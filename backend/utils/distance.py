"""
Distance and transit-time utilities.

Reference point: 255 E 55th Street, New York, NY (Midtown East)
Geocoded coordinates: 40.75742, -73.96621

For accurate transit times, set GOOGLE_MAPS_API_KEY in your .env file.
Without an API key, times are estimated from straight-line distance.
"""

import math
import os
import asyncio
import httpx
from typing import Optional, Tuple

REFERENCE_LAT = 40.75742
REFERENCE_LNG = -73.96621
REFERENCE_ADDRESS = "255 E 55th Street, New York, NY 10022"


def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return straight-line distance between two lat/lon points in miles."""
    R = 3959.0  # Earth radius in miles
    lat1, lon1, lat2, lon2 = map(math.radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return R * 2 * math.asin(math.sqrt(a))


def estimate_transit_times(distance_miles: float) -> Tuple[int, int]:
    """
    Rough estimate of walking and transit times for NYC.

    Walking   : ~3 mph
    Subway/bus: ~15 mph average (including station access + wait time overhead)

    Returns (walk_minutes, transit_minutes).
    """
    walk_minutes = int((distance_miles / 3.0) * 60)
    transit_minutes = int((distance_miles / 15.0) * 60) + 5  # +5 min overhead
    return walk_minutes, transit_minutes


async def geocode_address(address: str) -> Optional[Tuple[float, float]]:
    """
    Geocode an address string via Nominatim (OpenStreetMap, free, no key needed).
    Rate-limited to ~1 req/sec by the caller.
    """
    url = "https://nominatim.openstreetmap.org/search"
    params = {
        "q": f"{address}, New York, NY",
        "format": "json",
        "limit": 1,
        "countrycodes": "us",
    }
    headers = {"User-Agent": "NYC-Apartment-Tracker/1.0"}
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(url, params=params, headers=headers)
            data = resp.json()
            if data:
                return float(data[0]["lat"]), float(data[0]["lon"])
    except Exception as e:
        print(f"[geocode] Error for '{address}': {e}")
    return None


async def google_transit_minutes(
    lat: float, lng: float, api_key: str
) -> Optional[int]:
    """Return transit travel time (minutes) from listing → 255 E 55th St via Google Maps."""
    url = "https://maps.googleapis.com/maps/api/distancematrix/json"
    params = {
        "origins": f"{lat},{lng}",
        "destinations": f"{REFERENCE_LAT},{REFERENCE_LNG}",
        "mode": "transit",
        "key": api_key,
    }
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(url, params=params)
            data = resp.json()
            if data.get("status") == "OK":
                element = data["rows"][0]["elements"][0]
                if element.get("status") == "OK":
                    return int(element["duration"]["value"] / 60)
    except Exception as e:
        print(f"[google_maps] Error: {e}")
    return None


def calculate_distance_info(lat: float, lng: float) -> dict:
    """
    Synchronously compute distance and estimated transit times.
    Optionally call the async Google Maps version separately for accuracy.
    """
    dist = haversine_distance(REFERENCE_LAT, REFERENCE_LNG, lat, lng)
    walk_min, transit_min = estimate_transit_times(dist)
    return {
        "distance_miles": round(dist, 2),
        "transit_time_walk": walk_min,
        "transit_time_transit": transit_min,
    }
