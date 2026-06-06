import uuid
from datetime import date
from typing import Sequence

from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.sector_allocation import SectorAllocation


class SectorRepository:
    """Data access layer for sector allocations."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def replace_sectors(
        self,
        fund_id: uuid.UUID,
        factsheet_date: date,
        sectors: list[dict],
    ) -> list[SectorAllocation]:
        """Delete existing sectors for fund+date, then insert new ones."""
        await self.db.execute(
            delete(SectorAllocation).where(
                SectorAllocation.fund_id == fund_id,
                SectorAllocation.factsheet_date == factsheet_date,
            )
        )

        new_sectors = []
        for s in sectors:
            sector = SectorAllocation(
                fund_id=fund_id,
                sector_name=s["sector_name"],
                allocation_pct=s["allocation_pct"],
                factsheet_date=factsheet_date,
            )
            self.db.add(sector)
            new_sectors.append(sector)

        await self.db.flush()
        return new_sectors

    async def get_by_fund_id(
        self, fund_id: uuid.UUID, factsheet_date: date | None = None
    ) -> Sequence[SectorAllocation]:
        query = select(SectorAllocation).where(SectorAllocation.fund_id == fund_id)
        if factsheet_date:
            query = query.where(SectorAllocation.factsheet_date == factsheet_date)
        query = query.order_by(SectorAllocation.allocation_pct.desc())
        result = await self.db.execute(query)
        return result.scalars().all()
