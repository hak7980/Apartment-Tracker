# NYC Apartment Tracker

A self-hosted dashboard that aggregates apartment listings from **Craigslist**, **StreetEasy**, **Apartments.com**, and **RentHop** and displays them in one place with distance/transit info from your reference address.

---

## Your Search Criteria

| Criteria | Value |
|---|---|
| Reference address | 255 E 55th Street, New York, NY |
| Max transit time  | ≤ 15 min walk / subway / bus |
| Bedrooms          | 1–2 BR |
| Min square feet   | 750 ft² |
| Max monthly rent  | $5,300 |
| Move-in target    | Around April 1, 2026 (±2 weeks) |

---

## Features

- **Multi-source scraping** – Craigslist, StreetEasy, Apartments.com, RentHop
- **Automatic geocoding** via OpenStreetMap Nominatim (free, no API key)
- **Transit time estimates** – walking & subway/bus from 255 E 55th St
- **Optional accurate transit times** via Google Maps Distance Matrix API
- **Dashboard with three views** – Card grid, Table list, Interactive map
- **Live filters** – price, bedrooms, sqft, transit time, source, borough
- **Detail modal** – photo gallery, map with route line, amenities, description
- **Incremental updates** – re-scraping adds new listings and updates existing ones

---

## Quick Start

### 1. Install dependencies

```bash
bash setup.sh
```

This creates a Python virtual environment, installs all packages, and installs Playwright's Chromium browser.

### 2. (Optional) Configure Google Maps

```bash
cp .env.example .env
# Edit .env and add your GOOGLE_MAPS_API_KEY for accurate transit times
```

Without a Google Maps key, transit times are estimated from straight-line distance (reasonably accurate for Manhattan, slightly off for further neighborhoods).

### 3. Start the server

```bash
source venv/bin/activate
cd backend
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### 4. Open the dashboard

Navigate to **http://localhost:8000** in your browser.

### 5. Scrape listings

Click the **Refresh Listings** button. A banner shows live progress. Scraping all four sites takes approximately 5–15 minutes depending on your network and the number of listings.

---

## Architecture

```
Apartment-Tracker/
├── backend/
│   ├── main.py              # FastAPI app + scraping orchestration
│   ├── database.py          # SQLAlchemy engine + session
│   ├── models.py            # Listing ORM model
│   ├── requirements.txt
│   ├── scrapers/
│   │   ├── base.py          # Shared HTTP client, rate limiting
│   │   ├── craigslist.py    # httpx + BeautifulSoup
│   │   ├── streeteasy.py    # httpx + BS4 + JSON-LD extraction
│   │   ├── apartments_com.py# httpx first, Playwright fallback
│   │   └── renthop.py       # httpx + BeautifulSoup
│   └── utils/
│       └── distance.py      # Haversine distance, Nominatim geocoding
└── frontend/
    ├── index.html           # Single-page app
    ├── style.css            # Dark theme styles
    └── app.js               # Vanilla JS, Leaflet maps
```

**Backend**: FastAPI (Python) + SQLite (via SQLAlchemy)
**Frontend**: Vanilla JS + Bootstrap 5 + Leaflet.js (no build step needed)
**Maps**: OpenStreetMap tiles via CartoDB (free, no API key)

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/listings` | Get listings with filter params |
| GET | `/api/listings/{id}` | Get a single listing |
| POST | `/api/scrape` | Start a background scrape |
| GET | `/api/scrape/status` | Check scraping progress |
| GET | `/api/stats` | Summary stats |
| DELETE | `/api/listings/{id}` | Hide a listing |

Query params for `/api/listings`: `min_price`, `max_price`, `min_bedrooms`, `max_bedrooms`, `min_sqft`, `max_transit_minutes`, `source`, `borough`, `skip`, `limit`.

---

## Notes on Web Scraping

- Web scraping may be against the Terms of Service of these sites. This tool is intended for **personal, non-commercial use only**.
- Sites update their HTML structure frequently. If a scraper stops returning results, inspect the site and update the CSS selectors in the corresponding scraper file.
- Craigslist is the most reliable source. StreetEasy has some anti-scraping measures.
- Apartments.com uses heavy JavaScript; the scraper falls back to Playwright (headless Chromium) automatically.
- All scrapers include rate limiting (1–3 second delays between requests) to be respectful of the target servers.

---

## Updating Listings

Run scraping periodically to keep listings fresh:

```bash
# Manual – click "Refresh Listings" in the UI, or via API:
curl -X POST http://localhost:8000/api/scrape
```

For automatic scheduled updates, add a cron job:

```cron
# Scrape every 6 hours
0 */6 * * * curl -s -X POST http://localhost:8000/api/scrape
```
