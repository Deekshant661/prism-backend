"""NAV upload and history endpoints."""

import uuid
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.repositories.fund_repo import FundRepository
from app.repositories.nav_repo import NAVRepository
from app.schemas.nav_schema import NAVRecord, NAVUploadResponse
from app.services import nav_service

router = APIRouter()


@router.post("/funds/{fund_id}/nav/upload", response_model=NAVUploadResponse)
async def upload_nav(
    fund_id: uuid.UUID,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    """
    Upload NAV history CSV for a fund.
    Expected columns: date, nav_value
    Supports multiple date formats.
    """
    # Verify fund exists
    fund_repo = FundRepository(db)
    fund = await fund_repo.get_by_id(fund_id)
    if fund is None:
        raise HTTPException(status_code=404, detail="Fund not found")

    content = await file.read()
    result = await nav_service.upload_nav_for_fund(fund_id, content, db)
    return NAVUploadResponse(**result)


@router.post("/nav/bulk-upload")
async def bulk_upload_nav(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    """
    Bulk upload NAV CSV with multiple funds.
    Expected columns: scheme_code, date, nav_value
    """
    content = await file.read()
    parsed = nav_service.parse_bulk_nav_csv(content)

    if not parsed["by_scheme"]:
        raise HTTPException(
            status_code=400,
            detail=f"No data parsed. Warnings: {parsed['warnings']}",
        )

    results = {}
    for scheme_code, scheme_data in parsed["by_scheme"].items():
        results[scheme_code] = {
            "records_found": len(scheme_data.get("records", [])),
            "skipped": scheme_data.get("skipped", 0),
            "warnings": scheme_data.get("warnings", []),
        }

    return {
        "schemes_found": len(parsed["by_scheme"]),
        "results": results,
        "warnings": parsed["warnings"],
        "note": "Bulk upload parses data but requires fund_id mapping. Use /funds/{id}/nav/upload for actual ingestion.",
    }


@router.get("/funds/{fund_id}/nav", response_model=list[NAVRecord])
async def get_nav_history(
    fund_id: uuid.UUID,
    from_date: Optional[date] = Query(None, alias="from"),
    to_date: Optional[date] = Query(None, alias="to"),
    db: AsyncSession = Depends(get_db),
):
    """Get NAV history for a fund, optionally filtered by date range."""
    fund_repo = FundRepository(db)
    fund = await fund_repo.get_by_id(fund_id)
    if fund is None:
        raise HTTPException(status_code=404, detail="Fund not found")

    nav_repo = NAVRepository(db)
    records = await nav_repo.get_nav_history(fund_id, from_date, to_date)

    return [
        NAVRecord(nav_date=r.nav_date, nav_value=r.nav_value)
        for r in records
    ]
