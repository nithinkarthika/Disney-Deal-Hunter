"""
calendar_scan.py — Full Month Price Calendar Scanner
=====================================================
Uses Amadeus flight-inspiration + flight-dates endpoints to:
1. Scan entire months at once (1 API call per month)
2. Find cheapest week automatically
3. Build a price heatmap Claude can analyze
4. Identify patterns (which weeks are always cheap?)

No more guessing dates — Claude sees everything.
"""

import requests
import logging
import os
import time
from datetime import datetime, timedelta
from dotenv import load_dotenv
from flight_search import get_amadeus_token

load_dotenv()
log = logging.getLogger(__name__)

AMADEUS_BASE = "https://test.api.amadeus.com"
ORIGIN = "YYC"
DESTINATION = "MCO"

# Months to scan — update as needed
SCAN_MONTHS = [
    "2026-03",  # March — Spring Break season
    "2026-04",  # April — post Spring Break
    "2026-09",  # September — VALUE season ⭐
]

# Trip length to look for
TRIP_LENGTH_DAYS = 5


def scan_month_prices(token, year_month):
    """
    Scan cheapest flight prices for every day in a month.
    Uses Amadeus flight-dates endpoint — 1 call returns entire month.
    Returns list of {date, price, day_of_week} sorted cheapest first.
    """
    url = f"{AMADEUS_BASE}/v1/shopping/flight-dates"
    params = {
        "origin": ORIGIN,
        "destination": DESTINATION,
        "departureDate": year_month,   # Format: YYYY-MM gives entire month
        "duration": TRIP_LENGTH_DAYS,  # Trip length in days
        "nonStop": "false",
        "viewBy": "DATE",
        "currency": "CAD",
    }
    headers = {"Authorization": f"Bearer {token}"}

    try:
        res = requests.get(url, params=params, headers=headers, timeout=20)
        res.raise_for_status()
        data = res.json().get("data", [])

        results = []
        for item in data:
            depart = item.get("departureDate", "")
            ret = item.get("returnDate", "")
            price = float(item.get("price", {}).get("total", 0))

            if not depart or price == 0:
                continue

            depart_dt = datetime.strptime(depart, "%Y-%m-%d")
            day_name = depart_dt.strftime("%A")
            week_num = depart_dt.isocalendar()[1]

            results.append({
                "depart_date": depart,
                "return_date": ret,
                "price_cad": price,
                "day_of_week": day_name,
                "week_num": week_num,
                "month": depart_dt.strftime("%B %Y"),
                "is_cheap_day": day_name in ["Tuesday", "Wednesday", "Monday"],
            })

        results.sort(key=lambda x: x["price_cad"])
        log.info(f"Month {year_month}: found {len(results)} date options")
        return results

    except Exception as e:
        log.warning(f"Month scan failed for {year_month}: {e}")
        return []


def find_cheapest_weeks(monthly_data):
    """
    Group prices by week and find the cheapest weeks.
    Returns weeks ranked cheapest first.
    """
    weeks = {}

    for item in monthly_data:
        week = item["week_num"]
        if week not in weeks:
            weeks[week] = {
                "week_num": week,
                "dates": [],
                "prices": [],
                "cheapest_date": None,
                "cheapest_price": 9999,
                "month": item["month"],
            }

        weeks[week]["dates"].append(item["depart_date"])
        weeks[week]["prices"].append(item["price_cad"])

        if item["price_cad"] < weeks[week]["cheapest_price"]:
            weeks[week]["cheapest_price"] = item["price_cad"]
            weeks[week]["cheapest_date"] = item["depart_date"]
            weeks[week]["cheapest_day"] = item["day_of_week"]
            weeks[week]["cheapest_return"] = item.get("return_date", "")

    # Calculate week averages and rank
    ranked = []
    for week_data in weeks.values():
        if week_data["prices"]:
            week_data["avg_price"] = round(
                sum(week_data["prices"]) / len(week_data["prices"]), 2
            )
            week_data["price_range"] = (
                f"CAD${min(week_data['prices']):,.0f} – "
                f"CAD${max(week_data['prices']):,.0f}"
            )
            ranked.append(week_data)

    ranked.sort(key=lambda x: x["cheapest_price"])
    return ranked


def build_price_heatmap(all_monthly_results):
    """
    Build a visual price heatmap across all months.
    Shows which dates are cheap vs expensive at a glance.
    Claude uses this to give specific date recommendations.
    """
    heatmap = []

    for item in all_monthly_results:
        price = item["price_cad"]

        # Categorize price level
        if price < 1100:
            level = "🟢 CHEAP"
        elif price < 1400:
            level = "🟡 AVERAGE"
        elif price < 1700:
            level = "🟠 EXPENSIVE"
        else:
            level = "🔴 VERY EXPENSIVE"

        heatmap.append({
            "date": item["depart_date"],
            "day": item["day_of_week"],
            "price_cad": price,
            "level": level,
            "return_date": item.get("return_date", ""),
        })

    return heatmap


def scan_all_months():
    """
    Master function — scans all target months.
    Returns comprehensive price intelligence for Claude.
    """
    token = get_amadeus_token()
    if not token:
        log.error("Cannot scan — no Amadeus token")
        return None

    all_results = []
    monthly_summaries = []

    for month in SCAN_MONTHS:
        log.info(f"Scanning {month}...")
        monthly_data = scan_month_prices(token, month)

        if not monthly_data:
            log.warning(f"No data for {month}")
            continue

        all_results.extend(monthly_data)

        # Find cheapest weeks in this month
        weeks = find_cheapest_weeks(monthly_data)

        monthly_summaries.append({
            "month": month,
            "total_dates_found": len(monthly_data),
            "cheapest_date": monthly_data[0]["depart_date"] if monthly_data else None,
            "cheapest_price": monthly_data[0]["price_cad"] if monthly_data else None,
            "cheapest_day": monthly_data[0]["day_of_week"] if monthly_data else None,
            "cheapest_return": monthly_data[0].get("return_date") if monthly_data else None,
            "most_expensive_price": monthly_data[-1]["price_cad"] if monthly_data else None,
            "price_spread": (
                round(monthly_data[-1]["price_cad"] - monthly_data[0]["price_cad"], 2)
                if monthly_data else 0
            ),
            "top_3_cheapest": monthly_data[:3],
            "cheapest_weeks": weeks[:3],  # Top 3 cheapest weeks
        })

        time.sleep(2)  # Avoid rate limiting

    if not all_results:
        return None

    # Sort everything by price
    all_results.sort(key=lambda x: x["price_cad"])

    # Build heatmap
    heatmap = build_price_heatmap(all_results)

    # Find absolute best date across all months
    best_overall = all_results[0]
    worst_overall = all_results[-1]

    return {
        "scan_date": datetime.now().isoformat(),
        "months_scanned": SCAN_MONTHS,
        "total_dates_analyzed": len(all_results),
        "best_overall": {
            "depart_date": best_overall["depart_date"],
            "return_date": best_overall.get("return_date", ""),
            "day_of_week": best_overall["day_of_week"],
            "month": best_overall["month"],
            "price_cad": best_overall["price_cad"],
        },
        "worst_overall": {
            "depart_date": worst_overall["depart_date"],
            "price_cad": worst_overall["price_cad"],
            "month": worst_overall["month"],
        },
        "potential_saving_by_date_choice": round(
            worst_overall["price_cad"] - best_overall["price_cad"], 2
        ),
        "monthly_summaries": monthly_summaries,
        "top_10_cheapest_dates": all_results[:10],
        "price_heatmap": heatmap[:30],  # First 30 for Claude
    }


def format_calendar_whatsapp(scan_results):
    """Format calendar scan results for WhatsApp."""
    if not scan_results:
        return "📅 Calendar scan unavailable"

    best = scan_results["best_overall"]
    saving = scan_results["potential_saving_by_date_choice"]
    top3 = scan_results["top_10_cheapest_dates"][:3]

    top3_text = ""
    for i, d in enumerate(top3, 1):
        top3_text += (
            f"  {i}. {d['depart_date']} ({d['day_of_week']})\n"
            f"     CAD${d['price_cad']:,.0f} → {d.get('return_date','')}\n"
        )

    return (
        f"📅 *Monthly Price Calendar Scan*\n"
        f"━━━━━━━━━━━━━━━━━━━━\n\n"
        f"🏆 *Cheapest date across all months:*\n"
        f"   {best['depart_date']} ({best['day_of_week']})\n"
        f"   CAD${best['price_cad']:,.0f} → {best['return_date']}\n\n"
        f"📊 *Top 3 cheapest options:*\n{top3_text}\n"
        f"💰 Choosing right date saves: CAD${saving:,.0f}\n\n"
        f"🔍 Analyzed {scan_results['total_dates_analyzed']} "
        f"dates across {len(scan_results['months_scanned'])} months"
    )
