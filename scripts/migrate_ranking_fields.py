"""
Migration: Add ranking eligibility, fund age, 10Y CAGR, and return-based ranks to fund_metrics.

Usage:
    python scripts/migrate_ranking_fields.py
"""

import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text
from app.database import async_session


COLUMNS = [
    ("ten_year_cagr",         "FLOAT"),
    ("one_year_rank",         "INTEGER"),
    ("five_year_rank",        "INTEGER"),
    ("ten_year_rank",         "INTEGER"),
    ("fund_age_days",         "INTEGER"),
    ("fund_age_years",        "FLOAT"),
    ("ranking_eligible",      "BOOLEAN DEFAULT FALSE"),
    ("ineligibility_reason",  "VARCHAR(200)"),
]


async def migrate():
    async with async_session() as session:
        for col_name, col_type in COLUMNS:
            try:
                await session.execute(
                    text(f"ALTER TABLE fund_metrics ADD COLUMN {col_name} {col_type}")
                )
                print(f"  ADD:  {col_name} ({col_type})")
            except Exception as e:
                if "already exists" in str(e).lower() or "duplicate column" in str(e).lower():
                    print(f"  SKIP: {col_name} (already exists)")
                    await session.rollback()
                    # Re-enter transaction
                    async with async_session() as session2:
                        session = session2
                else:
                    raise
        await session.commit()
        print("\nMigration complete!")


if __name__ == "__main__":
    print("Adding new columns to fund_metrics...\n")
    asyncio.run(migrate())
