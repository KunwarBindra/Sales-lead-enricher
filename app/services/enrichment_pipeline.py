"""
Enrichment Pipeline

Orchestrates all four enrichers concurrently, then hands off to the
lead scorer and email generator to produce the final SDR package.
"""

import asyncio
import logging

from app.config import settings
from app.enrichers import census, fred, news, wikipedia
from app.services import email_generator, lead_scorer

logger = logging.getLogger(__name__)


def _build_sales_insights(
    census_data: dict,
    fred_data: dict,
    news_data: dict,
    wiki_data: dict,
) -> list[str]:
    insights: list[str] = []

    renter_units = census_data.get("renter_occupied_units") or 0
    renter_pct = census_data.get("renter_percentage") or 0
    median_income = census_data.get("median_household_income") or 0
    total_units = census_data.get("total_housing_units") or 0
    area_name = census_data.get("area_name", "")
    state_ur = fred_data.get("state_unemployment_rate")
    rental_vacancy = fred_data.get("national_rental_vacancy_rate")
    company_total = news_data.get("company_news", {}).get("total_results") or 0
    company_articles = news_data.get("company_news", {}).get("articles", [])

    if renter_units:
        insights.append(
            f"Market size: {renter_units:,} renter-occupied units in {area_name or 'the area'} — "
            "strong demand base for property-management software."
        )

    if renter_pct >= 45:
        insights.append(
            f"High renter concentration ({renter_pct}%) — competitive leasing market "
            "where AI follow-up speed is a clear differentiator."
        )
    elif renter_pct:
        insights.append(f"Renter population: {renter_pct}% of housing units.")

    if median_income >= 70_000:
        insights.append(
            f"Above-average median income (${median_income:,}) — residents likely value "
            "a premium, tech-enabled leasing and resident experience."
        )
    elif median_income:
        insights.append(f"Median household income: ${median_income:,}.")

    if state_ur is not None:
        if state_ur <= 4.0:
            insights.append(
                f"Low state unemployment ({state_ur}%) — tight labor market makes "
                "automation more attractive than hiring additional leasing staff."
            )
        else:
            insights.append(f"State unemployment rate: {state_ur}%.")

    if rental_vacancy is not None:
        if rental_vacancy <= 6.0:
            insights.append(
                f"Tight national rental market ({rental_vacancy}% vacancy rate) — "
                "speed-to-lease is a direct revenue driver."
            )
        else:
            insights.append(f"National rental vacancy rate: {rental_vacancy}%.")

    if company_total >= 5:
        insights.append(
            f"Company has {company_total} recent news mentions — actively growing "
            "or in the spotlight; receptive moment for a tech pitch."
        )
    elif company_total == 1:
        latest = company_articles[0].get("title", "")
        insights.append(f"Recent news: \"{latest[:100]}\"")
    else:
        insights.append(
            "No recent news found — likely smaller/private company. "
            "Verify portfolio size before outreach."
        )

    if wiki_data.get("company_has_wiki_page"):
        title = (wiki_data.get("company_wiki") or {}).get("title", "")
        insights.append(
            f"Company has a Wikipedia page ({title}) — established organization "
            "with likely formal procurement process; engage decision-maker early."
        )

    city_wiki = wiki_data.get("city_wiki")
    if city_wiki:
        extract = (city_wiki.get("extract") or "")[:180]
        if extract:
            insights.append(f"City context: {extract}…")

    return insights


async def enrich_lead(lead_data: dict) -> dict:
    """
    Run all four enrichers concurrently, then score and generate email.

    Returns a dict containing all raw API data plus processed outputs.
    """
    city = lead_data.get("city", "")
    state = lead_data.get("state", "")
    company = lead_data.get("company", "")
    address = lead_data.get("property_address", "")

    logger.info("Starting enrichment for %s (%s, %s)", company, city, state)

    census_task = census.get_census_data(city, state, address, settings.census_api_key)
    fred_task = fred.get_fred_data(state, settings.fred_api_key)
    news_task = asyncio.gather(
        news.get_company_news(company, settings.news_api_key),
        news.get_market_news(city, state, settings.news_api_key),
    )
    wiki_task = wikipedia.get_wikipedia_data(company, city)

    census_data, fred_data, (company_news, market_news), wiki_data = await asyncio.gather(
        census_task, fred_task, news_task, wiki_task
    )

    news_data = {"company_news": company_news, "market_news": market_news}

    score_result = lead_scorer.score_lead(census_data, fred_data, news_data, wiki_data)
    draft_email = email_generator.generate_outreach_email(
        lead_data, census_data, fred_data, news_data, wiki_data, score_result
    )
    sales_insights = _build_sales_insights(census_data, fred_data, news_data, wiki_data)

    logger.info(
        "Enrichment complete for %s — score %s (%s)",
        company,
        score_result["score"],
        score_result["tier"],
    )

    return {
        "census_data": census_data,
        "fred_data": fred_data,
        "news_data": news_data,
        "wikipedia_data": wiki_data,
        "score_result": score_result,
        "draft_email": draft_email,
        "sales_insights": sales_insights,
    }
