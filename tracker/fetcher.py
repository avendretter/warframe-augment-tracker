"""Warframe.market API client and in-memory price cache."""

import logging
import threading
import time
from datetime import datetime, timezone

import requests

from tracker.augment_data import AUGMENT_MODS, STANDING_COST
from tracker.config import API_BASE, CACHE_TTL, RATE_LIMIT_DELAY, USER_AGENT
from tracker.database import save_price_snapshot

logger = logging.getLogger(__name__)


# ─── Module-level cache state ───────────────────────────────────────────

_price_cache: dict = {}
_cache_lock = threading.Lock()
_last_full_fetch: float = 0
_fetch_in_progress_event = threading.Event()
_fetch_progress: dict = {"current": 0, "total": 0}

# Slugs the user has active sell orders on; refreshed every 1 min (only these items)
_user_order_slugs: set = set()
_user_order_slugs_lock = threading.Lock()


# ─── Public accessors ───────────────────────────────────────────────────

def get_last_fetch_time() -> float:
    return _last_full_fetch


def is_fetching() -> bool:
    return _fetch_in_progress_event.is_set()


def get_fetch_progress() -> dict | None:
    return dict(_fetch_progress) if _fetch_in_progress_event.is_set() else None


def warm_cache(prices: dict) -> None:
    """Populate the in-memory cache (e.g. from DB on startup)."""
    global _last_full_fetch
    with _cache_lock:
        _price_cache.update(prices)
        _last_full_fetch = time.time()
    logger.info("Warmed cache with %d mods", len(prices))


# ─── API helpers ─────────────────────────────────────────────────────────

def _get_headers():
    return {
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
        "Language": "en",
    }


def fetch_item_orders(slug: str) -> list:
    """Fetch live orders for an item from warframe.market v2 API.

    Retries up to 3 times on 429 (with Retry-After backoff) and 5xx errors.
    """
    url = f"{API_BASE}/orders/item/{slug}"
    for attempt in range(3):
        try:
            t0 = time.time()
            resp = requests.get(url, headers=_get_headers(), timeout=15)
            elapsed = time.time() - t0
            if resp.status_code == 200:
                data = resp.json().get("data", [])
                logger.info("GET /orders/item/%s → 200 (%.2fs, %d orders)", slug, elapsed, len(data))
                return data
            if resp.status_code == 429:
                retry_after = int(resp.headers.get("Retry-After", 5 * (attempt + 1)))
                logger.warning("GET /orders/item/%s → 429 — retry in %ds", slug, retry_after)
                time.sleep(retry_after)
                continue
            if resp.status_code >= 500:
                wait = 2 ** attempt
                logger.warning("GET /orders/item/%s → %d — retry in %ds", slug, resp.status_code, wait)
                time.sleep(wait)
                continue
            logger.warning("GET /orders/item/%s → %d", slug, resp.status_code)
            return []
        except requests.RequestException as e:
            wait = 2 ** attempt
            logger.warning("GET /orders/item/%s → error: %s — retry in %ds", slug, e, wait)
            time.sleep(wait)
    return []


def compute_price_stats(orders: list) -> dict | None:
    """Compute price statistics from orders.

    All stats use only online+ingame sellers (tradeable offers).
    Falls back to all visible sell orders when no live sellers exist.
    """
    sell_orders = [
        o for o in orders
        if o.get("type") == "sell" and o.get("visible", True)
    ]

    live_sells = [
        o for o in sell_orders
        if o.get("user", {}).get("status") in ("ingame", "online")
    ]

    if not sell_orders:
        return None

    tradeable = live_sells if live_sells else sell_orders
    tradeable_prices = sorted(o["platinum"] for o in tradeable)
    total = len(tradeable_prices)
    mid = total // 2
    median = (tradeable_prices[mid] if total % 2 else (tradeable_prices[mid - 1] + tradeable_prices[mid]) // 2)

    return {
        "min": tradeable_prices[0],
        "max": tradeable_prices[-1],
        "median": median,
        "avg": round(sum(tradeable_prices) / total, 1),
        "total_sellers": len(sell_orders),
        "live_sellers": len(live_sells),
        "lowest_5": tradeable_prices[:5],
    }


# ─── Full fetch ──────────────────────────────────────────────────────────

def fetch_all_prices() -> None:
    """Fetch prices for all augment mods. Rate-limited. Writes to DB + cache."""
    global _last_full_fetch, _fetch_progress

    if _fetch_in_progress_event.is_set():
        return

    _fetch_in_progress_event.set()
    results = {}
    slugs = [(name, data["slug"]) for name, data in AUGMENT_MODS.items()]
    total = len(slugs)
    _fetch_progress = {"current": 0, "total": total}
    fetched_at = datetime.now(timezone.utc).isoformat()

    logger.info("Starting price fetch for %d augment mods...", total)

    try:
        for i, (name, slug) in enumerate(slugs):
            orders = fetch_item_orders(slug)
            stats = compute_price_stats(orders)

            if stats:
                results[slug] = stats
                try:
                    save_price_snapshot(slug, stats, fetched_at)
                except Exception as e:
                    logger.warning("DB write failed for %s: %s", slug, e)

                logger.debug("[%d/%d] %s: %dp min (%d live sellers)",
                             i + 1, total, name, stats["min"], stats["live_sellers"])
            else:
                results[slug] = None
                logger.info("[%d/%d] %s: no data", i + 1, total, name)

            _fetch_progress["current"] = i + 1

            # Update in-memory cache progressively
            if (i + 1) % 10 == 0 or i == total - 1:
                with _cache_lock:
                    _price_cache.update(results)

            time.sleep(RATE_LIMIT_DELAY)

        with _cache_lock:
            _price_cache.clear()
            _price_cache.update(results)
            _last_full_fetch = time.time()

        logger.info("Price fetch complete. Got data for %d/%d mods.",
                    sum(1 for v in results.values() if v), total)
    finally:
        _fetch_in_progress_event.clear()


# ─── User-order cache (for notifications) ───────────────────────────────────

_user_orders_data: list = []
_user_orders_data_lock = threading.Lock()


def set_user_orders_data(orders: list) -> None:
    with _user_orders_data_lock:
        _user_orders_data.clear()
        _user_orders_data.extend(orders)


def get_user_orders_data() -> list:
    with _user_orders_data_lock:
        return list(_user_orders_data)


# ─── User-order slugs refresh (every 1 min, only those items) ─────────────

def set_user_order_slugs(slugs: set) -> None:
    """Set the list of slugs the user has active sell orders on.
    Prices for these slugs are refreshed every 1 min."""
    with _user_order_slugs_lock:
        _user_order_slugs.clear()
        _user_order_slugs.update(slugs)


def get_user_order_slugs() -> list:
    """Return a copy of slugs to refresh (for the background loop)."""
    with _user_order_slugs_lock:
        return list(_user_order_slugs)


def refresh_prices_for_slugs(slugs: list) -> None:
    """Fetch and update cache (and DB) for the given slugs only. Rate-limited."""
    if not slugs:
        return
    fetched_at = datetime.now(timezone.utc).isoformat()
    for slug in slugs:
        try:
            orders = fetch_item_orders(slug)
            stats = compute_price_stats(orders)
            with _cache_lock:
                if stats:
                    _price_cache[slug] = stats
                    try:
                        save_price_snapshot(slug, stats, fetched_at)
                    except Exception as e:
                        logger.warning("DB write failed for %s: %s", slug, e)
                else:
                    _price_cache[slug] = None
        except Exception as e:
            logger.warning("Refresh price for %s failed: %s", slug, e)
        time.sleep(RATE_LIMIT_DELAY)
    logger.debug("Refreshed prices for %d user-order slugs", len(slugs))


def _run_user_order_slugs_refresh_loop() -> None:
    """Background loop: every 60s refresh prices only for slugs the user has orders on."""
    while True:
        time.sleep(60)
        slugs = get_user_order_slugs()
        if slugs:
            refresh_prices_for_slugs(slugs)


def _get_top10_slugs() -> list[str]:
    """Return slugs of the top 10 mods by median price from current cache."""
    with _cache_lock:
        ranked = sorted(
            ((slug, stats["median"]) for slug, stats in _price_cache.items() if stats),
            key=lambda x: x[1],
            reverse=True,
        )
    return [slug for slug, _ in ranked[:10]]


def _run_top10_refresh_loop() -> None:
    """Continuously refresh top-10 mods by median price, one at a time, in a round-robin."""
    # Wait for the initial full fetch to finish before starting
    while _last_full_fetch == 0 or _fetch_in_progress_event.is_set():
        time.sleep(5)

    idx = 0
    top10 = _get_top10_slugs()
    fetched_at = datetime.now(timezone.utc).isoformat()

    while True:
        if not top10:
            time.sleep(10)
            top10 = _get_top10_slugs()
            continue

        slug = top10[idx]
        try:
            orders = fetch_item_orders(slug)
            stats = compute_price_stats(orders)
            if stats:
                with _cache_lock:
                    _price_cache[slug] = stats
                try:
                    save_price_snapshot(slug, stats, fetched_at)
                except Exception as e:
                    logger.warning("DB write failed for top-10 %s: %s", slug, e)
            logger.debug("Top-10 refresh [%d/10] %s: %dp", idx + 1, slug, stats["min"] if stats else 0)
        except Exception as e:
            logger.warning("Top-10 refresh failed for %s: %s", slug, e)

        idx += 1
        if idx >= len(top10):
            idx = 0
            top10 = _get_top10_slugs()
            fetched_at = datetime.now(timezone.utc).isoformat()

        time.sleep(RATE_LIMIT_DELAY)


# ─── Cache access ────────────────────────────────────────────────────────

def get_cached_prices() -> dict:
    """Return cached prices, trigger refresh if stale."""
    with _cache_lock:
        age = time.time() - _last_full_fetch
        if age > CACHE_TTL and not _fetch_in_progress_event.is_set():
            thread = threading.Thread(target=fetch_all_prices, daemon=True)
            thread.start()
        return dict(_price_cache)


def build_mod_table() -> list[dict]:
    """Build the full mod table with current prices."""
    prices = get_cached_prices()
    table = []

    for mod_name, mod_data in AUGMENT_MODS.items():
        slug = mod_data["slug"]
        stats = prices.get(slug)

        entry = {
            "name": mod_name,
            "warframe": mod_data["warframe"],
            "syndicates": mod_data["syndicates"],
            "slug": slug,
            "market_url": f"https://warframe.market/items/{slug}",
            "standing_cost": STANDING_COST,
        }

        if stats:
            entry.update({
                "min_price": stats["min"],
                "median_price": stats["median"],
                "avg_price": stats["avg"],
                "live_sellers": stats["live_sellers"],
                "total_sellers": stats["total_sellers"],
                "lowest_5": stats["lowest_5"],
                "has_data": True,
            })
        else:
            entry.update({
                "min_price": 0,
                "median_price": 0,
                "avg_price": 0,
                "live_sellers": 0,
                "total_sellers": 0,
                "lowest_5": [],
                "has_data": False,
            })

        table.append(entry)

    table.sort(key=lambda x: x["median_price"], reverse=True)
    return table
