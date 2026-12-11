"""Application configuration."""

import os
from pathlib import Path

# ─── Warframe.market API ────────────────────────────────────────────────

API_BASE = "https://api.warframe.market/v2"
RATE_LIMIT_DELAY = float(os.environ.get("RATE_LIMIT_DELAY", 0.35))
USER_AGENT = "WFAugmentTracker/1.0"

# ─── Price cache ────────────────────────────────────────────────────────

CACHE_TTL = int(os.environ.get("CACHE_TTL", 300))  # seconds

# ─── Database ───────────────────────────────────────────────────────────

DB_PATH = Path(
    os.environ.get("DB_PATH", Path(__file__).resolve().parent.parent / "data" / "augment_prices.db")
)

# ─── Server ─────────────────────────────────────────────────────────────

HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", 5050))
