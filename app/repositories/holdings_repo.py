import uuid
from datetime import date
from typing import Sequence

from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.holdings import Holding


class HoldingsRepository:
    """Data access layer for fund holdings."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def replace_holdings(
        self,
        fund_id: uuid.UUID,
        factsheet_date: date,
        holdings: list[dict],
    ) -> list[Holding]:
        """Delete existing holdings for fund+date, then insert new ones."""
        # Delete old holdings for this fund and date
        await self.db.execute(
            delete(Holding).where(
                Holding.fund_id == fund_id,
                Holding.factsheet_date == factsheet_date,
            )
        )

        # Insert new holdings
        new_holdings = []
        for h in holdings:
            holding = Holding(
                fund_id=fund_id,
                company_name=h["company_name"],
                allocation_pct=h["allocation_pct"],
                factsheet_date=factsheet_date,
            )
            self.db.add(holding)
            new_holdings.append(holding)

        await self.db.flush()
        return new_holdings

    async def get_by_fund_id(
        self, fund_id: uuid.UUID, factsheet_date: date | None = None
    ) -> Sequence[Holding]:
        query = select(Holding).where(Holding.fund_id == fund_id)
        if factsheet_date:
            query = query.where(Holding.factsheet_date == factsheet_date)
        query = query.order_by(Holding.allocation_pct.desc())
        result = await self.db.execute(query)
        return result.scalars().all()
