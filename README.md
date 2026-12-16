# 🏰 Disney Deal Hunter Agent

An AI-powered deal alert agent that monitors flights from Calgary (YYC) to 
Orlando (MCO) and hotels near Disney World — then alerts you on WhatsApp and 
email when a genuinely good deal is found.

**Powered by:** Claude AI (Anthropic) · Amadeus API · Twilio · SendGrid

---

## How It Works

1. Runs every 8 hours automatically
2. Fetches real flight prices (YYC → MCO) via Amadeus
3. Fetches hotel prices near Disney World
4. Sends data to Claude, which decides if it's a real deal for YOUR family
5. If score ≥ 7/10 → sends WhatsApp + email alert instantly

---

## Setup (30 minutes total)

### Step 1 — Clone & Install

```bash
git clone https://github.com/yourusername/disney-agent.git
cd disney-agent

python3 -m venv venv
source venv/bin/activate        # Mac/Linux
# venv\Scripts\activate         # Windows

pip install -r requirements.txt
```

### Step 2 — Get Your API Keys

| Service | Where to get it | Cost |
|---|---|---|
| **Anthropic** | console.anthropic.com → API Keys | ~$0.50/month |
| **Amadeus** | developers.amadeus.com → Create App | FREE |
| **Twilio** | twilio.com → Console | ~$0.03/month |
| **SendGrid** | sendgrid.com → API Keys | FREE (100 emails/day) |

### Step 3 — Configure

```bash
# Copy the example env file
cp .env.example .env

# Open .env and fill in all your API keys
nano .env   # or open in VS Code
```

Edit `config.py` to set your travel dates and budget:
```python
TARGET_DATES = [
    ("2025-09-08", "2025-09-13"),
    ("2025-09-15", "2025-09-20"),
    # Add more dates...
]

BUDGET = {
    "flights": 950,   # CAD total for 3 people
    "hotel": 600,     # USD total for 4 nights
}
```

### Step 4 — Test Alerts

```bash
# Test that WhatsApp + email work before deploying
python alerts.py
```

You should receive a test message on WhatsApp and in your email inbox.

### Step 5 — Run It!

```bash
# Run locally
python main.py

# OR deploy free to Railway.app (runs 24/7 in the cloud)
# See deployment section below
```

---

## Deploy to Railway (Free — Runs 24/7)

1. Push your code to GitHub (make sure `.env` is in `.gitignore`!)
2. Go to [railway.app](https://railway.app) → New Project → Deploy from GitHub
3. Select your repo
4. Go to **Variables** tab → add all your `.env` variables
5. Railway auto-detects the `Procfile` and starts your worker

That's it. Your agent now runs forever in the cloud for free.

---

## Project Structure

```
disney-agent/
├── main.py           # Orchestrator — runs everything on a schedule
├── config.py         # ← EDIT THIS: your dates, budget, trip details
├── flight_search.py  # Amadeus flight search
├── hotel_search.py   # Amadeus hotel search  
├── agent.py          # Claude AI analysis brain
├── alerts.py         # WhatsApp + email notifications
├── requirements.txt  # Python dependencies
├── Procfile          # For Railway/Render deployment
├── .env.example      # Template for your secrets
└── .gitignore        # Keeps .env out of GitHub
```

---

## Example WhatsApp Alert

```
🏰 DISNEY DEAL ALERT! (Score: 9/10)

📅 Dates: Sep 15 → Sep 20
✈️ WestJet direct, CAD$847 total (3 pax) — departs 7am
🏨 Fairfield Flamingo Crossings, USD$520 total — free breakfast + shuttle
💰 Est. Total: ~CAD$1,550

Book flights NOW — this is 18% under your budget target and 
direct WestJet seats at this price are rare for September.

⏰ Found at Sep 3, 9:14 AM
```

---

## Estimated Monthly Cost

| Service | Monthly Cost |
|---|---|
| Claude API (~60 calls) | ~$0.50 |
| Amadeus API | FREE |
| Twilio WhatsApp (~5 alerts) | ~$0.03 |
| SendGrid email | FREE |
| Railway hosting | FREE |
| **Total** | **~$0.53/month** |

---

## Tips

- Add more dates to `TARGET_DATES` — more dates = better chance of catching a deal
- Lower `BUDGET['ideal_score']` from 7 to 6 if you want more (but less exclusive) alerts
- Check `agent.log` to see exactly what Claude said about each search
- Run `python alerts.py` anytime to test your notification setup
