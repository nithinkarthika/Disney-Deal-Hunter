"""
Disney Deal Hunter Agent — with Price Calendar Scanner
=======================================================
Schedule:
  Weekdays 9am + 7pm Calgary  → Regular deal check (±2 days)
  Sunday 6pm Calgary          → Weekly price summary
  Monday 9am Calgary          → Full month calendar scan (new!)
"""

import schedule
import time
import logging
import json
from datetime import datetime
from flight_search import search_flights, search_flights_combined
from hotel_search import search_hotels
from agent import analyze_deals, analyze_calendar_scan
from alerts import send_whatsapp_alert
from price_history import get_weekly_summary
from disney_tickets import get_ticket_prices, format_ticket_summary
from calendar_scan import scan_all_months, format_calendar_whatsapp, SCAN_MONTHS
from config import TARGET_DATES, BUDGET

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("agent.log")
    ]
)
log = logging.getLogger(__name__)
alerted_deals = set()


def fmt_price(val):
    try:
        return f"CAD${float(val):,.0f}"
    except:
        return f"CAD${val}"


def _fmt_date(d):
    """Convert 2026-03-23 → Mar 23 (Mon)"""
    try:
        return datetime.strptime(d, "%Y-%m-%d").strftime("%b %d (%a)")
    except:
        return d


def build_deal_alert(analysis, depart, ret):
    """Clean, human-friendly deal alert."""
    flight = analysis.get("best_flight", {})
    if isinstance(flight, str):
        airline      = "Check Expedia"
        flight_price = analysis.get("total_trip_breakdown", {}).get("flights_cad", 0)
        depart_str   = depart
        return_str   = ret
        stops_str    = ""
        family_note  = ""
    else:
        airline      = flight.get("airline", "Flight")
        flight_price = flight.get("price_cad_total", flight.get("price_cad", 0))
        depart_str   = flight.get("depart_date", depart)
        return_str   = flight.get("return_date", ret)
        stops        = flight.get("stops", 1)
        stops_str    = "Direct ✅" if stops == 0 else f"{stops} stop"
        family_note  = flight.get("family_note", "")

    breakdown = analysis.get("total_trip_breakdown", {})
    expiry    = analysis.get("deal_expiry", {})
    disney    = analysis.get("disney_context", {})
    urgency   = analysis.get("book_now_urgency", "medium").upper()
    verdict   = analysis.get("price_verdict", "")

    flights_c = breakdown.get("flights_cad", flight_price)
    hotel_c   = breakdown.get("hotel_cad", 0)
    tickets_c = breakdown.get("tickets_cad", 0)
    total     = breakdown.get("grand_total_cad", 0)

    urgency_line = {
        "EXTREME": "🚨 Book in the next few hours!",
        "HIGH":    "⚡ Book within 48 hours",
        "MEDIUM":  "👀 Good deal — book this week",
        "LOW":     "📌 Worth watching",
    }.get(urgency, "👀 Check this deal")

    book_by      = expiry.get("book_by", "")
    book_line    = f"\nBook by: {book_by}" if book_by and book_by != "Soon" else ""
    family_line  = f"\n⚠️ {family_note}" if family_note else ""
    crowd        = disney.get("crowd_level", "Moderate")
    season       = disney.get("season", "regular")

    return (
        f"🏰 Disney trip deal found!\n\n"
        f"✈️  {airline}\n"
        f"📅  {_fmt_date(depart_str)} → {_fmt_date(return_str)}\n"
        f"🛑  {stops_str}"
        f"{family_line}\n\n"
        f"──────────────────\n"
        f"Flights:  {fmt_price(flights_c)}\n"
        f"Hotel:    {fmt_price(hotel_c)}\n"
        f"Tickets:  {fmt_price(tickets_c)}\n"
        f"──────────────────\n"
        f"*Total:   {fmt_price(total)}* for 3 people\n\n"
        f"{urgency_line}"
        f"{book_line}\n\n"
        f"🎭 {crowd} crowds · {season} season\n"
        f"💬 {verdict}"
    )


def build_heartbeat(cheapest_price, cheapest_date, flexible_tip, ticket_info):
    """Simple daily check-in — just the facts."""
    tip = flexible_tip.split("—")[0].strip() if "—" in flexible_tip else flexible_tip
    tip = tip[:80] + "..." if len(tip) > 80 else tip
    return (
        f"👀 No deal yet — still watching\n\n"
        f"Cheapest seen today:\n"
        f"✈️  {fmt_price(cheapest_price)} — {cheapest_date}\n\n"
        f"💡 {tip}\n\n"
        f"Next check tonight 7pm Calgary"
    )


def run_agent():
    """Main agent run — regular deal check on target dates."""
    today = datetime.now().strftime("%A")
    log.info("=" * 50)
    log.info(f"🔍 Disney Deal Hunter — {today} search starting...")

    found_any_deal = False
    cheapest_overall = None
    flexible_tip = "Try Tuesday departure for 15-25% savings"
    ticket_info = None

    for depart, ret in TARGET_DATES:
        log.info(f"Base dates: {depart} → {ret}")
        flights, comparison = search_flights_combined(depart, ret)
        if not flights:
            log.warning(f"No flights found around {depart}")
            continue

        # Log if Google Flights found cheaper budget airline deals
        budget_deals = comparison.get("budget_airline_deals", [])
        savings = comparison.get("amadeus_missed_savings", 0)
        if budget_deals and savings > 50:
            names = ", ".join(set(d.get("airline","Budget") for d in budget_deals[:3]))
            log.info(f"💰 Budget airline deal: {names} saves CAD${savings:.0f} vs Amadeus!")

        hotels = search_hotels(depart, ret)
        cheapest_this_run = min(flights, key=lambda x: x["price_cad"])
        if cheapest_overall is None or cheapest_this_run["price_cad"] < cheapest_overall["price_cad"]:
            cheapest_overall = cheapest_this_run

        ticket_info = get_ticket_prices(depart)

        log.info("🤖 Asking Claude to analyze...")
        analysis = analyze_deals(flights, hotels, depart, ret)
        if not analysis:
            continue

        if analysis.get("flexible_date_tip"):
            flexible_tip = analysis["flexible_date_tip"]

        score = analysis.get("deal_score", 0)
        is_deal = analysis.get("is_deal", False)
        deal_key = f"{depart}-{ret}-{score}"

        if is_deal and score >= BUDGET["ideal_score"] and deal_key not in alerted_deals:
            alerted_deals.add(deal_key)
            found_any_deal = True
            log.info(f"✅ DEAL FOUND! Score {score}/10 — sending alert...")
            try:
                send_whatsapp_alert(build_deal_alert(analysis, depart, ret))
                log.info("✅ WhatsApp alert sent!")
            except Exception as e:
                log.error(f"Alert formatting failed: {e}")
                send_whatsapp_alert(
                    f"🏰 *DISNEY DEAL!* Score {score}/10\n\n"
                    f"✈️ Flight total: {fmt_price(cheapest_this_run['price_cad'])}\n"
                    f"📅 {cheapest_this_run['depart_date']} "
                    f"({cheapest_this_run.get('depart_day','')})\n\n"
                    f"⚡ {analysis.get('book_now_urgency','medium').upper()} urgency\n"
                    f"Check Expedia now!"
                )
        elif deal_key in alerted_deals:
            log.info("⏭️  Already alerted.")
        else:
            log.info(f"❌ Score {score}/10 — below threshold {BUDGET['ideal_score']}.")

    if not found_any_deal:
        if cheapest_overall:
            send_whatsapp_alert(build_heartbeat(
                cheapest_overall["price_cad"],
                f"{cheapest_overall['depart_date']} ({cheapest_overall.get('depart_day','')})",
                flexible_tip,
                ticket_info
            ))
        else:
            send_whatsapp_alert(
                "🔍 *Disney Agent*\n\n"
                "⚠️ No flight data today.\n"
                "Amadeus may be slow — retry next check."
            )

    log.info("✅ Search complete.\n")


def weekly_calendar_scan():
    """
    Monday morning — scan entire months at once.
    Finds cheapest week across all target months.
    Sends a definitive 'best dates to book' WhatsApp.
    """
    log.info("=" * 50)
    log.info("📅 Running monthly calendar scan...")

    send_whatsapp_alert(
        "📅 *Monthly Calendar Scan Starting...*\n\n"
        f"Scanning {len(SCAN_MONTHS)} months for cheapest dates.\n"
        "Results in ~2 minutes ⏳"
    )

    scan_results = scan_all_months()

    if not scan_results:
        send_whatsapp_alert(
            "📅 *Calendar Scan Failed*\n\n"
            "Could not fetch monthly data.\n"
            "Daily checks continuing normally."
        )
        return

    # Build ticket data for each month
    ticket_by_month = {}
    for month_str in SCAN_MONTHS:
        sample_date = f"{month_str}-15"
        ticket_data = get_ticket_prices(sample_date)
        if ticket_data:
            ticket_by_month[month_str] = {
                "season": ticket_data["pricing_tier"],
                "crowd_level": ticket_data["crowd_label"],
                "crowd_score": ticket_data["crowd_level"],
                "total_tickets_cad": ticket_data["total_tickets_cad"],
                "recommendation": ticket_data["recommendation"],
            }

    # Ask Claude to analyze the full calendar
    log.info("🤖 Asking Claude to analyze calendar...")
    calendar_analysis = analyze_calendar_scan(scan_results, ticket_by_month)

    # Send the raw calendar summary
    calendar_msg = format_calendar_whatsapp(scan_results)
    send_whatsapp_alert(calendar_msg)
    time.sleep(3)

    # Send Claude's recommendation
    if calendar_analysis:
        best = calendar_analysis.get("best_week", {})
        top3 = calendar_analysis.get("top_3_recommendations", [])
        pattern = calendar_analysis.get("price_pattern", {})
        timing = calendar_analysis.get("buy_timing", {})

        top3_text = ""
        for r in top3:
            top3_text += (
                f"  {r.get('rank','?')}. {r.get('depart_date','')} → {r.get('return_date','')}\n"
                f"     {fmt_price(r.get('flight_cad',0))} flight | "
                f"~{fmt_price(r.get('total_trip_estimate_cad',0))} total\n"
                f"     ✅ {r.get('pros','')}\n"
                f"     ⚠️ {r.get('cons','')}\n\n"
            )

        send_whatsapp_alert(
            f"🤖 *Claude's Calendar Analysis*\n"
            f"━━━━━━━━━━━━━━━━━━━━\n\n"
            f"🏆 *Best week overall:*\n"
            f"   {best.get('depart_date','')} ({best.get('day_of_week','')})\n"
            f"   {fmt_price(best.get('flight_price_cad',0))} flight\n"
            f"   {best.get('disney_season','')} Disney season\n"
            f"   {best.get('crowd_level','')} crowds\n\n"
            f"📊 *Top 3 date options:*\n{top3_text}"
            f"💡 *Pattern found:*\n"
            f"   Cheapest day: {pattern.get('cheapest_day','Tuesday')}\n"
            f"   Cheapest month: {pattern.get('cheapest_month','September')}\n"
            f"   {pattern.get('insight','')}\n\n"
            f"⏰ *When to buy:*\n"
            f"   {timing.get('recommendation','')}\n"
            f"   {timing.get('reason','')}"
        )
        log.info(f"✅ Calendar analysis: best date = {best.get('depart_date')}")
    else:
        log.warning("Claude calendar analysis returned None")

    log.info("✅ Calendar scan complete!\n")


def sunday_weekly_summary():
    """Sunday evening — weekly price trend summary."""
    log.info("📊 Building weekly summary...")
    weekly = get_weekly_summary()

    if not weekly:
        send_whatsapp_alert(
            "📊 *Weekly Summary*\n\n"
            "Still building price history.\n"
            "More data next week!\n\n"
            "🏰 Agent watching 24/7"
        )
        return

    lines = ""
    for item in weekly[:5]:
        arrow = "📉" if item["week_change_pct"] < -3 else "📈" if item["week_change_pct"] > 3 else "➡️"
        lines += (
            f"{arrow} {item['dates']}\n"
            f"   {fmt_price(item['current_price'])} "
            f"({item['week_change_pct']:+.1f}% this week)\n"
            f"   Lowest ever: {fmt_price(item['lowest_ever'])}\n\n"
        )

    send_whatsapp_alert(
        f"📊 *Weekly Flight Price Report*\n"
        f"━━━━━━━━━━━━━━━━━━━━\n\n"
        f"{lines}"
        f"💡 Cheapest departure day: Tuesday\n"
        f"📅 Full calendar scan: every Monday morning\n"
        f"🏰 Your deal is coming!"
    )
    log.info("✅ Weekly summary sent!")


if __name__ == "__main__":
    log.info("🚀 Disney Deal Hunter Agent starting up...")
    log.info(f"Budget: Total trip < CAD${BUDGET['total_trip']}")
    log.info("📅 Calendar scan: every Monday 9am Calgary")
    log.info("⏰ Deal checks: 9am + 7pm weekdays")
    log.info("📊 Weekly summary: Sunday 6pm")

    # Run deal check immediately on startup
    run_agent()

    # Weekday deal checks
    # Calgary is MST (UTC-7) Nov-Mar, MDT (UTC-6) Mar-Nov
    # Using MST times for now (update in March when clocks change)
    # 9:00 AM MST  = 16:00 UTC
    # 7:00 PM MST  = 02:00 UTC
    for day in ["monday", "tuesday", "wednesday", "thursday", "friday"]:
        getattr(schedule.every(), day).at("16:00").do(run_agent)  # 9am Calgary MST
        getattr(schedule.every(), day).at("02:00").do(run_agent)  # 7pm Calgary MST

    # Monday 9am Calgary = 16:00 UTC — also run calendar scan
    schedule.every().monday.at("16:00").do(weekly_calendar_scan)

    # Sunday 6pm MST = Monday 01:00 UTC
    schedule.every().monday.at("01:00").do(sunday_weekly_summary)

    log.info("✅ Agent running. Press Ctrl+C to stop.")

    # Keep-alive loop — logs every 5 min so Railway doesn't kill the process
    keepalive_counter = 0
    while True:
        schedule.run_pending()
        time.sleep(30)  # Check every 30s for more reliable firing
        keepalive_counter += 1
        if keepalive_counter >= 10:  # Every 5 minutes
            next_run = schedule.next_run()
            log.info(f"⏰ Agent alive — next scheduled run: {next_run}")
            keepalive_counter = 0
