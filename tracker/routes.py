"""Flask routes and request handlers."""

import threading
import time
from datetime import datetime, timezone

from flask import Blueprint, jsonify, render_template, request

from tracker.augment_data import SYNDICATE_COLORS, SYNDICATE_GROUPS
from tracker.database import get_price_history
from tracker.fetcher import (
    build_mod_table,
    fetch_all_prices,
    get_cached_prices,
    get_fetch_progress,
    get_last_fetch_time,
    is_fetching,
    set_user_order_slugs,
    set_user_orders_data,
    get_user_orders_data,
    _run_user_order_slugs_refresh_loop,
    _run_top10_refresh_loop,
)
from tracker.market_auth import (
    create_order,
    delete_order,
    update_order,
    fetch_user_orders,
    get_session_status,
    logout,
    restore_session,
    set_jwt,
    warm_augment_item_ids,
)
from tracker.websocket_client import start_ws_client, get_ws_status
from tracker.log_buffer import get_entries as get_log_entries

bp = Blueprint("main", __name__)

_initial_fetch_started = False
_augment_prewarm_started = False
_user_order_refresh_loop_started = False
_top10_refresh_loop_started = False
_ws_client_started = False


@bp.before_app_request
def _trigger_initial_fetch():
    if request.endpoint == "static":
        return
    global _initial_fetch_started, _augment_prewarm_started, _user_order_refresh_loop_started, _top10_refresh_loop_started, _ws_client_started
    if not _initial_fetch_started:
        _initial_fetch_started = True
        threading.Thread(target=fetch_all_prices, daemon=True).start()
    if not _augment_prewarm_started:
        _augment_prewarm_started = True
        threading.Thread(target=warm_augment_item_ids, daemon=True).start()
    if not _user_order_refresh_loop_started:
        _user_order_refresh_loop_started = True
        threading.Thread(target=_run_user_order_slugs_refresh_loop, daemon=True).start()
    if not _top10_refresh_loop_started:
        _top10_refresh_loop_started = True
        threading.Thread(target=_run_top10_refresh_loop, daemon=True).start()
    if not _ws_client_started:
        _ws_client_started = True
        restore_session()
        start_ws_client()


@bp.route("/")
def index():
    return render_template("index.html", syndicate_colors=SYNDICATE_COLORS, syndicate_groups=SYNDICATE_GROUPS)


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


# ─── Warframe.market authentication & orders ─────────────────────────────

@bp.route("/api/wfm/login", methods=["POST"])
def api_wfm_login():
    data = request.get_json(silent=True) or {}
    token = data.get("jwt", "").strip()

    if not token:
        return jsonify({"success": False, "error": "JWT token is required"}), 400

    result = set_jwt(token)
    status_code = 200 if result["success"] else 401
    return jsonify(result), status_code


@bp.route("/api/wfm/logout", methods=["POST"])
def api_wfm_logout():
    logout()
    return jsonify({"success": True})


@bp.route("/api/wfm/status")
def api_wfm_status():
    return jsonify(get_session_status())


@bp.route("/api/wfm/order", methods=["POST"])
def api_wfm_order():
    data = request.get_json(silent=True) or {}
    slug = data.get("slug", "").strip()
    platinum = data.get("platinum")
    quantity = data.get("quantity", 1)
    order_type = data.get("type", "sell")
    rank = data.get("rank", 0)
    visible = data.get("visible", True)

    if not slug:
        return jsonify({"success": False, "error": "Item slug is required"}), 400
    if not platinum or not isinstance(platinum, (int, float)) or platinum < 1:
        return jsonify({"success": False, "error": "Valid platinum price is required"}), 400

    result = create_order(
        slug=slug,
        platinum=int(platinum),
        quantity=int(quantity),
        order_type=order_type,
        rank=int(rank),
        visible=bool(visible),
    )
    status_code = 200 if result["success"] else 400
    return jsonify(result), status_code


@bp.route("/api/wfm/orders")
def api_wfm_orders():
    result = fetch_user_orders()
    if not result.get("success") or "orders" not in result:
        status_code = 200 if result.get("success") else 400
        return jsonify(result), status_code

    orders = result["orders"]
    prices = get_cached_prices()

    for o in orders:
        if o.get("type") != "sell" or not o.get("slug"):
            continue
        stats = prices.get(o["slug"])
        if not stats:
            o["market_min"] = None
            o["undercut"] = False
            o["next_lowest"] = None
            o["suggest_raise_to"] = None
            continue
        market_min = stats.get("min")
        user_price = o.get("platinum", 0)
        lowest_5 = stats.get("lowest_5") or []
        o["market_min"] = market_min
        o["undercut"] = market_min is not None and market_min < user_price
        # When we're the lowest, suggest raising to just below next seller
        o["next_lowest"] = None
        o["suggest_raise_to"] = None
        if not o["undercut"] and market_min is not None and user_price == market_min:
            next_above = [p for p in lowest_5 if p > user_price]
            if next_above:
                next_lowest = min(next_above)
                o["next_lowest"] = next_lowest
                o["suggest_raise_to"] = max(1, next_lowest - 1)

    # So we refresh prices only for these slugs every 1 min
    sell_slugs = {o["slug"] for o in orders if o.get("type") == "sell" and o.get("slug")}
    set_user_order_slugs(sell_slugs)

    # Cache orders for the notifications endpoint
    set_user_orders_data(orders)

    status_code = 200
    return jsonify(result), status_code


@bp.route("/debug")
def debug_page():
    return render_template("debug.html")


@bp.route("/api/debug")
def api_debug():
    last_fetch = get_last_fetch_time()
    ws = get_ws_status()
    return jsonify({
        "fetch": {
            "in_progress": is_fetching(),
            "progress": get_fetch_progress(),
            "last_updated": (
                datetime.fromtimestamp(last_fetch, tz=timezone.utc).isoformat()
                if last_fetch else None
            ),
        },
        "websocket": ws,
        "logs": get_log_entries(),
    })


@bp.route("/api/wfm/order/<order_id>", methods=["DELETE"])
def api_wfm_delete_order(order_id):
    result = delete_order(order_id)
    status_code = 200 if result["success"] else 400
    return jsonify(result), status_code


@bp.route("/api/wfm/order/<order_id>/visible", methods=["POST"])
def api_wfm_set_order_visible(order_id):
    data = request.get_json(silent=True) or {}
    visible = bool(data.get("visible", True))
    result = update_order(order_id, visible)
    status_code = 200 if result["success"] else 400
    return jsonify(result), status_code


# ─── Notifications ───────────────────────────────────────────────────────────

@bp.route("/api/notifications")
def api_notifications():
    from tracker.database import load_setting
    from tracker.augment_data import AUGMENT_MODS
    from tracker.market_auth import get_session_status

    threshold = int(load_setting("notification_threshold") or 20)
    if not get_session_status().get("logged_in"):
        return jsonify({"notifications": [], "threshold": threshold})

    prices = get_cached_prices()
    user_orders = get_user_orders_data()
    listed_slugs = {o["slug"] for o in user_orders if o.get("slug") and o.get("type") == "sell"}

    slug_to_name = {data["slug"]: name for name, data in AUGMENT_MODS.items()}
    notifications = []

    # Undercut: sell orders where market min < user's price
    for order in user_orders:
        if order.get("type") != "sell" or not order.get("slug"):
            continue
        if order.get("undercut"):
            notifications.append({
                "type": "undercut",
                "slug": order["slug"],
                "mod_name": order.get("mod_name", order["slug"]),
                "your_price": order.get("platinum"),
                "market_min": order.get("market_min"),
            })

    # Profitable: not listed, median >= threshold
    for slug, stats in prices.items():
        if not stats or slug in listed_slugs:
            continue
        if stats.get("median", 0) >= threshold:
            notifications.append({
                "type": "profitable",
                "slug": slug,
                "mod_name": slug_to_name.get(slug, slug),
                "median": stats["median"],
                "min": stats["min"],
                "suggested_price": max(1, stats["min"] - 1),
            })

    return jsonify({"notifications": notifications, "threshold": threshold})


@bp.route("/api/settings/threshold", methods=["GET", "POST"])
def api_settings_threshold():
    from tracker.database import load_setting, save_setting
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        try:
            val = max(1, int(data.get("threshold", 20)))
        except (ValueError, TypeError):
            val = 20
        save_setting("notification_threshold", str(val))
        return jsonify({"threshold": val})
    return jsonify({"threshold": int(load_setting("notification_threshold") or 20)})
