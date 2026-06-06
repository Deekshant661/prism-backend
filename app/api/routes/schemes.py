"""Scheme discovery, listing, and NAV endpoints."""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.repositories.scheme_repo import SchemeRepository
from app.repositories.nav_repo import NAVRepository
from app.services import scheme_discovery_service, nav_import_service

router = APIRouter()


@router.post("/schemes/discover/{fund_id}")
async def discover_fund_schemes(fund_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    """Discover Direct/Regular/IDCW scheme variants for one fund via MFAPI."""
    try:
        result = await scheme_discovery_service.discover_schemes_for_fund(str(fund_id), db)
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Discovery failed: {str(e)}")


@router.post("/schemes/discover-all")
async def discover_all_schemes(db: AsyncSession = Depends(get_db)):
    """Discover scheme variants for all funds. May take 10-30 seconds."""
    try:
        result = await scheme_discovery_service.discover_all_schemes(db)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Discovery failed: {str(e)}")


@router.get("/schemes/{fund_id}")
async def list_fund_schemes(fund_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    """List all scheme variants for a fund."""
    repo = SchemeRepository(db)
    schemes = await repo.get_schemes_for_fund(fund_id)
    return [
        {
            "scheme_id": str(s.id),
            "scheme_code": s.scheme_code,
            "plan_type": s.plan_type,
            "option_type": s.option_type,
            "expense_ratio": s.expense_ratio,
            "is_primary": s.is_primary,
        }
        for s in schemes
    ]


@router.get("/schemes/{scheme_id}/nav")
async def get_scheme_nav(
    scheme_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    from_date: date | None = Query(None, alias="from"),
    to_date: date | None = Query(None, alias="to"),
):
    """Get NAV history for a specific scheme (Direct/Regular/IDCW variant)."""
    nav_repo = NAVRepository(db)
    records = await nav_repo.get_nav_by_scheme_id(scheme_id, from_date, to_date)
    return [
        {
            "nav_date": r.nav_date.isoformat(),
            "nav_value": r.nav_value,
        }
        for r in records
    ]


@router.post("/nav/import-scheme/{scheme_id}")
async def import_scheme_nav(scheme_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    """Import NAV history for a specific scheme from MFAPI."""
    try:
        result = await nav_import_service.import_scheme_navs(str(scheme_id), db)
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Import failed: {str(e)}")
