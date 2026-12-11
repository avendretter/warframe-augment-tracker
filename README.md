# Warframe Augment Mod Profit Tracker

A self-hosted web tool that helps Warframe players find the most profitable augment mods to buy from syndicates and sell on [warframe.market](https://warframe.market). Each syndicate augment costs **25,000 standing** — this tracker shows you which ones sell for the most platinum.

[![CI](https://github.com/avendretter/warframe-augment-tracker/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/avendretter/warframe-augment-tracker/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.13-blue)
![Flask](https://img.shields.io/badge/Flask-3.1-lightgrey)
![License](https://img.shields.io/badge/License-MIT-green)

![Warframe Augment Mod Profit Tracker](docs/screenshot.png)

## Features

- **Live market prices** — Fetches real-time sell order data from the warframe.market v2 API for all 201 syndicate augment mods
- **Price statistics** — Min, median, and average prices plus live/total seller counts
- **Syndicate filtering** — Multi-select individual syndicates to see only their mods
- **Search** — Filter by mod name, warframe, or syndicate
- **Sorting** — Sort by median price, min price, name, warframe, or seller count
- **SQLite persistence** — Price snapshots are stored in a local database so the UI isn't blank on restart
- **Auto-refresh** — Prices refresh automatically every 5 minutes; progress is shown in the UI
- **Summary cards** — At-a-glance view of the most profitable mod, top price, average, and data coverage
- **Suggested offers & notifications** — Highlight unlisted augment opportunities above a configurable Platinum threshold, with optional browser notifications
- **Order management** — Connect a warframe.market account to view augment sell orders, create listings, and manage visibility or deletion
- **Live market updates** — A WebSocket listener detects new market activity and triggers a REST refresh; `/debug` provides connection and event diagnostics
- **Proxmox LXC deployment** — Native systemd-based Debian/Ubuntu LXC deployment is documented alongside Docker for local/alternate use
- **Docker ready** — Run with a single `docker compose up`

## How It Works

1. On first page load, the app fetches live sell orders for every augment mod from the warframe.market API (~201 requests, rate-limited to ~3/sec)
2. Orders are filtered to online/in-game sellers, then price stats (min, median, avg) are computed
3. Each fetch is saved as a snapshot in the SQLite database
4. The frontend polls for updates every 30 seconds and shows a live progress bar during fetches; a WebSocket listener also triggers refreshes when new market orders arrive
5. If the cache is older than 5 minutes, the next API request automatically triggers a background refresh

## Project Structure

```
.
├── tracker/                  # Python package
│   ├── __init__.py           # App factory (create_app)
│   ├── config.py             # Configuration (env vars + defaults)
│   ├── database.py           # SQLite persistence layer
│   ├── fetcher.py            # warframe.market REST API client & price cache
│   ├── market_auth.py        # Account token and order-management client
│   ├── websocket_client.py   # Live market event listener
│   ├── log_buffer.py         # In-memory diagnostics log buffer
│   ├── routes.py             # Flask API routes (Blueprint)
│   ├── augment_data.py       # 201 augment mods, warframe→syndicate mappings
│   ├── static/
│   │   └── favicon.svg
│   └── templates/
│       ├── index.html        # Main single-page frontend (vanilla JS)
│       └── debug.html        # WebSocket and API diagnostics
├── ct/                       # Guided Proxmox host setup
├── install/                  # Installation inside a new container
├── deploy/                   # LXC service, updater, and deployment guide
├── wsgi.py                   # Entry point (dev server + gunicorn)
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
├── Makefile
├── .editorconfig
├── LICENSE
└── README.md
```

## Quick Start

### Option 1: Python (local)

**Requirements:** Python 3.13+

```bash
# Clone the repo
git clone https://github.com/avendretter/warframe-augment-tracker.git
cd warframe-augment-tracker

# Create a virtual environment
python -m venv venv
source venv/bin/activate   # Linux/macOS
# venv\Scripts\activate    # Windows

# Install dependencies
make install
# or: pip install -r requirements.txt

# Optional: set TRACKER_ACCESS_SECRET to enable tracker login (see Security).
# Only for local HTTP; HTTPS requires the default true setting
export TRACKER_COOKIE_SECURE=false

# Run
make run
# or: python wsgi.py
```

Open **http://localhost:5050** in your browser.

### Option 2: Docker

```bash
# Optional: set TRACKER_ACCESS_SECRET to enable tracker login (see Security).
# Only for local HTTP
export TRACKER_COOKIE_SECURE=false
make docker
# or: docker compose up -d --build
```

The app will be available at **http://localhost:5050**. Price data is persisted in a `./data/` volume.

### Option 3: Proxmox LXC

On an amd64 Proxmox host, run as root with curl, git and internet access:

```bash
bash -c "$(curl -fsSL https://raw.githubusercontent.com/avendretter/warframe-augment-tracker/main/ct/install.sh)"
```

The guided setup is inspired by [Community Scripts for Proxmox VE](https://github.com/community-scripts/ProxmoxVE). It is maintained in this repository and creates an unprivileged Debian 12 container with a native systemd service. It prompts for storage, networking, and resources. The
service listens on the container's loopback interface by default; use an SSH
tunnel or an authenticated HTTPS reverse proxy to access it. The
[Proxmox deployment guide](deploy/proxmox-lxc.md) covers prerequisites,
access, the optional tracker password, in-place updates, and backups.

## warframe.market Login & Order Management

> **⚠️ DISCLAIMER — USE AT YOUR OWN RISK.** This is an unofficial, community-built integration with warframe.market. It can create, delete, and change the visibility of sell orders on your account. The project is provided without guarantees; verify every price and order on warframe.market yourself. The maintainers are not responsible for unexpected listings, stale prices, or resulting loss of items or Platinum.

The tracker can connect to your warframe.market account so you can view and manage your active sell orders from its sidebar. To connect:

1. Open the tracker and choose **Login**.
2. In the login dialog, open warframe.market and sign in.
3. In the warframe.market browser tab, open Developer Tools and find the `JWT` cookie under **Application → Cookies → https://warframe.market**. Copy its value.
4. Paste the value into the tracker's login dialog and select **Connect**.

After connecting, the tracker can show your active orders, create new augment sell orders, change an order's visibility, and delete orders. Editing an existing order creates the replacement first and then deletes the old one; if the delete request fails, both orders may remain active. Suggested-offer buttons and notifications can create a sell order immediately at the shown price, so verify the item and price before using them.

### Security and session storage

- Tracker login is optional and disabled by default. Without it, anyone who can reach the app can access its account APIs, including order management. To enable it, set `TRACKER_ACCESS_SECRET` to a private, randomly generated secret of at least 32 bytes (for example, generate one with `python3 -c 'import secrets; print(secrets.token_urlsafe(32))'`) and restart. Login sessions expire after 12 hours or a service restart. The app uses one Gunicorn worker; multiple workers do not share sessions.
- The service and Docker publish only on loopback. For remote use, use an SSH tunnel or an authenticated HTTPS reverse proxy. Keep `TRACKER_COOKIE_SECURE=true` for HTTPS. Set it to `false` only for local HTTP access, including an SSH tunnel to localhost. Do not expose HTTP to a network: it transmits credentials in clear text. Restrict proxy access and apply rate limiting there; the application does not throttle login attempts.
- To recover access, replace `TRACKER_ACCESS_SECRET` in the deployment configuration and restart the service. This invalidates all tracker sessions; it does not change the warframe.market connection. Docker users must recreate the container with the new environment value. Never commit secrets or place them in shared shell history.
- The JWT is sent to the tracker when you connect and is stored **unencrypted in the SQLite database** (`DB_PATH`, `./data/augment_prices.db` by default). It is restored after app restarts. Protect the database, backups, and host account as you would an account credential.
- **Logout** removes the token from this tracker's memory and database. It does not revoke or sign out the session on warframe.market itself. If you think the token was exposed, use warframe.market's account/session controls to invalidate that session, if available.
- Never paste the JWT into an issue, pull request, chat, or log, and never commit the SQLite database or its backups.

The connection uses warframe.market's public API. The tracker is not affiliated with Digital Extremes or warframe.market, and API behavior, token lifetime, and availability may change.

## Configuration

All configuration is via environment variables (see `tracker/config.py`):

| Variable / Constant | Default | Description |
|---|---|---|
| `TRACKER_ACCESS_SECRET` | unset | Optional tracker login secret, 32–1024 bytes when set; unset disables tracker login |
| `TRACKER_COOKIE_SECURE` | `true` | Set to `false` only for local HTTP |
| `DB_PATH` (env) | `./data/augment_prices.db` | Path to the SQLite database file (deployment configurations may override this) |
| `CACHE_TTL` (env) | `300` (5 min) | Seconds before cached prices are considered stale |
| `RATE_LIMIT_DELAY` (env) | `0.35` | Delay between warframe.market API requests (seconds) |
| `PORT` (env) | `5050` | Server port |

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/` | Main UI |
| `GET` | `/api/mods` | All mods with current prices, cache status, fetch progress |
| `POST` | `/api/refresh` | Manually trigger a price refresh |
| `GET` | `/api/history/<slug>` | Price history for a single mod (up to 500 snapshots) |

### Example: `/api/mods` response

```json
{
  "mods": [
    {
      "name": "Pilfering Swarm",
      "warframe": "Hydroid",
      "syndicates": ["Cephalon Suda", "New Loka"],
      "slug": "pilfering_swarm",
      "market_url": "https://warframe.market/items/pilfering_swarm",
      "standing_cost": 25000,
      "min_price": 12,
      "median_price": 15,
      "avg_price": 14.8,
      "live_sellers": 23,
      "total_sellers": 45,
      "lowest_5": [12, 12, 13, 14, 14],
      "has_data": true
    }
  ],
  "cache_age_seconds": 120,
  "fetching": false,
  "fetch_progress": null,
  "last_updated": "2026-10-08T16:00:00+00:00",
  "total_mods": 201
}
```

## Data Sources

- **Mod list & syndicate assignments** — [Warframe Wiki: Augment Mods](https://wiki.warframe.com/w/Warframe_Augment_Mods/PvE)
- **Market prices** — [warframe.market v2 API](https://api.warframe.market/v2)

The mod catalog in `tracker/augment_data.py` covers all **201 augment mods** across **63 warframes** that are purchasable from the six syndicates:

| Syndicate | Alliance |
|---|---|
| Steel Meridian | Group A |
| Arbiters of Hexis | Group A |
| Cephalon Suda | Group A |
| Red Veil | Group B |
| New Loka | Group B |
| The Perrin Sequence | Group B |

## Contributing

1. Fork the repo
2. Create a feature branch (`git checkout -b feature/cool-thing`)
3. Commit your changes (`git commit -m "Add cool thing"`)
4. Push to the branch (`git push origin feature/cool-thing`)
5. Open a Pull Request

If you notice a mod that's missing or has the wrong syndicate assignment, please open an issue with a link to the wiki page.

## License

This project is open source under the [MIT License](LICENSE).

## Disclaimer

This project is not affiliated with Digital Extremes or warframe.market. Warframe is a registered trademark of Digital Extremes Ltd. Market data is provided by warframe.market's public API.
