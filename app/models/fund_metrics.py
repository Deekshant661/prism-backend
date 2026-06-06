import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, Float, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.enums import DataSufficiency


class FundMetrics(Base):
    """Calculated performance metrics for a fund."""

    __tablename__ = "fund_metrics"

    fund_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("funds.id", ondelete="CASCADE"),
        primary_key=True,
    )

    # Return metrics
    one_month_return: Mapped[float | None] = mapped_column(Float, nullable=True)
    three_month_return: Mapped[float | None] = mapped_column(Float, nullable=True)
    six_month_return: Mapped[float | None] = mapped_column(Float, nullable=True)
    one_year_return: Mapped[float | None] = mapped_column(Float, nullable=True)
    three_year_cagr: Mapped[float | None] = mapped_column(Float, nullable=True)
    five_year_cagr: Mapped[float | None] = mapped_column(Float, nullable=True)
    ten_year_cagr: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Risk & quality scores
    consistency_score: Mapped[float | None] = mapped_column(Float, nullable=True)  # 0-100
    downside_protection_score: Mapped[float | None] = mapped_column(Float, nullable=True)  # 0-100
    max_drawdown: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Advanced analytics
    sharpe_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)
    sortino_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)
    annualised_volatility: Mapped[float | None] = mapped_column(Float, nullable=True)  # %
    rolling_1y_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    rolling_1y_max: Mapped[float | None] = mapped_column(Float, nullable=True)
    rolling_1y_mean: Mapped[float | None] = mapped_column(Float, nullable=True)
    rolling_1y_std: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Composite ranking
    composite_score: Mapped[float | None] = mapped_column(Float, nullable=True)  # 0-100
    rank_within_category: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Return-based sub-ranks (within category, eligible only)
    one_year_rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    five_year_rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ten_year_rank: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Fund age (from NAV history span)
    fund_age_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fund_age_years: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Ranking eligibility
    ranking_eligible: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    ineligibility_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)

    # Data quality
    data_sufficiency: Mapped[DataSufficiency] = mapped_column(
        Enum(DataSufficiency, name="data_sufficiency"),
        nullable=False,
        default=DataSufficiency.INSUFFICIENT,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # Relationships
    fund = relationship("Fund", back_populates="metrics")

    def __repr__(self) -> str:
        return f"<FundMetrics(fund_id={self.fund_id}, score={self.composite_score}, rank={self.rank_within_category})>"
