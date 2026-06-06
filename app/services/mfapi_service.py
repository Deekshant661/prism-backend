"""
MFAPI service — fetches mutual fund scheme data and NAV history from api.mfapi.in.

Public API, no auth required. Free for personal use.
Endpoints:
  GET https://api.mfapi.in/mf              → all schemes
  GET https://api.mfapi.in/mf/{scheme_code} → NAV history for one scheme
"""

import asyncio
import logging
from datetime import datetime
from typing import Optional

import httpx
from rapidfuzz import fuzz, process

logger = logging.getLogger(__name__)

MFAPI_BASE = "https://api.mfapi.in/mf"
TIMEOUT = 30.0
MAX_RETRIES = 3
BACKOFF_FACTORS = [1, 2, 4]  # seconds

# In-memory cache for scheme list (fetched once per process lifetime)
_scheme_cache: Optional[list[dict]] = None


async def _request_with_retry(url: str) -> dict | list:
    """Make an HTTP GET with retries and exponential backoff."""
    last_error = None
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        for attempt in range(MAX_RETRIES):
            try:
                response = await client.get(url)
                if response.status_code >= 500:
                    raise httpx.HTTPStatusError(
                        f"Server error {response.status_code}",
                        request=response.request,
                        response=response,
                    )
                response.raise_for_status()
                return response.json()
            except (httpx.HTTPStatusError, httpx.ConnectError, httpx.ReadTimeout) as e:
                last_error = e
                if attempt < MAX_RETRIES - 1:
                    wait = BACKOFF_FACTORS[attempt]
                    logger.warning(f"MFAPI: attempt {attempt + 1} failed for {url}: {e}. Retrying in {wait}s...")
                    await asyncio.sleep(wait)
                else:
                    logger.error(f"MFAPI: all {MAX_RETRIES} attempts failed for {url}: {e}")
    raise last_error  # type: ignore


async def fetch_all_schemes() -> list[dict]:
    """
    Fetch the full scheme list from MFAPI.
    Returns: [{"scheme_code": "100033", "scheme_name": "Aditya Birla..."}]
    Caches in memory for process lifetime.
    """
    global _scheme_cache
    if _scheme_cache is not None:
        logger.info(f"MFAPI: using cached scheme list ({len(_scheme_cache)} schemes)")
        return _scheme_cache

    logger.info("MFAPI: fetching all schemes...")
    data = await _request_with_retry(MFAPI_BASE)

    # Normalize keys: MFAPI returns schemeCode/schemeName
    schemes = []
    for item in data:
        schemes.append({
            "scheme_code": str(item.get("schemeCode", "")),
            "scheme_name": str(item.get("schemeName", "")),
        })

    _scheme_cache = schemes
    logger.info(f"MFAPI: fetched and cached {len(schemes)} schemes")
    return schemes


async def fetch_nav_history(scheme_code: str) -> list[dict]:
    """
    Fetch full NAV history for a scheme.
    Returns: [{"nav_date": date, "nav_value": float}], sorted ascending by date.
    """
    url = f"{MFAPI_BASE}/{scheme_code}"
    logger.info(f"MFAPI: fetching scheme {scheme_code}")

    data = await _request_with_retry(url)
    nav_entries = data.get("data", [])

    records = []
    skipped = 0
    for entry in nav_entries:
        date_str = entry.get("date", "")
        nav_str = entry.get("nav", "")


        # Parse date from DD-MM-YYYY format
        try:
            nav_date = datetime.strptime(
                date_str,
                "%d-%m-%Y"
            ).date()

            nav_value = float(nav_str)

            # Mutual fund NAV can never be <= 0
            if nav_value <= 0:
                skipped += 1
                continue

        except (ValueError, TypeError):
            skipped += 1
            continue

        records.append({
            "nav_date": nav_date,
            "nav_value": nav_value,
        })

    # Sort ascending by date
    records.sort(key=lambda r: r["nav_date"])

    logger.info(f"MFAPI: got {len(records)} NAV records for scheme {scheme_code} (skipped {skipped})")
    return records


async def search_schemes(fund_name: str) -> list[dict]:
    """
    Search the cached scheme list using rapidfuzz fuzzy matching.
    Returns top 5 matches with confidence scores.
    """
    schemes = await fetch_all_schemes()

    # Build name list for matching
    scheme_names = [s["scheme_name"] for s in schemes]

    # Use rapidfuzz process.extract for top matches
    results = process.extract(
        fund_name,
        scheme_names,
        scorer=fuzz.token_sort_ratio,
        limit=5,
    )

    matches = []
    for name, score, idx in results:
        matches.append({
            "scheme_code": schemes[idx]["scheme_code"],
            "scheme_name": schemes[idx]["scheme_name"],
            "score": round(score, 1),
        })

    return matches
