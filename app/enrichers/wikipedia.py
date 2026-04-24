"""
Wikipedia enricher.

Two lookups per lead:
  1. Company page  — confirms the prospect is an established, named organization
  2. City page     — quick geographic/demographic context for the SDR
"""

import logging
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

WIKI_API = "https://en.wikipedia.org/w/api.php"


async def _search_and_extract(query: str) -> Optional[dict]:
    search_params = {
        "action": "query",
        "format": "json",
        "list": "search",
        "srsearch": query,
        "srlimit": 1,
    }
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.get(WIKI_API, params=search_params)
            r.raise_for_status()
            results = r.json().get("query", {}).get("search", [])
            if not results:
                return None
            page_id = results[0].get("pageid")
            raw_snippet = results[0].get("snippet", "")
            title = results[0].get("title", "")

            extract_params = {
                "action": "query",
                "format": "json",
                "prop": "extracts",
                "exintro": True,
                "explaintext": True,
                "pageids": page_id,
            }
            r2 = await client.get(WIKI_API, params=extract_params)
            r2.raise_for_status()
            page = r2.json().get("query", {}).get("pages", {}).get(str(page_id), {})
            extract = page.get("extract", "")

        snippet = (
            raw_snippet.replace('<span class="searchmatch">', "")
            .replace("</span>", "")
            .strip()
        )

        return {
            "title": title,
            "snippet": snippet,
            "extract": extract[:600] if extract else "",
            "page_id": page_id,
            "url": f"https://en.wikipedia.org/?curid={page_id}",
        }
    except Exception as exc:
        logger.warning("Wikipedia lookup failed for '%s': %s", query, exc)
        return None


async def get_wikipedia_data(company: str, city: str) -> dict:
    company_info = await _search_and_extract(company)
    city_info = await _search_and_extract(f"{city} city")

    return {
        "company_wiki": company_info,
        "city_wiki": city_info,
        "company_has_wiki_page": company_info is not None,
    }
