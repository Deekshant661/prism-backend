"""NAV import and scheme matching endpoints."""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.fund import Fund
from app.models.nav_history import NAVHistory
from app.models.fund_metrics import FundMetrics
from app.repositories.fund_repo import FundRepository
from app.services import matching_service, nav_import_service, calculation_service

router = APIRouter()


@router.post("/nav/match-schemes")
async def match_schemes(db: AsyncSession = Depends(get_db)):
    """
    Run auto-matching for all funds without scheme_code.
    Links fund records to MFAPI scheme codes using fuzzy matching.
    """
    try:
        result = await matching_service.auto_match_all_funds(db)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Scheme matching failed: {str(e)}")


@router.post("/nav/import/{fund_id}")
async def import_fund(fund_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    """
    Import full NAV history for one fund from MFAPI, then recalculate its metrics.
    """
    try:
        result = await nav_import_service.import_fund_navs(str(fund_id), db)

        # Recalculate metrics for this fund
        metrics = await calculation_service.run_for_fund(fund_id, db)
        if metrics:
            from app.repositories.metrics_repo import MetricsRepository
            metrics_repo = MetricsRepository(db)
            await metrics_repo.upsert(metrics)

        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Import failed: {str(e)}")


@router.post("/nav/import-all")
async def import_all(db: AsyncSession = Depends(get_db)):
    """
    Import full NAV history for all matched funds, then recalculate all metrics.
    This may take 30-60 seconds.
    """
    try:
        result = await nav_import_service.import_all_funds(db)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Bulk import failed: {str(e)}")


@router.post("/nav/sync/{fund_id}")
async def sync_fund(fund_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    """
    Sync recent NAV data (last 30 days) for one fund, then recalculate its metrics.
    """
    try:
        result = await nav_import_service.sync_fund_navs(str(fund_id), db)

        # Recalculate metrics for this fund
        metrics = await calculation_service.run_for_fund(fund_id, db)
        if metrics:
            from app.repositories.metrics_repo import MetricsRepository
            metrics_repo = MetricsRepository(db)
            await metrics_repo.upsert(metrics)

        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Sync failed: {str(e)}")


@router.get("/nav/status")
async def get_nav_status(db: AsyncSession = Depends(get_db)):
    """
    Return current data status for all funds:
    scheme matching state, NAV record count, date range, metrics last updated.
    """
    # Get all active funds
    fund_repo = FundRepository(db)
    funds = await fund_repo.list_all()

    status_list = []
    for fund in funds:
        # NAV stats
        nav_stats = await db.execute(
            select(
                func.count(NAVHistory.id),
                func.min(NAVHistory.nav_date),
                func.max(NAVHistory.nav_date),
            ).where(NAVHistory.fund_id == fund.id)
        )
        row = nav_stats.one()
        nav_count = row[0] or 0
        earliest = row[1]
        latest = row[2]

        # Metrics last updated
        metrics_updated = None
        ranking_eligible = False
        ineligibility_reason = None
        if fund.metrics:
            metrics_updated = fund.metrics.updated_at.isoformat() if fund.metrics.updated_at else None
            ranking_eligible = fund.metrics.ranking_eligible
            ineligibility_reason = fund.metrics.ineligibility_reason

        status_list.append({
            "fund_id": str(fund.id),
            "fund_name": fund.name,
            "category": fund.category.value,
            "scheme_code": fund.scheme_code,
            "scheme_matched": fund.scheme_code is not None,
            "nav_record_count": nav_count,
            "earliest_nav_date": earliest.isoformat() if earliest else None,
            "latest_nav_date": latest.isoformat() if latest else None,
            "metrics_last_updated": metrics_updated,
            "ranking_eligible": ranking_eligible,
            "ineligibility_reason": ineligibility_reason,
        })

    return status_list
