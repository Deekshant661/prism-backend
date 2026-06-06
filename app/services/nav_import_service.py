"""
NAV import service — downloads real NAV data from MFAPI and inserts into nav_history.

Handles:
- Single fund import (full history)
- All funds import (batch, with auto-calculation trigger)
- Sync (last 30 days only)

Uses bulk insert with ON CONFLICT DO NOTHING for efficiency.
"""

import logging
import uuid
from datetime import date, timedelta

from sqlalchemy import select, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.fund import Fund
from app.models.nav_history import NAVHistory
from app.models.scheme import Scheme
from app.repositories.fund_repo import FundRepository
from app.repositories.scheme_repo import SchemeRepository
from app.services import mfapi_service, calculation_service

logger = logging.getLogger(__name__)


async def import_fund_navs(fund_id: str, db: AsyncSession) -> dict:
    """
    Import full NAV history for a single fund from MFAPI.
    Skips records that already exist in DB.
    """
    fund_uuid = uuid.UUID(fund_id) if isinstance(fund_id, str) else fund_id

    fund_repo = FundRepository(db)
    fund = await fund_repo.get_by_id(fund_uuid)

    if fund is None:
        raise ValueError(f"Fund {fund_id} not found")

    if not fund.scheme_code:
        raise ValueError(f"Fund '{fund.name}' has no scheme_code. Run scheme matching first.")

    logger.info(f"IMPORT: fetching NAV history for {fund.name} (scheme: {fund.scheme_code})")

    # Fetch NAV history from MFAPI
    nav_records = await mfapi_service.fetch_nav_history(fund.scheme_code)
    records_fetched = len(nav_records)

    if not nav_records:
        logger.warning(f"IMPORT: no NAV records returned for {fund.name}")
        return {
            "fund_id": str(fund.id),
            "fund_name": fund.name,
            "records_fetched": 0,
            "records_inserted": 0,
            "records_skipped": 0,
        }

    # Load existing nav_dates for this fund (one query)
    existing_result = await db.execute(
        select(NAVHistory.nav_date).where(NAVHistory.fund_id == fund_uuid)
    )
    existing_dates = set(existing_result.scalars().all())

    # Filter to only new records
    new_records = [r for r in nav_records if r["nav_date"] not in existing_dates]
    records_skipped = records_fetched - len(new_records)

    # Resolve primary scheme for scheme_id linkage
    scheme_repo = SchemeRepository(db)
    primary_scheme = await scheme_repo.get_primary_scheme(fund_uuid)
    scheme_id_val = primary_scheme.id if primary_scheme else None

    if new_records:
        # Bulk insert with ON CONFLICT DO NOTHING
        batch_size = 500
        total_inserted = 0

        for i in range(0, len(new_records), batch_size):
            batch = new_records[i: i + batch_size]
            values = [
                {
                    "id": uuid.uuid4(),
                    "fund_id": fund_uuid,
                    "scheme_id": scheme_id_val,
                    "nav_date": r["nav_date"],
                    "nav_value": r["nav_value"],
                }
                for r in batch
            ]
            stmt = insert(NAVHistory).values(values)
            stmt = stmt.on_conflict_do_nothing(constraint="uq_fund_nav_date")
            result = await db.execute(stmt)
            total_inserted += result.rowcount  # type: ignore

        await db.flush()
        records_inserted = total_inserted
    else:
        records_inserted = 0

    logger.info(
        f"IMPORT: {fund.name} — fetched {records_fetched}, "
        f"inserted {records_inserted}, skipped {records_skipped}"
    )

    return {
        "fund_id": str(fund.id),
        "fund_name": fund.name,
        "records_fetched": records_fetched,
        "records_inserted": records_inserted,
        "records_skipped": records_skipped,
    }


async def import_all_funds(db: AsyncSession) -> dict:
    """
    Import NAV history for all funds that have a scheme_code.
    Then trigger full metrics recalculation.
    """
    # Get all matched funds
    result = await db.execute(
        select(Fund).where(
            Fund.is_deleted == False,  # noqa: E712
            Fund.scheme_code.isnot(None),
        ).order_by(Fund.name)
    )
    funds = result.scalars().all()

    if not funds:
        logger.info("IMPORT: no funds with scheme_code found")
        return {
            "funds_processed": 0,
            "total_inserted": 0,
            "total_skipped": 0,
            "errors": [],
        }

    logger.info(f"IMPORT: starting import for {len(funds)} funds")

    total_inserted = 0
    total_skipped = 0
    errors = []
    fund_results = []

    for fund in funds:
        try:
            result_data = await import_fund_navs(str(fund.id), db)
            total_inserted += result_data["records_inserted"]
            total_skipped += result_data["records_skipped"]
            fund_results.append(result_data)
        except Exception as e:
            error_msg = f"{fund.name}: {str(e)}"
            logger.error(f"IMPORT: error for {fund.name}: {e}")
            errors.append(error_msg)

    # Trigger full metrics recalculation
    logger.info("IMPORT: triggering metrics recalculation for all funds...")
    try:
        await calculation_service.run_for_all(db)
        logger.info("IMPORT: metrics recalculation complete")
    except Exception as e:
        logger.error(f"IMPORT: metrics recalculation failed: {e}")
        errors.append(f"Calculation error: {str(e)}")

    return {
        "funds_processed": len(funds),
        "total_inserted": total_inserted,
        "total_skipped": total_skipped,
        "errors": errors,
        "fund_results": fund_results,
    }


async def sync_fund_navs(fund_id: str, db: AsyncSession) -> dict:
    """
    Sync recent NAV data (last 30 days) for a single fund.
    Same as import_fund_navs but uses filtering on the fetched data.
    """
    fund_uuid = uuid.UUID(fund_id) if isinstance(fund_id, str) else fund_id

    fund_repo = FundRepository(db)
    fund = await fund_repo.get_by_id(fund_uuid)

    if fund is None:
        raise ValueError(f"Fund {fund_id} not found")

    if not fund.scheme_code:
        raise ValueError(f"Fund '{fund.name}' has no scheme_code. Run scheme matching first.")

    logger.info(f"SYNC: syncing last 30 days for {fund.name} (scheme: {fund.scheme_code})")

    # Fetch full NAV history (MFAPI doesn't support date filtering)
    all_records = await mfapi_service.fetch_nav_history(fund.scheme_code)

    # Filter to last 30 days
    cutoff = date.today() - timedelta(days=30)
    recent_records = [r for r in all_records if r["nav_date"] >= cutoff]
    records_fetched = len(recent_records)

    if not recent_records:
        return {
            "fund_id": str(fund.id),
            "fund_name": fund.name,
            "records_fetched": 0,
            "records_inserted": 0,
            "records_skipped": 0,
        }

    # Load existing dates for this period
    existing_result = await db.execute(
        select(NAVHistory.nav_date).where(
            NAVHistory.fund_id == fund_uuid,
            NAVHistory.nav_date >= cutoff,
        )
    )
    existing_dates = set(existing_result.scalars().all())

    new_records = [r for r in recent_records if r["nav_date"] not in existing_dates]
    records_skipped = records_fetched - len(new_records)

    if new_records:
        values = [
            {
                "id": uuid.uuid4(),
                "fund_id": fund_uuid,
                "nav_date": r["nav_date"],
                "nav_value": r["nav_value"],
            }
            for r in new_records
        ]
        stmt = insert(NAVHistory).values(values)
        stmt = stmt.on_conflict_do_nothing(constraint="uq_fund_nav_date")
        result = await db.execute(stmt)
        records_inserted = result.rowcount  # type: ignore
        await db.flush()
    else:
        records_inserted = 0

    logger.info(
        f"SYNC: {fund.name} — fetched {records_fetched}, "
        f"inserted {records_inserted}, skipped {records_skipped}"
    )

    return {
        "fund_id": str(fund.id),
        "fund_name": fund.name,
        "records_fetched": records_fetched,
        "records_inserted": records_inserted,
        "records_skipped": records_skipped,
    }


async def import_scheme_navs(scheme_id: str, db: AsyncSession) -> dict:
    """
    Import NAV history for any scheme (not just primary).
    Uses scheme.scheme_code to fetch from MFAPI.
    Inserts into nav_history with both fund_id and scheme_id.
    """
    scheme_uuid = uuid.UUID(scheme_id) if isinstance(scheme_id, str) else scheme_id

    scheme_repo = SchemeRepository(db)
    scheme = await scheme_repo.get_by_id(scheme_uuid)

    if scheme is None:
        raise ValueError(f"Scheme {scheme_id} not found")

    logger.info(f"IMPORT-SCHEME: fetching NAV for scheme {scheme.scheme_code} ({scheme.plan_type} {scheme.option_type})")

    # Fetch NAV history from MFAPI
    nav_records = await mfapi_service.fetch_nav_history(scheme.scheme_code)
    records_fetched = len(nav_records)

    if not nav_records:
        logger.warning(f"IMPORT-SCHEME: no NAV records returned for scheme {scheme.scheme_code}")
        return {
            "scheme_id": str(scheme.id),
            "scheme_code": scheme.scheme_code,
            "plan_type": scheme.plan_type,
            "option_type": scheme.option_type,
            "records_fetched": 0,
            "records_inserted": 0,
            "records_skipped": 0,
        }

    # Load existing nav_dates for this scheme
    existing_result = await db.execute(
        select(NAVHistory.nav_date).where(NAVHistory.scheme_id == scheme_uuid)
    )
    existing_dates = set(existing_result.scalars().all())

    new_records = [r for r in nav_records if r["nav_date"] not in existing_dates]
    records_skipped = records_fetched - len(new_records)

    if new_records:
        batch_size = 500
        total_inserted = 0

        for i in range(0, len(new_records), batch_size):
            batch = new_records[i: i + batch_size]
            values = [
                {
                    "id": uuid.uuid4(),
                    "fund_id": scheme.fund_id,
                    "scheme_id": scheme_uuid,
                    "nav_date": r["nav_date"],
                    "nav_value": r["nav_value"],
                }
                for r in batch
            ]
            stmt = insert(NAVHistory).values(values)
            stmt = stmt.on_conflict_do_nothing(constraint="uq_nav_scheme_date")
            result = await db.execute(stmt)
            total_inserted += result.rowcount  # type: ignore

        await db.flush()
        records_inserted = total_inserted
    else:
        records_inserted = 0

    logger.info(
        f"IMPORT-SCHEME: {scheme.scheme_code} — fetched {records_fetched}, "
        f"inserted {records_inserted}, skipped {records_skipped}"
    )

    return {
        "scheme_id": str(scheme.id),
        "scheme_code": scheme.scheme_code,
        "plan_type": scheme.plan_type,
        "option_type": scheme.option_type,
        "records_fetched": records_fetched,
        "records_inserted": records_inserted,
        "records_skipped": records_skipped,
    }

