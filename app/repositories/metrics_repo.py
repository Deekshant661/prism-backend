import uuid
from typing import Sequence

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.fund_metrics import FundMetrics
from app.models.fund import Fund
from app.models.enums import FundCategory


class MetricsRepository:
    """Data access layer for fund metrics."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def upsert(self, metrics_data: dict) -> FundMetrics:
        """Insert or update metrics for a fund (fund_id is the PK)."""
        stmt = insert(FundMetrics).values(**metrics_data)
        stmt = stmt.on_conflict_do_update(
            index_elements=["fund_id"],
            set_={k: v for k, v in metrics_data.items() if k != "fund_id"},
        )
        await self.db.execute(stmt)
        await self.db.flush()

        # Fetch and return the upserted record
        result = await self.db.execute(
            select(FundMetrics).where(
                FundMetrics.fund_id == metrics_data["fund_id"]
            )
        )
        return result.scalar_one()

    async def get_by_fund_id(self, fund_id: uuid.UUID) -> FundMetrics | None:
        result = await self.db.execute(
            select(FundMetrics).where(FundMetrics.fund_id == fund_id)
        )
        return result.scalar_one_or_none()

    async def get_all_by_category(self, category: FundCategory) -> Sequence[FundMetrics]:
        """Get all metrics for funds in a category."""
        result = await self.db.execute(
            select(FundMetrics)
            .join(Fund, Fund.id == FundMetrics.fund_id)
            .where(Fund.category == category, Fund.is_deleted == False)  # noqa: E712
            .order_by(FundMetrics.composite_score.desc().nullslast())
        )
        return result.scalars().all()

    async def get_ranked_by_category(
        self,
        category: FundCategory,
        sort_by: str = "composite_score",
        order: str = "desc",
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[Sequence[FundMetrics], int]:
        """
        Get ranked metrics for a category with sorting, pagination.
        Only returns ranking-eligible funds.
        Returns (metrics_list, total_count).
        """
        # Base filter: active funds, eligible only
        base_filter = [
            Fund.category == category,
            Fund.is_deleted == False,  # noqa: E712
            FundMetrics.ranking_eligible == True,  # noqa: E712
        ]

        base_query = (
            select(FundMetrics)
            .join(Fund, Fund.id == FundMetrics.fund_id)
            .where(*base_filter)
        )

        # Determine sort column
        sort_column_map = {
            "composite_score": FundMetrics.composite_score,
            "score": FundMetrics.composite_score,
            "1y": FundMetrics.one_year_return,
            "3y": FundMetrics.three_year_cagr,
            "5y": FundMetrics.five_year_cagr,
            "10y": FundMetrics.ten_year_cagr,
            "consistency": FundMetrics.consistency_score,
        }
        sort_col = sort_column_map.get(sort_by, FundMetrics.composite_score)

        if order == "asc":
            base_query = base_query.order_by(sort_col.asc().nullslast())
        else:
            base_query = base_query.order_by(sort_col.desc().nullslast())

        # Count total eligible
        from sqlalchemy import func
        count_query = (
            select(func.count())
            .select_from(FundMetrics)
            .join(Fund, Fund.id == FundMetrics.fund_id)
            .where(*base_filter)
        )
        count_result = await self.db.execute(count_query)
        total = count_result.scalar()

        # Paginate
        paginated_query = base_query.offset(offset).limit(limit)
        result = await self.db.execute(paginated_query)

        return result.scalars().all(), total

    async def update_ranks(self, category: FundCategory) -> None:
        """Update rank_within_category for eligible funds in a category. Ineligible get NULL."""
        # Rank eligible funds by composite_score DESC
        eligible_result = await self.db.execute(
            select(FundMetrics)
            .join(Fund, Fund.id == FundMetrics.fund_id)
            .where(
                Fund.category == category,
                Fund.is_deleted == False,  # noqa: E712
                FundMetrics.ranking_eligible == True,  # noqa: E712
            )
            .order_by(FundMetrics.composite_score.desc().nullslast())
        )
        for rank, metrics in enumerate(eligible_result.scalars().all(), start=1):
            metrics.rank_within_category = rank

        # Set NULL rank for ineligible funds
        ineligible_result = await self.db.execute(
            select(FundMetrics)
            .join(Fund, Fund.id == FundMetrics.fund_id)
            .where(
                Fund.category == category,
                Fund.is_deleted == False,  # noqa: E712
                FundMetrics.ranking_eligible == False,  # noqa: E712
            )
        )
        for metrics in ineligible_result.scalars().all():
            metrics.rank_within_category = None
            metrics.one_year_rank = None
            metrics.five_year_rank = None
            metrics.ten_year_rank = None

        await self.db.flush()

    async def update_return_ranks(self, category: FundCategory) -> None:
        """
        Assign one_year_rank, five_year_rank, ten_year_rank among eligible
        funds within the same category. NULL values rank last.
        """
        # Fetch all eligible metrics for this category
        result = await self.db.execute(
            select(FundMetrics)
            .join(Fund, Fund.id == FundMetrics.fund_id)
            .where(
                Fund.category == category,
                Fund.is_deleted == False,  # noqa: E712
                FundMetrics.ranking_eligible == True,  # noqa: E712
            )
        )
        eligible = list(result.scalars().all())

        if not eligible:
            return

        # 1Y rank
        sorted_1y = sorted(
            eligible,
            key=lambda m: m.one_year_return if m.one_year_return is not None else -float("inf"),
            reverse=True,
        )
        for rank, m in enumerate(sorted_1y, 1):
            m.one_year_rank = rank if m.one_year_return is not None else None

        # 5Y rank
        sorted_5y = sorted(
            eligible,
            key=lambda m: m.five_year_cagr if m.five_year_cagr is not None else -float("inf"),
            reverse=True,
        )
        for rank, m in enumerate(sorted_5y, 1):
            m.five_year_rank = rank if m.five_year_cagr is not None else None

        # 10Y rank
        sorted_10y = sorted(
            eligible,
            key=lambda m: m.ten_year_cagr if m.ten_year_cagr is not None else -float("inf"),
            reverse=True,
        )
        for rank, m in enumerate(sorted_10y, 1):
            m.ten_year_rank = rank if m.ten_year_cagr is not None else None

        await self.db.flush()
