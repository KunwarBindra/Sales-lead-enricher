"""
U.S. Census Bureau enricher.

Two-step approach:
  1. Census Geocoder API  →  resolve city/state to state-FIPS + county-FIPS
  2. ACS 5-year estimates  →  pull housing, income, population metrics for that county
"""

import logging
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

GEOCODER_URL = "https://geocoding.geo.census.gov/geocoder/locations/address"
ACS_URL = "https://api.census.gov/data/2022/acs/acs5"

ACS_VARIABLES = {
    "B25001_001E": "total_housing_units",
    "B19013_001E": "median_household_income",
    "B01003_001E": "total_population",
    "B25003_002E": "owner_occupied_units",
    "B25003_003E": "renter_occupied_units",
}


async def _geocode(city: str, state: str, street: str = "") -> Optional[dict]:
    """Return state/county FIPS codes from a city+state (street optional)."""
    params: dict = {
        "city": city,
        "state": state,
        "benchmark": "Public_AR_Current",
        "format": "json",
    }
    if street:
        params["street"] = street

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(GEOCODER_URL, params=params)
            resp.raise_for_status()
            data = resp.json()
    except Exception as exc:
        logger.warning("Census geocoder failed for %s, %s: %s", city, state, exc)
        return None

    matches = data.get("result", {}).get("addressMatches", [])
    if not matches:
        logger.warning("No geocoder matches for %s, %s", city, state)
        return None

    geographies = matches[0].get("geographies", {})
    counties = geographies.get("Counties", [{}])
    states = geographies.get("States", [{}])

    if not counties or not states:
        return None

    return {
        "state_fips": states[0].get("STATE"),
        "county_fips": counties[0].get("COUNTY"),
        "state_name": states[0].get("NAME"),
        "county_name": counties[0].get("NAME"),
    }


async def get_census_data(city: str, state: str, street: str = "", api_key: str = "") -> dict:
    """Fetch ACS 5-year demographic data for the county containing city/state."""
    geo = await _geocode(city, state, street)
    if not geo:
        return {
            "error": "Could not geocode address",
            "city": city,
            "state": state,
            "total_housing_units": 0,
            "median_household_income": 0,
            "total_population": 0,
            "renter_occupied_units": 0,
            "owner_occupied_units": 0,
            "renter_percentage": 0,
        }

    variables = list(ACS_VARIABLES.keys()) + ["NAME"]
    params: dict = {
        "get": ",".join(variables),
        "for": f"county:{geo['county_fips']}",
        "in": f"state:{geo['state_fips']}",
    }
    if api_key:
        params["key"] = api_key

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(ACS_URL, params=params)
            resp.raise_for_status()
            rows = resp.json()
    except Exception as exc:
        logger.warning("ACS request failed for %s/%s: %s", geo["state_fips"], geo["county_fips"], exc)
        return {"error": str(exc), **geo, "renter_percentage": 0}

    if not rows or len(rows) < 2:
        return {"error": "No ACS data returned", **geo, "renter_percentage": 0}

    headers, values = rows[0], rows[1]
    row = dict(zip(headers, values))

    def _int(key: str) -> int:
        v = row.get(key)
        try:
            return max(int(v), 0)
        except (TypeError, ValueError):
            return 0

    total_units = _int("B25001_001E")
    renter_units = _int("B25003_003E")
    renter_pct = round(renter_units / total_units * 100, 1) if total_units else 0

    return {
        "area_name": row.get("NAME"),
        "total_housing_units": total_units,
        "median_household_income": _int("B19013_001E"),
        "total_population": _int("B01003_001E"),
        "owner_occupied_units": _int("B25003_002E"),
        "renter_occupied_units": renter_units,
        "renter_percentage": renter_pct,
        **geo,
    }
