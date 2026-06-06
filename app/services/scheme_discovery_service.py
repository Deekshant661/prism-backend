"""
Scheme discovery service — finds Direct/Regular/IDCW variants of existing funds on MFAPI.

For each fund, searches the full MFAPI scheme list for matching variants,
classifies them by plan_type and option_type, and inserts new scheme records.
"""

import logging
import re
import uuid

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.fund import Fund
from app.models.scheme import Scheme
from app.repositories.scheme_repo import SchemeRepository
from app.services import mfapi_service

logger = logging.getLogger(__name__)

# Keywords for classifying scheme names
PLAN_KEYWORDS = {
    "DIRECT": ["direct"],
    "REGULAR": ["regular"],
}

OPTION_KEYWORDS = {
    "GROWTH": ["growth"],
    "IDCW": ["idcw", "dividend", "div payout", "div reinvestment"],
}

# Suffixes to strip when extracting base fund name
_STRIP_PATTERNS = [
    r"\s*[-–—]\s*direct\s+plan\s*",
    r"\s*[-–—]\s*regular\s+plan\s*",
    r"\s*[-–—]\s*growth\s*",
    r"\s*[-–—]\s*idcw\s*",
    r"\s*[-–—]\s*dividend\s*",
    r"\s*[-–—]\s*div\s+payout\s*",
    r"\s*[-–—]\s*div\s+reinvestment\s*",
    r"\s*\(\s*growth\s*\)\s*",
    r"\s*\(\s*idcw\s*\)\s*",
    r"\s*\(\s*dividend\s*\)\s*",
    r"\s*\(\s*direct\s*\)\s*",
    r"\s*\(\s*regular\s*\)\s*",
]


def _extract_base_name(scheme_name: str) -> str:
    """Strip plan/option suffixes to get the core fund name."""
    name = scheme_name
    for pattern in _STRIP_PATTERNS:
        name = re.sub(pattern, "", name, flags=re.IGNORECASE)
    # Clean up extra whitespace and trailing dashes
    name = re.sub(r"\s*[-–—]\s*$", "", name).strip()
    return name


def _classify_scheme(scheme_name: str) -> tuple[str | None, str | None]:
    """Classify a scheme name into (plan_type, option_type)."""
    lower = scheme_name.lower()

    plan_type = None
    for ptype, keywords in PLAN_KEYWORDS.items():
        if any(kw in lower for kw in keywords):
            plan_type = ptype
            break

    option_type = None
    for otype, keywords in OPTION_KEYWORDS.items():
        if any(kw in lower for kw in keywords):
            option_type = otype
            break

    return plan_type, option_type


async def discover_schemes_for_fund(fund_id: str, db: AsyncSession) -> dict:
    """
    Given a fund, search MFAPI for all variants of that fund name.
    Returns dict with discovered count, already_existed count, and scheme details.
    """
    fund_uuid = uuid.UUID(fund_id) if isinstance(fund_id, str) else fund_id
    scheme_repo = SchemeRepository(db)

    # Get the primary scheme for this fund
    primary = await scheme_repo.get_primary_scheme(fund_uuid)
    if primary is None:
        # Try fund.scheme_code as fallback
        result = await db.execute(select(Fund).where(Fund.id == fund_uuid))
        fund = result.scalar_one_or_none()
        if fund is None:
            raise ValueError(f"Fund {fund_id} not found")
        if not fund.scheme_code:
            raise ValueError(f"Fund '{fund.name}' has no scheme_code and no primary scheme")
        primary_code = fund.scheme_code
        fund_name = fund.name
    else:
        primary_code = primary.scheme_code
        # Get fund name
        result = await db.execute(select(Fund.name).where(Fund.id == fund_uuid))
        fund_name = result.scalar_one()

    logger.info(f"DISCOVER: searching variants for '{fund_name}' (primary: {primary_code})")

    # Fetch scheme name from MFAPI to get the canonical name
    all_schemes = await mfapi_service.fetch_all_schemes()

    # Find the primary scheme's full name
    primary_full_name = None
    for s in all_schemes:
        if s["scheme_code"] == primary_code:
            primary_full_name = s["scheme_name"]
            break

    if not primary_full_name:
        logger.warning(f"DISCOVER: primary scheme {primary_code} not found in MFAPI scheme list")
        primary_full_name = fund_name

    # Extract base name
    base_name = _extract_base_name(primary_full_name)
    if len(base_name) < 5:
        # Fallback: use fund name from DB
        base_name = _extract_base_name(fund_name)

    logger.info(f"DISCOVER: base name = '{base_name}'")

    # Search for matching schemes
    base_lower = base_name.lower()
    matching_schemes = []
    for s in all_schemes:
        s_lower = s["scheme_name"].lower()
        # Must contain the base name
        if base_lower in s_lower:
            plan_type, option_type = _classify_scheme(s["scheme_name"])
            if plan_type and option_type:
                matching_schemes.append({
                    "scheme_code": s["scheme_code"],
                    "scheme_name": s["scheme_name"],
                    "plan_type": plan_type,
                    "option_type": option_type,
                })

    logger.info(f"DISCOVER: found {len(matching_schemes)} matching schemes for '{fund_name}'")

    # Insert new schemes (skip if scheme_code already exists)
    discovered = 0
    already_existed = 0
    scheme_details = []

    for match in matching_schemes:
        exists = await scheme_repo.scheme_code_exists(match["scheme_code"])
        if exists:
            already_existed += 1
            scheme_details.append({**match, "status": "already_existed"})
            continue

        # Create new scheme record
        new_scheme = Scheme(
            id=uuid.uuid4(),
            fund_id=fund_uuid,
            scheme_code=match["scheme_code"],
            plan_type=match["plan_type"],
            option_type=match["option_type"],
            is_primary=(match["scheme_code"] == primary_code),
        )

        try:
            db.add(new_scheme)
            await db.flush()
            discovered += 1
            scheme_details.append({**match, "status": "discovered", "scheme_id": str(new_scheme.id)})
            logger.info(f"  + {match['plan_type']} {match['option_type']}: {match['scheme_code']}")
        except Exception as e:
            await db.rollback()
            logger.warning(f"  SKIP {match['scheme_code']}: {e}")
            already_existed += 1
            scheme_details.append({**match, "status": "error", "error": str(e)})

    logger.info(
        f"DISCOVER: {fund_name} — discovered={discovered}, already_existed={already_existed}"
    )

    return {
        "fund_id": str(fund_uuid),
        "fund_name": fund_name,
        "base_name": base_name,
        "discovered": discovered,
        "already_existed": already_existed,
        "schemes": scheme_details,
    }


async def discover_all_schemes(db: AsyncSession) -> dict:
    """Run scheme discovery for all funds that have a primary scheme or scheme_code."""
    # Get all active funds with scheme_code
    result = await db.execute(
        select(Fund).where(
            Fund.is_deleted == False,  # noqa: E712
            Fund.scheme_code.isnot(None),
        ).order_by(Fund.name)
    )
    funds = result.scalars().all()

    logger.info(f"DISCOVER-ALL: running discovery for {len(funds)} funds")

    total_discovered = 0
    total_already_existed = 0
    errors = []
    fund_results = []

    for fund in funds:
        try:
            result_data = await discover_schemes_for_fund(str(fund.id), db)
            total_discovered += result_data["discovered"]
            total_already_existed += result_data["already_existed"]
            fund_results.append({
                "fund_name": fund.name,
                "discovered": result_data["discovered"],
                "already_existed": result_data["already_existed"],
                "total_schemes": result_data["discovered"] + result_data["already_existed"],
            })
        except Exception as e:
            logger.error(f"DISCOVER-ALL: error for {fund.name}: {e}")
            errors.append(f"{fund.name}: {str(e)}")

    # Get scheme count stats
    scheme_counts = await db.execute(
        select(
            func.count(func.distinct(Scheme.fund_id)).filter(
                func.count(Scheme.id) == 1
            )
        ).select_from(Scheme).group_by(Scheme.fund_id)
    )

    logger.info(
        f"DISCOVER-ALL: total discovered={total_discovered}, "
        f"already_existed={total_already_existed}, errors={len(errors)}"
    )

    return {
        "funds_processed": len(funds),
        "total_discovered": total_discovered,
        "total_already_existed": total_already_existed,
        "errors": errors,
        "fund_results": fund_results,
    }
