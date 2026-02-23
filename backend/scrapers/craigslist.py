"""
Craigslist NYC apartment scraper.

Searches Manhattan, Brooklyn, and Queens for listings matching the criteria.
Fetches detail pages for exact coordinates, images, and full descriptions.
"""
import asyncio
import hashlib
import re
from typing import Dict, List, Optional

from bs4 import BeautifulSoup

from scrapers.base import BaseScraper

# NYC borough area codes for Craigslist
SEARCH_AREAS = [
    ("mnh", "Manhattan"),
    ("brk", "Brooklyn"),
    ("que", "Queens"),
]

BASE_URL = "https://newyork.craigslist.org"


class CraigslistScraper(BaseScraper):

    async def scrape_listings(
        self,
        min_price: int = 1000,
        max_price: int = 5300,
        min_bedrooms: int = 1,
        max_bedrooms: int = 2,
        **kwargs,
    ) -> List[Dict]:
        all_listings: List[Dict] = []

        for area_code, borough in SEARCH_AREAS:
            print(f"[Craigslist] Scraping {borough} ({area_code})…")
            listings = await self._scrape_area(
                area_code, borough, min_price, max_price, min_bedrooms, max_bedrooms
            )
            print(f"[Craigslist] {borough}: {len(listings)} listings found")
            all_listings.extend(listings)
            await asyncio.sleep(3)

        # Fetch detail pages for the first 60 listings to get coords + images
        to_detail = [l for l in all_listings if not l.get("lat")][:60]
        print(f"[Craigslist] Fetching details for {len(to_detail)} listings…")
        for listing in to_detail:
            details = await self._get_listing_details(listing["url"])
            listing.update({k: v for k, v in details.items() if v is not None})
            await asyncio.sleep(1.5)

        return all_listings

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _scrape_area(
        self,
        area: str,
        borough: str,
        min_price: int,
        max_price: int,
        min_bedrooms: int,
        max_bedrooms: int,
    ) -> List[Dict]:
        base_url = (
            f"{BASE_URL}/search/{area}/apa"
            f"?min_price={min_price}&max_price={max_price}"
            f"&min_bedrooms={min_bedrooms}&max_bedrooms={max_bedrooms}"
            f"&availabilityMode=0"
        )
        listings: List[Dict] = []

        for page in range(4):  # max 4 pages × 120 results = 480
            url = f"{base_url}&start={page * 120}"
            html = await self.get_page(url, delay=2)
            if not html:
                break

            soup = BeautifulSoup(html, "lxml")
            items = soup.select("li.cl-search-result") or soup.select("li.result-row")
            if not items:
                break

            for item in items:
                parsed = self._parse_item(item, area, borough)
                if parsed:
                    listings.append(parsed)

            # Stop if fewer results than a full page
            if len(items) < 100:
                break

        return listings

    def _parse_item(self, item, area: str, borough: str) -> Optional[Dict]:
        try:
            # --- link / title ---
            link_el = item.select_one("a.posting-title") or item.select_one("a.result-title")
            if not link_el:
                return None
            href = link_el.get("href", "")
            url = href if href.startswith("http") else BASE_URL + href
            title = link_el.get_text(strip=True)

            # --- price ---
            price_el = item.select_one("span.priceinfo") or item.select_one("span.result-price")
            price = _parse_price(price_el.get_text() if price_el else "")

            # --- beds / sqft from meta line ---
            meta_el = item.select_one("span.meta") or item.select_one("span.housing")
            bedrooms = sqft = None
            if meta_el:
                meta_text = meta_el.get_text()
                m_bed = re.search(r"(\d+)\s*br", meta_text, re.I)
                m_sqft = re.search(r"([\d,]+)\s*ft", meta_text, re.I)
                if m_bed:
                    bedrooms = int(m_bed.group(1))
                if m_sqft:
                    sqft = int(m_sqft.group(1).replace(",", ""))

            # --- neighborhood ---
            hood_el = item.select_one("span.result-hood") or item.select_one(".maptag")
            neighborhood = hood_el.get_text(strip=True).strip("() ") if hood_el else None

            # --- thumbnail ---
            img_el = item.select_one("img")
            images = []
            if img_el:
                src = img_el.get("src", "")
                if "craigslist.org" in src:
                    images = [_cl_full_size(src)]

            pid = item.get("data-pid") or hashlib.md5(url.encode()).hexdigest()

            return {
                "source": "craigslist",
                "external_id": f"cl_{pid}",
                "url": url,
                "title": title,
                "price": price,
                "bedrooms": bedrooms,
                "bathrooms": None,
                "sqft": sqft,
                "neighborhood": neighborhood,
                "borough": borough,
                "images": images,
                "description": "",
                "available_date": None,
            }
        except Exception as e:
            print(f"[Craigslist] parse error: {e}")
            return None

    async def _get_listing_details(self, url: str) -> Dict:
        html = await self.get_page(url, delay=1.5)
        if not html:
            return {}

        soup = BeautifulSoup(html, "lxml")
        details: Dict = {}

        # Coordinates from map div
        map_div = soup.select_one("div#map")
        if map_div:
            try:
                details["lat"] = float(map_div["data-latitude"])
                details["lng"] = float(map_div["data-longitude"])
            except (KeyError, ValueError):
                pass

        # Full-resolution images
        images = []
        for img in soup.select("div.swipe img, figure.iw img"):
            src = img.get("src", "")
            if "craigslist.org" in src:
                images.append(_cl_full_size(src))
        if images:
            details["images"] = images

        # Description
        body = soup.select_one("section#postingbody")
        if body:
            details["description"] = body.get_text(separator="\n", strip=True)

        # Attributes (beds, baths, sqft, available date, amenities)
        amenities = []
        for group in soup.select("p.attrgroup"):
            for span in group.select("span"):
                text = span.get_text(strip=True)
                m_bed = re.search(r"(\d+)\s*BR", text, re.I)
                m_bath = re.search(r"(\d+\.?\d*)\s*Ba", text, re.I)
                m_sqft = re.search(r"([\d,]+)\s*ft", text, re.I)
                if m_bed:
                    details["bedrooms"] = int(m_bed.group(1))
                elif m_bath:
                    details["bathrooms"] = float(m_bath.group(1))
                elif m_sqft:
                    details["sqft"] = int(m_sqft.group(1).replace(",", ""))
                elif text:
                    amenities.append(text)
        if amenities:
            details["amenities"] = amenities

        # Available date
        for p in soup.select("p.attrgroup"):
            txt = p.get_text()
            if "available" in txt.lower():
                details["available_date"] = txt.strip()
                break

        return details


# ------------------------------------------------------------------
# Module-level helpers
# ------------------------------------------------------------------

def _parse_price(text: str) -> Optional[int]:
    m = re.search(r"\$?([\d,]+)", text)
    return int(m.group(1).replace(",", "")) if m else None


def _cl_full_size(src: str) -> str:
    """Convert Craigslist thumbnail URL to full-size image URL."""
    return re.sub(r"_\d+x\d+\.", "_1200x900.", src)
