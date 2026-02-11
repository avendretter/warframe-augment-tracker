"""Flask routes and request handlers."""

import threading
import time
from datetime import datetime, timezone

from flask import Blueprint, jsonify, render_template

from tracker.augment_data import SYNDICATE_COLORS
from tracker.database import get_price_history
from tracker.fetcher import (
    build_mod_table,
    fetch_all_prices,
    get_fetch_progress,
    get_last_fetch_time,
    is_fetching,
)

bp = Blueprint("main", __name__)

_initial_fetch_started = False


@bp.before_app_request
def _trigger_initial_fetch():
    global _initial_fetch_started
    if not _initial_fetch_started:
        _initial_fetch_started = True
        thread = threading.Thread(target=fetch_all_prices, daemon=True)
        thread.start()


@bp.route("/")
def index():
    return render_template("index.html", syndicate_colors=SYNDICATE_COLORS)


@bp.route("/api/mods")
def api_mods():
    table = build_mod_table()
    last_fetch = get_last_fetch_time()
    cache_age = time.time() - last_fetch if last_fetch else None

    return jsonify({
        "mods": table,
        "cache_age_seconds": round(cache_age) if cache_age else None,
        "fetching": is_fetching(),
        "fetch_progress": get_fetch_progress(),
        "last_updated": (
            datetime.fromtimestamp(last_fetch, tz=timezone.utc).isoformat()
            if last_fetch else None
        ),
        "total_mods": len(table),
    })


@bp.route("/api/refresh", methods=["POST"])
def api_refresh():
    if not is_fetching():
        thread = threading.Thread(target=fetch_all_prices, daemon=True)
        thread.start()
        return jsonify({"status": "started"})
    return jsonify({"status": "already_running"})


@bp.route("/api/history/<slug>")
def api_history(slug):
    return jsonify(get_price_history(slug))
