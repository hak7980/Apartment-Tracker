"""
RentHop scraper – NYC-focused rental listings site.

RentHop serves relatively clean server-rendered HTML, making it
straightforward to scrape without Playwright.
"""
import asyncio
import re
from typing import Dict, List, Optional
from urllib.parse import urlencode

from bs4 import BeautifulSoup

from scrapers.base import BaseScraper

BASE_URL = "https://www.renthop.com"

# Neighborhoods near Midtown East (within ~15 min transit)
NEIGHBORHOODS = [
    "Midtown East",
    "Murray Hill",
    "Gramercy",
    "Turtle Bay",
    "Upper East Side",
    "Kips Bay",
    "Sutton Place",
    "Long Island City",
    "Astoria",
]


class RentHopScraper(BaseScraper):

    def __init__(self):
        super().__init__()
        self.headers.update({"Referer": "https://www.renthop.com/"})

    async def scrape_listings(
        self,
        min_price: int = 1000,
        max_price: int = 5300,
        min_bedrooms: int = 1,
        max_bedrooms: int = 2,
        **kwargs,
    ) -> List[Dict]:
        all_listings: List[Dict] = []

        for neighborhood in NEIGHBORHOODS:
            print(f"[RentHop] Scraping {neighborhood}…")
            listings = await self._scrape_neighborhood(
                neighborhood, min_price, max_price, min_bedrooms, max_bedrooms
            )
            print(f"[RentHop] {neighborhood}: {len(listings)} listings")
            all_listings.extend(listings)
            await asyncio.sleep(3)

        return all_listings

    async def _scrape_neighborhood(
        self,
        neighborhood: str,
        min_price: int,
        max_price: int,
        min_bedrooms: int,
        max_bedrooms: int,
    ) -> List[Dict]:
        params = {
            "q": neighborhood + ", New York, NY",
            "min_price": min_price,
            "max_price": max_price,
            "bedrooms[]": [str(b) for b in range(min_bedrooms, max_bedrooms + 1)],
            "sort": "listings.score DESC",
            "listing_type": "for-rent",
        }
        # urlencode handles repeated keys
        qs = urlencode(params, doseq=True)
        base_url = f"{BASE_URL}/apartments/nyc/search?{qs}"

        listings: List[Dict] = []
        for page in range(1, 4):
            url = f"{base_url}&page={page}" if page > 1 else base_url
            html = await self.get_page(url, delay=2)
            if not html:
                break

            soup = BeautifulSoup(html, "lxml")
            cards = (
                soup.select("div.listing-item")
                or soup.select("div[class*='listing-card']")
                or soup.select("li.search-listing")
                or soup.select("div.search-listing-card")
            )
            if not cards:
                break

            for card in cards:
                l = self._parse_card(card, neighborhood)
                if l:
                    listings.append(l)

            if len(cards) < 10:
                break

        return listings

    def _parse_card(self, card, neighborhood: str) -> Optional[Dict]:
        try:
            link = card.select_one("a[href*='/apartments/']") or card.select_one("a")
            if not link:
                return None
            href = link.get("href", "")
            url = href if href.startswith("http") else BASE_URL + href

            title = link.get("title") or link.get_text(strip=True) or "NYC Apartment"

            # Price
            price_el = (
                card.select_one("[class*='price']")
                or card.select_one("[class*='rent']")
            )
            price = _parse_price(price_el.get_text() if price_el else "")

            # Beds / baths / sqft
            beds = baths = sqft = None
            details_el = card.select_one("[class*='details'], [class*='meta'], [class*='specs']")
            if details_el:
                text = details_el.get_text()
                m_bed = re.search(r"(\d+)\s*(?:bed|br|BD)", text, re.I)
                m_bath = re.search(r"(\d+\.?\d*)\s*(?:bath|ba)", text, re.I)
                m_sqft = re.search(r"([\d,]+)\s*(?:sqft|ft²|sq\.?\s*ft)", text, re.I)
                if m_bed:
                    beds = int(m_bed.group(1))
                if m_bath:
                    baths = float(m_bath.group(1))
                if m_sqft:
                    sqft = int(m_sqft.group(1).replace(",", ""))

            # Address
            addr_el = card.select_one("[class*='address'], address")
            address = addr_el.get_text(strip=True) if addr_el else None

            # Image
            img_el = card.select_one("img")
            images = []
            if img_el:
                src = img_el.get("src") or img_el.get("data-src", "")
                if src and src.startswith("http"):
                    images = [src]

            listing_id = url.rstrip("/").split("/")[-1]
            return {
                "source": "renthop",
                "external_id": f"rh_{listing_id}",
                "url": url,
                "title": title,
                "price": price,
                "bedrooms": float(beds) if beds is not None else None,
                "bathrooms": baths,
                "sqft": sqft,
                "address": address,
                "neighborhood": neighborhood,
                "borough": _infer_borough(neighborhood),
                "images": images,
                "description": "",
            }
        except Exception as e:
            print(f"[RentHop] parse error: {e}")
            return None


def _parse_price(text: str) -> Optional[int]:
    nums = re.findall(r"[\d,]+", text.replace("$", ""))
    vals = [int(n.replace(",", "")) for n in nums if 200 < int(n.replace(",", "")) < 30000]
    return min(vals) if vals else None


def _infer_borough(neighborhood: str) -> str:
    queens = {"long island city", "astoria", "sunnyside", "woodside", "flushing"}
    brooklyn = {"williamsburg", "dumbo", "brooklyn heights", "cobble hill", "park slope"}
    if neighborhood.lower() in queens:
        return "Queens"
    if neighborhood.lower() in brooklyn:
        return "Brooklyn"
    return "Manhattan"
