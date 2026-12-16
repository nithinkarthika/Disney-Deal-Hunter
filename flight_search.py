"""
flight_search.py — YYC → MCO with Flexible Date Search
========================================================
Fixed route: Calgary (YYC) → Orlando (MCO)
Flexible dates: checks ±2 days (reduced from ±3 to avoid rate limits)
"""

import requests
import logging
import os
import time
from datetime import datetime, timedelta
from dotenv import load_dotenv

load_dotenv()
log = logging.getLogger(__name__)

AMADEUS_BASE = "https://test.api.amadeus.com"
ORIGIN = "YYC"
DESTINATION = "MCO"


def get_amadeus_token():
    url = f"{AMADEUS_BASE}/v1/security/oauth2/token"
    data = {
        "grant_type": "client_credentials",
        "client_id": os.getenv("AMADEUS_API_KEY"),
        "client_secret": os.getenv("AMADEUS_API_SECRET"),
    }
    try:
        res = requests.post(url, data=data, timeout=10)
        res.raise_for_status()
        return res.json()["access_token"]
    except Exception as e:
        log.error(f"Failed to get Amadeus token: {e}")
        return None


def get_date_variations(base_date_str, window=2):
    """
    Generate ±window days. Prioritizes Tue/Wed/Mon (cheapest).
    Window=2 gives 5 date combos — safe for test API rate limits.
    """
    base = datetime.strptime(base_date_str, "%Y-%m-%d")
    variations = []
    for delta in range(-window, window + 1):
        d = base + timedelta(days=delta)
        day_name = d.strftime("%A")
        priority = 1 if day_name in ["Tuesday", "Wednesday", "Monday"] else 2
        variations.append({
            "date": d.strftime("%Y-%m-%d"),
            "day": day_name,
            "delta": delta,
            "priority": priority,
        })
    variations.sort(key=lambda x: (x["priority"], abs(x["delta"])))
    return variations


def search_single_date(token, depart_date, return_date):
    """Search one specific date combo."""
    url = f"{AMADEUS_BASE}/v2/shopping/flight-offers"
    params = {
        "originLocationCode": ORIGIN,
        "destinationLocationCode": DESTINATION,
        "departureDate": depart_date,
        "returnDate": return_date,
        "adults": 2,
        "children": 1,
        "currencyCode": "CAD",
        "nonStop": "false",
        "max": 3,
    }
    headers = {"Authorization": f"Bearer {token}"}
    try:
        res = requests.get(url, params=params, headers=headers, timeout=20)
        res.raise_for_status()
        offers = res.json().get("data", [])
        results = []
        for offer in offers:
            outbound = offer["itineraries"][0]
            segments = outbound["segments"]
            duration = outbound["duration"].replace("PT","").replace("H","h ").replace("M","m")
            stops = len(segments) - 1
            layovers = [s["arrival"]["iataCode"] for s in segments[:-1]]
            results.append({
                "origin": ORIGIN,
                "destination": DESTINATION,
                "price_cad": float(offer["price"]["total"]),  # TOTAL for all 3 passengers
                "airline": offer["validatingAirlineCodes"][0],
                "stops": stops,
                "layovers": layovers,
                "duration": duration,
                "depart_date": depart_date,
                "return_date": return_date,
                "depart_day": datetime.strptime(depart_date, "%Y-%m-%d").strftime("%A"),
                "return_day": datetime.strptime(return_date, "%Y-%m-%d").strftime("%A"),
                "departure_time": segments[0]["departure"]["at"],
                "arrival_time": segments[-1]["arrival"]["at"],
            })
        return results
    except Exception as e:
        log.warning(f"Search failed {depart_date}→{return_date}: {e}")
        return []


def search_flights(base_depart, base_return):
    """
    Search ±2 days around target dates.
    Adds 2 second delay between calls to avoid 429 rate limit.
    Returns ALL results sorted cheapest first.
    """
    token = get_amadeus_token()
    if not token:
        return []

    depart_dt = datetime.strptime(base_depart, "%Y-%m-%d")
    return_dt = datetime.strptime(base_return, "%Y-%m-%d")
    trip_days = (return_dt - depart_dt).days

    depart_variations = get_date_variations(base_depart, window=2)
    all_results = []
    searches_run = 0

    log.info(f"Flexible search: {base_depart} ±2 days → {ORIGIN} to {DESTINATION}")
    log.info(f"Trip: {trip_days} days | Checking {len(depart_variations)} date combos")

    for depart_var in depart_variations:
        depart_dt_var = datetime.strptime(depart_var["date"], "%Y-%m-%d")
        return_dt_var = depart_dt_var + timedelta(days=trip_days)
        return_date_var = return_dt_var.strftime("%Y-%m-%d")

        if return_dt_var < datetime.now():
            continue

        log.info(f"  Checking {depart_var['date']} ({depart_var['day']}) → {return_date_var}")
        results = search_single_date(token, depart_var["date"], return_date_var)

        if results:
            all_results.extend(results)
            cheapest = min(results, key=lambda x: x["price_cad"])
            log.info(f"  ✓ {len(results)} flights. Cheapest: CAD${cheapest['price_cad']:.2f} total for 3")
        else:
            log.info(f"  ✗ No results for {depart_var['date']}")

        searches_run += 1
        time.sleep(2)  # Avoid 429 rate limit

    if not all_results:
        log.warning("No flights found across all date variations")
        return []

    all_results.sort(key=lambda x: x["price_cad"])

    cheapest_overall = all_results[0]
    most_expensive = all_results[-1]
    log.info(f"━━━ Summary ━━━")
    log.info(f"Total: {len(all_results)} options across {searches_run} date combos")
    log.info(f"Cheapest: CAD${cheapest_overall['price_cad']:.2f} on {cheapest_overall['depart_day']} {cheapest_overall['depart_date']}")
    log.info(f"Most expensive: CAD${most_expensive['price_cad']:.2f}")
    log.info(f"Potential saving by picking right day: CAD${most_expensive['price_cad'] - cheapest_overall['price_cad']:.2f}")

    return all_results


def search_flights_combined(base_depart, base_return):
    """
    Search wrapper — uses Amadeus only for now.
    Google Flights scraping removed (too heavy for Railway).
    Will add SerpAPI budget airline search when Amadeus production approved.
    """
    results = search_flights(base_depart, base_return)
    return results, {"budget_airline_deals": [], "amadeus_missed_savings": 0}
