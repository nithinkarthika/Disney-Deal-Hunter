"""
google_flights.py — Google Flights Scraper
==========================================
Scrapes Google Flights to catch budget airlines
that Amadeus completely misses:
  - Spirit Airlines    (flies into SFB/MCO cheap)
  - Frontier Airlines  (very cheap but basic)
  - Allegiant Air      (SFB specialist)
  - Swoop              (Canadian budget, YYC based)
  - Flair Airlines     (Canadian ultra-low-cost)

Uses playwright (headless browser) — free, no API key needed.
Install: pip install playwright && playwright install chromium

IMPORTANT: This runs alongside Amadeus, not instead of it.
Combined results give Claude a complete picture.
"""

import logging
import time
import json
from datetime import datetime

log = logging.getLogger(__name__)

# Budget airlines Amadeus typically misses
BUDGET_AIRLINES = [
    "Spirit", "Frontier", "Allegiant", "Swoop",
    "Flair", "Sunwing", "WOW", "Lynx"
]

# Destination airports near Disney (Google Flights checks all)
DISNEY_AIRPORTS = {
    "MCO": {"name": "Orlando Intl", "drive_min": 25},
    "SFB": {"name": "Sanford Orlando", "drive_min": 45},
    "TPA": {"name": "Tampa", "drive_min": 90},
}


def scrape_google_flights(depart_date, return_date, origin="YYC"):
    """
    Scrape Google Flights for cheapest options including budget airlines.
    Returns list of flights comparable to Amadeus results.
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        log.error("Playwright not installed. Run: pip install playwright && playwright install chromium")
        return []

    results = []

    # Search each destination airport
    for dest_code, dest_info in DISNEY_AIRPORTS.items():
        flights = _scrape_route(
            origin, dest_code, depart_date, return_date,
            dest_info["drive_min"]
        )
        results.extend(flights)
        time.sleep(2)  # Be respectful between requests

    # Sort by effective price (including drive cost estimate)
    results.sort(key=lambda x: x["price_cad"])
    return results


def _scrape_route(origin, destination, depart_date, return_date, drive_min_to_disney):
    """Scrape one specific route from Google Flights."""
    try:
        from playwright.sync_api import sync_playwright

        url = (
            f"https://www.google.com/travel/flights?"
            f"q=flights+from+{origin}+to+{destination}"
            f"+on+{depart_date}+returning+{return_date}"
            f"&curr=CAD"
        )

        results = []

        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=["--no-sandbox", "--disable-setuid-sandbox"]
            )
            context = browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                ),
                viewport={"width": 1280, "height": 800}
            )
            page = context.new_page()

            log.info(f"  Google Flights: {origin}→{destination} {depart_date}")

            try:
                page.goto(url, wait_until="networkidle", timeout=30000)
                page.wait_for_timeout(3000)  # Let results load

                # Try to find flight result cards
                flight_cards = page.query_selector_all(
                    '[data-gs], [jsname="IWWQLc"], .pIav2d, [class*="result"]'
                )

                if not flight_cards:
                    # Try alternate selectors
                    flight_cards = page.query_selector_all('li[class*="flight"]')

                log.info(f"  Found {len(flight_cards)} flight cards")

                for card in flight_cards[:5]:  # Top 5 results
                    try:
                        text = card.inner_text()
                        flight = _parse_flight_card(
                            text, origin, destination,
                            depart_date, return_date,
                            drive_min_to_disney
                        )
                        if flight:
                            results.append(flight)
                    except Exception:
                        continue

                # If parsing failed, try getting raw price data
                if not results:
                    results = _extract_prices_from_page(
                        page, origin, destination,
                        depart_date, return_date,
                        drive_min_to_disney
                    )

            except Exception as e:
                log.warning(f"  Page load failed for {origin}→{destination}: {e}")

            finally:
                browser.close()

        log.info(f"  Google Flights {origin}→{destination}: {len(results)} results")
        return results

    except Exception as e:
        log.error(f"Google Flights scrape failed: {e}")
        return []


def _parse_flight_card(text, origin, destination, depart_date, return_date, drive_min):
    """
    Parse text from a Google Flights result card.
    Google's HTML changes frequently so we parse text content.
    """
    if not text or len(text) < 10:
        return None

    lines = [l.strip() for l in text.split("\n") if l.strip()]

    price = None
    airline = None
    stops = None
    duration = None

    for line in lines:
        # Extract price (CAD$X,XXX or $X,XXX)
        if "$" in line and any(c.isdigit() for c in line):
            try:
                price_str = line.replace("CAD", "").replace("$", "").replace(",", "").strip()
                # Get first number found
                import re
                nums = re.findall(r'\d+\.?\d*', price_str)
                if nums:
                    candidate = float(nums[0])
                    # Sanity check: flight for 3 people should be $500-$5000
                    if 500 <= candidate <= 5000:
                        price = candidate
            except Exception:
                pass

        # Extract airline name
        for budget in BUDGET_AIRLINES:
            if budget.lower() in line.lower():
                airline = budget
                break
        if not airline:
            for known in ["WestJet", "Air Canada", "United", "Delta", "American", "Porter"]:
                if known.lower() in line.lower():
                    airline = known
                    break

        # Extract stops
        if "nonstop" in line.lower() or "non-stop" in line.lower():
            stops = 0
        elif "1 stop" in line.lower():
            stops = 1
        elif "2 stop" in line.lower():
            stops = 2

        # Extract duration
        import re
        duration_match = re.search(r'(\d+)\s*hr?\s*(\d+)?\s*min?', line, re.IGNORECASE)
        if duration_match:
            hrs = duration_match.group(1)
            mins = duration_match.group(2) or "0"
            duration = f"{hrs}h {mins}m"

    if not price:
        return None

    return {
        "source": "google_flights",
        "origin": origin,
        "destination": destination,
        "price_cad": price,
        "airline": airline or "Unknown",
        "is_budget_airline": airline in BUDGET_AIRLINES if airline else False,
        "stops": stops if stops is not None else 1,
        "duration": duration or "Unknown",
        "depart_date": depart_date,
        "return_date": return_date,
        "depart_day": datetime.strptime(depart_date, "%Y-%m-%d").strftime("%A"),
        "drive_to_disney_min": drive_min,
        "dest_airport": destination,
    }


def _extract_prices_from_page(page, origin, destination, depart_date, return_date, drive_min):
    """
    Fallback: extract any prices visible on the page.
    Used when card parsing fails.
    """
    import re
    results = []

    try:
        # Get all text content
        body_text = page.inner_text("body")

        # Find all CAD prices
        prices = re.findall(r'CAD\s*\$?\s*([\d,]+)', body_text)
        prices += re.findall(r'\$\s*([\d,]+)', body_text)

        seen_prices = set()
        for price_str in prices[:10]:
            try:
                price = float(price_str.replace(",", ""))
                if 500 <= price <= 5000 and price not in seen_prices:
                    seen_prices.add(price)
                    results.append({
                        "source": "google_flights",
                        "origin": origin,
                        "destination": destination,
                        "price_cad": price,
                        "airline": "See Google Flights",
                        "is_budget_airline": False,
                        "stops": 1,
                        "duration": "Unknown",
                        "depart_date": depart_date,
                        "return_date": return_date,
                        "depart_day": datetime.strptime(depart_date, "%Y-%m-%d").strftime("%A"),
                        "drive_to_disney_min": drive_min,
                        "dest_airport": destination,
                        "note": "Price extracted — verify on Google Flights"
                    })
            except Exception:
                continue

    except Exception as e:
        log.warning(f"Fallback extraction failed: {e}")

    return results[:3]


def compare_with_amadeus(google_results, amadeus_results):
    """
    Compare Google and Amadeus results side by side.
    Identifies budget airline deals Amadeus missed.
    Returns combined ranked list with source tagged.
    """
    # Tag Amadeus results
    for r in amadeus_results:
        r["source"] = r.get("source", "amadeus")
        r["dest_airport"] = r.get("destination", "MCO")
        r["drive_to_disney_min"] = DISNEY_AIRPORTS.get(
            r.get("destination", "MCO"), {}
        ).get("drive_min", 25)

    combined = amadeus_results + google_results
    combined.sort(key=lambda x: x["price_cad"])

    # Find budget airline deals Amadeus missed
    amadeus_prices = {r["price_cad"] for r in amadeus_results}
    google_only = [
        r for r in google_results
        if r["price_cad"] not in amadeus_prices
        and r.get("is_budget_airline")
    ]

    if google_only:
        log.info(f"🎯 Found {len(google_only)} budget airline deals Amadeus missed!")
        for deal in google_only[:3]:
            log.info(
                f"   {deal.get('airline')} CAD${deal['price_cad']:.0f} "
                f"into {deal.get('dest_airport')} "
                f"({deal.get('drive_to_disney_min')}min drive)"
            )

    return {
        "combined": combined[:15],
        "amadeus_cheapest": min(amadeus_results, key=lambda x: x["price_cad"])["price_cad"] if amadeus_results else None,
        "google_cheapest": min(google_results, key=lambda x: x["price_cad"])["price_cad"] if google_results else None,
        "budget_airline_deals": google_only[:5],
        "amadeus_missed_savings": (
            round(
                min(amadeus_results, key=lambda x: x["price_cad"])["price_cad"] -
                min(google_results, key=lambda x: x["price_cad"])["price_cad"],
                2
            )
            if amadeus_results and google_results else 0
        )
    }
