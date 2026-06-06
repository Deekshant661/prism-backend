import uuid
from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, Field

from app.models.enums import FundCategory


class FundCreate(BaseModel):
    """Schema for creating a new fund."""
    name: str = Field(..., min_length=1, max_length=255)
    category: FundCategory
    amc: Optional[str] = None
    fund_manager: Optional[str] = None
    expense_ratio: Optional[float] = Field(None, ge=0, le=10)
    aum_cr: Optional[float] = Field(None, ge=0)
    inception_date: Optional[date] = None
    benchmark_index: Optional[str] = None


class FundUpdate(BaseModel):
    """Schema for updating an existing fund."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    category: Optional[FundCategory] = None
    amc: Optional[str] = None
    fund_manager: Optional[str] = None
    expense_ratio: Optional[float] = Field(None, ge=0, le=10)
    aum_cr: Optional[float] = Field(None, ge=0)
    inception_date: Optional[date] = None
    benchmark_index: Optional[str] = None


class MetricsSummary(BaseModel):
    """Full metrics summary for fund detail and list views."""
    one_month_return: Optional[float] = None
    three_month_return: Optional[float] = None
    six_month_return: Optional[float] = None
    one_year_return: Optional[float] = None
    three_year_cagr: Optional[float] = None
    five_year_cagr: Optional[float] = None
    ten_year_cagr: Optional[float] = None
    consistency_score: Optional[float] = None
    downside_protection_score: Optional[float] = None
    max_drawdown: Optional[float] = None
    sharpe_ratio: Optional[float] = None
    sortino_ratio: Optional[float] = None
    annualised_volatility: Optional[float] = None
    rolling_1y_min: Optional[float] = None
    rolling_1y_max: Optional[float] = None
    rolling_1y_mean: Optional[float] = None
    rolling_1y_std: Optional[float] = None
    composite_score: Optional[float] = None
    rank_within_category: Optional[int] = None
    one_year_rank: Optional[int] = None
    five_year_rank: Optional[int] = None
    ten_year_rank: Optional[int] = None
    fund_age_days: Optional[int] = None
    fund_age_years: Optional[float] = None
    ranking_eligible: Optional[bool] = None
    ineligibility_reason: Optional[str] = None
    data_sufficiency: Optional[str] = None

    model_config = {"from_attributes": True}


class HoldingResponse(BaseModel):
    """Holding entry in fund detail."""
    id: uuid.UUID
    company_name: str
    allocation_pct: float
    factsheet_date: date

    model_config = {"from_attributes": True}


class SectorAllocationResponse(BaseModel):
    """Sector allocation entry in fund detail."""
    id: uuid.UUID
    sector_name: str
    allocation_pct: float
    factsheet_date: date

    model_config = {"from_attributes": True}


class SchemeResponse(BaseModel):
    """Scheme variant in fund detail."""
    scheme_id: uuid.UUID
    scheme_code: str
    plan_type: str
    option_type: str
    expense_ratio: Optional[float] = None
    is_primary: bool = False

    model_config = {"from_attributes": True}


class FundResponse(BaseModel):
    """Schema for fund in list responses (includes latest metrics summary)."""
    id: uuid.UUID
    name: str
    category: FundCategory
    amc: Optional[str] = None
    fund_manager: Optional[str] = None
    expense_ratio: Optional[float] = None
    aum_cr: Optional[float] = None
    inception_date: Optional[date] = None
    benchmark_index: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    metrics: Optional[MetricsSummary] = None

    model_config = {"from_attributes": True}


class FundDetailResponse(BaseModel):
    """Full fund detail with metrics, holdings, sector allocations, and scheme variants."""
    id: uuid.UUID
    name: str
    category: FundCategory
    amc: Optional[str] = None
    fund_manager: Optional[str] = None
    expense_ratio: Optional[float] = None
    aum_cr: Optional[float] = None
    inception_date: Optional[date] = None
    benchmark_index: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    metrics: Optional[MetricsSummary] = None
    holdings: list[HoldingResponse] = []
    sector_allocations: list[SectorAllocationResponse] = []
    schemes: list[SchemeResponse] = []

    model_config = {"from_attributes": True}


class HoldingsOverlapRequest(BaseModel):
    """Request body for holdings overlap analysis."""
    fund_ids: list[uuid.UUID] = Field(..., min_length=2, max_length=4)


class FundHoldingEntry(BaseModel):
    """A single fund's allocation for a common holding."""
    fund_id: str
    fund_name: str
    allocation_pct: float


class CommonHolding(BaseModel):
    """A holding shared across multiple funds."""
    company_name: str
    funds: list[FundHoldingEntry]


class HoldingsOverlapResponse(BaseModel):
    """Response for holdings overlap analysis."""
    overlap_pct: float
    common_holdings: list[CommonHolding]
    unique_to_each: dict[str, list[str]]
