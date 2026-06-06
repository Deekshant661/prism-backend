"""
NAV ingestion service — parses CSV files with flexible date formats,
validates data, and upserts into the database.
"""

import io
import logging
import uuid
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.nav_repo import NAVRepository

logger = logging.getLogger(__name__)

# Supported date formats for parsing
DATE_FORMATS = [
    "%d-%m-%Y",      # DD-MM-YYYY
    "%Y-%m-%d",      # YYYY-MM-DD
    "%d/%m/%Y",      # DD/MM/YYYY
    "%d-%b-%Y",      # DD-Mon-YYYY (e.g., 01-Jan-2024)
]


def _parse_date(date_str: str) -> date | None:
    """Try multiple date formats to parse a date string."""
    date_str = str(date_str).strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(date_str, fmt).date()
        except ValueError:
            continue
    return None


def parse_nav_csv(
    file_content: bytes | str,
    fund_id: uuid.UUID,
) -> dict:
    """
    Parse a NAV CSV file for a single fund.

    Expected columns: date, nav_value (or nav, value)
    Flexible date parsing with 4 format support.

    Returns: {
        "records": [{"nav_date": date, "nav_value": float}],
        "skipped": int,
        "warnings": [str]
    }
    """
    warnings = []
    skipped = 0
    records = []

    try:
        if isinstance(file_content, bytes):
            file_content = file_content.decode("utf-8")

        df = pd.read_csv(io.StringIO(file_content))

        # Normalize column names
        df.columns = [col.strip().lower().replace(" ", "_") for col in df.columns]

        # Find date column
        date_col = None
        for col in ["date", "nav_date", "trade_date"]:
            if col in df.columns:
                date_col = col
                break

        if date_col is None:
            return {"records": [], "skipped": 0, "warnings": ["No date column found (expected: date, nav_date, or trade_date)"]}

        # Find NAV value column
        nav_col = None
        for col in ["nav_value", "nav", "value", "net_asset_value"]:
            if col in df.columns:
                nav_col = col
                break

        if nav_col is None:
            return {"records": [], "skipped": 0, "warnings": ["No NAV value column found (expected: nav_value, nav, value, or net_asset_value)"]}

        today = date.today()
        prev_date = None

        for idx, row in df.iterrows():
            # Parse date
            parsed_date = _parse_date(str(row[date_col]))
            if parsed_date is None:
                skipped += 1
                warnings.append(f"Row {idx + 2}: could not parse date '{row[date_col]}'")
                continue

            # Validate: reject future dates
            if parsed_date > today:
                skipped += 1
                warnings.append(f"Row {idx + 2}: future date {parsed_date} rejected")
                continue

            # Parse NAV value
            try:
                nav_value = float(row[nav_col])
            except (ValueError, TypeError):
                skipped += 1
                warnings.append(f"Row {idx + 2}: invalid NAV value '{row[nav_col]}'")
                continue

            # Validate: reject negative NAVs
            if nav_value < 0:
                skipped += 1
                warnings.append(f"Row {idx + 2}: negative NAV {nav_value} rejected")
                continue

            # Warn on gaps > 10 business days (but don't block)
            if prev_date is not None:
                gap_days = (parsed_date - prev_date).days
                # Approximate business days (exclude weekends)
                business_days = sum(
                    1 for d in range(1, gap_days)
                    if (prev_date + timedelta(days=d)).weekday() < 5
                )
                if business_days > 10:
                    warnings.append(
                        f"Gap of {business_days} business days between {prev_date} and {parsed_date}"
                    )

            records.append({
                "nav_date": parsed_date,
                "nav_value": nav_value,
            })
            prev_date = parsed_date

    except Exception as e:
        logger.error(f"Error parsing NAV CSV: {e}")
        return {"records": [], "skipped": 0, "warnings": [f"CSV parsing error: {str(e)}"]}

    return {"records": records, "skipped": skipped, "warnings": warnings}


def parse_bulk_nav_csv(file_content: bytes | str) -> dict:
    """
    Parse a bulk NAV CSV with multiple funds.
    Expected columns: scheme_code, date, nav_value

    Returns: {
        "by_scheme": {scheme_code: {"records": [...], ...}},
        "warnings": [str]
    }
    """
    warnings = []

    try:
        if isinstance(file_content, bytes):
            file_content = file_content.decode("utf-8")

        df = pd.read_csv(io.StringIO(file_content))
        df.columns = [col.strip().lower().replace(" ", "_") for col in df.columns]

        if "scheme_code" not in df.columns:
            return {"by_scheme": {}, "warnings": ["No scheme_code column found"]}

        by_scheme = {}
        for scheme_code, group in df.groupby("scheme_code"):
            csv_text = group.to_csv(index=False)
            # Use a dummy UUID; the caller will map scheme_code → fund_id
            result = parse_nav_csv(csv_text, uuid.uuid4())
            by_scheme[str(scheme_code)] = result
            warnings.extend(result.get("warnings", []))

        return {"by_scheme": by_scheme, "warnings": warnings}

    except Exception as e:
        logger.error(f"Error parsing bulk NAV CSV: {e}")
        return {"by_scheme": {}, "warnings": [f"Bulk CSV parsing error: {str(e)}"]}


async def upload_nav_for_fund(
    fund_id: uuid.UUID,
    file_content: bytes,
    db: AsyncSession,
) -> dict:
    """
    Parse and upsert NAV data for a single fund.
    Returns upload summary.
    """
    parsed = parse_nav_csv(file_content, fund_id)

    if not parsed["records"]:
        return {
            "inserted": 0,
            "updated": 0,
            "skipped": parsed["skipped"],
            "warnings": parsed["warnings"],
        }

    nav_repo = NAVRepository(db)
    result = await nav_repo.bulk_upsert(fund_id, parsed["records"])

    return {
        "inserted": result["inserted"],
        "updated": result["updated"],
        "skipped": parsed["skipped"],
        "warnings": parsed["warnings"],
    }
