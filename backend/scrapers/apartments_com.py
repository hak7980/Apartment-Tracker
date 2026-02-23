"""
Apartments.com scraper.

Attempts httpx first (server-side rendering via their Next.js app sometimes
delivers HTML content). Falls back to Playwright if installed.
"""
import asyncio
import json
import re
from typing import Dict, List, Optional

from bs4 import BeautifulSoup

from scrapers.base import BaseScraper

BASE_URL = "https://www.apartments.com"

# Manhattan/nearby neighborhoods with short commute to Midtown East
SEARCH_PATHS = [
    "new-york-ny/midtown-east/",
    "new-york-ny/murray-hill/",
    "new-york-ny/gramercy-park/",
    "new-york-ny/turtle-bay/",
    "new-york-ny/upper-east-side/",
    "new-york-ny/kips-bay/",
    "new-york-ny/sutton-place/",
    "long-island-city-new-york-ny/",
]


class ApartmentsComScraper(BaseScraper):

    async def scrape_listings(
        self,
        min_price: int = 1000,
        max_price: int = 5300,
        min_bedrooms: int = 1,
        max_bedrooms: int = 2,
        **kwargs,
    ) -> List[Dict]:
        all_listings: List[Dict] = []

        for path in SEARCH_PATHS:
            neighborhood = path.split("/")[0].replace("-new-york-ny", "").replace("-", " ").title()
            print(f"[Apartments.com] Scraping {neighborhood}…")

            # Build filter URL: e.g. /new-york-ny/midtown-east/min-1000-max-5300-1-2-bedrooms/
            beds_str = f"{min_bedrooms}-{max_bedrooms}-bedrooms" if min_bedrooms != max_bedrooms else f"{min_bedrooms}-bedrooms"
            url = f"{BASE_URL}/{path}min-{min_price}-max-{max_price}-{beds_str}/"

            listings = await self._scrape_url(url)
            if not listings:
                # Try without bedroom filter in URL (rely on default params)
                url = f"{BASE_URL}/{path}"
                listings = await self._scrape_url(url)

            print(f"[Apartments.com] {neighborhood}: {len(listings)} listings")
            all_listings.extend(listings)
            await asyncio.sleep(3)

        return all_listings

    async def _scrape_url(self, url: str) -> List[Dict]:
        html = await self.get_page(url, delay=2)
        if not html:
            # Try Playwright as fallback
            return await self._playwright_scrape(url)

        soup = BeautifulSoup(html, "lxml")
        listings: List[Dict] = []

        # 1) JSON-LD
        for script in soup.select('script[type="application/ld+json"]'):
            try:
                raw = json.loads(script.string or "[]")
                items = raw if isinstance(raw, list) else [raw]
                for item in items:
                    l = _parse_json_ld(item, url)
                    if l:
                        listings.append(l)
            except Exception:
                pass

        # 2) Placard articles
        cards = soup.select("article.placard") or soup.select("li.mortar-wrapper")
        for card in cards:
            l = _parse_card(card)
            if l:
                listings.append(l)

        # 3) __NEXT_DATA__ / window.__paginationOptions__
        if not listings:
            for script in soup.select("script"):
                txt = script.string or ""
                if "listingInfo" in txt or "placard" in txt.lower():
                    try:
                        match = re.search(r'"listings"\s*:\s*(\[.*?\])', txt, re.S)
                        if match:
                            for item in json.loads(match.group(1)):
                                l = _build_from_api(item)
                                if l:
                                    listings.append(l)
                    except Exception:
                        pass

        return listings

    async def _playwright_scrape(self, url: str) -> List[Dict]:
        try:
            from playwright.async_api import async_playwright
        except ImportError:
            print("[Apartments.com] Playwright not installed – skipping JS render")
            return []

        listings: List[Dict] = []
        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                page = await browser.new_page(
                    user_agent=self.headers["User-Agent"]
                )
                await page.goto(url, wait_until="networkidle", timeout=30000)
                await asyncio.sleep(2)
                content = await page.content()
                await browser.close()

            soup = BeautifulSoup(content, "lxml")
            for card in soup.select("article.placard") or soup.select("li.mortar-wrapper"):
                l = _parse_card(card)
                if l:
                    listings.append(l)
        except Exception as e:
            print(f"[Apartments.com] Playwright error: {e}")

        return listings


# ------------------------------------------------------------------
# Parsing helpers
# ------------------------------------------------------------------

def _parse_json_ld(obj: dict, source_url: str) -> Optional[Dict]:
    try:
        t = obj.get("@type", "")
        if t not in ("ApartmentComplex", "Apartment", "Residence"):
            return None
        name = obj.get("name", "")
        url = obj.get("url", source_url)
        address_obj = obj.get("address", {})
        address = address_obj.get("streetAddress", "") if isinstance(address_obj, dict) else ""
        neighborhood = address_obj.get("addressLocality", "") if isinstance(address_obj, dict) else ""
        images = obj.get("photo", [])
        if isinstance(images, str):
            images = [images]
        elif isinstance(images, list):
            images = [i.get("url", i) if isinstance(i, dict) else i for i in images]
        listing_id = re.sub(r"[^a-z0-9]", "_", (url or name).lower())[-40:]
        return {
            "source": "apartments_com",
            "external_id": f"acom_{listing_id}",
            "url": url,
            "title": name,
            "price": None,
            "bedrooms": None,
            "bathrooms": None,
            "sqft": None,
            "address": address,
            "neighborhood": neighborhood,
            "borough": "Manhattan",
            "images": images[:10],
            "description": obj.get("description", ""),
        }
    except Exception:
        return None


def _parse_card(card) -> Optional[Dict]:
    try:
        link = card.select_one("a.property-link") or card.select_one("a[href*='apartments.com']") or card.select_one("a")
        if not link:
            return None
        url = link.get("href", "")
        if not url.startswith("http"):
            url = BASE_URL + url

        title = link.get("title", "") or link.get_text(strip=True)

        price_el = card.select_one(".price-range, .rentLabel, [class*='rent']")
        price = _parse_price(price_el.get_text() if price_el else "")

        beds_el = card.select_one(".bed-range, [class*='bed']")
        beds = None
        if beds_el:
            m = re.search(r"(\d+)", beds_el.get_text())
            if m:
                beds = int(m.group(1))

        img_el = card.select_one("img")
        images = []
        if img_el:
            src = img_el.get("src") or img_el.get("data-src", "")
            if src and src.startswith("http"):
                images = [src]

        addr_el = card.select_one(".property-address, [class*='address']")
        address = addr_el.get_text(strip=True) if addr_el else None

        listing_id = url.rstrip("/").split("/")[-1] or re.sub(r"[^a-z0-9]", "_", (title or "").lower())[-20:]
        return {
            "source": "apartments_com",
            "external_id": f"acom_{listing_id}",
            "url": url,
            "title": title,
            "price": price,
            "bedrooms": float(beds) if beds else None,
            "bathrooms": None,
            "sqft": None,
            "address": address,
            "neighborhood": None,
            "borough": "Manhattan",
            "images": images,
            "description": "",
        }
    except Exception:
        return None


def _build_from_api(obj: dict) -> Optional[Dict]:
    try:
        url = obj.get("url") or obj.get("detailUrl", "")
        if not url:
            return None
        price = _parse_price(str(obj.get("rentLabel") or obj.get("price") or ""))
        beds_raw = obj.get("beds") or obj.get("bedrooms")
        listing_id = url.rstrip("/").split("/")[-1]
        return {
            "source": "apartments_com",
            "external_id": f"acom_{listing_id}",
            "url": url,
            "title": obj.get("name", ""),
            "price": price,
            "bedrooms": float(beds_raw) if beds_raw else None,
            "bathrooms": None,
            "sqft": None,
            "address": obj.get("address"),
            "neighborhood": None,
            "borough": "Manhattan",
            "images": [],
            "description": "",
        }
    except Exception:
        return None


def _parse_price(text: str) -> Optional[int]:
    nums = re.findall(r"[\d,]+", text.replace("$", ""))
    vals = [int(n.replace(",", "")) for n in nums if 200 < int(n.replace(",", "")) < 30000]
    return min(vals) if vals else None
