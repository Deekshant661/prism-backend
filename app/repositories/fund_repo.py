import uuid
from typing import Sequence

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.fund import Fund
from app.models.enums import FundCategory


class FundRepository:
    """Data access layer for Fund records."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(self, fund: Fund) -> Fund:
        self.db.add(fund)
        await self.db.flush()
        await self.db.refresh(fund)
        return fund

    async def get_by_id(self, fund_id: uuid.UUID) -> Fund | None:
        result = await self.db.execute(
            select(Fund).where(Fund.id == fund_id, Fund.is_deleted == False)  # noqa: E712
        )
        return result.scalar_one_or_none()

    async def list_all(self, include_deleted: bool = False) -> Sequence[Fund]:
        query = select(Fund)
        if not include_deleted:
            query = query.where(Fund.is_deleted == False)  # noqa: E712
        query = query.order_by(Fund.name)
        result = await self.db.execute(query)
        return result.scalars().all()

    async def get_by_category(self, category: FundCategory) -> Sequence[Fund]:
        result = await self.db.execute(
            select(Fund).where(
                Fund.category == category,
                Fund.is_deleted == False,  # noqa: E712
            ).order_by(Fund.name)
        )
        return result.scalars().all()

    async def update(self, fund_id: uuid.UUID, **kwargs) -> Fund | None:
        fund = await self.get_by_id(fund_id)
        if fund is None:
            return None
        for key, value in kwargs.items():
            if hasattr(fund, key):
                setattr(fund, key, value)
        await self.db.flush()
        await self.db.refresh(fund)
        return fund

    async def soft_delete(self, fund_id: uuid.UUID) -> bool:
        result = await self.db.execute(
            update(Fund)
            .where(Fund.id == fund_id, Fund.is_deleted == False)  # noqa: E712
            .values(is_deleted=True)
        )
        return result.rowcount > 0

    async def get_all_fund_names(self) -> list[tuple[uuid.UUID, str]]:
        """Get all fund IDs and names for fuzzy matching."""
        result = await self.db.execute(
            select(Fund.id, Fund.name).where(Fund.is_deleted == False)  # noqa: E712
        )
        return list(result.all())
