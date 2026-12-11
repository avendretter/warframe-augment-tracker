# Warframe Augment Mod Profit Tracker

Self-hosted Flask tool that tracks augment mod prices on warframe.market and helps manage sell orders. Single-user, designed for local or LXC deployment.

## Running locally

```bash
pip install -r requirements.txt
python wsgi.py          # dev server on :5050
# or
make run
```

Production (Docker or LXC):
```bash
make docker             # docker compose up -d --build
```

Environment variables (all optional):
| Variable | Default | Purpose |
|---|---|---|
| `PORT` | `5050` | Server port |
| `HOST` | `0.0.0.0` | Bind address |
| `DB_PATH` | `data/augment_prices.db` next to `tracker/` | SQLite file path |
| `CACHE_TTL` | `300` | Seconds before prices are considered stale |
| `RATE_LIMIT_DELAY` | `0.35` | Seconds between warframe.market API calls |

## Architecture

```
tracker/
  __init__.py          # Flask app factory (init_db, seed_mods, warm_cache)
  config.py            # All env-var config in one place
  augment_data.py      # Static mod catalog: slug, warframe, syndicates
  database.py          # SQLite: init, seed, save snapshots, load history, settings
  fetcher.py           # Price cache + warframe.market v2 fetch logic
  routes.py            # Flask Blueprint: UI + REST API endpoints
  market_auth.py       # JWT auth + order create/delete/list via WFM v2 API
  websocket_client.py  # WFM WebSocket feed — real-time order events
  log_buffer.py        # In-memory circular log buffer (deque maxlen=300) for debug page
  templates/
    index.html         # Main UI (single-file, vanilla JS + inline CSS)
    debug.html         # WebSocket + API monitoring page (/debug)
```

**Data flow:** On startup the app warms the in-memory `_price_cache` from the DB, then kicks off:
1. **Full fetch** — hits `api.warframe.market/v2/orders/item/{slug}` for all ~181 augment mods (rate-limited, 0.35s/mod). Cache TTL is 5 min; `POST /api/refresh` triggers manually.
2. **Top-10 loop** — continuously refreshes the top-10 mods by median price in round-robin (0.35 s/mod).
3. **WebSocket client** — connects to `wss://ws.warframe.market/socket` (subprotocol `wfm`), subscribes to `@wfm|cmd/subscribe/newOrders`. When a new sell order arrives for an augment mod, the slug is queued for a fresh REST fetch so the cache gets accurate stats immediately. Reconnects with exponential backoff.
4. **JWT restore** — on first request, loads a persisted JWT from the `settings` table so the user stays logged in across restarts.

**Sidebar (fixed left panel, collapsible):** Three tabs — My Orders / Suggested Offers / Settings. Toggle button (‹/›) on the right edge collapses/expands it; state persisted in `localStorage` (`wf_sidebar_collapsed`).
- *My Orders*: live sell orders with undercut/raise-suggestion inline messages; auto-refreshes every 60s.
- *Suggested Offers*: unlisted mods above the configured threshold (default 20p), sorted by median price. Badge shows count. "+Xp" button lists the mod at `min − 1p` immediately. Main table rows for these mods get a `profitable-row` green left-border marker.
- *Settings*: 🔔 toggle for browser notifications, threshold input (persisted in DB via `/api/settings/threshold`), and syndicate checkboxes that mirror and sync with the filter bar. Syndicate selection is persisted in `localStorage` (key `wf_syndicates`).

**Notifications:** Two alert types, polled every 30s via `/api/notifications`:
- *Undercut*: shown inline on the order card in the "My Orders" sidebar (no toast). Browser notification fires when tab is hidden.
- *Profitable*: green toast with "Jetzt einstellen" (creates order at `min − 1p`) or "Nein". First poll silently seeds seen-set to avoid flood. Browser notifications fire when the tab is hidden (requires permission).

Visit `/debug` for a live monitoring page showing WS status, recent events, the full API data flow, and a live log feed (last 300 entries, filterable by WS / REST / Warnings). Log entries are captured via `log_buffer.py` — a `logging.Handler` attached to the `tracker.*` logger tree at DEBUG level.

**Prices — important invariant:** All stats (`min`, `max`, `lowest_5`, `median`, `avg`) use only **online+ingame** sellers, since those are the only actually tradeable offers. Falls back to all visible sell orders when no live sellers exist. Note: the WFM REST API status field can lag behind the website by minutes — occasional discrepancies are expected. See `fetcher.py:compute_price_stats`.

## warframe.market API

- **Base:** `https://api.warframe.market/v2`
- **Orders endpoint:** `GET /v2/orders/item/{slug}` → `{ "data": [ { "type", "platinum", "visible", "user": { "status" }, ... } ] }`
- **Auth:** JWT cookie (`JWT=<token>`). User copies value from browser DevTools → Application → Cookies after logging in on warframe.market.
- **Order creation:** `POST /v2/order` with `{ itemId, type, platinum, quantity, rank, visible }`. `itemId` is the WFM internal UUID, resolved from slug via `GET /v2/items/{slug}`.
- **User orders:** `GET /v2/orders/user/{username}` — username must be lowercase.
- The app also calls `GET /v1/items` (v1!) once at startup to bulk-build a slug↔id cache for order name resolution.

**WebSocket API:**
- **Endpoint:** `wss://ws.warframe.market/socket`, subprotocol `wfm`
- **Subscribe:** `{"route": "@wfm|cmd/subscribe/newOrders", "id": "<uuid>", "payload": {"platform": "pc", "crossplay": true}}`
- **Event:** `@wfm|event/subscriptions/newOrder` — payload contains `itemId` (UUID), `platinum`, `type`, `visible`, `user.status`
- The WS client waits for augment prewarm (slug→UUID mapping) before connecting. See `websocket_client.py`.

## Key files to edit

- **Add/remove mods:** `tracker/augment_data.py` — add an entry to `AUGMENT_MODS` with `slug`, `warframe`, and `syndicates`. Verify the slug against `https://api.warframe.market/v2/items/{slug}`.
- **Price logic:** `tracker/fetcher.py:compute_price_stats`
- **UI:** `tracker/templates/index.html` (single-file, vanilla JS + inline CSS)

## CI

GitHub Actions (`.github/workflows/ci.yml`) runs on push/PR to `main`:
1. Verifies augment data imports cleanly
2. Boots the app via `test_client()` and checks `total_mods == 181`
3. Builds the Docker image

No unit tests beyond these smoke checks. The expected mod count is now read dynamically from `len(AUGMENT_MODS)` — no manual update needed when adding mods.

## Deployment (LXC)

See `deploy/proxmox-lxc.md`. The `deploy/` scripts build a rootfs tarball (`build-lxc-image.sh`) and set up the container (`setup-lxc.sh`). The systemd service is at `deploy/wf-augment-tracker.service`.
