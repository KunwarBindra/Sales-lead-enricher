"""
Outreach email generator.

Builds a personalized first-touch email for the SDR using enriched lead data.
No LLM required — smart template logic conditioned on the enrichment signals.
"""


def _fmt_income(value: int) -> str:
    if value >= 100_000:
        return f"${value // 1_000}K+"
    return f"${value:,}"


def generate_outreach_email(
    lead: dict,
    census_data: dict,
    fred_data: dict,
    news_data: dict,
    wiki_data: dict,
    score_result: dict,
) -> str:
    name = lead.get("name", "")
    first_name = name.split()[0] if name else "there"
    company = lead.get("company", "your company")
    city = lead.get("city", "")
    state = lead.get("state", "")

    renter_units = census_data.get("renter_occupied_units") or 0
    renter_pct = census_data.get("renter_percentage") or 0
    median_income = census_data.get("median_household_income") or 0
    rental_vacancy = fred_data.get("national_rental_vacancy_rate")

    company_articles = news_data.get("company_news", {}).get("articles", [])
    latest_article = company_articles[0] if company_articles else None
    market_articles = news_data.get("market_news", {}).get("articles", [])

    wiki_company = wiki_data.get("company_wiki")
    tier = score_result.get("tier", "warm")

    # ── Subject line ─────────────────────────────────────────────────────────
    if latest_article:
        subject = f"Congrats on the news, {first_name} — quick question for {company}"
    elif renter_pct >= 45:
        subject = f"AI leasing for {city}'s competitive rental market | EliseAI"
    elif renter_units >= 50_000:
        subject = f"Helping {company} convert more leads in {city}"
    else:
        subject = f"Transforming resident experience at {company} | EliseAI"

    # ── Opening hook ─────────────────────────────────────────────────────────
    if latest_article:
        hook = (
            f'I came across the recent coverage of {company} '
            f'("{latest_article["title"][:80].rstrip()}...") — '
            f"congrats on the momentum. Companies at that stage of growth often find that "
            f"manual leasing workflows become the bottleneck."
        )
    elif wiki_company:
        hook = (
            f"I've been researching property management leaders in {city} and "
            f"{company} stood out — impressive footprint in the area."
        )
    else:
        hook = (
            f"I'm reaching out because we've been working with property managers in "
            f"{city}, {state} and I wanted to connect with the team at {company}."
        )

    # ── Market context paragraph ──────────────────────────────────────────────
    market_facts = []
    if renter_units > 0:
        market_facts.append(f"{renter_units:,} renter-occupied units in the county")
    if renter_pct > 0:
        market_facts.append(f"a {renter_pct}% renter population")
    if median_income > 0:
        market_facts.append(f"median household income of {_fmt_income(median_income)}")

    if market_facts:
        market_para = (
            f"The {city} market has {', '.join(market_facts[:2])} — "
            + (
                f"that's a market where every day a unit sits vacant has a real dollar cost."
                if rental_vacancy and rental_vacancy <= 7
                else f"a strong base for premium, tech-enabled resident experiences."
            )
        )
    else:
        market_para = (
            f"Property managers in {city} are under increasing pressure to lease faster "
            f"and deliver a better resident experience without growing headcount."
        )

    # ── Urgency line for hot leads ────────────────────────────────────────────
    urgency = ""
    if tier == "hot":
        urgency = (
            "\n\nGiven the size and competitiveness of your market, even a 10% improvement "
            "in time-to-lease could translate to significant revenue recovery. "
            "Our clients in similar markets typically see results within the first 30 days."
        )

    # ── Assemble ──────────────────────────────────────────────────────────────
    email = f"""Subject: {subject}

Hi {first_name},

{hook}

{market_para}{urgency}

At EliseAI, we build AI that handles the full leasing conversation — answering prospect inquiries instantly, scheduling tours, and following up 24/7 — so your team can focus on closing and retention rather than chasing cold leads.

Our clients typically see:
  • 30–50% reduction in time-to-lease
  • 24/7 coverage with no added headcount
  • Higher resident satisfaction scores

I'd love to show you a quick demo tailored to {company}'s portfolio. Would you have 15 minutes this week or next?

Best,
[SDR Name]
EliseAI | AI for Property Management
[Phone] | [Email]
"""
    return email.strip()
