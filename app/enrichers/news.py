"""
NewsAPI enricher.

Fetches two news feeds per lead:
  1. Company news  — surface recent press about the prospect for email personalization
  2. Market news   — local real estate / property-management headlines for context
"""

import logging

import httpx

logger = logging.getLogger(__name__)

NEWS_URL = "https://newsapi.org/v2/everything"


def _clean_articles(articles: list, limit: int = 5) -> list:
    return [
        {
            "title": a.get("title"),
            "source": a.get("source", {}).get("name"),
            "published_at": a.get("publishedAt"),
            "description": a.get("description"),
            "url": a.get("url"),
        }
        for a in articles[:limit]
    ]


async def get_company_news(company: str, api_key: str, page_size: int = 10) -> dict:
    """Recent news articles mentioning the prospect's company."""
    params = {
        "q": f'"{company}"',
        "apiKey": api_key,
        "pageSize": page_size,
        "language": "en",
        "sortBy": "publishedAt",
    }
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(NEWS_URL, params=params)
            resp.raise_for_status()
            data = resp.json()
        return {
            "total_results": data.get("totalResults", 0),
            "articles": _clean_articles(data.get("articles", [])),
        }
    except Exception as exc:
        logger.warning("NewsAPI company query failed for '%s': %s", company, exc)
        return {"total_results": 0, "articles": [], "error": str(exc)}


async def get_market_news(city: str, state: str, api_key: str) -> dict:
    """Recent local real estate and property-management news."""
    query = f"{city} {state} real estate property management multifamily"
    params = {
        "q": query,
        "apiKey": api_key,
        "pageSize": 5,
        "language": "en",
        "sortBy": "publishedAt",
    }
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(NEWS_URL, params=params)
            resp.raise_for_status()
            data = resp.json()
        return {
            "total_results": data.get("totalResults", 0),
            "articles": _clean_articles(data.get("articles", []), limit=3),
        }
    except Exception as exc:
        logger.warning("NewsAPI market query failed for %s, %s: %s", city, state, exc)
        return {"total_results": 0, "articles": [], "error": str(exc)}
