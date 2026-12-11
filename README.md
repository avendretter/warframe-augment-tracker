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
- **Docker ready** — Run with a single `docker compose up`

## How It Works

1. On first page load, the app fetches live sell orders for every augment mod from the warframe.market API (~201 requests, rate-limited to ~3/sec)
2. Orders are filtered to online/in-game sellers, then price stats (min, median, avg) are computed
3. Each fetch is saved as a snapshot in the SQLite database
4. The frontend polls for updates every 30 seconds and shows a live progress bar during fetches
5. If the cache is older than 5 minutes, the next API request automatically triggers a background refresh

## Project Structure

```
.
├── tracker/                  # Python package
│   ├── __init__.py           # App factory (create_app)
│   ├── config.py             # Configuration (env vars + defaults)
│   ├── database.py           # SQLite persistence layer
│   ├── fetcher.py            # warframe.market API client & price cache
│   ├── routes.py             # Flask routes (Blueprint)
│   ├── augment_data.py       # 201 augment mods, warframe→syndicate mappings
│   ├── static/
│   │   └── favicon.svg
│   └── templates/
│       └── index.html        # Single-page frontend (vanilla JS)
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

# Run
make run
# or: python wsgi.py
```

Open **http://localhost:5050** in your browser.

### Option 2: Docker

```bash
make docker
# or: docker compose up -d --build
```

The app will be available at **http://localhost:5050**. Price data is persisted in a `./data/` volume.

## Configuration

All configuration is via environment variables (see `tracker/config.py`):

| Variable / Constant | Default | Description |
|---|---|---|
| `DB_PATH` (env) | `./augment_prices.db` | Path to the SQLite database file |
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
