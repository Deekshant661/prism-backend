import uuid
from datetime import date
from typing import Sequence

from sqlalchemy import select, delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.nav_history import NAVHistory


class NAVRepository:
    """Data access layer for NAV history records."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def bulk_upsert(
        self, fund_id: uuid.UUID, records: list[dict]
    ) -> dict[str, int]:
        """
        Upsert NAV records using PostgreSQL ON CONFLICT.
        Each record: {"nav_date": date, "nav_value": float}
        Returns: {"inserted": N, "updated": N}
        """
        if not records:
            return {"inserted": 0, "updated": 0}

        inserted = 0
        updated = 0

        for record in records:
            stmt = insert(NAVHistory).values(
                id=uuid.uuid4(),
                fund_id=fund_id,
                nav_date=record["nav_date"],
                nav_value=record["nav_value"],
            )
            stmt = stmt.on_conflict_do_update(
                constraint="uq_fund_nav_date",
                set_={"nav_value": stmt.excluded.nav_value},
            )
            # Check if the row existed
            existing = await self.db.execute(
                select(NAVHistory).where(
                    NAVHistory.fund_id == fund_id,
                    NAVHistory.nav_date == record["nav_date"],
                )
            )
            if existing.scalar_one_or_none() is not None:
                updated += 1
            else:
                inserted += 1

            await self.db.execute(stmt)

        await self.db.flush()
        return {"inserted": inserted, "updated": updated}

    async def get_nav_history(
        self,
        fund_id: uuid.UUID,
        from_date: date | None = None,
        to_date: date | None = None,
    ) -> Sequence[NAVHistory]:
        """Get NAV history for a fund, optionally filtered by date range."""
        query = select(NAVHistory).where(NAVHistory.fund_id == fund_id)
        if from_date:
            query = query.where(NAVHistory.nav_date >= from_date)
        if to_date:
            query = query.where(NAVHistory.nav_date <= to_date)
        query = query.order_by(NAVHistory.nav_date)
        result = await self.db.execute(query)
        return result.scalars().all()

    async def get_all_nav_for_category_funds(
        self, fund_ids: list[uuid.UUID]
    ) -> Sequence[NAVHistory]:
        """Get all NAV records for a list of fund IDs (for category-level calculations)."""
        result = await self.db.execute(
            select(NAVHistory)
            .where(NAVHistory.fund_id.in_(fund_ids))
            .order_by(NAVHistory.fund_id, NAVHistory.nav_date)
        )
        return result.scalars().all()

    async def get_latest_nav(self, fund_id: uuid.UUID) -> NAVHistory | None:
        result = await self.db.execute(
            select(NAVHistory)
            .where(NAVHistory.fund_id == fund_id)
            .order_by(NAVHistory.nav_date.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def delete_all_for_fund(self, fund_id: uuid.UUID) -> int:
        result = await self.db.execute(
            delete(NAVHistory).where(NAVHistory.fund_id == fund_id)
        )
        return result.rowcount

    async def get_nav_by_scheme_id(
        self,
        scheme_id: uuid.UUID,
        from_date: date | None = None,
        to_date: date | None = None,
    ) -> Sequence[NAVHistory]:
        """Get NAV history for a specific scheme, optionally filtered by date range."""
        query = select(NAVHistory).where(NAVHistory.scheme_id == scheme_id)
        if from_date:
            query = query.where(NAVHistory.nav_date >= from_date)
        if to_date:
            query = query.where(NAVHistory.nav_date <= to_date)
        query = query.order_by(NAVHistory.nav_date)
        result = await self.db.execute(query)
        return result.scalars().all()

