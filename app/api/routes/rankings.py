"""Rankings endpoints."""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.enums import FundCategory
from app.services import ranking_service

router = APIRouter()


@router.get("/rankings")
async def get_rankings(
    category: Optional[FundCategory] = Query(None, description="Filter by fund category"),
    sort_by: str = Query("composite_score", description="Sort by: score, 1y, 3y, 5y, 10y, consistency"),
    order: str = Query("desc", description="Sort order: asc or desc"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    """Get ranked list of funds, optionally filtered by category."""
    return await ranking_service.get_rankings(
        db=db,
        category=category,
        sort_by=sort_by,
        order=order,
        limit=limit,
        offset=offset,
    )


@router.get("/rankings/{category}")
async def get_rankings_by_category(
    category: FundCategory,
    db: AsyncSession = Depends(get_db),
):
    """Get ranked list of funds for a specific category."""
    return await ranking_service.get_rankings_by_category(category, db)
