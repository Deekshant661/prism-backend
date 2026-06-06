from datetime import datetime
from typing import Optional

from pydantic import BaseModel

from app.models.enums import DataSufficiency


class MetricsResponse(BaseModel):
    """Full metrics response for a fund."""
    fund_id: str
    one_month_return: Optional[float] = None
    three_month_return: Optional[float] = None
    six_month_return: Optional[float] = None
    one_year_return: Optional[float] = None
    three_year_cagr: Optional[float] = None
    five_year_cagr: Optional[float] = None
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
    data_sufficiency: Optional[str] = None
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}
