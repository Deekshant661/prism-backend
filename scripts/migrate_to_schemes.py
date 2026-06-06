"""
Data migration script: Populates the schemes table from existing fund.scheme_code values,
then links all nav_history records to their corresponding scheme.

Run AFTER: alembic upgrade head
Run ONCE: This is a one-time migration.

Usage:
    python scripts/migrate_to_schemes.py
"""

import asyncio
import logging
import sys
import uuid
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import select, update, func, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session
from app.models.fund import Fund
from app.models.nav_history import NAVHistory
from app.models.scheme import Scheme

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


async def migrate():
    """Main migration logic."""
    async with async_session() as db:
        try:
            # Get all funds with a scheme_code
            result = await db.execute(
                select(Fund).where(
                    Fund.is_deleted == False,  # noqa: E712
                    Fund.scheme_code.isnot(None),
                )
            )
            funds = result.scalars().all()

            logger.info(f"Found {len(funds)} funds with scheme_code to migrate")

            migrated = 0
            skipped = 0
            errors = []

            for fund in funds:
                try:
                    # Check if scheme already exists for this fund
                    existing = await db.execute(
                        select(Scheme).where(
                            Scheme.fund_id == fund.id,
                            Scheme.is_primary == True,  # noqa: E712
                        )
                    )
                    if existing.scalar_one_or_none() is not None:
                        logger.info(f"  SKIP: {fund.name} — primary scheme already exists")
                        skipped += 1
                        continue

                    # Also check by scheme_code to avoid unique constraint violation
                    existing_code = await db.execute(
                        select(Scheme).where(Scheme.scheme_code == fund.scheme_code)
                    )
                    if existing_code.scalar_one_or_none() is not None:
                        logger.info(f"  SKIP: {fund.name} — scheme_code {fund.scheme_code} already exists")
                        skipped += 1
                        continue

                    # Create the primary scheme record
                    scheme = Scheme(
                        id=uuid.uuid4(),
                        fund_id=fund.id,
                        scheme_code=fund.scheme_code,
                        plan_type="DIRECT",
                        option_type="GROWTH",
                        expense_ratio=fund.expense_ratio,
                        is_primary=True,
                    )
                    db.add(scheme)
                    await db.flush()

                    # Count nav_history records for this fund BEFORE update
                    count_before = await db.execute(
                        select(func.count(NAVHistory.id)).where(NAVHistory.fund_id == fund.id)
                    )
                    nav_count = count_before.scalar_one()

                    # Update all nav_history records for this fund
                    await db.execute(
                        update(NAVHistory)
                        .where(NAVHistory.fund_id == fund.id)
                        .values(scheme_id=scheme.id)
                    )

                    # Verify: count by scheme_id should match
                    count_after = await db.execute(
                        select(func.count(NAVHistory.id)).where(NAVHistory.scheme_id == scheme.id)
                    )
                    scheme_nav_count = count_after.scalar_one()

                    if nav_count != scheme_nav_count:
                        logger.error(
                            f"  MISMATCH: {fund.name} — fund_id count={nav_count}, "
                            f"scheme_id count={scheme_nav_count}"
                        )
                        errors.append(fund.name)
                    else:
                        logger.info(
                            f"  OK: {fund.name} — scheme {scheme.scheme_code}, "
                            f"{scheme_nav_count} NAV records linked"
                        )
                        migrated += 1

                except Exception as e:
                    logger.error(f"  ERROR: {fund.name} — {e}")
                    errors.append(f"{fund.name}: {str(e)}")

            await db.commit()

            # Verification queries
            logger.info("\n--- VERIFICATION ---")

            # 1. Check for NULL scheme_ids
            null_count = await db.execute(
                text("SELECT COUNT(*) FROM nav_history WHERE scheme_id IS NULL")
            )
            null_val = null_count.scalar_one()
            logger.info(f"NAV records with NULL scheme_id: {null_val}")
            if null_val > 0:
                logger.warning(f"  ⚠ {null_val} records still have no scheme_id!")

            # 2. Check every fund has exactly 1 primary scheme
            bad_funds = await db.execute(
                text("""
                    SELECT f.name, COUNT(s.id) as scheme_count
                    FROM funds f
                    LEFT JOIN schemes s ON s.fund_id = f.id AND s.is_primary = true
                    WHERE f.is_deleted = false AND f.scheme_code IS NOT NULL
                    GROUP BY f.id, f.name
                    HAVING COUNT(s.id) != 1
                """)
            )
            bad_rows = bad_funds.all()
            if bad_rows:
                logger.warning(f"  ⚠ {len(bad_rows)} funds don't have exactly 1 primary scheme:")
                for row in bad_rows:
                    logger.warning(f"    {row[0]}: {row[1]} primary schemes")
            else:
                logger.info("All funds have exactly 1 primary scheme ✓")

            # Summary
            logger.info(f"\n--- SUMMARY ---")
            logger.info(f"Migrated: {migrated}")
            logger.info(f"Skipped (already existed): {skipped}")
            logger.info(f"Errors: {len(errors)}")
            if errors:
                for e in errors:
                    logger.error(f"  {e}")

        except Exception as e:
            await db.rollback()
            logger.error(f"Migration failed: {e}")
            raise


if __name__ == "__main__":
    asyncio.run(migrate())
