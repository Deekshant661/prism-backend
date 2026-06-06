"""
Seed script — inserts 15 real Indian mutual funds into the database.

Usage:
    python scripts/seed_real_funds.py

Fund records only (no NAV data). NAV data comes from MFAPI import.
Skips funds that already exist (matched by name).
"""

import asyncio
import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select
from app.database import async_session
from app.models.fund import Fund
from app.models.enums import FundCategory

REAL_FUNDS = [
    # Large Cap
    {"name": "HDFC Top 100 Fund", "category": FundCategory.LARGE_CAP, "amc": "HDFC"},
    {"name": "ICICI Prudential Bluechip Fund", "category": FundCategory.LARGE_CAP, "amc": "ICICI Prudential"},
    {"name": "SBI Bluechip Fund", "category": FundCategory.LARGE_CAP, "amc": "SBI"},

    # Flexi Cap
    {"name": "Parag Parikh Flexi Cap Fund", "category": FundCategory.FLEXI_CAP, "amc": "PPFAS"},
    {"name": "HDFC Flexi Cap Fund", "category": FundCategory.FLEXI_CAP, "amc": "HDFC"},
    {"name": "Quant Flexi Cap Fund", "category": FundCategory.FLEXI_CAP, "amc": "Quant"},

    # Mid Cap
    {"name": "HDFC Mid-Cap Opportunities Fund", "category": FundCategory.MID_CAP, "amc": "HDFC"},
    {"name": "Quant Mid Cap Fund", "category": FundCategory.MID_CAP, "amc": "Quant"},
    {"name": "Kotak Emerging Equity Fund", "category": FundCategory.MID_CAP, "amc": "Kotak"},

    # Small Cap
    {"name": "Nippon India Small Cap Fund", "category": FundCategory.SMALL_CAP, "amc": "Nippon"},
    {"name": "SBI Small Cap Fund", "category": FundCategory.SMALL_CAP, "amc": "SBI"},
    {"name": "Quant Small Cap Fund", "category": FundCategory.SMALL_CAP, "amc": "Quant"},

    # Index
    {"name": "UTI Nifty 50 Index Fund", "category": FundCategory.INDEX, "amc": "UTI"},
    {"name": "HDFC Index Fund Nifty 50 Plan", "category": FundCategory.INDEX, "amc": "HDFC"},

    # Balanced Advantage
    {"name": "HDFC Balanced Advantage Fund", "category": FundCategory.BALANCED_ADVANTAGE, "amc": "HDFC"},
]


async def seed():
    async with async_session() as session:
        try:
            inserted = 0
            skipped = 0

            for fund_data in REAL_FUNDS:
                # Check if fund already exists
                result = await session.execute(
                    select(Fund).where(Fund.name == fund_data["name"])
                )
                existing = result.scalar_one_or_none()

                if existing:
                    print(f"  SKIP: {fund_data['name']} (already exists)")
                    skipped += 1
                    continue

                fund = Fund(
                    name=fund_data["name"],
                    category=fund_data["category"],
                    amc=fund_data["amc"],
                )
                session.add(fund)
                print(f"  ADD:  {fund_data['name']} ({fund_data['category'].value})")
                inserted += 1

            await session.commit()
            print(f"\nDone: {inserted} inserted, {skipped} skipped")

        except Exception as e:
            await session.rollback()
            print(f"\nError: {e}")
            raise


if __name__ == "__main__":
    print("Seeding 15 real mutual funds...\n")
    asyncio.run(seed())
