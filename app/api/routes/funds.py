"""Fund CRUD endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.fund import Fund
from app.models.enums import FundCategory
from app.repositories.fund_repo import FundRepository
from app.schemas.fund_schema import (
    FundCreate,
    FundUpdate,
    FundResponse,
    FundDetailResponse,
    MetricsSummary,
    HoldingResponse,
    SectorAllocationResponse,
    SchemeResponse,
    HoldingsOverlapRequest,
    HoldingsOverlapResponse,
    CommonHolding,
    FundHoldingEntry,
)

router = APIRouter()


def _build_metrics_summary(metrics) -> MetricsSummary:
    """Build a MetricsSummary from a FundMetrics ORM object."""
    return MetricsSummary(
        one_month_return=metrics.one_month_return,
        three_month_return=metrics.three_month_return,
        six_month_return=metrics.six_month_return,
        one_year_return=metrics.one_year_return,
        three_year_cagr=metrics.three_year_cagr,
        five_year_cagr=metrics.five_year_cagr,
        ten_year_cagr=metrics.ten_year_cagr,
        consistency_score=metrics.consistency_score,
        downside_protection_score=metrics.downside_protection_score,
        max_drawdown=metrics.max_drawdown,
        sharpe_ratio=metrics.sharpe_ratio,
        sortino_ratio=metrics.sortino_ratio,
        annualised_volatility=metrics.annualised_volatility,
        rolling_1y_min=metrics.rolling_1y_min,
        rolling_1y_max=metrics.rolling_1y_max,
        rolling_1y_mean=metrics.rolling_1y_mean,
        rolling_1y_std=metrics.rolling_1y_std,
        composite_score=metrics.composite_score,
        rank_within_category=metrics.rank_within_category,
        one_year_rank=metrics.one_year_rank,
        five_year_rank=metrics.five_year_rank,
        ten_year_rank=metrics.ten_year_rank,
        fund_age_days=metrics.fund_age_days,
        fund_age_years=metrics.fund_age_years,
        ranking_eligible=metrics.ranking_eligible,
        ineligibility_reason=metrics.ineligibility_reason,
        data_sufficiency=metrics.data_sufficiency.value if metrics.data_sufficiency else None,
    )


@router.get("/funds", response_model=list[FundResponse])
async def list_funds(db: AsyncSession = Depends(get_db)):
    """List all funds with latest metrics summary."""
    repo = FundRepository(db)
    funds = await repo.list_all()

    results = []
    for fund in funds:
        metrics_summary = None
        if fund.metrics:
            metrics_summary = _build_metrics_summary(fund.metrics)

        results.append(FundResponse(
            id=fund.id,
            name=fund.name,
            category=fund.category,
            amc=fund.amc,
            fund_manager=fund.fund_manager,
            expense_ratio=fund.expense_ratio,
            aum_cr=fund.aum_cr,
            inception_date=fund.inception_date,
            benchmark_index=fund.benchmark_index,
            created_at=fund.created_at,
            updated_at=fund.updated_at,
            metrics=metrics_summary,
        ))

    return results


@router.post("/funds", response_model=FundResponse, status_code=status.HTTP_201_CREATED)
async def create_fund(
    fund_data: FundCreate,
    db: AsyncSession = Depends(get_db),
):
    """Create a new fund."""
    repo = FundRepository(db)

    fund = Fund(
        name=fund_data.name,
        category=fund_data.category,
        amc=fund_data.amc,
        fund_manager=fund_data.fund_manager,
        expense_ratio=fund_data.expense_ratio,
        aum_cr=fund_data.aum_cr,
        inception_date=fund_data.inception_date,
        benchmark_index=fund_data.benchmark_index,
    )

    fund = await repo.create(fund)
    return FundResponse(
        id=fund.id,
        name=fund.name,
        category=fund.category,
        amc=fund.amc,
        fund_manager=fund.fund_manager,
        expense_ratio=fund.expense_ratio,
        aum_cr=fund.aum_cr,
        inception_date=fund.inception_date,
        benchmark_index=fund.benchmark_index,
        created_at=fund.created_at,
        updated_at=fund.updated_at,
        metrics=None,
    )


@router.get("/funds/{fund_id}", response_model=FundDetailResponse)
async def get_fund(fund_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    """Get fund detail with metrics, holdings, and sector allocations."""
    repo = FundRepository(db)
    fund = await repo.get_by_id(fund_id)

    if fund is None:
        raise HTTPException(status_code=404, detail="Fund not found")

    metrics_summary = None
    if fund.metrics:
        metrics_summary = _build_metrics_summary(fund.metrics)

    holdings = [
        HoldingResponse(
            id=h.id,
            company_name=h.company_name,
            allocation_pct=h.allocation_pct,
            factsheet_date=h.factsheet_date,
        )
        for h in (fund.holdings or [])
    ]

    sectors = [
        SectorAllocationResponse(
            id=s.id,
            sector_name=s.sector_name,
            allocation_pct=s.allocation_pct,
            factsheet_date=s.factsheet_date,
        )
        for s in (fund.sector_allocations or [])
    ]

    schemes = [
        SchemeResponse(
            scheme_id=s.id,
            scheme_code=s.scheme_code,
            plan_type=s.plan_type,
            option_type=s.option_type,
            expense_ratio=s.expense_ratio,
            is_primary=s.is_primary,
        )
        for s in (fund.schemes or [])
    ]

    return FundDetailResponse(
        id=fund.id,
        name=fund.name,
        category=fund.category,
        amc=fund.amc,
        fund_manager=fund.fund_manager,
        expense_ratio=fund.expense_ratio,
        aum_cr=fund.aum_cr,
        inception_date=fund.inception_date,
        benchmark_index=fund.benchmark_index,
        created_at=fund.created_at,
        updated_at=fund.updated_at,
        metrics=metrics_summary,
        holdings=holdings,
        sector_allocations=sectors,
        schemes=schemes,
    )


@router.put("/funds/{fund_id}", response_model=FundResponse)
async def update_fund(
    fund_id: uuid.UUID,
    fund_data: FundUpdate,
    db: AsyncSession = Depends(get_db),
):
    """Update fund metadata."""
    repo = FundRepository(db)

    update_dict = fund_data.model_dump(exclude_unset=True)
    if not update_dict:
        raise HTTPException(status_code=400, detail="No fields to update")

    fund = await repo.update(fund_id, **update_dict)
    if fund is None:
        raise HTTPException(status_code=404, detail="Fund not found")

    return FundResponse(
        id=fund.id,
        name=fund.name,
        category=fund.category,
        amc=fund.amc,
        fund_manager=fund.fund_manager,
        expense_ratio=fund.expense_ratio,
        aum_cr=fund.aum_cr,
        inception_date=fund.inception_date,
        benchmark_index=fund.benchmark_index,
        created_at=fund.created_at,
        updated_at=fund.updated_at,
        metrics=None,
    )


@router.delete("/funds/{fund_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_fund(fund_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    """Soft-delete a fund."""
    repo = FundRepository(db)
    deleted = await repo.soft_delete(fund_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Fund not found")


@router.post("/funds/holdings-overlap", response_model=HoldingsOverlapResponse)
async def get_holdings_overlap(
    request: HoldingsOverlapRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Calculate holdings overlap across 2–4 funds.
    Returns overlap percentage, common holdings, and unique holdings per fund.
    """
    repo = FundRepository(db)

    # Fetch all funds with holdings
    funds_data = []
    for fund_id in request.fund_ids:
        fund = await repo.get_by_id(fund_id)
        if fund is None:
            raise HTTPException(status_code=404, detail=f"Fund {fund_id} not found")
        funds_data.append(fund)

    # Build holdings map: company_name -> list of (fund_id, fund_name, allocation)
    company_map: dict[str, list[dict]] = {}
    fund_companies: dict[str, set[str]] = {}

    for fund in funds_data:
        fid = str(fund.id)
        fund_companies[fid] = set()
        for holding in (fund.holdings or []):
            company_key = holding.company_name.strip().lower()
            fund_companies[fid].add(company_key)
            if company_key not in company_map:
                company_map[company_key] = []
            company_map[company_key].append({
                "fund_id": fid,
                "fund_name": fund.name,
                "allocation_pct": holding.allocation_pct,
                "company_name_display": holding.company_name,
            })

    # Calculate overlap
    all_unique_companies = set(company_map.keys())
    common_companies = {k for k, v in company_map.items() if len(v) >= 2}
    overlap_pct = (len(common_companies) / len(all_unique_companies) * 100) if all_unique_companies else 0.0

    # Build common holdings response
    common_holdings = []
    for company_key in sorted(common_companies):
        entries = company_map[company_key]
        display_name = entries[0]["company_name_display"]
        common_holdings.append(CommonHolding(
            company_name=display_name,
            funds=[
                FundHoldingEntry(
                    fund_id=e["fund_id"],
                    fund_name=e["fund_name"],
                    allocation_pct=e["allocation_pct"],
                )
                for e in entries
            ],
        ))

    # Sort by number of funds holding it (descending)
    common_holdings.sort(key=lambda x: len(x.funds), reverse=True)

    # Build unique-to-each
    unique_to_each: dict[str, list[str]] = {}
    for fund in funds_data:
        fid = str(fund.id)
        unique = fund_companies[fid] - common_companies
        unique_to_each[fid] = sorted([
            company_map[c][0]["company_name_display"]
            for c in unique
            if c in company_map
        ])

    return HoldingsOverlapResponse(
        overlap_pct=round(overlap_pct, 1),
        common_holdings=common_holdings,
        unique_to_each=unique_to_each,
    )
