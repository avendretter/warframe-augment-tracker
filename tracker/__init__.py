"""Warframe Augment Mod Profit Tracker — Flask application factory."""

import logging

from flask import Flask

from tracker.database import init_db, load_latest_prices, seed_mods
from tracker.fetcher import warm_cache
from tracker.routes import bp

logging.basicConfig(level=logging.INFO)


def create_app() -> Flask:
    from tracker import log_buffer
    log_buffer.setup()
    """Create and configure the Flask application."""
    app = Flask(__name__)

    from tracker.access import configure_access, install_access
    configure_access(app)
    install_access(app)

    # Database
    init_db()
    seed_mods()

    # Warm in-memory cache from last DB snapshot
    db_prices = load_latest_prices()
    if db_prices:
        warm_cache(db_prices)

    # Routes
    app.register_blueprint(bp)

    return app
