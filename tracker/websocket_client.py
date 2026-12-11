"""WebSocket client for warframe.market real-time order feed.

Subscribes to @wfm|cmd/subscribe/newOrders on wss://ws.warframe.market/socket
with subprotocol "wfm".  When a new visible sell order arrives for an augment
mod we track, the slug is queued for a fresh REST-API fetch so the price cache
gets accurate stats (not just the single new data point).
"""

import asyncio
import json
import logging
import threading
import time
import uuid
from collections import deque

logger = logging.getLogger(__name__)

WS_URL = "wss://ws.warframe.market/socket"
WS_SUBPROTOCOL = "wfm"

_ws_connected = False

# Deduped refresh queue: set for O(1) membership, deque for ordered pop
_ws_pending: set = set()
_ws_deque: deque = deque()
_ws_lock = threading.Lock()

_augment_slug_set: frozenset | None = None

# Circular buffer of last 50 WS events (newest first)
_recent_events: deque = deque(maxlen=50)
_events_lock = threading.Lock()


def _get_augment_slugs() -> frozenset:
    global _augment_slug_set
    if _augment_slug_set is None:
        from tracker.augment_data import AUGMENT_MODS
        _augment_slug_set = frozenset(m["slug"] for m in AUGMENT_MODS.values())
    return _augment_slug_set


def is_ws_connected() -> bool:
    return _ws_connected


def get_ws_status() -> dict:
    """Return WS connection status and recent events for monitoring."""
    with _ws_lock:
        pending = len(_ws_pending)
    with _events_lock:
        events = list(_recent_events)
    return {
        "connected": _ws_connected,
        "refresh_queue_size": pending,
        "recent_events": events,
    }


def _queue_refresh(slug: str) -> None:
    with _ws_lock:
        if slug not in _ws_pending:
            _ws_pending.add(slug)
            _ws_deque.append(slug)


def _run_refresh_processor() -> None:
    """Rate-limited thread: fetch fresh REST data for WS-notified slugs."""
    # Lazy imports keep startup import order clean
    from tracker.fetcher import (
        fetch_item_orders,
        compute_price_stats,
        _cache_lock,
        _price_cache,
    )
    from tracker.database import save_price_snapshot
    from datetime import datetime, timezone
    from tracker.config import RATE_LIMIT_DELAY

    while True:
        slug = None
        with _ws_lock:
            if _ws_deque:
                slug = _ws_deque.popleft()
                _ws_pending.discard(slug)

        if slug:
            try:
                orders = fetch_item_orders(slug)
                stats = compute_price_stats(orders)
                if stats:
                    with _cache_lock:
                        _price_cache[slug] = stats
                    fetched_at = datetime.now(timezone.utc).isoformat()
                    try:
                        save_price_snapshot(slug, stats, fetched_at)
                    except Exception as e:
                        logger.warning("WS refresh DB write for %s: %s", slug, e)
                    logger.info(
                        "WS refresh %s: %dp min (%d live sellers)",
                        slug, stats["min"], stats["live_sellers"],
                    )
            except Exception as e:
                logger.warning("WS refresh failed for %s: %s", slug, e)
            time.sleep(RATE_LIMIT_DELAY)
        else:
            time.sleep(1)


async def _ws_loop() -> None:
    """Async receive loop; reconnects with exponential backoff on failure."""
    from websockets.asyncio.client import connect
    from tracker.market_auth import _item_id_reverse

    global _ws_connected
    augment_slugs = _get_augment_slugs()
    backoff = 5

    while True:
        try:
            async with connect(
                WS_URL,
                subprotocols=[WS_SUBPROTOCOL],
                # WFM server manages its own keepalive; disable library pings
                ping_interval=None,
            ) as ws:
                _ws_connected = True
                backoff = 5
                logger.info("WFM WebSocket connected")

                await ws.send(json.dumps({
                    "route": "@wfm|cmd/subscribe/newOrders",
                    "id": str(uuid.uuid4()),
                    "payload": {"platform": "pc", "crossplay": True},
                }))

                async for raw in ws:
                    try:
                        msg = json.loads(raw)
                    except json.JSONDecodeError:
                        continue

                    if msg.get("route") != "@wfm|event/subscriptions/newOrder":
                        continue

                    payload = msg.get("payload", {})
                    if not isinstance(payload, dict):
                        continue
                    if payload.get("type") != "sell" or not payload.get("visible", True):
                        continue

                    item_id = str(payload.get("itemId", ""))
                    slug = _item_id_reverse.get(item_id)
                    if not slug or slug not in augment_slugs:
                        continue

                    _queue_refresh(slug)

                    import time as _time
                    event = {
                        "ts": _time.time(),
                        "slug": slug,
                        "platinum": payload.get("platinum", 0),
                        "user": payload.get("user", {}).get("ingameName", "?"),
                        "status": payload.get("user", {}).get("status", "?"),
                    }
                    with _events_lock:
                        _recent_events.appendleft(event)

                    logger.info(
                        "WS newOrder: %s %dp by %s (%s)",
                        slug,
                        payload.get("platinum", 0),
                        payload.get("user", {}).get("ingameName", "?"),
                        payload.get("user", {}).get("status", "?"),
                    )

        except Exception as e:
            _ws_connected = False
            logger.warning("WS disconnected: %s — retry in %ds", e, backoff)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 120)


def _run_ws_thread() -> None:
    """Wait for augment prewarm (so item IDs are known), then run the WS loop."""
    import tracker.market_auth as _ma

    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        with _ma._augment_prewarm_lock:
            if _ma._augment_prewarm_done:
                break
        time.sleep(2)

    asyncio.run(_ws_loop())


def start_ws_client() -> None:
    """Start the WebSocket client and refresh-processor daemon threads."""
    threading.Thread(target=_run_ws_thread, daemon=True, name="ws-client").start()
    threading.Thread(target=_run_refresh_processor, daemon=True, name="ws-refresh").start()
    logger.info("WFM WebSocket client threads started")
