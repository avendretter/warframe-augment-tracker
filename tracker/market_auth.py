"""Warframe.market authentication and order management.

The user logs in on warframe.market in their browser, then copies the JWT
cookie value from DevTools → Application → Cookies.  We decode the JWT
locally (no API validation call needed) and store it for order creation.

Designed for a single-user, self-hosted tool.
"""

import base64
import json
import logging
import re
import threading

import requests

from tracker.config import USER_AGENT

logger = logging.getLogger(__name__)

# ─── Module-level session state ──────────────────────────────────────────

_session_lock = threading.Lock()
_jwt_token: str | None = None
_user_info: dict | None = None
_item_id_cache: dict[str, str] = {}        # slug → item_id
_item_id_reverse: dict[str, str] = {}      # item_id → slug
_item_name_cache: dict[str, str] = {}      # item_id → display name
_full_item_cache_built = False              # True once v1 bulk fetch succeeded
_augment_prewarm_done = False               # True once v2 augment slug→id prewarm finished
_augment_prewarm_lock = threading.Lock()

WFM_API_V1 = "https://api.warframe.market/v1"
WFM_API_V2 = "https://api.warframe.market/v2"
WFM_ORIGIN = "https://warframe.market"


# ─── Internal helpers ────────────────────────────────────────────────────

def _base_headers() -> dict:
    return {
        "User-Agent": USER_AGENT,
        "Accept": "application/json, text/plain, */*",
        "Language": "en",
        "Platform": "pc",
        "Crossplay": "true",
        "Origin": WFM_ORIGIN,
        "Referer": f"{WFM_ORIGIN}/",
    }


def _auth_headers() -> dict:
    """Return headers with JWT cookie for authenticated requests."""
    headers = _base_headers()
    if _jwt_token:
        headers["Cookie"] = f"JWT={_jwt_token}"
    return headers


def _decode_jwt_payload(jwt: str) -> dict | None:
    """Decode the payload section of a JWT (no signature verification)."""
    try:
        parts = jwt.split(".")
        if len(parts) < 2:
            return None
        payload_b64 = parts[1]
        payload_b64 += "=" * (-len(payload_b64) % 4)  # fix padding
        payload_bytes = base64.urlsafe_b64decode(payload_b64)
        return json.loads(payload_bytes)
    except Exception:
        return None


def _clean_jwt_input(raw: str) -> str | None:
    """Extract a bare JWT token from various input formats.

    Handles:
      - bare token:  eyJ0eXAi...
      - cookie line:  JWT=eyJ0eXAi...; other=stuff
      - full cookie string with JWT somewhere inside
    """
    raw = raw.strip()
    if not raw:
        return None

    # If it looks like a cookie string, pull the JWT out
    match = re.search(r'(?:^|;\s*)JWT=([^\s;]+)', raw)
    if match:
        return match.group(1)

    # Already a bare token (starts with eyJ)
    if raw.startswith("eyJ"):
        return raw

    return None


# ─── Authentication ──────────────────────────────────────────────────────

def set_jwt(raw_input: str) -> dict:
    """Accept a JWT token (or cookie string containing one), store it.

    Decodes the JWT to verify it's well-formed, then calls ``/v2/me``
    to fetch the in-game name.
    """
    global _jwt_token, _user_info

    jwt = _clean_jwt_input(raw_input)
    if not jwt:
        return {"success": False, "error": "No valid JWT token found in the input"}

    # Decode to verify it's a real JWT
    payload = _decode_jwt_payload(jwt)
    if not payload:
        return {"success": False, "error": "Could not decode token — make sure you copied the full value"}

    # Fetch the user profile via /v2/me
    user = _fetch_me(jwt)

    with _session_lock:
        _jwt_token = jwt
        _user_info = user

    from tracker.database import save_setting
    save_setting("jwt", jwt)

    logger.info("JWT stored — logged in as %s", user.get("ingame_name", "?"))
    return {
        "success": True,
        "user": user,
    }


def _fetch_me(jwt: str) -> dict:
    """Call GET /v2/me with the JWT cookie to get the current user profile."""
    headers = _auth_headers_with(jwt)

    try:
        resp = requests.get(f"{WFM_API_V2}/me", headers=headers, timeout=10)
        logger.info("/v2/me → HTTP %d", resp.status_code)

        if resp.status_code == 200:
            data = resp.json().get("data", {})
            name = data.get("ingameName") or data.get("ingame_name")
            if name:
                return {"ingame_name": name, "avatar": data.get("avatar")}
    except requests.RequestException as e:
        logger.warning("/v2/me request failed: %s", e)

    return {"ingame_name": "Connected"}


def _auth_headers_with(jwt: str) -> dict:
    """Build full browser-like auth headers for a given JWT."""
    return {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/142.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json, text/plain, */*",
        "Language": "en",
        "Platform": "pc",
        "Crossplay": "true",
        "Origin": WFM_ORIGIN,
        "Referer": f"{WFM_ORIGIN}/",
        "Cookie": f"JWT={jwt}",
    }


def logout() -> None:
    """Clear the stored session."""
    global _jwt_token, _user_info
    with _session_lock:
        _jwt_token = None
        _user_info = None
    from tracker.database import save_setting
    save_setting("jwt", None)
    logger.info("Logged out from warframe.market")


def restore_session() -> None:
    """Load a persisted JWT from the DB and re-authenticate with WFM.

    Called at startup so the user stays logged in across container restarts.
    """
    from tracker.database import load_setting
    stored = load_setting("jwt")
    if not stored:
        return
    logger.info("Restoring persisted JWT session…")
    result = set_jwt(stored)
    if not result.get("success"):
        logger.warning("Persisted JWT invalid or expired — clearing it")


def get_session_status() -> dict:
    """Return current login status and basic user info."""
    with _session_lock:
        if _jwt_token and _user_info:
            return {
                "logged_in": True,
                "user": {
                    "ingame_name": _user_info.get("ingame_name"),
                    "avatar": _user_info.get("avatar"),
                },
            }
    return {"logged_in": False}


# ─── Item ID resolution ──────────────────────────────────────────────────

def _resolve_item_id(slug: str) -> str | None:
    """Look up the warframe.market internal item ID for a given URL slug.

    Uses the v2 items endpoint (accepts underscore slugs like the rest of
    the app) and caches results since IDs never change.
    """
    if slug in _item_id_cache:
        return _item_id_cache[slug]

    try:
        resp = requests.get(
            f"{WFM_API_V2}/items/{slug}",
            headers=_base_headers(),
            timeout=15,
        )
        if resp.status_code != 200:
            logger.warning("Item lookup for %s returned HTTP %d", slug, resp.status_code)
            return None

        data = resp.json()

        # v2 returns { "data": { "id": "...", "url_name": "...", ... } }
        # or { "data": { "item": {...}, "items_in_set": [...] } }
        item_data = data.get("data", {})

        # Direct item with id
        if isinstance(item_data, dict) and item_data.get("id"):
            item_id = str(item_data["id"])
            _item_id_cache[slug] = item_id
            _item_id_reverse[item_id] = slug
            return item_id

        # Nested: look inside items_in_set
        items_in_set = item_data.get("items_in_set", [])
        for item in items_in_set:
            if item.get("url_name") == slug:
                item_id = item.get("id")
                if item_id is not None:
                    item_id = str(item_id)
                    _item_id_cache[slug] = item_id
                    _item_id_reverse[item_id] = slug
                    return item_id

        # Fallback: first item in set
        if len(items_in_set) == 1:
            item_id = items_in_set[0].get("id")
            if item_id is not None:
                item_id = str(item_id)
                _item_id_cache[slug] = item_id
                _item_id_reverse[item_id] = slug
                return item_id

        logger.warning("Could not find item ID for slug %s", slug)

    except requests.RequestException as e:
        logger.warning("Failed to resolve item ID for %s: %s", slug, e)

    return None


# ─── Order creation ──────────────────────────────────────────────────────

def create_order(
    slug: str,
    platinum: int,
    quantity: int = 1,
    order_type: str = "sell",
    rank: int = 0,
    visible: bool = True,
) -> dict:
    """Create a sell/buy order on warframe.market via the v2 API."""
    if not _jwt_token:
        return {"success": False, "error": "Not logged in to warframe.market"}

    item_id = _resolve_item_id(slug)
    if not item_id:
        return {"success": False, "error": f"Could not resolve item ID for '{slug}'"}

    headers = _auth_headers()
    headers["Content-Type"] = "application/json"

    payload = {
        "itemId": item_id,
        "type": order_type,
        "visible": visible,
        "platinum": platinum,
        "quantity": quantity,
        "rank": rank,
    }

    try:
        resp = requests.post(
            f"{WFM_API_V2}/order",
            json=payload,
            headers=headers,
            timeout=15,
        )

        if resp.status_code == 200:
            data = resp.json()
            logger.info(
                "Created %s order for %s at %dp x%d",
                order_type, slug, platinum, quantity,
            )
            return {"success": True, "order": data.get("data", data)}

        # Extract error message
        try:
            err_body = resp.json()
            error_msg = (
                err_body.get("error", {}).get("message")
                or err_body.get("message")
                or f"HTTP {resp.status_code}"
            )
        except Exception:
            error_msg = f"HTTP {resp.status_code}"

        logger.warning("Order creation failed for %s: %s", slug, error_msg)
        return {"success": False, "error": error_msg}

    except requests.RequestException as e:
        logger.warning("Order request failed for %s: %s", slug, e)
        return {"success": False, "error": str(e)}


# ─── Order listing & deletion ────────────────────────────────────────────

def _ensure_full_item_cache() -> None:
    """Fetch ALL items from warframe.market (once) and populate the caches.

    Uses GET /v1/items which returns every tradeable item with its ``id``
    and ``url_name`` in a single response.  This lets us resolve any
    item-id → slug without per-item API calls.
    """
    global _full_item_cache_built
    if _full_item_cache_built:
        return

    try:
        resp = requests.get(
            f"{WFM_API_V1}/items",
            headers=_base_headers(),
            timeout=30,
        )
        if resp.status_code == 200:
            items = resp.json().get("payload", {}).get("items", [])
            for item in items:
                iid = item.get("id")
                if iid is None:
                    continue
                iid = str(iid)  # normalize so lookup matches v2 orders (string itemId)
                slug = item.get("url_name")
                name = (
                    item.get("item_name")
                    or item.get("name")
                    or (item.get("en", {}) or {}).get("item_name")
                )
                if slug:
                    _item_id_cache.setdefault(slug, iid)
                    _item_id_reverse.setdefault(iid, slug)
                if name:
                    _item_name_cache.setdefault(iid, name)
            if _item_id_reverse:
                logger.info(
                    "Built full item cache: %d items", len(_item_id_reverse),
                )
            else:
                logger.warning("v1/items returned no items (wrong response shape?)")
        else:
            logger.warning(
                "Full item cache fetch returned HTTP %d", resp.status_code,
            )
    except requests.RequestException as e:
        logger.warning("Failed to fetch full item list: %s", e)
    # Mark done so we don't retry v1 every time; augment prewarm fills id→slug via v2
    _full_item_cache_built = True


def _resolve_slug_for_item_id(item_id: str) -> str | None:
    """Reverse-lookup: given an item_id, return its slug.

    Uses v1 full cache if available, otherwise relies on v2 prewarm (augment slugs).
    """
    _ensure_full_item_cache()
    return _item_id_reverse.get(item_id)


def warm_augment_item_ids() -> None:
    """Pre-fill item_id caches by resolving each known augment slug via v2 API.

    This guarantees order names work even when v1/items fails or returns a
    different format. Runs in a background thread at startup.
    """
    global _augment_prewarm_done
    import time
    from tracker.augment_data import AUGMENT_MODS
    slugs = [m["slug"] for m in AUGMENT_MODS.values()]
    for i, slug in enumerate(slugs):
        try:
            _resolve_item_id(slug)
        except Exception as e:
            logger.debug("Prewarm slug %s: %s", slug, e)
        if (i + 1) % 20 == 0:
            logger.info("Item ID prewarm: %d/%d slugs", i + 1, len(slugs))
        time.sleep(0.25)
    with _augment_prewarm_lock:
        _augment_prewarm_done = True
    logger.info("Item ID prewarm done: %d id→slug entries", len(_item_id_reverse))


def _wait_for_augment_prewarm(timeout: float = 5.0) -> None:
    """Block until augment prewarm is done or timeout (so order names can resolve)."""
    import time
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with _augment_prewarm_lock:
            if _augment_prewarm_done:
                return
        time.sleep(0.1)


def fetch_user_orders() -> dict:
    """Fetch the current user's orders from warframe.market."""
    if not _jwt_token or not _user_info:
        return {"success": False, "error": "Not logged in"}

    username = _user_info.get("ingame_name")
    if not username or username == "Connected":
        return {"success": False, "error": "Username not available"}

    headers = _auth_headers_with(_jwt_token)

    try:
        resp = requests.get(
            f"{WFM_API_V2}/orders/user/{username.lower()}",
            headers=headers,
            timeout=15,
        )
        logger.info("/v2/orders/user/%s → HTTP %d", username, resp.status_code)

        if resp.status_code != 200:
            return {"success": False, "error": f"HTTP {resp.status_code}"}

        raw_orders = resp.json().get("data", [])

        # Give prewarm time to finish so we can resolve item_id → slug (v2-based)
        _wait_for_augment_prewarm(timeout=5.0)

        # Import AUGMENT_MODS to map slug → mod info
        from tracker.augment_data import AUGMENT_MODS
        slug_to_mod = {m["slug"]: {"name": name, **m} for name, m in AUGMENT_MODS.items()}

        orders = []
        for o in raw_orders:
            item_id = o.get("itemId", "")
            if item_id is not None:
                item_id = str(item_id)
            else:
                item_id = ""
            slug = _resolve_slug_for_item_id(item_id)
            mod = slug_to_mod.get(slug, {})
            # Prefer augment name, then v1 display name, then slug, then truncated ID
            mod_name = (
                mod.get("name")
                or _item_name_cache.get(item_id)
                or (slug.replace("_", " ").title() if slug else None)
                or item_id[:12]
            )

            orders.append({
                "id": o.get("id"),
                "type": o.get("type"),
                "platinum": o.get("platinum"),
                "quantity": o.get("quantity"),
                "rank": o.get("rank"),
                "visible": o.get("visible"),
                "created_at": o.get("createdAt"),
                "updated_at": o.get("updatedAt"),
                "item_id": item_id,
                "slug": slug,
                "mod_name": mod_name,
                "market_url": f"https://warframe.market/items/{slug}" if slug else None,
                "syndicates": mod.get("syndicates", []),
            })

        return {"success": True, "orders": orders}

    except requests.RequestException as e:
        logger.warning("Failed to fetch user orders: %s", e)
        return {"success": False, "error": str(e)}


def update_order(order_id: str, visible: bool) -> dict:
    """Update an order's visibility on warframe.market via PATCH /v2/order/{id}."""
    if not _jwt_token:
        return {"success": False, "error": "Not logged in"}

    headers = _auth_headers_with(_jwt_token)
    headers["Content-Type"] = "application/json"

    try:
        resp = requests.patch(
            f"{WFM_API_V2}/order/{order_id}",
            json={"visible": visible},
            headers=headers,
            timeout=15,
        )
        if resp.status_code == 200:
            logger.info("Updated order %s visible=%s", order_id, visible)
            return {"success": True}
        logger.warning("Update order %s → HTTP %d", order_id, resp.status_code)
        return {"success": False, "error": f"HTTP {resp.status_code}"}
    except requests.RequestException as e:
        logger.warning("Update order request failed: %s", e)
        return {"success": False, "error": str(e)}


def delete_order(order_id: str) -> dict:
    """Delete an order on warframe.market."""
    if not _jwt_token:
        return {"success": False, "error": "Not logged in"}

    headers = _auth_headers_with(_jwt_token)

    try:
        resp = requests.delete(
            f"{WFM_API_V2}/order/{order_id}",
            headers=headers,
            timeout=15,
        )

        if resp.status_code == 200:
            logger.info("Deleted order %s", order_id)
            return {"success": True}

        logger.warning("Delete order %s → HTTP %d", order_id, resp.status_code)
        return {"success": False, "error": f"HTTP {resp.status_code}"}

    except requests.RequestException as e:
        logger.warning("Delete order request failed: %s", e)
        return {"success": False, "error": str(e)}
