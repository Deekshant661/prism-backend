import uuid
from datetime import date

from sqlalchemy import Date, Float, ForeignKey, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class NAVHistory(Base):
    """Daily NAV (Net Asset Value) history for a fund."""

    __tablename__ = "nav_history"
    __table_args__ = (
        UniqueConstraint("fund_id", "nav_date", name="uq_fund_nav_date"),
        UniqueConstraint("scheme_id", "nav_date", name="uq_nav_scheme_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    fund_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("funds.id", ondelete="CASCADE"), nullable=False, index=True
    )
    scheme_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schemes.id", ondelete="SET NULL"), nullable=True, index=True
    )
    nav_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    nav_value: Mapped[float] = mapped_column(Float, nullable=False)

    # Relationships
    fund = relationship("Fund", back_populates="nav_history")
    scheme = relationship("Scheme")

    def __repr__(self) -> str:
        return f"<NAVHistory(fund_id={self.fund_id}, date={self.nav_date}, nav={self.nav_value})>"
