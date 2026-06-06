from typing import Optional

from pydantic import BaseModel


class RankedFundResponse(BaseModel):
    """Single fund in a rankings response."""
    rank: Optional[int] = None
    fund_id: str
    fund_name: str
    amc: Optional[str] = None
    category: Optional[str] = None
    expense_ratio: Optional[float] = None
    aum_cr: Optional[float] = None
    one_year_return: Optional[float] = None
    three_year_cagr: Optional[float] = None
    five_year_cagr: Optional[float] = None
    consistency_score: Optional[float] = None
    downside_protection_score: Optional[float] = None
    composite_score: Optional[float] = None
    data_sufficiency: Optional[str] = None


class RankingListResponse(BaseModel):
    """Full rankings response with metadata."""
    category: str
    total: int
    generated_at: str
    funds: list[RankedFundResponse] = []
