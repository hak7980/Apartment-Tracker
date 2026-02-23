"""
NYC Apartment Tracker – FastAPI backend.

Run with:
    uvicorn main:app --reload --host 0.0.0.0 --port 8000

The server serves the frontend SPA at / and the REST API at /api/.
"""
import asyncio
import os
from datetime import datetime
from typing import Optional

from dotenv import load_dotenv
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

load_dotenv()

from database import Base, SessionLocal, engine, get_db
from models import Listing
from scrapers.apartments_com import ApartmentsComScraper
from scrapers.craigslist import CraigslistScraper
from scrapers.renthop import RentHopScraper
from scrapers.streeteasy import StreetEasyScraper
from utils.distance import calculate_distance_info, geocode_address

Base.metadata.create_all(bind=engine)

# ---------------------------------------------------------------------------
app = FastAPI(title="NYC Apartment Tracker", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

SCRAPERS = {
    "craigslist": CraigslistScraper,
    "streeteasy": StreetEasyScraper,
    "apartments_com": ApartmentsComScraper,
    "renthop": RentHopScraper,
}

scrape_state = {
    "is_running": False,
    "last_run": None,
    "progress": {},
    "errors": {},
}

# ---------------------------------------------------------------------------
# API Routes
# ---------------------------------------------------------------------------


@app.get("/api/listings")
async def get_listings(
    db: Session = Depends(get_db),
    min_price: Optional[int] = Query(default=None),
    max_price: Optional[int] = Query(default=5300),
    min_bedrooms: Optional[float] = Query(default=1),
    max_bedrooms: Optional[float] = Query(default=2),
    min_sqft: Optional[int] = Query(default=None),
    max_transit_minutes: Optional[int] = Query(default=None),
    source: Optional[str] = Query(default=None),
    borough: Optional[str] = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=200, le=500),
):
    """Return filtered apartment listings."""
    q = db.query(Listing).filter(Listing.is_active.is_(True))

    if min_price is not None:
        q = q.filter(Listing.price >= min_price)
    if max_price is not None:
        q = q.filter(Listing.price <= max_price)
    if min_bedrooms is not None:
        q = q.filter(Listing.bedrooms >= min_bedrooms)
    if max_bedrooms is not None:
        q = q.filter(Listing.bedrooms <= max_bedrooms)
    if min_sqft is not None:
        # Include listings where sqft is unknown OR meets the minimum
        q = q.filter((Listing.sqft >= min_sqft) | (Listing.sqft.is_(None)))
    if max_transit_minutes is not None:
        q = q.filter(
            (Listing.transit_time_transit <= max_transit_minutes)
            | (Listing.transit_time_transit.is_(None))
        )
    if source:
        q = q.filter(Listing.source == source)
    if borough:
        q = q.filter(Listing.borough == borough)

    total = q.count()
    rows = q.order_by(Listing.price.asc().nullslast()).offset(skip).limit(limit).all()
    return {"total": total, "listings": [_to_dict(r) for r in rows]}


@app.get("/api/listings/{listing_id}")
async def get_listing(listing_id: int, db: Session = Depends(get_db)):
    listing = db.query(Listing).filter(Listing.id == listing_id).first()
    if not listing:
        raise HTTPException(status_code=404, detail="Listing not found")
    return _to_dict(listing)


@app.post("/api/scrape")
async def trigger_scrape(background_tasks: BackgroundTasks):
    """Start a background scraping run (non-blocking)."""
    if scrape_state["is_running"]:
        return {"message": "Scraping already in progress", "status": scrape_state}
    background_tasks.add_task(_run_all_scrapers)
    return {"message": "Scraping started", "status": scrape_state}


@app.get("/api/scrape/status")
async def scrape_status():
    return scrape_state


@app.get("/api/stats")
async def get_stats(db: Session = Depends(get_db)):
    total = db.query(Listing).filter(Listing.is_active.is_(True)).count()
    by_source = {}
    for name in SCRAPERS:
        by_source[name] = (
            db.query(Listing)
            .filter(Listing.is_active.is_(True), Listing.source == name)
            .count()
        )
    with_coords = (
        db.query(Listing)
        .filter(Listing.is_active.is_(True), Listing.lat.isnot(None))
        .count()
    )
    return {
        "total_listings": total,
        "by_source": by_source,
        "with_coordinates": with_coords,
        "last_scraped": scrape_state.get("last_run"),
    }


@app.delete("/api/listings/{listing_id}")
async def hide_listing(listing_id: int, db: Session = Depends(get_db)):
    """Soft-delete (hide) a listing from the dashboard."""
    listing = db.query(Listing).filter(Listing.id == listing_id).first()
    if not listing:
        raise HTTPException(status_code=404, detail="Listing not found")
    listing.is_active = False
    db.commit()
    return {"message": "Listing hidden"}


# ---------------------------------------------------------------------------
# Background scraping task
# ---------------------------------------------------------------------------


async def _run_all_scrapers():
    scrape_state["is_running"] = True
    scrape_state["progress"] = {name: "pending" for name in SCRAPERS}
    scrape_state["errors"] = {}
    db = SessionLocal()

    try:
        for name, ScraperClass in SCRAPERS.items():
            scrape_state["progress"][name] = "running"
            try:
                scraper = ScraperClass()
                raw_listings = await scraper.scrape_listings(
                    min_price=1000,
                    max_price=5300,
                    min_bedrooms=1,
                    max_bedrooms=2,
                )
                new_count = 0
                for data in raw_listings:
                    if await _save_listing(data, db):
                        new_count += 1
                scrape_state["progress"][name] = f"done ({new_count} new / {len(raw_listings)} found)"
            except Exception as exc:
                msg = str(exc)[:200]
                scrape_state["progress"][name] = f"error"
                scrape_state["errors"][name] = msg
                print(f"[scraper:{name}] FAILED – {msg}")
    finally:
        db.close()
        scrape_state["is_running"] = False
        scrape_state["last_run"] = datetime.utcnow().isoformat() + "Z"


async def _save_listing(data: dict, db: Session) -> bool:
    """
    Geocode if needed, calculate distances, then upsert into DB.
    Returns True if a new record was created.
    """
    if not data.get("external_id"):
        return False

    # Geocode address if we lack coordinates
    if not data.get("lat") and data.get("address"):
        coords = await geocode_address(data["address"])
        if coords:
            data["lat"], data["lng"] = coords
        await asyncio.sleep(1.2)  # Nominatim: max 1 req/sec

    # Distance info
    if data.get("lat") and data.get("lng"):
        dist = calculate_distance_info(data["lat"], data["lng"])
        data.update(dist)

    existing = db.query(Listing).filter_by(external_id=data["external_id"]).first()
    if existing:
        for k, v in data.items():
            if hasattr(existing, k) and v is not None:
                setattr(existing, k, v)
        db.commit()
        return False
    else:
        valid = {k: v for k, v in data.items() if hasattr(Listing, k)}
        db.add(Listing(**valid))
        db.commit()
        return True


# ---------------------------------------------------------------------------
# Frontend serving
# ---------------------------------------------------------------------------

FRONTEND_DIR = os.path.join(os.path.dirname(__file__), "..", "frontend")


@app.get("/", include_in_schema=False)
async def root():
    return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))


# Mount static assets AFTER all API routes so /api/* is never intercepted
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _to_dict(listing: Listing) -> dict:
    return {
        "id": listing.id,
        "source": listing.source,
        "url": listing.url,
        "title": listing.title,
        "price": listing.price,
        "bedrooms": listing.bedrooms,
        "bathrooms": listing.bathrooms,
        "sqft": listing.sqft,
        "address": listing.address,
        "neighborhood": listing.neighborhood,
        "borough": listing.borough,
        "lat": listing.lat,
        "lng": listing.lng,
        "distance_miles": listing.distance_miles,
        "transit_time_walk": listing.transit_time_walk,
        "transit_time_transit": listing.transit_time_transit,
        "available_date": listing.available_date,
        "images": listing.images or [],
        "description": listing.description,
        "amenities": listing.amenities or [],
        "pets_allowed": listing.pets_allowed,
        "laundry": listing.laundry,
        "created_at": listing.created_at.isoformat() if listing.created_at else None,
    }
