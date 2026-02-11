import json
import os
import sqlite3
import time
import threading
import logging
from datetime import datetime, timezone
from pathlib import Path

import requests
from flask import Flask, render_template, jsonify

from augment_data import AUGMENT_MODS, STANDING_COST, SYNDICATE_COLORS

app = Flask(__name__)
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

API_BASE = "https://api.warframe.market/v2"
RATE_LIMIT_DELAY = 0.35  # ~3 req/s
CACHE_TTL = 300  # 5 minutes
DB_PATH = Path(os.environ.get("DB_PATH", Path(__file__).parent / "augment_prices.db"))

_price_cache = {}
_cache_lock = threading.Lock()
_last_full_fetch = 0
_fetch_in_progress = False
_fetch_progress = {"current": 0, "total": 0}


# ─── SQLite ─────────────────────────────────────────────────────────────

def init_db():
    """Create the database and tables if they don't exist."""
    con = sqlite3.connect(DB_PATH)
    con.execute("PRAGMA journal_mode=WAL")  # better for concurrent reads
    con.executescript("""
        CREATE TABLE IF NOT EXISTS mods (
            slug        TEXT PRIMARY KEY,
            name        TEXT NOT NULL,
            warframe    TEXT NOT NULL,
            syndicates  TEXT NOT NULL          -- JSON array
        );

        CREATE TABLE IF NOT EXISTS price_snapshots (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            slug          TEXT NOT NULL REFERENCES mods(slug),
            fetched_at    TEXT NOT NULL,        -- ISO-8601 UTC
            min_price     INTEGER,
            max_price     INTEGER,
            median_price  INTEGER,
            avg_price     REAL,
            live_sellers  INTEGER,
            total_sellers INTEGER,
            lowest_5      TEXT                  -- JSON array
        );

        CREATE INDEX IF NOT EXISTS idx_snapshots_slug
            ON price_snapshots(slug);
        CREATE INDEX IF NOT EXISTS idx_snapshots_fetched
            ON price_snapshots(fetched_at);
    """)
    con.close()
    logger.info("Database ready at %s", DB_PATH)


def seed_mods():
    """Insert / update the static mod catalog from augment_data."""
    con = sqlite3.connect(DB_PATH)
    for name, data in AUGMENT_MODS.items():
        con.execute(
            """INSERT INTO mods (slug, name, warframe, syndicates)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(slug) DO UPDATE SET
                   name       = excluded.name,
                   warframe   = excluded.warframe,
                   syndicates = excluded.syndicates""",
            (data["slug"], name, data["warframe"], json.dumps(data["syndicates"])),
        )
    con.commit()
    con.close()
    logger.info("Seeded %d mods into database", len(AUGMENT_MODS))


def save_price_snapshot(slug, stats, fetched_at):
    """Write one price snapshot row to the database."""
    con = sqlite3.connect(DB_PATH)
    con.execute(
        """INSERT INTO price_snapshots
           (slug, fetched_at, min_price, max_price, median_price,
            avg_price, live_sellers, total_sellers, lowest_5)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            slug,
            fetched_at,
            stats["min"],
            stats["max"],
            stats["median"],
            stats["avg"],
            stats["live_sellers"],
            stats["total_sellers"],
            json.dumps(stats["lowest_5"]),
        ),
    )
    con.commit()
    con.close()


def load_latest_prices():
    """Load the most recent price snapshot for every mod from the DB.
    Used to warm the in-memory cache on startup so the UI isn't empty."""
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    rows = con.execute("""
        SELECT ps.*
        FROM price_snapshots ps
        INNER JOIN (
            SELECT slug, MAX(fetched_at) AS latest
            FROM price_snapshots
            GROUP BY slug
        ) latest ON ps.slug = latest.slug AND ps.fetched_at = latest.latest
    """).fetchall()
    con.close()

    prices = {}
    for r in rows:
        prices[r["slug"]] = {
            "min": r["min_price"],
            "max": r["max_price"],
            "median": r["median_price"],
            "avg": r["avg_price"],
            "live_sellers": r["live_sellers"],
            "total_sellers": r["total_sellers"],
            "lowest_5": json.loads(r["lowest_5"]) if r["lowest_5"] else [],
        }
    return prices


# ─── API fetching ───────────────────────────────────────────────────────

def _get_headers():
    return {
        "User-Agent": "WFAugmentTracker/1.0",
        "Accept": "application/json",
        "Language": "en",
    }


def fetch_item_orders(slug):
    """Fetch live orders for an item from warframe.market v2 API."""
    url = f"{API_BASE}/orders/item/{slug}"
    try:
        resp = requests.get(url, headers=_get_headers(), timeout=15)
        if resp.status_code == 200:
            return resp.json().get("data", [])
        logger.warning("Failed to fetch orders for %s: HTTP %d", slug, resp.status_code)
    except requests.RequestException as e:
        logger.warning("Error fetching orders for %s: %s", slug, e)
    return []


def compute_price_stats(orders):
    """Compute price statistics from orders, focusing on online/ingame sellers."""
    sell_orders = [
        o for o in orders
        if o.get("type") == "sell" and o.get("visible", True)
    ]

    live_sells = [
        o for o in sell_orders
        if o.get("user", {}).get("status") in ("ingame", "online")
    ]

    relevant = live_sells if live_sells else sell_orders

    if not relevant:
        return None

    prices = sorted(o["platinum"] for o in relevant)
    total = len(prices)

    return {
        "min": prices[0],
        "max": prices[-1],
        "median": prices[total // 2],
        "avg": round(sum(prices) / total, 1),
        "total_sellers": len(sell_orders),
        "live_sellers": len(live_sells),
        "lowest_5": prices[:5],
    }


def fetch_all_prices():
    """Fetch prices for all augment mods. Rate-limited. Writes to DB + cache."""
    global _last_full_fetch, _fetch_in_progress, _fetch_progress

    if _fetch_in_progress:
        return

    _fetch_in_progress = True
    results = {}
    slugs = [(name, data["slug"]) for name, data in AUGMENT_MODS.items()]
    total = len(slugs)
    _fetch_progress = {"current": 0, "total": total}
    fetched_at = datetime.now(timezone.utc).isoformat()

    logger.info("Starting price fetch for %d augment mods...", total)

    for i, (name, slug) in enumerate(slugs):
        orders = fetch_item_orders(slug)
        stats = compute_price_stats(orders)

        if stats:
            results[slug] = stats
            # Persist to SQLite
            try:
                save_price_snapshot(slug, stats, fetched_at)
            except Exception as e:
                logger.warning("DB write failed for %s: %s", slug, e)

            logger.info("[%d/%d] %s: %dp min (%d live sellers)",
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

    _fetch_in_progress = False
    logger.info("Price fetch complete. Got data for %d/%d mods.",
                sum(1 for v in results.values() if v), total)


def get_cached_prices():
    """Return cached prices, trigger refresh if stale."""
    with _cache_lock:
        age = time.time() - _last_full_fetch
        if age > CACHE_TTL and not _fetch_in_progress:
            thread = threading.Thread(target=fetch_all_prices, daemon=True)
            thread.start()
        return dict(_price_cache)


def build_mod_table():
    """Build the full mod table with prices."""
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
            entry["min_price"] = stats["min"]
            entry["median_price"] = stats["median"]
            entry["avg_price"] = stats["avg"]
            entry["live_sellers"] = stats["live_sellers"]
            entry["total_sellers"] = stats["total_sellers"]
            entry["lowest_5"] = stats["lowest_5"]
            entry["has_data"] = True
        else:
            entry["min_price"] = 0
            entry["median_price"] = 0
            entry["avg_price"] = 0
            entry["live_sellers"] = 0
            entry["total_sellers"] = 0
            entry["lowest_5"] = []
            entry["has_data"] = False

        table.append(entry)

    table.sort(key=lambda x: x["median_price"], reverse=True)
    return table


# ─── Routes ─────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html",
                           syndicate_colors=SYNDICATE_COLORS)


@app.route("/api/mods")
def api_mods():
    table = build_mod_table()
    cache_age = time.time() - _last_full_fetch if _last_full_fetch else None
    return jsonify({
        "mods": table,
        "cache_age_seconds": round(cache_age) if cache_age else None,
        "fetching": _fetch_in_progress,
        "fetch_progress": _fetch_progress if _fetch_in_progress else None,
        "last_updated": (
            datetime.fromtimestamp(_last_full_fetch, tz=timezone.utc).isoformat()
            if _last_full_fetch else None
        ),
        "total_mods": len(table),
    })


@app.route("/api/refresh", methods=["POST"])
def api_refresh():
    if not _fetch_in_progress:
        thread = threading.Thread(target=fetch_all_prices, daemon=True)
        thread.start()
        return jsonify({"status": "started"})
    return jsonify({"status": "already_running"})


@app.route("/api/history/<slug>")
def api_history(slug):
    """Return price history for a single mod (all snapshots)."""
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    rows = con.execute(
        """SELECT fetched_at, min_price, median_price, avg_price,
                  live_sellers, total_sellers
           FROM price_snapshots
           WHERE slug = ?
           ORDER BY fetched_at DESC
           LIMIT 500""",
        (slug,),
    ).fetchall()
    con.close()
    return jsonify([dict(r) for r in rows])


# ─── Startup ────────────────────────────────────────────────────────────

# Initialize DB and seed mod catalog at import time
init_db()
seed_mods()

# Warm the in-memory cache from the last DB snapshot so the UI isn't
# blank while the first live fetch runs
_db_prices = load_latest_prices()
if _db_prices:
    _price_cache.update(_db_prices)
    _last_full_fetch = time.time()
    logger.info("Warmed cache from DB: %d mods with saved prices", len(_db_prices))

_initial_fetch_started = False


@app.before_request
def _trigger_initial_fetch():
    global _initial_fetch_started
    if not _initial_fetch_started:
        _initial_fetch_started = True
        thread = threading.Thread(target=fetch_all_prices, daemon=True)
        thread.start()


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5050)
