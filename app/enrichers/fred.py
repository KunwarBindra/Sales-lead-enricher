"""
FRED (Federal Reserve Economic Data) enricher.

Pulls two signals per lead:
  - State-level unemployment rate  (e.g. CAUR for California)
  - National rental vacancy rate   (RRVRUSQ156N)

Both are strong proxies for rental-market health — a key buying signal for
property-management software like EliseAI.
"""

import logging
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

FRED_BASE = "https://api.stlouisfed.org/fred/series/observations"

# Two-letter state abbreviation → FRED unemployment series ID
_STATE_UR: dict[str, str] = {
    "AL": "ALUR", "AK": "AKUR", "AZ": "AZUR", "AR": "ARUR",
    "CA": "CAUR", "CO": "COUR", "CT": "CTUR", "DE": "DEUR",
    "FL": "FLUR", "GA": "GAUR", "HI": "HIUR", "ID": "IDUR",
    "IL": "ILUR", "IN": "INUR", "IA": "IAUR", "KS": "KSUR",
    "KY": "KYUR", "LA": "LAUR", "ME": "MEUR", "MD": "MDUR",
    "MA": "MAUR", "MI": "MIUR", "MN": "MNUR", "MS": "MSUR",
    "MO": "MOUR", "MT": "MTUR", "NE": "NEUR", "NV": "NVUR",
    "NH": "NHUR", "NJ": "NJUR", "NM": "NMUR", "NY": "NYUR",
    "NC": "NCUR", "ND": "NDUR", "OH": "OHUR", "OK": "OKUR",
    "OR": "ORUR", "PA": "PAUR", "RI": "RIUR", "SC": "SCUR",
    "SD": "SDUR", "TN": "TNUR", "TX": "TXUR", "UT": "UTUR",
    "VT": "VTUR", "VA": "VAUR", "WA": "WAUR", "WV": "WVUR",
    "WI": "WIUR", "WY": "WYUR", "DC": "DCUR",
}


async def _latest_value(series_id: str, api_key: str) -> Optional[float]:
    params = {
        "series_id": series_id,
        "api_key": api_key,
        "file_type": "json",
        "limit": 1,
        "sort_order": "desc",
    }
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(FRED_BASE, params=params)
            resp.raise_for_status()
            data = resp.json()
        observations = data.get("observations", [])
        if observations:
            val = observations[0].get("value")
            return float(val) if val and val != "." else None
    except Exception as exc:
        logger.warning("FRED request failed for series %s: %s", series_id, exc)
    return None


async def get_fred_data(state: str, api_key: str) -> dict:
    """Return state unemployment rate + national rental vacancy rate."""
    state_upper = state.strip().upper()
    ur_series = _STATE_UR.get(state_upper, "UNRATE")

    state_ur = await _latest_value(ur_series, api_key)
    rental_vacancy = await _latest_value("RRVRUSQ156N", api_key)
    homeownership = await _latest_value("RHORUSQ156N", api_key)

    return {
        "state": state_upper,
        "unemployment_series": ur_series,
        "state_unemployment_rate": state_ur,
        "national_rental_vacancy_rate": rental_vacancy,
        "national_homeownership_rate": homeownership,
    }
