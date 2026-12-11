"""SQLite persistence layer for mod catalog and price snapshots."""

import json
import logging
import sqlite3

from tracker.augment_data import AUGMENT_MODS
from tracker.config import DB_PATH

logger = logging.getLogger(__name__)


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def init_db():
    """Create the database and tables if they don't exist."""
    with _connect() as con:
        con.execute("PRAGMA journal_mode=WAL")
        con.executescript("""
            CREATE TABLE IF NOT EXISTS mods (
                slug        TEXT PRIMARY KEY,
                name        TEXT NOT NULL,
                warframe    TEXT NOT NULL,
                syndicates  TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS price_snapshots (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                slug          TEXT NOT NULL REFERENCES mods(slug),
                fetched_at    TEXT NOT NULL,
                min_price     INTEGER,
                max_price     INTEGER,
                median_price  INTEGER,
                avg_price     REAL,
                live_sellers  INTEGER,
                total_sellers INTEGER,
                lowest_5      TEXT
            );

            CREATE INDEX IF NOT EXISTS idx_snapshots_slug
                ON price_snapshots(slug);
            CREATE INDEX IF NOT EXISTS idx_snapshots_fetched
                ON price_snapshots(fetched_at);

            CREATE TABLE IF NOT EXISTS settings (
                key   TEXT PRIMARY KEY,
                value TEXT
            );
        """)
    logger.info("Database ready at %s", DB_PATH)


def seed_mods():
    """Insert / update the static mod catalog from augment_data."""
    with _connect() as con:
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
    logger.info("Seeded %d mods into database", len(AUGMENT_MODS))


def save_price_snapshot(slug, stats, fetched_at):
    """Write one price snapshot row to the database."""
    with _connect() as con:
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


def load_latest_prices():
    """Load the most recent price snapshot for every mod from the DB.
    Used to warm the in-memory cache on startup so the UI isn't empty."""
    with _connect() as con:
        rows = con.execute("""
            SELECT ps.*
            FROM price_snapshots ps
            INNER JOIN (
                SELECT slug, MAX(fetched_at) AS latest
                FROM price_snapshots
                GROUP BY slug
            ) latest ON ps.slug = latest.slug AND ps.fetched_at = latest.latest
        """).fetchall()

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
    with _connect() as con:
        rows = con.execute(
            """SELECT fetched_at, min_price, median_price, avg_price,
                      live_sellers, total_sellers
               FROM price_snapshots
               WHERE slug = ?
               ORDER BY fetched_at DESC
               LIMIT ?""",
            (slug, limit),
        ).fetchall()
    return [dict(r) for r in rows]


def save_setting(key: str, value: str | None) -> None:
    with _connect() as con:
        if value is None:
            con.execute("DELETE FROM settings WHERE key = ?", (key,))
        else:
            con.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )


def load_setting(key: str) -> str | None:
    with _connect() as con:
        row = con.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None
