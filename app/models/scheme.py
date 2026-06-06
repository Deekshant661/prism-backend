import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, String, func, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Scheme(Base):
    """A specific plan/option variant of a mutual fund (e.g. Direct Growth, Regular IDCW)."""

    __tablename__ = "schemes"
    __table_args__ = (
        UniqueConstraint("fund_id", "plan_type", "option_type", name="uq_scheme_fund_plan_option"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    fund_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("funds.id", ondelete="CASCADE"), nullable=False, index=True
    )
    scheme_code: Mapped[str] = mapped_column(
        String(20), nullable=False, unique=True, index=True
    )
    plan_type: Mapped[str] = mapped_column(
        String(10), nullable=False  # 'DIRECT' or 'REGULAR'
    )
    option_type: Mapped[str] = mapped_column(
        String(10), nullable=False  # 'GROWTH' or 'IDCW'
    )
    expense_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_primary: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # Relationships
    fund = relationship("Fund", back_populates="schemes")

    def __repr__(self) -> str:
        return f"<Scheme(id={self.id}, code={self.scheme_code}, {self.plan_type} {self.option_type}, primary={self.is_primary})>"
