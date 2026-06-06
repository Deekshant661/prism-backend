"""
Ranking service — retrieves ranked fund lists by category.
"""

import logging
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import FundCategory
from app.repositories.fund_repo import FundRepository
from app.repositories.metrics_repo import MetricsRepository

logger = logging.getLogger(__name__)

# Derived fund type from category
CATEGORY_TO_FUND_TYPE = {
    "LARGE_CAP": "Equity",
    "MID_CAP": "Equity",
    "SMALL_CAP": "Equity",
    "FLEXI_CAP": "Equity",
    "ELSS": "Tax Saving (ELSS)",
    "INDEX": "Index",
    "DEBT": "Debt",
    "BALANCED_ADVANTAGE": "Hybrid",
}


def _format_fund_age(age_years: float | None) -> str | None:
    """Format fund age as human-readable string."""
    if age_years is None:
        return None
    if age_years < 1:
        months = int(age_years * 12)
        return f"{months} months" if months != 1 else "1 month"
    return f"{age_years:.1f} years"


async def get_rankings(
    db: AsyncSession,
    category: FundCategory | None = None,
    sort_by: str = "composite_score",
    order: str = "desc",
    limit: int = 50,
    offset: int = 0,
) -> dict:
    """
    Get ranked fund list with metrics, optionally filtered by category.
    Only returns ranking-eligible funds.
    Returns the full rankings response schema.
    """
    metrics_repo = MetricsRepository(db)
    fund_repo = FundRepository(db)

    if category:
        metrics_list, total = await metrics_repo.get_ranked_by_category(
            category=category,
            sort_by=sort_by,
            order=order,
            limit=limit,
            offset=offset,
        )
    else:
        # All categories — fetch each and combine
        all_metrics = []
        total = 0
        for cat in FundCategory:
            cat_metrics, cat_total = await metrics_repo.get_ranked_by_category(
                category=cat,
                sort_by=sort_by,
                order=order,
                limit=1000,  # Fetch all for cross-category view
                offset=0,
            )
            all_metrics.extend(cat_metrics)
            total += cat_total

        # Sort combined list
        sort_attr = {
            "composite_score": "composite_score",
            "score": "composite_score",
            "1y": "one_year_return",
            "3y": "three_year_cagr",
            "5y": "five_year_cagr",
            "10y": "ten_year_cagr",
            "consistency": "consistency_score",
        }.get(sort_by, "composite_score")

        all_metrics.sort(
            key=lambda m: getattr(m, sort_attr) or -float("inf"),
            reverse=(order == "desc"),
        )
        metrics_list = all_metrics[offset: offset + limit]

    # Build response
    funds_response = []
    for metrics in metrics_list:
        fund = await fund_repo.get_by_id(metrics.fund_id)
        if fund is None:
            continue

        cat_value = fund.category.value
        fund_type = CATEGORY_TO_FUND_TYPE.get(cat_value, cat_value)
        fund_age = _format_fund_age(metrics.fund_age_years)

        funds_response.append({
            "rank": metrics.rank_within_category,
            "overall_rank": metrics.rank_within_category,
            "fund_id": str(fund.id),
            "fund_name": fund.name,
            "amc": fund.amc,
            "category": cat_value,
            "fund_type": fund_type,
            "fund_age": fund_age,
            "expense_ratio": fund.expense_ratio,
            "aum_cr": fund.aum_cr,
            "one_year_return": metrics.one_year_return,
            "one_year_rank": metrics.one_year_rank,
            "three_year_cagr": metrics.three_year_cagr,
            "five_year_cagr": metrics.five_year_cagr,
            "five_year_rank": metrics.five_year_rank,
            "ten_year_cagr": metrics.ten_year_cagr,
            "ten_year_rank": metrics.ten_year_rank,
            "consistency_score": metrics.consistency_score,
            "downside_protection_score": metrics.downside_protection_score,
            "max_drawdown": metrics.max_drawdown,
            "sharpe_ratio": metrics.sharpe_ratio,
            "sortino_ratio": metrics.sortino_ratio,
            "annualised_volatility": metrics.annualised_volatility,
            "composite_score": metrics.composite_score,
            "ranking_eligible": metrics.ranking_eligible,
            "data_sufficiency": metrics.data_sufficiency.value if metrics.data_sufficiency else None,
        })

    return {
        "category": category.value if category else "ALL",
        "total": total,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "funds": funds_response,
    }


async def get_rankings_by_category(
    category: FundCategory,
    db: AsyncSession,
) -> dict:
    """Shortcut for single-category ranking view."""
    return await get_rankings(db=db, category=category)

