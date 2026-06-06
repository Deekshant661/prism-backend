"""
Fix script — adds BALANCED_ADVANTAGE to the PostgreSQL enum and updates
HDFC Balanced Advantage Fund from FLEXI_CAP to BALANCED_ADVANTAGE.

Usage:
    python scripts/fix_balanced_advantage.py
"""

import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text
from app.database import async_session


async def fix():
    async with async_session() as session:
        try:
            # Step 1: Add BALANCED_ADVANTAGE to PostgreSQL enum if not exists
            # Check if value already exists
            result = await session.execute(
                text("SELECT EXISTS(SELECT 1 FROM pg_enum WHERE enumlabel = 'BALANCED_ADVANTAGE')")
            )
            exists = result.scalar()

            if not exists:
                await session.execute(
                    text("ALTER TYPE fund_category ADD VALUE IF NOT EXISTS 'BALANCED_ADVANTAGE'")
                )
                await session.commit()  # enum changes must commit separately
                print("  ADD:  BALANCED_ADVANTAGE added to fund_category enum")
            else:
                print("  SKIP: BALANCED_ADVANTAGE already in enum")

            # Step 2: Update HDFC Balanced Advantage Fund
            result = await session.execute(
                text("UPDATE funds SET category = 'BALANCED_ADVANTAGE' WHERE name = 'HDFC Balanced Advantage Fund' AND category != 'BALANCED_ADVANTAGE' RETURNING name")
            )
            updated = result.fetchall()
            if updated:
                print(f"  FIX:  Updated HDFC Balanced Advantage Fund -> BALANCED_ADVANTAGE")
            else:
                print("  SKIP: HDFC Balanced Advantage Fund already correct or not found")

            await session.commit()
            print("\nDone!")

        except Exception as e:
            await session.rollback()
            print(f"\nError: {e}")
            raise


if __name__ == "__main__":
    print("Fixing BALANCED_ADVANTAGE category...\n")
    asyncio.run(fix())
