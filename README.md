# Sales Lead Enricher

An automated inbound lead enrichment tool for EliseAI SDRs.

When a new lead arrives (name, email, company, property address), the tool concurrently calls four public APIs, scores the lead, generates a personalized outreach email, and surfaces key sales insights — all in seconds.

---

## Quick Start

### 1. Install dependencies

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure API keys

```bash
cp .env.example .env
# Edit .env and fill in your free API keys (see links below)
```

| Key | Where to get it |
|-----|----------------|
| `CENSUS_API_KEY` | https://api.census.gov/data/key_signup.html |
| `FRED_API_KEY` | https://fredaccount.stlouisfed.org/login/secure/ |
| `NEWS_API_KEY` | https://newsapi.org/register |

> **Note:** The Wikipedia API requires no key. The app works without any keys (enrichment results will have empty/error fields for keyed APIs).

### 3. Run the server

```bash
uvicorn app.main:app --reload
```

Open **http://localhost:8000/docs** for the interactive Swagger UI.

---

## How It Works

```
Inbound Lead
     │
     ▼
POST /leads
     │
     ├─── Census Geocoder + ACS 5-yr ──► housing units, income, renter %
     ├─── FRED ───────────────────────► state unemployment, rental vacancy
     ├─── NewsAPI ────────────────────► company news, local market news
     └─── Wikipedia ──────────────────► company credibility, city context
                                              │
                                              ▼
                                        Lead Scorer (0–100)
                                              │
                                              ▼
                              Draft Email + Sales Insights
                                              │
                                              ▼
                                       Saved to SQLite DB
```

### APIs Used

| API | What it provides | Why it matters |
|-----|-----------------|----------------|
| **U.S. Census Bureau ACS** | Housing units, median income, renter %, population | Market size and demand signals |
| **FRED (Federal Reserve)** | State unemployment rate, national rental vacancy rate | Economic health of the market |
| **NewsAPI** | Recent company news + local real estate headlines | Company momentum, email personalization hooks |
| **Wikipedia** | Company & city summaries | Company credibility; SDR context |

---

## Lead Scoring Logic

Leads are scored **0–100** across five dimensions:

| Dimension | Max | Signal |
|-----------|-----|--------|
| Market Size | 25 | Renter-occupied units in the county |
| Economic Health | 20 | Median income + state unemployment |
| Rental Market Demand | 20 | Renter % + national vacancy rate |
| Company News Presence | 20 | Number of recent articles about the company |
| Company Credibility | 15 | Wikipedia page existence |

**Score Tiers:**

| Score | Tier | SDR Action |
|-------|------|-----------|
| 80–100 | 🔥 Hot | Immediate outreach; personalize with news hook |
| 65–79 | 🟡 Warm | Outreach within 24h |
| 45–64 | 🔵 Cool | Nurture sequence |
| 0–44 | ❄️ Cold | Deprioritize; verify fit manually |

**Key assumptions behind the scoring:**
- EliseAI's core buyer is a property manager overseeing multifamily (50+ unit) portfolios
- Renter-occupied unit count in the county is the best proxy for "how many units could this prospect bring under management"
- Low state unemployment → operators prefer automation over hiring leasing staff
- Low rental vacancy → speed-to-lease has a direct dollar value; AI urgency is real
- Company news presence (especially growth/funding stories) signals receptivity to new tech investment
- Wikipedia page = established, notable company with formal procurement capability

---

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/leads` | Create a lead; enrichment starts immediately in background |
| `GET` | `/leads` | List leads; filter by `?status=` or `?tier=` |
| `GET` | `/leads/{id}` | Full detail with enrichment results |
| `POST` | `/leads/{id}/enrich` | Force re-enrichment |
| `DELETE` | `/leads/{id}` | Remove a lead |
| `GET` | `/stats` | Dashboard counts by status and tier |
| `POST` | `/scheduler/run-now` | Manually trigger the daily batch job |

### Example: Create a Lead

```bash
curl -X POST http://localhost:8000/leads \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Jane Smith",
    "email": "jane@greystar.com",
    "company": "Greystar Real Estate",
    "property_address": "123 Main St",
    "city": "Atlanta",
    "state": "GA",
    "country": "US"
  }'
```

### Example response (after enrichment)

```json
{
  "id": 1,
  "name": "Jane Smith",
  "company": "Greystar Real Estate",
  "status": "enriched",
  "enrichment": {
    "lead_score": 82,
    "score_tier": "hot",
    "sales_insights": [
      "Market has 187,432 renter-occupied units in Fulton County — strong demand base.",
      "High renter concentration (52.3%) — competitive leasing market.",
      "Median income $68,000 — residents value premium experiences.",
      "Low state unemployment (3.2%) — automation more attractive than hiring.",
      "Company has 14 recent news mentions — actively growing."
    ],
    "draft_email": "Subject: Congrats on the news, Jane...\n\nHi Jane,\n..."
  }
}
```

---

## Automation

### Scheduled (default)
The server automatically processes all `pending` leads **daily at 9:00 AM** (configurable via `SCHEDULER_TIMEZONE` in `.env`).

### Trigger-based
Any call to `POST /leads` triggers enrichment immediately in the background.  
For bulk imports, call `POST /scheduler/run-now` to process all pending leads immediately.

---

## Project Structure

```
Sales_Enricher/
├── app/
│   ├── config.py                    # Pydantic settings / .env loader
│   ├── database.py                  # SQLAlchemy engine + session
│   ├── models.py                    # Lead + EnrichmentResult ORM models
│   ├── schemas.py                   # Pydantic request/response schemas
│   ├── main.py                      # FastAPI app + endpoints
│   ├── enrichers/
│   │   ├── census.py                # Census Geocoder + ACS API
│   │   ├── fred.py                  # FRED economic data
│   │   ├── news.py                  # NewsAPI
│   │   └── wikipedia.py             # Wikipedia Action API
│   └── services/
│       ├── enrichment_pipeline.py   # Concurrent enricher orchestration
│       ├── lead_scorer.py           # 0–100 scoring algorithm
│       ├── email_generator.py       # Personalized outreach email builder
│       └── scheduler.py             # APScheduler daily job
├── requirements.txt
├── .env.example
└── README.md
```

---

---

# Part B — Project Plan: Rolling Out to the Sales Org

## Overview

This plan covers going from a working MVP to a production tool used daily by the EliseAI SDR team.

---

## Phase 1: MVP Testing (Weeks 1–2)

**Goal:** Validate that the enrichment data is accurate, scoring is correctly calibrated, and emails are useful.

### What to test

| Test | Method | Success criteria |
|------|--------|-----------------|
| API accuracy | Compare Census/FRED data against known public stats for 5–10 cities | <10% discrepancy |
| Scoring calibration | Score 20–30 historical closed-won + closed-lost leads | Hot/Warm tier ≥70% overlap with actual wins |
| Email quality | SDR team reviews 10 generated emails | Rated "usable with minor edits" or better by 3/3 SDRs |
| Enrichment latency | Time enrichment for 50 leads | p95 < 10 seconds |
| Scheduler reliability | Let daily job run for 5 days | 0 missed runs, 0 silent failures |

### Stakeholders
- **SDR Manager** — defines what "good" lead scoring looks like; provides historical data for calibration
- **1–2 SDRs** — review email quality and usability
- **Engineering** — instrument error logging, monitor API rate limits

### Deliverable
A short written summary of calibration results with any recommended score-weight adjustments.

---

## Phase 2: Pilot Rollout (Weeks 3–5)

**Goal:** One SDR uses the tool on all inbound leads for two weeks, with the old manual process as a control.

### Process

1. **Integrate with lead source** — connect to wherever leads currently arrive (CRM, spreadsheet, form). Most likely: a webhook that POSTs to `POST /leads` whenever a new row is added to a Google Sheet or a new lead enters HubSpot/Salesforce.
2. **SDR pilot** — the pilot SDR uses the draft email as a starting point (not verbatim). They note which insights they actually used and which they ignored.
3. **Track outcomes** — compare email reply rate and time-to-first-contact vs. baseline.

### Stakeholders
- **VP/Head of Sales** — sign-off on pilot; owns success metrics
- **SDR pilot volunteer** — daily user; provides qualitative feedback
- **RevOps** — ensures CRM fields are updated; tracks email reply rates
- **Legal/Compliance** — review data sources and storage against privacy policy

### Key risks and mitigations

| Risk | Mitigation |
|------|-----------|
| Census/FRED API downtime | Graceful fallback: enrich with available APIs, flag partial data |
| NewsAPI free-tier rate limits | Cache company news for 24h; batch requests during off-peak |
| SDR doesn't trust the score | Show breakdown transparently; let SDR override tier |
| Email sounds robotic | Add a "regenerate" endpoint; keep SDR in control of final copy |

---

## Phase 3: Full Rollout (Weeks 6–8)

**Goal:** All SDRs using the tool as part of standard inbound workflow.

### Rollout steps

1. **30-min training session** — walk SDRs through the Swagger UI or a lightweight internal UI; explain what each score dimension means
2. **CRM integration** — write enrichment results back to CRM (HubSpot / Salesforce) as custom properties so SDRs see scores inline
3. **Slack alerting** — post a Slack message when a new Hot lead is enriched (instant notification, no polling needed)
4. **SLA definition** — Hot leads contacted within 2h; Warm within 24h; Cool within 1 week
5. **Documentation** — one-page internal wiki page with score definitions and FAQ

### Stakeholders
- **All SDRs** — end users
- **SDR Manager** — enforces SLAs and reviews score calibration monthly
- **RevOps** — owns CRM field mapping and reporting dashboard
- **Engineering** — on-call for API failures; monitors error rate dashboard

---

## Timeline Summary

| Week | Milestone |
|------|-----------|
| 1 | Scoring calibration with historical data; SDR email review |
| 2 | Fix calibration issues; load test with 200 leads |
| 3–4 | Pilot SDR uses tool on all inbound leads |
| 5 | Pilot debrief; refine score weights if needed |
| 6 | CRM integration + Slack alerting live |
| 7 | Team training; all SDRs onboarded |
| 8 | Full production; monthly review cadence established |

---

## Success Metrics (90 days post-launch)

| Metric | Target |
|--------|--------|
| Time-to-first-contact on inbound leads | Reduce by 50% |
| SDR time spent on manual research per lead | Reduce from ~15 min to <2 min |
| Email reply rate | Improve by ≥10% vs. baseline |
| Hot lead conversion to demo | Track baseline in first 30 days, improve by 15% by day 90 |
| Tool adoption | 100% of SDRs using enrichment for all inbound leads by week 8 |

---

## Future Enhancements (Post-MVP)

- **LLM-powered email generation** — pass enrichment JSON to GPT-4o for truly bespoke copy
- **LinkedIn enrichment** — infer company headcount and industry from public LinkedIn data
- **Zillow/CoStar data** — property-level unit counts (stronger signal than county-level Census)
- **CRM feedback loop** — automatically re-weight scoring model based on won/lost outcomes
- **Bulk CSV upload** — endpoint to ingest a full lead list at once
- **Internal dashboard UI** — React front-end showing lead queue, score distribution, and email previews
