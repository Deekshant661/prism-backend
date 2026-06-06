"""
Matching service — links Fund records to MFAPI scheme codes via fuzzy matching.

Strips plan suffixes from MFAPI scheme names before matching to improve accuracy.
Prefers "Direct Plan - Growth" variants.
"""

import logging
import re

from rapidfuzz import fuzz, process
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.fund import Fund
from app.services import mfapi_service

logger = logging.getLogger(__name__)

# Suffixes to strip from MFAPI scheme names before matching
STRIP_SUFFIXES = [
    "- direct plan - growth",
    "- direct plan - idcw",
    "- regular plan - growth",
    "- regular plan - idcw",
    "- direct - growth",
    "- regular - growth",
    "- direct - idcw",
    "- regular - idcw",
    "direct plan",
    "regular plan",
    "growth option",
    "idcw option",
    "bonus option",
    "- growth",
    "- idcw",
]


def _clean_scheme_name(name: str) -> str:
    """Strip plan/option suffixes from a scheme name for matching."""
    cleaned = name.lower().strip()
    for suffix in STRIP_SUFFIXES:
        if cleaned.endswith(suffix):
            cleaned = cleaned[: -len(suffix)].strip()
    # Remove trailing hyphens and whitespace
    cleaned = cleaned.rstrip("- ").strip()
    return cleaned


def _is_direct_growth(scheme_name: str) -> bool:
    """Check if a scheme is a Direct Plan Growth variant (preferred)."""
    lower = scheme_name.lower()
    return "direct" in lower and "growth" in lower


async def match_fund_to_scheme(fund_name: str, all_schemes: list[dict]) -> dict | None:
    """
    Match a fund name against MFAPI scheme list.
    Returns: {"scheme_code": ..., "scheme_name": ..., "confidence": float} or None
    """
    # Clean fund name
    clean_fund = _clean_scheme_name(fund_name)

    # Build cleaned scheme name list for matching
    cleaned_schemes = []
    for scheme in all_schemes:
        cleaned_schemes.append({
            "scheme_code": scheme["scheme_code"],
            "scheme_name": scheme["scheme_name"],
            "clean_name": _clean_scheme_name(scheme["scheme_name"]),
        })

    # Extract top 10 matches using cleaned names
    clean_names = [s["clean_name"] for s in cleaned_schemes]
    results = process.extract(
        clean_fund,
        clean_names,
        scorer=fuzz.token_sort_ratio,
        limit=10,
    )

    if not results:
        return None

    # Filter matches above threshold
    good_matches = []
    for name, score, idx in results:
        if score >= 80:
            good_matches.append({
                "scheme_code": cleaned_schemes[idx]["scheme_code"],
                "scheme_name": cleaned_schemes[idx]["scheme_name"],
                "confidence": round(score, 1),
                "is_direct_growth": _is_direct_growth(cleaned_schemes[idx]["scheme_name"]),
            })

    if not good_matches:
        # Return None but log the best score for debugging
        best_name, best_score, _ = results[0]
        logger.info(
            f'NO MATCH: "{fund_name}" -> "{best_name}" ({best_score})'
        )
        return None

    # Prefer Direct Plan - Growth variant
    direct_growth = [m for m in good_matches if m["is_direct_growth"]]
    if direct_growth:
        best = max(direct_growth, key=lambda m: m["confidence"])
    else:
        best = max(good_matches, key=lambda m: m["confidence"])

    logger.info(
        f"MATCH: \"{fund_name}\" → \"{best['scheme_name']}\" (score: {best['confidence']})"
    )


    return {
        "scheme_code": best["scheme_code"],
        "scheme_name": best["scheme_name"],
        "confidence": best["confidence"],
    }


async def auto_match_all_funds(db: AsyncSession) -> dict:
    """
    Match all funds without scheme_code to MFAPI schemes.
    Updates fund.scheme_code for confident matches.
    Returns: {"matched": N, "unmatched": N, "results": [...]}
    """
    # Fetch unmatched funds
    result = await db.execute(
        select(Fund).where(
            Fund.is_deleted == False,  # noqa: E712
            Fund.scheme_code.is_(None),
        )
    )
    unmatched_funds = result.scalars().all()

    if not unmatched_funds:
        logger.info("MATCH: no unmatched funds found")
        return {"matched": 0, "unmatched": 0, "results": []}

    logger.info(f"MATCH: {len(unmatched_funds)} funds to match")

    # Fetch all MFAPI schemes (cached)
    all_schemes = await mfapi_service.fetch_all_schemes()

    matched_count = 0
    unmatched_count = 0
    results = []

    for fund in unmatched_funds:
        match = await match_fund_to_scheme(fund.name, all_schemes)

        if match:
            fund.scheme_code = match["scheme_code"]
            matched_count += 1
            results.append({
                "fund_id": str(fund.id),
                "fund_name": fund.name,
                "scheme_code": match["scheme_code"],
                "scheme_name": match["scheme_name"],
                "confidence": match["confidence"],
                "matched": True,
            })
        else:
            unmatched_count += 1
            results.append({
                "fund_id": str(fund.id),
                "fund_name": fund.name,
                "scheme_code": None,
                "scheme_name": None,
                "confidence": 0,
                "matched": False,
            })

    await db.flush()
    logger.info(f"MATCH: completed — {matched_count} matched, {unmatched_count} unmatched")

    return {
        "matched": matched_count,
        "unmatched": unmatched_count,
        "results": results,
    }


