"""
Base scraper with shared HTTP client, rotating user-agents, and rate limiting.
"""
import asyncio
import random
from abc import ABC, abstractmethod
from typing import Dict, List, Optional

import httpx

USER_AGENTS = [
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15",
]

BASE_HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
    "sec-ch-ua": '"Not_A Brand";v="8", "Chromium";v="120"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"macOS"',
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
}


class BaseScraper(ABC):
    def __init__(self):
        self.headers = {**BASE_HEADERS, "User-Agent": random.choice(USER_AGENTS)}

    @abstractmethod
    async def scrape_listings(self, **kwargs) -> List[Dict]:
        pass

    async def get_page(self, url: str, delay: float = 1.5, **kwargs) -> Optional[str]:
        await asyncio.sleep(delay + random.uniform(0, 1))
        try:
            async with httpx.AsyncClient(
                follow_redirects=True,
                timeout=30,
                headers=self.headers,
            ) as client:
                resp = await client.get(url, **kwargs)
                if resp.status_code == 200:
                    return resp.text
                print(f"[{self.__class__.__name__}] HTTP {resp.status_code} for {url}")
                return None
        except Exception as e:
            print(f"[{self.__class__.__name__}] Error fetching {url}: {e}")
            return None
