"""
agent.py — Claude AI Flight Analyst Brain
==========================================
Scores deals based on TOTAL trip cost (flights + hotel + tickets)
NOT just flight price alone.
"""

import anthropic
import json
import logging
from datetime import datetime
from dotenv import load_dotenv
from price_history import record_price, get_price_analysis, get_best_historical_day
from disney_tickets import get_ticket_prices, format_ticket_summary

load_dotenv()
log = logging.getLogger(__name__)
client = anthropic.Anthropic()

USD_TO_CAD = 1.38


def analyze_deals(flights, hotels, depart_date, return_date):
    """
    Claude analyzes flights as a former airline insider.
    Scores on TOTAL trip cost — flights + hotel + tickets combined.
    price_cad in flight data = TOTAL for all 3 passengers (not per person).
    """

    if not flights:
        log.warning("No flights to analyze")
        return _fallback_analysis([])

    # Record cheapest price to history
    cheapest = min(flights, key=lambda x: x["price_cad"])
    record_price(
        cheapest["depart_date"],
        cheapest["return_date"],
        cheapest["price_cad"],
        cheapest["airline"],
        cheapest["stops"]
    )

    # Get price trend from history
    price_analysis = get_price_analysis(
        cheapest["depart_date"],
        cheapest["return_date"],
        cheapest["price_cad"]
    )

    best_day = get_best_historical_day()

    # Calculate trip length
    trip_days = (
        datetime.strptime(return_date, "%Y-%m-%d") -
        datetime.strptime(depart_date, "%Y-%m-%d")
    ).days

    # Get Disney ticket costs (tiered pricing)
    ticket_data = get_ticket_prices(depart_date, trip_days=trip_days)

    # Calculate total trip cost
    flight_total_cad = cheapest["price_cad"]  # already total for 3 people

    # Fix: use total_usd not price_usd
    hotel_cheapest = min(hotels, key=lambda x: x.get("total_usd", 9999)) if hotels else None
    hotel_total_usd = hotel_cheapest["total_usd"] if hotel_cheapest else 516
    hotel_total_cad = round(hotel_total_usd * USD_TO_CAD, 2)

    ticket_cad = ticket_data["total_tickets_cad"] if ticket_data else 1710
    total_trip_cad = round(flight_total_cad + hotel_total_cad + ticket_cad, 2)

    top_flights = flights[:10]

    prompt = f"""
You are a former airline revenue analyst (15 years at Air Canada + WestJet).
A Calgary family needs you to judge if this is a genuine deal worth booking.

━━━ IMPORTANT PRICING CLARIFICATION ━━━
price_cad in the flight data = TOTAL for ALL 3 passengers (2 adults + 1 child)
NOT per person. Do not multiply by 3.
Example: price_cad=1393.32 means CAD$1,393.32 total for the whole family.

━━━ TRIP DETAILS ━━━
Route: YYC (Calgary) → MCO (Orlando)
Family: 2 adults + 5-year-old child
Trip: {depart_date} → {return_date} ({trip_days} days)

━━━ FLIGHTS FOUND (total price for 3 people, cheapest first) ━━━
{json.dumps(top_flights, indent=2)}

━━━ PRICE HISTORY ━━━
{json.dumps(price_analysis, indent=2)}
Best historically cheap departure day: {best_day}

━━━ HOTELS NEAR DISNEY ━━━
{json.dumps(hotels[:3] if hotels else [], indent=2)}

━━━ DISNEY TICKETS (2 adults + 1 child, {trip_days} park days) ━━━
{json.dumps(ticket_data, indent=2)}

━━━ PRE-CALCULATED TOTAL ━━━
Flights (total 3 pax):  CAD${flight_total_cad:,.2f}
Hotel (total stay):     CAD${hotel_total_cad:,.2f}  (USD${hotel_total_usd} × {USD_TO_CAD})
Disney tickets:         CAD${ticket_cad:,.2f}
━━━━━━━━━━━━━━━━━━━━━━━
GRAND TOTAL:            CAD${total_trip_cad:,.2f}

━━━ SCORING RULES — FOLLOW EXACTLY ━━━

Use the GRAND TOTAL above to score:
  Score 9-10: Grand total UNDER CAD$3,500 — exceptional, very rare
  Score 7-8:  Grand total CAD$3,500–4,200 — genuine deal, alert worthy
  Score 5-6:  Grand total CAD$4,200–5,000 — average, keep watching
  Score 3-4:  Grand total CAD$5,000–6,000 — expensive
  Score 1-2:  Grand total OVER CAD$6,000  — do not alert

is_deal = true ONLY if grand total is UNDER CAD$4,200
is_deal = false if grand total is CAD$4,200 or more

book_now_urgency rules:
  EXTREME: grand total under CAD$3,200 (possible error fare)
  high:    grand total under CAD$3,800
  medium:  grand total CAD$3,800–4,200
  low:     grand total over CAD$4,200

━━━ ADDITIONAL ANALYSIS ━━━

1. FAMILY SUITABILITY
   - Flag any departure before 6am or after 9pm (bad with 5yo)
   - Flag connections under 60 min (too tight with child)
   - Prefer direct or max 1 stop
   - Note if 12:45am departure like previous alert — this is a BAD option

2. PRICE TREND
   Is price dropping or rising based on history?
   Should they book now or wait?

3. FLEXIBLE DATE TIP
   Is there a cheaper date in the data?
   Tuesday/Wednesday departures are typically cheapest.

4. INSIDER TRICKS
   - 6-week window: departure 5-7 weeks away = airlines dump unsold seats
   - Tuesday reset: fresh sales posted Tuesday 2pm ET
   - Error fare: price 40%+ below typical YYC-MCO (~CAD$1,400 typical)

━━━ RESPOND WITH ONLY valid JSON ━━━
{{
  "is_deal": true or false,
  "deal_score": 1-10,
  "deal_type": "flash sale / error fare / off-peak / regular / standard",

  "best_flight": {{
    "airline": "airline name only",
    "price_cad_total": {flight_total_cad},
    "depart_date": "YYYY-MM-DD",
    "depart_day": "day name",
    "return_date": "YYYY-MM-DD",
    "stops": 0,
    "layover_airports": [],
    "duration": "Xh Ym",
    "departure_time": "HH:MM",
    "family_friendly": true or false,
    "family_note": "any concern for 5yo e.g. midnight departure"
  }},

  "best_hotel": {{
    "name": "hotel name",
    "total_usd": 0.0,
    "total_cad": 0.0,
    "key_perks": "free breakfast, free shuttle etc"
  }},

  "total_trip_breakdown": {{
    "flights_cad": {flight_total_cad},
    "hotel_cad": {hotel_total_cad},
    "tickets_cad": {ticket_cad},
    "grand_total_cad": {total_trip_cad}
  }},

  "price_verdict": "one sentence — cheap or expensive vs history and vs CAD$4,200 target?",

  "deal_expiry": {{
    "estimated_hours": 48,
    "expiry_note": "brief reason",
    "book_by": "specific e.g. Tuesday midnight ET"
  }},

  "disney_context": {{
    "season": "value/regular/peak",
    "crowd_level": "Low/Moderate/High",
    "verdict": "good or bad month to visit with young child?"
  }},

  "insider_tricks_found": [
    {{
      "trick": "trick name",
      "finding": "what you found",
      "action": "what to do"
    }}
  ],

  "flexible_date_tip": "specific cheaper date from the data with exact saving in CAD",

  "alert_message": "3-line WhatsApp. Show grand total, flight total, urgency. Use emojis.",
  "book_now_urgency": "low / medium / high / EXTREME",
  "reasoning": "2-3 sentences explaining your verdict based on TOTAL cost vs CAD$4,200 budget"
}}

CRITICAL REMINDERS:
- price_cad is TOTAL for 3 people, never multiply by 3
- Score and is_deal must be based on grand_total_cad vs CAD$4,200
- A CAD$6,000 total trip is NEVER a deal regardless of how cheap the flight looks
- Flag midnight/early morning departures as bad for 5-year-old
"""

    try:
        message = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=2048,
            messages=[{"role": "user", "content": prompt}]
        )

        raw = message.content[0].text.strip()
        if "```" in raw:
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:].strip()

        result = json.loads(raw)

        # Post-process: extract numbers from string fields Claude sometimes returns
        result = _fix_numeric_fields(result)

        grand_total = result.get("total_trip_breakdown", {}).get("grand_total_cad", "?")
        log.info(
            f"Claude analysis: is_deal={result.get('is_deal')}, "
            f"score={result.get('deal_score')}/10, "
            f"grand_total=CAD${grand_total}, "
            f"urgency={result.get('book_now_urgency')}"
        )
        return result

    except json.JSONDecodeError as e:
        log.error(f"Claude returned invalid JSON: {e}")
        return _fallback_analysis(flights)
    except Exception as e:
        log.error(f"Claude API call failed: {e}")
        return _fallback_analysis(flights)


def _fix_numeric_fields(result):
    """
    Claude sometimes returns price fields as descriptive strings instead of numbers.
    e.g. "CAD$1,092.12 per person" instead of 1092.12
    This function extracts the first number found in any price field.
    """
    import re

    def extract_first_number(val):
        """Extract first float from a string like 'CAD$1,092.12 per person'"""
        if isinstance(val, (int, float)):
            return val
        if isinstance(val, str):
            # Remove commas and find first number
            cleaned = val.replace(",", "")
            nums = re.findall(r'\d+\.?\d*', cleaned)
            if nums:
                try:
                    return float(nums[0])
                except Exception:
                    pass
        return None

    # Fix best_flight if it's a string — extract price and keep as dict
    flight = result.get("best_flight", {})
    if isinstance(flight, str):
        price = extract_first_number(flight)
        result["best_flight"] = {
            "airline": _extract_airline_name(flight),
            "price_cad": price or 0,
            "price_cad_total": price or 0,
            "depart_date": "",
            "depart_day": "",
            "return_date": "",
            "stops": "?",
            "duration": "?",
            "family_note": flight[:120] if len(flight) > 30 else ""
        }

    # Fix best_hotel if it's a string
    hotel = result.get("best_hotel", {})
    if isinstance(hotel, str):
        price = extract_first_number(hotel)
        result["best_hotel"] = {
            "name": hotel[:60],
            "total_usd": price or 0,
            "total_cad": round((price or 0) * 1.38, 2),
            "key_perks": ""
        }

    # Fix total_trip_breakdown — ensure all fields are numbers
    breakdown = result.get("total_trip_breakdown", {})
    if isinstance(breakdown, dict):
        for field in ["flights_cad", "hotel_cad", "tickets_cad", "grand_total_cad"]:
            val = breakdown.get(field)
            if not isinstance(val, (int, float)):
                num = extract_first_number(str(val) if val else "")
                breakdown[field] = num or 0
        result["total_trip_breakdown"] = breakdown

        # Recalculate grand total if it looks wrong
        flights_cad = breakdown.get("flights_cad", 0)
        hotel_cad = breakdown.get("hotel_cad", 0)
        tickets_cad = breakdown.get("tickets_cad", 0)
        if flights_cad > 0 and breakdown.get("grand_total_cad", 0) == 0:
            breakdown["grand_total_cad"] = round(flights_cad + hotel_cad + tickets_cad, 2)

    return result


def _extract_airline_name(text):
    """Extract airline name from a descriptive string."""
    airlines = [
        "Air Canada", "WestJet", "United", "Delta", "American",
        "Spirit", "Frontier", "Allegiant", "Swoop", "Flair",
        "Porter", "Sunwing", "AC", "WS"
    ]
    for airline in airlines:
        if airline.lower() in text.lower():
            return airline
    return "See details below"



def _fallback_analysis(flights):
    """Fallback if Claude API fails — uses total trip cost logic."""
    if not flights:
        return {"is_deal": False, "deal_score": 1, "alert_message": "No flights found.", "book_now_urgency": "low"}

    cheapest = min(flights, key=lambda x: x.get("price_cad", 9999))
    flight_cad = cheapest.get("price_cad", 9999)

    # Estimate total (flight + fallback hotel + fallback tickets)
    hotel_cad = round(516 * USD_TO_CAD, 0)   # fallback hotel
    tickets_cad = 1710                         # regular season fallback
    total_cad = flight_cad + hotel_cad + tickets_cad

    is_deal = total_cad < 4200
    score = (
        8 if total_cad < 3500 else
        7 if total_cad < 4000 else
        6 if total_cad < 4200 else
        4 if total_cad < 5000 else 2
    )

    return {
        "is_deal": is_deal,
        "deal_score": score,
        "deal_type": "standard pricing",
        "best_flight": cheapest,
        "best_hotel": {"name": "Fairfield Flamingo Crossings", "total_usd": 516, "total_cad": round(516 * USD_TO_CAD, 0)},
        "total_trip_breakdown": {
            "flights_cad": flight_cad,
            "hotel_cad": hotel_cad,
            "tickets_cad": tickets_cad,
            "grand_total_cad": total_cad
        },
        "price_verdict": f"Total CAD${total_cad:,.0f} — {'under' if is_deal else 'over'} CAD$4,200 target",
        "deal_expiry": {"estimated_hours": 48, "expiry_note": "Typical window", "book_by": "Within 48 hours"},
        "disney_context": {"season": "unknown", "crowd_level": "Unknown", "verdict": "Check Disney calendar"},
        "insider_tricks_found": [],
        "flexible_date_tip": "Try Tuesday departure — typically 15-25% cheaper",
        "alert_message": (
            f"✈️ YYC→MCO total for 3: CAD${flight_cad:,.0f}\n"
            f"💰 Est. trip total: CAD${total_cad:,.0f}\n"
            f"{'✅ Under CAD$4,200 budget!' if is_deal else '📊 Over budget — keep watching'}"
        ),
        "book_now_urgency": "high" if total_cad < 3800 else "medium" if total_cad < 4200 else "low",
        "reasoning": f"Fallback: total CAD${total_cad:,.0f}. {'Deal!' if is_deal else 'Keep monitoring.'}"
    }


def analyze_calendar_scan(scan_results, ticket_data_by_month):
    """
    Claude analyzes the full price calendar and gives
    a definitive 'best week to go' recommendation.
    """
    if not scan_results:
        return None

    prompt = f"""
You are a former airline revenue analyst reviewing a full price calendar
for a Calgary family of 3 (2 adults + 5-year-old) flying YYC → MCO.

━━━ FULL CALENDAR SCAN RESULTS ━━━
{json.dumps(scan_results, indent=2)}

━━━ DISNEY TICKET COSTS BY MONTH ━━━
{json.dumps(ticket_data_by_month, indent=2)}

━━━ YOUR JOB ━━━
Look at ALL the data and give a definitive answer:

1. BEST WEEK TO BOOK
   Which specific week gives the best TOTAL value?
   Consider: flight price + Disney ticket season + crowd level
   A cheap flight in peak/crowded month may not beat
   a slightly pricier flight in value/quiet month.

2. PRICE PATTERN ANALYSIS
   Which day of week is consistently cheapest?
   Is there a clear pattern (e.g. mid-week always cheaper)?
   How much does date choice affect price?

3. SPECIFIC RECOMMENDATIONS
   Give 3 specific date combos ranked best to worst.
   Include exact dates, prices, and why each is good/bad.

4. WHEN TO BUY
   Based on the price spread and patterns:
   Should they book immediately or wait?
   Is there a predictable cheaper window coming?

RESPOND WITH ONLY valid JSON:
{{
  "best_week": {{
    "depart_date": "YYYY-MM-DD",
    "return_date": "YYYY-MM-DD",
    "day_of_week": "Tuesday",
    "flight_price_cad": 0.0,
    "disney_season": "value/regular/peak",
    "crowd_level": "Low/Moderate/High",
    "why_best": "2 sentence explanation"
  }},
  "top_3_recommendations": [
    {{
      "rank": 1,
      "depart_date": "YYYY-MM-DD",
      "return_date": "YYYY-MM-DD",
      "flight_cad": 0.0,
      "total_trip_estimate_cad": 0.0,
      "pros": "why good",
      "cons": "any downsides"
    }}
  ],
  "price_pattern": {{
    "cheapest_day": "Tuesday",
    "cheapest_month": "September",
    "avg_saving_by_day_choice": 0.0,
    "avg_saving_by_month_choice": 0.0,
    "insight": "key pattern insight in one sentence"
  }},
  "buy_timing": {{
    "recommendation": "book now / wait X weeks / monitor",
    "reason": "why",
    "latest_safe_book_date": "YYYY-MM-DD"
  }},
  "whatsapp_summary": "Punchy 5-line summary of findings. Be specific with dates and prices.",
  "headline": "One sentence that captures the single best finding e.g. September 8 Tuesday saves CAD$680 vs March spring break dates"
}}
"""

    import json as _json
    try:
        message = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=2048,
            messages=[{"role": "user", "content": prompt}]
        )
        raw = message.content[0].text.strip()
        if "```" in raw:
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:].strip()
        return _json.loads(raw)
    except Exception as e:
        log.error(f"Calendar analysis failed: {e}")
        return None
