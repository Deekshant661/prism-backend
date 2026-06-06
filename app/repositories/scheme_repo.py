import uuid
from typing import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.scheme import Scheme


class SchemeRepository:
    """Data access layer for Scheme records."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(self, scheme: Scheme) -> Scheme:
        """Insert a scheme. Caller should handle unique constraint violations."""
        self.db.add(scheme)
        await self.db.flush()
        await self.db.refresh(scheme)
        return scheme

    async def get_by_id(self, scheme_id: uuid.UUID) -> Scheme | None:
        result = await self.db.execute(
            select(Scheme).where(Scheme.id == scheme_id)
        )
        return result.scalar_one_or_none()

    async def get_primary_scheme(self, fund_id: uuid.UUID) -> Scheme | None:
        """Get the Direct Growth (primary) scheme for a fund."""
        result = await self.db.execute(
            select(Scheme).where(
                Scheme.fund_id == fund_id,
                Scheme.is_primary == True,  # noqa: E712
            )
        )
        return result.scalar_one_or_none()

    async def get_schemes_for_fund(self, fund_id: uuid.UUID) -> Sequence[Scheme]:
        """Get all scheme variants for a fund."""
        result = await self.db.execute(
            select(Scheme)
            .where(Scheme.fund_id == fund_id)
            .order_by(Scheme.is_primary.desc(), Scheme.plan_type, Scheme.option_type)
        )
        return result.scalars().all()

    async def get_by_scheme_code(self, scheme_code: str) -> Scheme | None:
        """Lookup a scheme by its MFAPI scheme code."""
        result = await self.db.execute(
            select(Scheme).where(Scheme.scheme_code == scheme_code)
        )
        return result.scalar_one_or_none()

    async def scheme_code_exists(self, scheme_code: str) -> bool:
        """Check if a scheme code is already in the table."""
        result = await self.db.execute(
            select(Scheme.id).where(Scheme.scheme_code == scheme_code).limit(1)
        )
        return result.scalar_one_or_none() is not None

    async def get_all_with_fund(self) -> Sequence[Scheme]:
        """Get all schemes with eager-loaded fund info."""
        result = await self.db.execute(
            select(Scheme).order_by(Scheme.fund_id, Scheme.is_primary.desc())
        )
        return result.scalars().all()
