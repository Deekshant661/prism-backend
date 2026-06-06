import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Enum, Float, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.enums import FundCategory


class Fund(Base):
    """Mutual fund master record."""

    __tablename__ = "funds"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    category: Mapped[FundCategory] = mapped_column(
        Enum(FundCategory, name="fund_category"), nullable=False, index=True
    )
    amc: Mapped[str | None] = mapped_column(String(255), nullable=True)
    fund_manager: Mapped[str | None] = mapped_column(String(255), nullable=True)
    expense_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)
    aum_cr: Mapped[float | None] = mapped_column(Float, nullable=True)
    inception_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    benchmark_index: Mapped[str | None] = mapped_column(String(255), nullable=True)
    scheme_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    # Relationships
    nav_history = relationship("NAVHistory", back_populates="fund", lazy="selectin")
    metrics = relationship("FundMetrics", back_populates="fund", uselist=False, lazy="selectin")
    holdings = relationship("Holding", back_populates="fund", lazy="selectin")
    sector_allocations = relationship("SectorAllocation", back_populates="fund", lazy="selectin")
    schemes = relationship("Scheme", back_populates="fund", lazy="selectin")

    def __repr__(self) -> str:
        return f"<Fund(id={self.id}, name='{self.name}', category={self.category})>"
