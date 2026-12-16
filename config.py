"""
config.py — Edit this file to customize your search
=====================================================
This is the ONLY file you need to edit for your trip details.
"""

# ── Your target travel dates ──────────────────────────────────────────────────
# Format: ("YYYY-MM-DD departure", "YYYY-MM-DD return")
# Tip: Off-peak weekdays are cheapest (avoid Fri/Sat depart)

TARGET_DATES = [
    ("2026-03-23", "2026-03-28"),   # March — Spring Break (regular season)
    ("2026-04-06", "2026-04-11"),   # April — post Spring Break (quieter)
    ("2026-09-07", "2026-09-12"),   # September — VALUE season, low crowds ⭐
    ("2026-09-14", "2026-09-19"),   # September — VALUE season, low crowds ⭐
    ("2026-09-21", "2026-09-26"),   # September — VALUE season, low crowds ⭐
]

# ── Your budget targets ───────────────────────────────────────────────────────
BUDGET = {
    # TOTAL flights for all 3 passengers round-trip (NOT per person)
    "flights_total": 2000,        # CAD — realistic target for 3 people YYC→MCO

    # Hotel total for the whole stay (USD)
    "hotel_total": 600,           # USD — total stay, not per night

    # Disney tickets estimate (CAD) — auto-calculated by disney_tickets.py
    # Value season: ~CAD$1,400 | Regular: ~CAD$1,700 | Peak: ~CAD$2,400

    # TOTAL TRIP budget (flights + hotel + tickets combined)
    "total_trip": 4200,           # CAD — alert only if total is under this

    # Minimum score to trigger WhatsApp alert (1-10)
    # Score is based on TOTAL trip value, not just flight price
    "ideal_score": 7,
}

# ── Trip details ──────────────────────────────────────────────────────────────
TRIP = {
    "origin": "YYC",              # Calgary airport code
    "destination": "MCO",         # Orlando airport code
    "adults": 2,
    "children": 1,                # Your 5-year-old (child ticket pricing)
    "currency": "CAD",
    "preferred_hotel_area": "Flamingo Crossings, Disney area",
}
