"""
price_history.py — Persistent Price History Tracker
=====================================================
Saves flight prices to a JSON file so Claude can:
- Detect real price trends over weeks
- Calculate % drops from historical highs
- Identify genuine flash sales vs normal pricing
- Give context like "lowest price in 3 weeks!"
"""

import json
import os
import logging
from datetime import datetime, timedelta

log = logging.getLogger(__name__)
HISTORY_FILE = "price_history.json"


def load_history():
    """Load price history from file."""
    if not os.path.exists(HISTORY_FILE):
        return {}
    try:
        with open(HISTORY_FILE, "r") as f:
            return json.load(f)
    except Exception as e:
        log.error(f"Failed to load price history: {e}")
        return {}


def save_history(history):
    """Save price history to file."""
    try:
        with open(HISTORY_FILE, "w") as f:
            json.dump(history, f, indent=2)
    except Exception as e:
        log.error(f"Failed to save price history: {e}")


def record_price(depart_date, return_date, price_cad, airline, stops):
    """Record a new price observation."""
    history = load_history()
    key = f"{depart_date}_{return_date}"

    if key not in history:
        history[key] = []

    history[key].append({
        "price": price_cad,
        "airline": airline,
        "stops": stops,
        "recorded_at": datetime.now().isoformat(),
        "day_of_week": datetime.strptime(depart_date, "%Y-%m-%d").strftime("%A")
    })

    # Keep last 30 observations per route
    history[key] = history[key][-30:]
    save_history(history)
    log.info(f"Recorded price CAD${price_cad} for {depart_date}→{return_date}")


def get_price_analysis(depart_date, return_date, current_price):
    """
    Analyze current price against history.
    Returns rich context for Claude to use.
    """
    history = load_history()
    key = f"{depart_date}_{return_date}"
    records = history.get(key, [])

    if len(records) < 2:
        return {
            "observations": len(records),
            "trend": "insufficient data — first few checks",
            "vs_average": "unknown",
            "vs_lowest": "unknown",
            "vs_highest": "unknown",
            "is_lowest_ever": len(records) == 0,
            "price_context": "Not enough history yet. Building baseline.",
            "weeks_tracked": 0
        }

    prices = [r["price"] for r in records]
    avg = sum(prices) / len(prices)
    lowest = min(prices)
    highest = max(prices)

    # Calculate trend (last 3 vs first 3)
    if len(prices) >= 6:
        recent_avg = sum(prices[-3:]) / 3
        early_avg = sum(prices[:3]) / 3
        trend_pct = ((recent_avg - early_avg) / early_avg) * 100
        if trend_pct < -5:
            trend = f"📉 Dropping ({trend_pct:.1f}% over tracking period)"
        elif trend_pct > 5:
            trend = f"📈 Rising ({trend_pct:.1f}% over tracking period)"
        else:
            trend = f"➡️ Stable ({trend_pct:.1f}% change)"
    else:
        trend = "building trend data"

    vs_avg = ((current_price - avg) / avg) * 100
    vs_lowest = ((current_price - lowest) / lowest) * 100
    vs_highest = ((current_price - highest) / highest) * 100

    # Calculate weeks tracked
    if records:
        first_date = datetime.fromisoformat(records[0]["recorded_at"])
        weeks = (datetime.now() - first_date).days / 7
    else:
        weeks = 0

    # Build human readable context
    if current_price <= lowest:
        context = f"🏆 LOWEST PRICE EVER recorded! ({len(records)} observations over {weeks:.1f} weeks)"
    elif vs_avg < -10:
        context = f"🔥 {abs(vs_avg):.0f}% BELOW average — strong deal signal"
    elif vs_avg < -5:
        context = f"👍 {abs(vs_avg):.0f}% below average — good value"
    elif vs_avg > 10:
        context = f"⚠️ {vs_avg:.0f}% ABOVE average — overpriced right now"
    elif vs_avg > 5:
        context = f"😐 {vs_avg:.0f}% above average — not a great time"
    else:
        context = f"Average pricing — nothing special"

    return {
        "observations": len(records),
        "weeks_tracked": round(weeks, 1),
        "trend": trend,
        "average_price": round(avg, 2),
        "lowest_ever": lowest,
        "highest_ever": highest,
        "vs_average_pct": round(vs_avg, 1),
        "vs_lowest_pct": round(vs_lowest, 1),
        "vs_highest_pct": round(vs_highest, 1),
        "is_lowest_ever": current_price <= lowest,
        "price_context": context,
        "recent_prices": prices[-5:]  # Last 5 for Claude to see pattern
    }


def get_weekly_summary():
    """
    Build weekly summary of all tracked routes.
    Used for Sunday evening summary message.
    """
    history = load_history()
    summary = []

    for key, records in history.items():
        if not records:
            continue
        parts = key.split("_")
        if len(parts) != 2:
            continue

        depart, ret = parts
        prices = [r["price"] for r in records]
        current = prices[-1]
        week_ago = prices[-7] if len(prices) >= 7 else prices[0]
        change = ((current - week_ago) / week_ago) * 100

        summary.append({
            "dates": f"{depart} → {ret}",
            "current_price": current,
            "week_change_pct": round(change, 1),
            "lowest_ever": min(prices),
            "trend": "↓ dropping" if change < -3 else "↑ rising" if change > 3 else "→ stable"
        })

    summary.sort(key=lambda x: x["current_price"])
    return summary


def get_best_historical_day():
    """Which day of week has historically been cheapest?"""
    history = load_history()
    day_prices = {}

    for records in history.values():
        for r in records:
            day = r.get("day_of_week", "Unknown")
            if day not in day_prices:
                day_prices[day] = []
            day_prices[day].append(r["price"])

    if not day_prices:
        return "Tuesday (typical cheapest day — insufficient local data)"

    day_avgs = {
        day: sum(prices) / len(prices)
        for day, prices in day_prices.items()
        if len(prices) >= 2
    }

    if not day_avgs:
        return "Tuesday (building local data)"

    best_day = min(day_avgs, key=day_avgs.get)
    return f"{best_day} (avg CAD${day_avgs[best_day]:.0f} based on your searches)"
