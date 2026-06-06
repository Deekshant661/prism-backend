import uuid
from datetime import date

from sqlalchemy import Date, Float, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Holding(Base):
    """Top holdings extracted from fund factsheets."""

    __tablename__ = "holdings"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    fund_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("funds.id", ondelete="CASCADE"), nullable=False, index=True
    )
    company_name: Mapped[str] = mapped_column(String(255), nullable=False)
    allocation_pct: Mapped[float] = mapped_column(Float, nullable=False)
    factsheet_date: Mapped[date] = mapped_column(Date, nullable=False)

    # Relationships
    fund = relationship("Fund", back_populates="holdings")

    def __repr__(self) -> str:
        return f"<Holding(fund_id={self.fund_id}, company='{self.company_name}', pct={self.allocation_pct})>"
