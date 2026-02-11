"""SQLite persistence layer for mod catalog and price snapshots."""

import json
import logging
import sqlite3

from tracker.augment_data import AUGMENT_MODS
from tracker.config import DB_PATH

logger = logging.getLogger(__name__)


def init_db():
    """Create the database and tables if they don't exist."""
    con = sqlite3.connect(DB_PATH)
    con.execute("PRAGMA journal_mode=WAL")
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


def get_price_history(slug, limit=500):
    """Return price history for a single mod."""
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    rows = con.execute(
        """SELECT fetched_at, min_price, median_price, avg_price,
                  live_sellers, total_sellers
           FROM price_snapshots
           WHERE slug = ?
           ORDER BY fetched_at DESC
           LIMIT ?""",
        (slug, limit),
    ).fetchall()
    con.close()
    return [dict(r) for r in rows]
