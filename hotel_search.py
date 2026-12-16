"""
hotel_search.py — Fetches hotel prices near Disney World
=========================================================
Uses Amadeus Hotel Search API (same account, no extra signup).
"""

import requests
import logging
import os
from datetime import datetime
from dotenv import load_dotenv
from flight_search import get_amadeus_token
from config import TRIP

load_dotenv()
log = logging.getLogger(__name__)

AMADEUS_BASE = "https://test.api.amadeus.com"


def search_hotels(check_in, check_out):
    """
    Search hotels near Disney World Orlando.
    Returns top options sorted by price.
    Nights calculated from actual check_in/check_out dates.
    """
    token = get_amadeus_token()
    if not token:
        return _fallback_hotels()

    headers = {"Authorization": f"Bearer {token}"}

    # Calculate actual nights from dates
    nights = (
        datetime.strptime(check_out, "%Y-%m-%d") -
        datetime.strptime(check_in, "%Y-%m-%d")
    ).days

    if nights <= 0:
        log.error(f"Invalid hotel dates: {check_in} → {check_out}")
        return _fallback_hotels()

    # Step 1: Get hotel list near Disney World
    # Disney World coordinates: 28.3852° N, 81.5639° W
    try:
        hotel_list_url = f"{AMADEUS_BASE}/v1/reference-data/locations/hotels/by-geocode"
        params = {
            "latitude": 28.3852,
            "longitude": -81.5639,
            "radius": 15,
            "radiusUnit": "KM",
            "ratings": "3,4",
        }
        res = requests.get(hotel_list_url, params=params, headers=headers, timeout=20)
        res.raise_for_status()
        hotels = res.json().get("data", [])[:20]
        hotel_ids = [h["hotelId"] for h in hotels]
        log.info(f"Found {len(hotel_ids)} hotels in area")

    except Exception as e:
        log.warning(f"Hotel list fetch failed: {e}. Using fallback.")
        return _fallback_hotels()

    if not hotel_ids:
        return _fallback_hotels()

    # Step 2: Get pricing for those hotels
    try:
        offers_url = f"{AMADEUS_BASE}/v3/shopping/hotel-offers"
        params = {
            "hotelIds": ",".join(hotel_ids[:10]),
            "checkInDate": check_in,
            "checkOutDate": check_out,
            "adults": TRIP["adults"],
            "roomQuantity": 1,
            "currency": "USD",
            "bestRateOnly": "true",
        }
        res = requests.get(offers_url, params=params, headers=headers, timeout=20)
        res.raise_for_status()
        data = res.json().get("data", [])

        results = []
        for item in data:
            hotel = item["hotel"]
            offer = item["offers"][0] if item.get("offers") else None
            if not offer:
                continue

            total_usd = float(offer["price"]["total"])
            per_night_usd = round(total_usd / nights, 2)

            results.append({
                "name": hotel.get("name", "Unknown Hotel"),
                "price_per_night_usd": per_night_usd,
                "total_usd": total_usd,           # total for entire stay
                "nights": nights,
                "rating": hotel.get("rating", "N/A"),
                "distance_to_disney_km": hotel.get("distance", {}).get("value", "N/A"),
                "amenities": hotel.get("amenities", [])[:5],
            })

        results.sort(key=lambda x: x["total_usd"])
        if results:
            log.info(f"Found {len(results)} hotels. Cheapest: USD${results[0]['total_usd']} ({nights} nights)")
        else:
            log.info("Found 0 hotels. Using fallback.")
            return _fallback_hotels()

        return results[:5]

    except Exception as e:
        log.error(f"Hotel offers fetch failed: {e}")
        return _fallback_hotels()


def _fallback_hotels():
    """
    Curated fallback hotels near Disney.
    Used when Amadeus hotel API times out or returns nothing.
    Prices are realistic 2026 estimates — verify before booking.
    """
    return [
        {
            "name": "Fairfield Inn Flamingo Crossings",
            "price_per_night_usd": 129,
            "total_usd": 516,          # 4 nights
            "nights": 4,
            "rating": "3",
            "distance_to_disney_km": 7,
            "amenities": ["FREE_BREAKFAST", "FREE_SHUTTLE_TO_DISNEY", "POOL", "FREE_PARKING"],
            "note": "Fallback estimate — verify at marriott.com"
        },
        {
            "name": "Holiday Inn at Walt Disney World",
            "price_per_night_usd": 145,
            "total_usd": 580,
            "nights": 4,
            "rating": "3",
            "distance_to_disney_km": 3,
            "amenities": ["POOL", "FREE_SHUTTLE_TO_DISNEY", "RESTAURANT"],
            "note": "Fallback estimate — verify before booking"
        }
    ]
