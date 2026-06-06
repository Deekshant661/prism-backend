"""
Expansion seed script — adds ~43 additional real Indian mutual funds with
pre-assigned scheme codes (Direct Plan - Growth variants from MFAPI).

Usage:
    python scripts/seed_expansion_funds.py

Checks for duplicates by scheme_code first, then by exact name.
Prints curl commands for NAV import + calculation after insertion.
"""

import asyncio
import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select, func
from app.database import async_session
from app.models.fund import Fund
from app.models.enums import FundCategory

EXPANSION_FUNDS = [

    # ── LARGE CAP ──────────────────────────────────────────────
    {"name": "Mirae Asset Large Cap Fund",           "category": FundCategory.LARGE_CAP,           "amc": "Mirae Asset",      "scheme_code": "118989"},
    {"name": "Axis Bluechip Fund",                   "category": FundCategory.LARGE_CAP,           "amc": "Axis",             "scheme_code": "120465"},
    {"name": "Kotak Bluechip Fund",                  "category": FundCategory.LARGE_CAP,           "amc": "Kotak",            "scheme_code": "120255"},
    {"name": "Canara Robeco Bluechip Equity Fund",   "category": FundCategory.LARGE_CAP,           "amc": "Canara Robeco",    "scheme_code": "130503"},
    {"name": "DSP Top 100 Equity Fund",              "category": FundCategory.LARGE_CAP,           "amc": "DSP",              "scheme_code": "100276"},
    {"name": "Nippon India Large Cap Fund",          "category": FundCategory.LARGE_CAP,           "amc": "Nippon",           "scheme_code": "118701"},

    # ── MID CAP ────────────────────────────────────────────────
    {"name": "Axis Midcap Fund",                     "category": FundCategory.MID_CAP,             "amc": "Axis",             "scheme_code": "120503"},
    {"name": "Nippon India Growth Fund",             "category": FundCategory.MID_CAP,             "amc": "Nippon",           "scheme_code": "118778"},
    {"name": "DSP Midcap Fund",                      "category": FundCategory.MID_CAP,             "amc": "DSP",              "scheme_code": "100282"},
    {"name": "Edelweiss Mid Cap Fund",               "category": FundCategory.MID_CAP,             "amc": "Edelweiss",        "scheme_code": "135798"},
    {"name": "Mirae Asset Midcap Fund",              "category": FundCategory.MID_CAP,             "amc": "Mirae Asset",      "scheme_code": "146256"},
    {"name": "Motilal Oswal Midcap Fund",            "category": FundCategory.MID_CAP,             "amc": "Motilal Oswal",    "scheme_code": "120847"},

    # ── SMALL CAP ──────────────────────────────────────────────
    {"name": "Axis Small Cap Fund",                  "category": FundCategory.SMALL_CAP,           "amc": "Axis",             "scheme_code": "125354"},
    {"name": "Kotak Small Cap Fund",                 "category": FundCategory.SMALL_CAP,           "amc": "Kotak",            "scheme_code": "120187"},
    {"name": "DSP Small Cap Fund",                   "category": FundCategory.SMALL_CAP,           "amc": "DSP",              "scheme_code": "100285"},
    {"name": "Canara Robeco Small Cap Fund",         "category": FundCategory.SMALL_CAP,           "amc": "Canara Robeco",    "scheme_code": "147059"},
    {"name": "ICICI Prudential Small Cap Fund",      "category": FundCategory.SMALL_CAP,           "amc": "ICICI Prudential", "scheme_code": "120591"},
    {"name": "Edelweiss Small Cap Fund",             "category": FundCategory.SMALL_CAP,           "amc": "Edelweiss",        "scheme_code": "147026"},

    # ── FLEXI CAP ──────────────────────────────────────────────
    {"name": "Kotak Flexicap Fund",                  "category": FundCategory.FLEXI_CAP,           "amc": "Kotak",            "scheme_code": "120261"},
    {"name": "DSP Flexi Cap Fund",                   "category": FundCategory.FLEXI_CAP,           "amc": "DSP",              "scheme_code": "100279"},
    {"name": "Nippon India Flexi Cap Fund",          "category": FundCategory.FLEXI_CAP,           "amc": "Nippon",           "scheme_code": "118766"},
    {"name": "Canara Robeco Flexi Cap Fund",         "category": FundCategory.FLEXI_CAP,           "amc": "Canara Robeco",    "scheme_code": "103503"},
    {"name": "UTI Flexi Cap Fund",                   "category": FundCategory.FLEXI_CAP,           "amc": "UTI",              "scheme_code": "120716"},
    {"name": "SBI Flexicap Fund",                    "category": FundCategory.FLEXI_CAP,           "amc": "SBI",              "scheme_code": "125497"},

    # ── ELSS ───────────────────────────────────────────────────
    {"name": "Mirae Asset ELSS Tax Saver Fund",      "category": FundCategory.ELSS,                "amc": "Mirae Asset",      "scheme_code": "120837"},
    {"name": "Quant ELSS Tax Saver Fund",            "category": FundCategory.ELSS,                "amc": "Quant",            "scheme_code": "120845"},
    {"name": "DSP ELSS Tax Saver Fund",              "category": FundCategory.ELSS,                "amc": "DSP",              "scheme_code": "100341"},
    {"name": "Canara Robeco ELSS Tax Saver Fund",    "category": FundCategory.ELSS,                "amc": "Canara Robeco",    "scheme_code": "100503"},
    {"name": "Kotak ELSS Tax Saver Fund",            "category": FundCategory.ELSS,                "amc": "Kotak",            "scheme_code": "120260"},
    {"name": "Axis ELSS Tax Saver Fund",             "category": FundCategory.ELSS,                "amc": "Axis",             "scheme_code": "120504"},
    {"name": "SBI Long Term Equity Fund",            "category": FundCategory.ELSS,                "amc": "SBI",              "scheme_code": "103504"},
    {"name": "HDFC ELSS Tax Saver Fund",             "category": FundCategory.ELSS,                "amc": "HDFC",             "scheme_code": "100300"},

    # ── INDEX ──────────────────────────────────────────────────
    {"name": "ICICI Prudential Nifty 50 Index Fund", "category": FundCategory.INDEX,               "amc": "ICICI Prudential", "scheme_code": "120620"},
    {"name": "SBI Nifty Index Fund",                 "category": FundCategory.INDEX,               "amc": "SBI",              "scheme_code": "125494"},
    {"name": "Nippon India Index Fund Nifty 50",     "category": FundCategory.INDEX,               "amc": "Nippon",           "scheme_code": "118701"},
    {"name": "Motilal Oswal Nifty Midcap 150 Index", "category": FundCategory.INDEX,               "amc": "Motilal Oswal",    "scheme_code": "135816"},
    {"name": "Nippon India Nifty Smallcap 250 Index","category": FundCategory.INDEX,               "amc": "Nippon",           "scheme_code": "147164"},
    {"name": "UTI Nifty Next 50 Index Fund",         "category": FundCategory.INDEX,               "amc": "UTI",              "scheme_code": "120726"},

    # ── BALANCED ADVANTAGE ─────────────────────────────────────
    {"name": "ICICI Prudential Balanced Advantage",  "category": FundCategory.BALANCED_ADVANTAGE,  "amc": "ICICI Prudential", "scheme_code": "120594"},
    {"name": "Nippon India Balanced Advantage Fund", "category": FundCategory.BALANCED_ADVANTAGE,  "amc": "Nippon",           "scheme_code": "118770"},
    {"name": "Edelweiss Balanced Advantage Fund",    "category": FundCategory.BALANCED_ADVANTAGE,  "amc": "Edelweiss",        "scheme_code": "135800"},
    {"name": "Kotak Balanced Advantage Fund",        "category": FundCategory.BALANCED_ADVANTAGE,  "amc": "Kotak",            "scheme_code": "133373"},
    {"name": "DSP Dynamic Asset Allocation Fund",    "category": FundCategory.BALANCED_ADVANTAGE,  "amc": "DSP",              "scheme_code": "100278"},
]


async def seed():
    async with async_session() as session:
        try:
            # Pre-load all existing scheme_codes and names for dedup
            existing_codes_result = await session.execute(
                select(Fund.scheme_code).where(Fund.scheme_code.isnot(None))
            )
            existing_codes = set(existing_codes_result.scalars().all())

            existing_names_result = await session.execute(
                select(func.lower(Fund.name))
            )
            existing_names = set(existing_names_result.scalars().all())

            inserted = 0
            skipped = 0

            for fund_data in EXPANSION_FUNDS:
                # Check by scheme_code first
                if fund_data["scheme_code"] in existing_codes:
                    print(f"  SKIP: {fund_data['name']} (scheme_code {fund_data['scheme_code']} exists)")
                    skipped += 1
                    continue

                # Check by exact name (case-insensitive)
                if fund_data["name"].lower() in existing_names:
                    print(f"  SKIP: {fund_data['name']} (name exists)")
                    skipped += 1
                    continue

                fund = Fund(
                    name=fund_data["name"],
                    category=fund_data["category"],
                    amc=fund_data["amc"],
                    scheme_code=fund_data["scheme_code"],  # Pre-assigned!
                )
                session.add(fund)
                existing_codes.add(fund_data["scheme_code"])
                existing_names.add(fund_data["name"].lower())
                print(f"  ADD:  {fund_data['name']:<45} {fund_data['category'].value:<22} scheme={fund_data['scheme_code']}")
                inserted += 1

            await session.commit()

            # Get total count
            total_result = await session.execute(
                select(func.count(Fund.id)).where(Fund.is_deleted == False)  # noqa: E712
            )
            total = total_result.scalar()

            print(f"\n{'='*60}")
            print(f"  Inserted:           {inserted} funds")
            print(f"  Skipped (duplicate): {skipped} funds")
            print(f"  Total funds in DB:  {total}")
            print(f"{'='*60}")

            if inserted > 0:
                print(f"\nNext steps — run these commands to import NAV data and calculate metrics:")
                print(f"  curl -X POST http://localhost:8000/nav/import-all --max-time 300")
                print(f"  curl -X POST http://localhost:8000/calculations/run-all")

        except Exception as e:
            await session.rollback()
            print(f"\nError: {e}")
            raise


if __name__ == "__main__":
    print(f"Expanding fund database with {len(EXPANSION_FUNDS)} real mutual funds...\n")
    asyncio.run(seed())
