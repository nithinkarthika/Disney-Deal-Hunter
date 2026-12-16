"""
disney_tickets.py — Disney World Ticket Price Tracker
======================================================
Uses realistic Disney 2026 ticket pricing.
No API key needed — built-in pricing data.

Disney tickets use TIERED pricing (not linear per-day):
- Day 1 is most expensive
- Each additional day gets cheaper
- 5-day ticket is barely more than 4-day
"""

import logging
from datetime import datetime

log = logging.getLogger(__name__)

# Disney 2026 estimated ticket prices (USD, per person)
# Based on 2025 pricing + ~5% inflation estimate
# Source: disneyworld.disney.go.com/admission/tickets/
# These are 1-park base tickets (no park hopper)

# Format: {days: {adult: price, child: price}}
# Child = ages 3-9 (your 5-year-old qualifies)
TICKET_PRICES = {
    "value": {
        "label": "Value Season",
        "months": ["January", "February", "September"],
        "notes": "Lowest crowds, best experience for families with young kids",
        "days": {
            1: {"adult": 109, "child": 104},
            2: {"adult": 195, "child": 185},
            3: {"adult": 270, "child": 257},
            4: {"adult": 330, "child": 314},
            5: {"adult": 345, "child": 328},  # barely more than 4-day
            6: {"adult": 355, "child": 338},
        }
    },
    "regular": {
        "label": "Regular Season",
        "months": ["March", "April", "May", "October", "November"],
        "notes": "Moderate crowds, decent value",
        "days": {
            1: {"adult": 134, "child": 128},
            2: {"adult": 240, "child": 228},
            3: {"adult": 330, "child": 314},
            4: {"adult": 405, "child": 385},
            5: {"adult": 420, "child": 399},
            6: {"adult": 432, "child": 411},
        }
    },
    "peak": {
        "label": "Peak Season",
        "months": ["June", "July", "August", "December"],
        "notes": "Highest crowds and prices — avoid if possible",
        "days": {
            1: {"adult": 189, "child": 180},
            2: {"adult": 340, "child": 323},
            3: {"adult": 468, "child": 445},
            4: {"adult": 572, "child": 544},
            5: {"adult": 595, "child": 566},
            6: {"adult": 612, "child": 582},
        }
    }
}

CROWD_PATTERNS = {
    "January":   {"level": 2, "label": "Very Low",  "emoji": "😊"},
    "February":  {"level": 3, "label": "Low",        "emoji": "😊"},
    "March":     {"level": 6, "label": "Moderate",   "emoji": "😐"},
    "April":     {"level": 7, "label": "High",       "emoji": "😬"},
    "May":       {"level": 5, "label": "Moderate",   "emoji": "😐"},
    "June":      {"level": 8, "label": "Very High",  "emoji": "😰"},
    "July":      {"level": 9, "label": "Packed",     "emoji": "🥵"},
    "August":    {"level": 8, "label": "Very High",  "emoji": "😰"},
    "September": {"level": 3, "label": "Low",        "emoji": "😊"},
    "October":   {"level": 5, "label": "Moderate",   "emoji": "😐"},
    "November":  {"level": 7, "label": "High",       "emoji": "😬"},
    "December":  {"level": 9, "label": "Packed",     "emoji": "🥵"},
}

USD_TO_CAD = 1.38  # Approximate — update if rate changes significantly


def get_ticket_prices(depart_date, trip_days=5):
    """
    Calculate realistic Disney ticket costs for the trip.
    Uses tiered pricing — NOT linear per-day multiplication.
    Family: 2 adults + 1 child (5yo)
    """
    try:
        travel_month = datetime.strptime(depart_date, "%Y-%m-%d").strftime("%B")

        # Find pricing tier
        tier_name = "regular"
        for name, tier_data in TICKET_PRICES.items():
            if travel_month in tier_data["months"]:
                tier_name = name
                break

        tier = TICKET_PRICES[tier_name]
        crowd_data = CROWD_PATTERNS.get(travel_month, {"level": 5, "label": "Moderate", "emoji": "😐"})

        # Cap at 6 days (max in our table)
        park_days = min(trip_days, 6)
        park_days = max(park_days, 1)

        day_prices = tier["days"][park_days]
        adult_price = day_prices["adult"]
        child_price = day_prices["child"]

        # Family of 3: 2 adults + 1 child
        total_usd = (adult_price * 2) + (child_price * 1)
        total_cad = round(total_usd * USD_TO_CAD, 2)

        # Park hopper upgrade (optional, ~$65/person/day)
        park_hopper_usd = 65 * 3  # per day for 3 people

        # Find if cheaper season exists
        cheaper_suggestion = ""
        if tier_name != "value":
            value_prices = TICKET_PRICES["value"]["days"][park_days]
            value_total = (value_prices["adult"] * 2) + (value_prices["child"])
            saving_usd = total_usd - value_total
            saving_cad = round(saving_usd * USD_TO_CAD, 0)
            cheaper_suggestion = (
                f"Traveling in September saves ~CAD${saving_cad:.0f} on tickets "
                f"(Value season: 2 adults + 1 child = USD${value_total})"
            )

        return {
            "travel_month": travel_month,
            "pricing_tier": tier["label"],
            "tier_name": tier_name,
            "park_days": park_days,
            "crowd_level": crowd_data["level"],
            "crowd_label": crowd_data["label"],
            "crowd_emoji": crowd_data["emoji"],
            "adult_ticket_usd": adult_price,
            "child_ticket_usd": child_price,
            "total_tickets_usd": total_usd,
            "total_tickets_cad": total_cad,
            "park_hopper_upgrade_per_day_usd": park_hopper_usd,
            "cheaper_suggestion": cheaper_suggestion,
            "tier_notes": tier["notes"],
            "recommendation": get_ticket_recommendation(tier_name, crowd_data["level"])
        }

    except Exception as e:
        log.error(f"Ticket price calculation failed: {e}")
        # Safe fallback
        return {
            "travel_month": "Unknown",
            "pricing_tier": "Regular Season",
            "tier_name": "regular",
            "park_days": 5,
            "crowd_level": 5,
            "crowd_label": "Moderate",
            "crowd_emoji": "😐",
            "adult_ticket_usd": 420,
            "child_ticket_usd": 399,
            "total_tickets_usd": 1239,
            "total_tickets_cad": 1710,
            "park_hopper_upgrade_per_day_usd": 195,
            "cheaper_suggestion": "Try September for value season pricing",
            "tier_notes": "Moderate crowds, decent value",
            "recommendation": "📊 Check Disney ticket calendar before booking"
        }


def get_ticket_recommendation(tier_name, crowd_level):
    """Give honest recommendation based on season and crowds."""
    if tier_name == "value" and crowd_level <= 3:
        return "🏆 BEST TIME TO GO — lowest prices AND lowest crowds!"
    elif tier_name == "value":
        return "✅ Great time — value pricing with manageable crowds"
    elif tier_name == "regular" and crowd_level <= 5:
        return "👍 Good time — regular pricing, moderate crowds"
    elif tier_name == "regular" and crowd_level > 5:
        return "😐 Busier than ideal — consider September instead"
    elif tier_name == "peak":
        return "⚠️ Peak season — expensive AND busy, avoid if possible"
    return "📊 Check Disney crowd calendar before booking"


def format_ticket_summary(ticket_data):
    """Format ticket info for WhatsApp message."""
    if not ticket_data:
        return "🎟️ Ticket data unavailable"

    return (
        f"🎟️ *Disney Tickets ({ticket_data['travel_month']})*\n"
        f"Season: {ticket_data['pricing_tier']}\n"
        f"Crowds: {ticket_data['crowd_emoji']} {ticket_data['crowd_label']} "
        f"({ticket_data['crowd_level']}/10)\n"
        f"Cost (2 adults + 1 child, {ticket_data['park_days']} park days): "
        f"~CAD${ticket_data['total_tickets_cad']:,.0f}\n"
        f"📝 {ticket_data['recommendation']}"
    )
