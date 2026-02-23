"""
StreetEasy scraper.

Tries server-rendered HTML first (Next.js __NEXT_DATA__ JSON) then falls
back to CSS-selector-based card parsing.
"""
import asyncio
import json
import re
from typing import Dict, List, Optional

from bs4 import BeautifulSoup

from scrapers.base import BaseScraper

BASE_URL = "https://streeteasy.com"

# Neighborhoods within ~15 min transit of Midtown East
SEARCH_SLUGS = [
    "midtown-east",
    "murray-hill",
    "gramercy-park",
    "turtle-bay",
    "upper-east-side",
    "kips-bay",
    "sutton-place",
    "long-island-city",   # Queens – quick E/M train ride
    "astoria",
]


class StreetEasyScraper(BaseScraper):

    def __init__(self):
        super().__init__()
        self.headers.update({"Referer": "https://streeteasy.com/"})

    async def scrape_listings(
        self,
        min_price: int = 1000,
        max_price: int = 5300,
        min_bedrooms: int = 1,
        max_bedrooms: int = 2,
        **kwargs,
    ) -> List[Dict]:
        all_listings: List[Dict] = []
        price_filter = f"price:{min_price}-{max_price}"
        beds_filter = f"beds:{min_bedrooms}-{max_bedrooms}"

        for slug in SEARCH_SLUGS:
            print(f"[StreetEasy] Scraping {slug}…")
            url = f"{BASE_URL}/for-rent/{slug}/{price_filter}%7C{beds_filter}"
            listings = await self._scrape_search(url)
            print(f"[StreetEasy] {slug}: {len(listings)} listings")
            all_listings.extend(listings)
            await asyncio.sleep(3)

        return all_listings

    async def _scrape_search(self, base_url: str) -> List[Dict]:
        listings: List[Dict] = []

        for page in range(1, 4):
            url = f"{base_url}?page={page}"
            html = await self.get_page(url, delay=2)
            if not html:
                break

            soup = BeautifulSoup(html, "lxml")

            # 1) Try __NEXT_DATA__ JSON blob (most reliable)
            next_data = soup.select_one("script#__NEXT_DATA__")
            if next_data:
                try:
                    data = json.loads(next_data.string or "{}")
                    extracted = _extract_next_data_listings(data)
                    listings.extend(extracted)
                    if extracted:
                        await asyncio.sleep(2)
                        continue
                except Exception:
                    pass

            # 2) JSON-LD structured data
            for script in soup.select('script[type="application/ld+json"]'):
                try:
                    raw = json.loads(script.string or "[]")
                    items = raw if isinstance(raw, list) else [raw]
                    for item in items:
                        l = _parse_json_ld(item)
                        if l:
                            listings.append(l)
                except Exception:
                    pass

            # 3) HTML card parsing fallback
            cards = (
                soup.select("article.listing-item")
                or soup.select("div[data-gtm-label='listing-card']")
                or soup.select("li.search-list-item")
            )
            for card in cards:
                l = _parse_card(card)
                if l:
                    listings.append(l)

            if not cards and not next_data:
                break

            await asyncio.sleep(2)

        return listings


# ------------------------------------------------------------------
# Parsing helpers (module level, no self needed)
# ------------------------------------------------------------------

def _extract_next_data_listings(data: dict) -> List[Dict]:
    """Walk the Next.js JSON tree looking for listing arrays."""
    listings: List[Dict] = []

    def walk(obj):
        if isinstance(obj, list):
            for item in obj:
                walk(item)
        elif isinstance(obj, dict):
            # Detect a listing node by common keys
            if "price" in obj and ("beds" in obj or "bedrooms" in obj) and "url" in obj:
                l = _build_from_next(obj)
                if l:
                    listings.append(l)
            else:
                for v in obj.values():
                    walk(v)

    walk(data)
    return listings


def _build_from_next(obj: dict) -> Optional[Dict]:
    try:
        url = obj.get("url", "")
        if not url:
            return None
        if not url.startswith("http"):
            url = BASE_URL + url
        price = _parse_price(str(obj.get("price", "")))
        beds = obj.get("beds") or obj.get("bedrooms")
        baths = obj.get("baths") or obj.get("bathrooms")
        sqft = obj.get("squareFeet") or obj.get("sqft") or obj.get("size")
        address = obj.get("address") or obj.get("streetAddress") or obj.get("fullAddress")
        neighborhood = obj.get("neighborhood") or obj.get("area")
        images = obj.get("photos") or obj.get("images") or []
        if isinstance(images, str):
            images = [images]
        listing_id = url.rstrip("/").split("/")[-1]
        return {
            "source": "streeteasy",
            "external_id": f"se_{listing_id}",
            "url": url,
            "title": address or f"StreetEasy – {neighborhood}",
            "price": price,
            "bedrooms": _safe_float(beds),
            "bathrooms": _safe_float(baths),
            "sqft": _safe_int(sqft),
            "address": address,
            "neighborhood": neighborhood,
            "borough": "Manhattan",
            "images": images[:10],
            "description": obj.get("description", ""),
            "available_date": obj.get("availableDate") or obj.get("moveInDate"),
        }
    except Exception:
        return None


def _parse_json_ld(obj: dict) -> Optional[Dict]:
    try:
        t = obj.get("@type", "")
        if t not in ("Apartment", "House", "SingleFamilyResidence", "Residence"):
            return None
        price = None
        offer = obj.get("offers", {})
        if isinstance(offer, list):
            offer = offer[0]
        if offer:
            price = _parse_price(str(offer.get("price", "")))
        url = obj.get("url", "")
        if not url.startswith("http"):
            url = BASE_URL + url
        listing_id = url.rstrip("/").split("/")[-1]
        addr = obj.get("address", {})
        images = obj.get("image", [])
        if isinstance(images, str):
            images = [images]
        return {
            "source": "streeteasy",
            "external_id": f"se_{listing_id}",
            "url": url,
            "title": obj.get("name", ""),
            "price": price,
            "bedrooms": _safe_float(obj.get("numberOfRooms")),
            "bathrooms": _safe_float(obj.get("numberOfBathroomsTotal")),
            "sqft": None,
            "address": addr.get("streetAddress") if isinstance(addr, dict) else None,
            "neighborhood": addr.get("addressLocality") if isinstance(addr, dict) else None,
            "borough": "Manhattan",
            "images": images[:10],
            "description": obj.get("description", ""),
        }
    except Exception:
        return None


def _parse_card(card) -> Optional[Dict]:
    try:
        link = card.select_one("a[href*='/rental/'], a[href*='/apartments/']") or card.select_one("a")
        if not link:
            return None
        url = link.get("href", "")
        if not url.startswith("http"):
            url = BASE_URL + url

        title_el = card.select_one("address, h2, h3, .listing-title")
        title = title_el.get_text(strip=True) if title_el else "NYC Apartment"

        price_el = card.select_one("[class*='price'], [class*='Price']")
        price = _parse_price(price_el.get_text() if price_el else "")

        beds = sqft = None
        for el in card.select("[class*='bed'], [class*='Bed']"):
            m = re.search(r"(\d+)", el.get_text())
            if m:
                beds = int(m.group(1))
                break
        for el in card.select("[class*='sqft'], [class*='size'], [class*='Size']"):
            m = re.search(r"([\d,]+)", el.get_text())
            if m:
                sqft = int(m.group(1).replace(",", ""))
                break

        img_el = card.select_one("img")
        images = []
        if img_el:
            src = img_el.get("src") or img_el.get("data-src", "")
            if src and src.startswith("http"):
                images = [src]

        listing_id = url.rstrip("/").split("/")[-1]
        return {
            "source": "streeteasy",
            "external_id": f"se_{listing_id}",
            "url": url,
            "title": title,
            "price": price,
            "bedrooms": _safe_float(beds),
            "bathrooms": None,
            "sqft": sqft,
            "neighborhood": None,
            "borough": "Manhattan",
            "images": images,
            "description": "",
        }
    except Exception:
        return None


def _parse_price(text: str) -> Optional[int]:
    nums = re.findall(r"[\d,]+", text.replace("$", ""))
    if nums:
        vals = [int(n.replace(",", "")) for n in nums if int(n.replace(",", "")) > 100]
        return min(vals) if vals else None
    return None


def _safe_float(v) -> Optional[float]:
    try:
        return float(v) if v is not None else None
    except (ValueError, TypeError):
        return None


def _safe_int(v) -> Optional[int]:
    try:
        return int(str(v).replace(",", "")) if v is not None else None
    except (ValueError, TypeError):
        return None
