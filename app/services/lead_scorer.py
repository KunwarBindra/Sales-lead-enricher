"""
Lead Scoring Service  —  max 100 points.

Scoring Assumptions (documented for EliseAI context):
-------------------------------------------------------
EliseAI sells AI-powered leasing & resident-communication software to
property-management companies, primarily multifamily (apartments).

A "great" lead is a company that:
  1. Operates in a large, renter-heavy market  →  more units = more ROI for EliseAI
  2. Is in an economically healthy metro        →  stable companies buy software
  3. Faces a tight rental market               →  speed-to-lease matters more
  4. Is visible / active in the news           →  growing companies invest in tech
  5. Is an established, named organization     →  Wikipedia page as a proxy

Score bands:
  80–100  Hot   — prioritize for immediate SDR outreach
  65–79   Warm  — strong candidate, outreach within 24h
  45–64   Cool  — worth nurturing, lower priority
  0–44    Cold  — deprioritize; may not be a good fit
"""


def score_lead(census_data: dict, fred_data: dict, news_data: dict, wiki_data: dict) -> dict:
    breakdown: dict = {}
    total = 0

    # ── 1. Market Size (25 pts) ──────────────────────────────────────────────
    # Renter-occupied units in the county are the clearest proxy for how many
    # units the prospect could bring under EliseAI management.
    renter_units = census_data.get("renter_occupied_units") or 0

    if renter_units >= 100_000:
        market_pts = 25
    elif renter_units >= 50_000:
        market_pts = 20
    elif renter_units >= 20_000:
        market_pts = 15
    elif renter_units >= 5_000:
        market_pts = 10
    else:
        market_pts = 5

    breakdown["market_size"] = {
        "score": market_pts,
        "max": 25,
        "detail": f"{renter_units:,} renter-occupied units in the county",
    }
    total += market_pts

    # ── 2. Economic Health (20 pts) ──────────────────────────────────────────
    # Wealthier residents can afford premium rents → PMs can justify tech spend.
    # Low unemployment → operators are growing, not cutting.
    median_income = census_data.get("median_household_income") or 0
    state_ur = fred_data.get("state_unemployment_rate") or 5.0

    income_pts = (
        12 if median_income >= 80_000 else
        9  if median_income >= 60_000 else
        6  if median_income >= 40_000 else
        3
    )
    ur_pts = (
        8 if state_ur <= 3.5 else
        6 if state_ur <= 5.0 else
        4 if state_ur <= 7.0 else
        2
    )
    econ_pts = income_pts + ur_pts

    breakdown["economic_health"] = {
        "score": econ_pts,
        "max": 20,
        "detail": f"Median income ${median_income:,} | State unemployment {state_ur}%",
    }
    total += econ_pts

    # ── 3. Rental Market Demand (20 pts) ─────────────────────────────────────
    # High renter % = more renters competing → faster leasing is a real advantage.
    # Low national vacancy = every day a unit sits empty costs real money.
    renter_pct = census_data.get("renter_percentage") or 0
    rental_vacancy = fred_data.get("national_rental_vacancy_rate") or 6.0

    renter_pct_pts = (
        10 if renter_pct >= 50 else
        8  if renter_pct >= 40 else
        5  if renter_pct >= 30 else
        2
    )
    vacancy_pts = (
        10 if rental_vacancy <= 5.0 else
        7  if rental_vacancy <= 7.0 else
        4  if rental_vacancy <= 9.0 else
        2
    )
    rental_pts = renter_pct_pts + vacancy_pts

    breakdown["rental_market"] = {
        "score": rental_pts,
        "max": 20,
        "detail": f"{renter_pct}% renter population | {rental_vacancy}% national vacancy rate",
    }
    total += rental_pts

    # ── 4. Company News Presence (20 pts) ────────────────────────────────────
    # Companies in the news are active: raising funding, expanding, or being
    # acquired — all moments when they're open to new tech investments.
    company_articles = news_data.get("company_news", {}).get("total_results") or 0

    news_pts = (
        20 if company_articles >= 10 else
        15 if company_articles >= 5  else
        10 if company_articles >= 1  else
        5
    )

    breakdown["company_news"] = {
        "score": news_pts,
        "max": 20,
        "detail": f"{company_articles} recent news articles found",
    }
    total += news_pts

    # ── 5. Company Credibility (15 pts) ──────────────────────────────────────
    # A Wikipedia page is a lightweight signal that the company is large enough
    # to be notable — it correlates with portfolio size and buying authority.
    has_wiki = wiki_data.get("company_has_wiki_page", False)
    cred_pts = 15 if has_wiki else 5

    breakdown["company_credibility"] = {
        "score": cred_pts,
        "max": 15,
        "detail": "Wikipedia page found (established organization)" if has_wiki else "No Wikipedia page — likely smaller/private company",
    }
    total += cred_pts

    # ── Tier assignment ───────────────────────────────────────────────────────
    if total >= 80:
        tier, tier_label = "hot", "Hot Lead"
    elif total >= 65:
        tier, tier_label = "warm", "Warm Lead"
    elif total >= 45:
        tier, tier_label = "cool", "Cool Lead"
    else:
        tier, tier_label = "cold", "Cold Lead"

    return {
        "score": total,
        "max_score": 100,
        "tier": tier,
        "tier_label": tier_label,
        "breakdown": breakdown,
    }
