"""Calculation trigger endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.repositories.fund_repo import FundRepository
from app.services import calculation_service

router = APIRouter()


@router.post("/calculations/run-all")
async def run_all_calculations(db: AsyncSession = Depends(get_db)):
    """Recalculate metrics for every fund and update rankings."""
    summary = await calculation_service.run_for_all(db)
    return {
        "status": "completed",
        "summary": summary,
    }


@router.post("/funds/{fund_id}/calculate")
async def calculate_fund(
    fund_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    """Recalculate metrics for a single fund."""
    fund_repo = FundRepository(db)
    fund = await fund_repo.get_by_id(fund_id)
    if fund is None:
        raise HTTPException(status_code=404, detail="Fund not found")

    metrics = await calculation_service.run_for_fund(fund_id, db)

    if not metrics:
        raise HTTPException(status_code=400, detail="No metrics could be calculated")

    # Also need to save the metrics
    from app.repositories.metrics_repo import MetricsRepository
    metrics_repo = MetricsRepository(db)
    await metrics_repo.upsert(metrics)

    return {
        "status": "completed",
        "fund_id": str(fund_id),
        "metrics": {k: v for k, v in metrics.items() if k != "fund_id"},
    }
