"""
PDF extraction service — extracts fund data from factsheet PDFs.

Uses pdfplumber first; falls back to PyPDF2 if extraction returns empty.
Extracts: fund_name, amc, fund_manager, expense_ratio, aum, inception_date,
          benchmark_index, top_holdings, sector_allocations.
Fuzzy-matches extracted fund name against DB using rapidfuzz.
"""

import logging
import re
import uuid
from datetime import date, datetime
from pathlib import Path
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.fund_repo import FundRepository
from app.repositories.holdings_repo import HoldingsRepository
from app.repositories.sector_repo import SectorRepository

logger = logging.getLogger(__name__)

# Holding names that should be filtered out (non-company entries)
INVALID_HOLDING_NAMES = [
    "total", "grand total", "sub total", "subtotal",
    "cash", "cash & cash equivalents", "cash equivalents",
    "direct plan", "regular plan", "idcw option", "growth option",
    "net assets", "net receivables", "other current assets",
    "reverse repo", "treps", "cblo", "",
]


def _is_valid_holding_name(name: str) -> bool:
    """Check if a holding name is a valid company name."""
    if not name or len(name.strip()) < 3:
        return False
    cleaned = name.strip().lower()
    if any(invalid in cleaned for invalid in INVALID_HOLDING_NAMES):
        return False
    # Must start with a capital letter (company names do)
    if not name.strip()[0].isupper():
        return False
    return True


def _extract_text_pdfplumber(file_path: str) -> tuple[str, list]:
    """Extract text and tables using pdfplumber."""
    try:
        import pdfplumber

        full_text = ""
        all_tables = []

        with pdfplumber.open(file_path) as pdf:
            for page in pdf.pages:
                text = page.extract_text()
                if text:
                    full_text += text + "\n"

                tables = page.extract_tables()
                if tables:
                    all_tables.extend(tables)

        return full_text, all_tables
    except Exception as e:
        logger.warning(f"pdfplumber extraction failed: {e}")
        return "", []


def _extract_text_pypdf2(file_path: str) -> str:
    """Fallback text extraction using PyPDF2."""
    try:
        from PyPDF2 import PdfReader

        reader = PdfReader(file_path)
        full_text = ""
        for page in reader.pages:
            text = page.extract_text()
            if text:
                full_text += text + "\n"
        return full_text
    except Exception as e:
        logger.warning(f"PyPDF2 extraction failed: {e}")
        return ""


def _extract_scalar_fields(text: str) -> dict:
    """Extract scalar fields using regex patterns."""
    result = {
        "fund_name": None,
        "amc": None,
        "fund_manager": None,
        "expense_ratio": None,
        "aum_cr": None,
        "inception_date": None,
        "benchmark_index": None,
    }

    if not text:
        return result

    # Fund name, AMC, manager, inception date are always in the top section
    top_text = "\n".join(text.splitlines()[:25])

    # Fund name — try AMC-prefixed patterns first for reliability
    name_patterns = [
        r"(HDFC\s[A-Za-z0-9\s&.,()-]+?Fund)",
        r"(ICICI\s[A-Za-z0-9\s&.,()-]+?Fund)",
        r"(Nippon\s[A-Za-z0-9\s&.,()-]+?Fund)",
        r"(Quant\s[A-Za-z0-9\s&.,()-]+?Fund)",
        r"(Parag\s[A-Za-z0-9\s&.,()-]+?Fund)",
        r"(Axis\s[A-Za-z0-9\s&.,()-]+?Fund)",
        r"(Kotak\s[A-Za-z0-9\s&.,()-]+?Fund)",
        r"(Mirae\s[A-Za-z0-9\s&.,()-]+?Fund)",
        r"(SBI\s[A-Za-z0-9\s&.,()-]+?Fund)",
        r"(DSP\s[A-Za-z0-9\s&.,()-]+?Fund)",
        r"([A-Z][A-Za-z0-9&.,()-\s]+?Fund\b)",
    ]
    for pattern in name_patterns:
        match = re.search(pattern, top_text)
        if match:
            result["fund_name"] = match.group(1).strip()
            break

    # AMC — search in top section
    amc_patterns = [
        r"(?:AMC|Asset\s*Management\s*Company|Fund\s*House)\s*[:\-]?\s*(.+?)(?:\n|$)",
    ]
    for pattern in amc_patterns:
        match = re.search(pattern, top_text, re.IGNORECASE)
        if match:
            result["amc"] = match.group(1).strip()
            break

    # Fund Manager — search in top section
    fm_patterns = [
        r"(?:Fund\s*Manager)\s*[:\-]?\s*(.+?)(?:\n|$)",
    ]
    for pattern in fm_patterns:
        match = re.search(pattern, top_text, re.IGNORECASE)
        if match:
            result["fund_manager"] = match.group(1).strip()
            break

    # Expense Ratio — can appear anywhere in the document
    er_patterns = [
        r"(?:Expense\s*Ratio|Total\s*Expense\s*Ratio|TER)\s*[:\-]?\s*([\d.]+)\s*%",
    ]
    for pattern in er_patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            try:
                result["expense_ratio"] = float(match.group(1))
            except ValueError:
                pass
            break

    # AUM — can appear anywhere in the document
    aum_patterns = [
        r"(?:AUM|Assets?\s*Under\s*Management|Fund\s*Size)\s*[:\-]?\s*(?:Rs\.?\s*|₹\s*)?([\d,]+(?:\.\d+)?)\s*(?:Cr|Crore)",
        r"(?:AUM|Fund\s*Size)\s*[:\-]?\s*([\d,]+(?:\.\d+)?)",
    ]
    for pattern in aum_patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            try:
                result["aum_cr"] = float(match.group(1).replace(",", ""))
            except ValueError:
                pass
            break

    # Inception Date — search in top section
    date_patterns = [
        r"(?:Inception\s*Date|Launch\s*Date|Date\s*of\s*Inception)\s*[:\-]?\s*(\d{1,2}[-/]\w{3}[-/]\d{4}|\d{1,2}[-/]\d{1,2}[-/]\d{4}|\w+\s+\d{1,2},?\s+\d{4})",
    ]
    for pattern in date_patterns:
        match = re.search(pattern, top_text, re.IGNORECASE)
        if match:
            date_str = match.group(1).strip()
            for fmt in ["%d-%b-%Y", "%d/%m/%Y", "%d-%m-%Y", "%B %d, %Y", "%B %d %Y"]:
                try:
                    result["inception_date"] = datetime.strptime(date_str, fmt).date().isoformat()
                    break
                except ValueError:
                    continue
            break

    # Benchmark — can appear anywhere
    bench_patterns = [
        r"(?:Benchmark|Benchmark\s*Index)\s*[:\-]?\s*(.+?)(?:\n|$)",
    ]
    for pattern in bench_patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            result["benchmark_index"] = match.group(1).strip()
            break

    # Extraction logging
    logger.info(f"PDF EXTRACTION — fund_name: {result.get('fund_name')}")
    logger.info(f"PDF EXTRACTION — amc: {result.get('amc')}")
    logger.info(f"PDF EXTRACTION — expense_ratio: {result.get('expense_ratio')}")
    logger.info(f"PDF EXTRACTION — aum_cr: {result.get('aum_cr')}")

    return result


def _extract_holdings_from_tables(tables: list) -> list[dict]:
    """Extract top holdings from tables."""
    holdings = []

    for table in tables:
        if not table or len(table) < 2:
            continue

        # Look for tables with company/stock names and percentages
        header = [str(cell).lower().strip() if cell else "" for cell in table[0]]

        # Find company name column
        name_idx = None
        for i, h in enumerate(header):
            if any(kw in h for kw in ["company", "stock", "holding", "name", "instrument", "issuer"]):
                name_idx = i
                break

        # Find allocation percentage column
        pct_idx = None
        for i, h in enumerate(header):
            if any(kw in h for kw in ["%", "allocation", "weight", "percentage", "proportion"]):
                pct_idx = i
                break

        if name_idx is None or pct_idx is None:
            # Try heuristic: first column = name, last column with numbers = percentage
            if len(table[0]) >= 2:
                name_idx = 0
                pct_idx = len(table[0]) - 1
            else:
                continue

        for row in table[1:]:
            if not row or len(row) <= max(name_idx, pct_idx):
                continue

            company = str(row[name_idx]).strip() if row[name_idx] else ""
            pct_str = str(row[pct_idx]).strip() if row[pct_idx] else ""

            # Use improved validity check
            if not _is_valid_holding_name(company):
                continue

            # Parse percentage
            try:
                pct_val = float(re.sub(r"[%,]", "", pct_str))
                if 0 < pct_val <= 100:
                    holdings.append({
                        "company_name": company,
                        "allocation_pct": pct_val,
                    })
            except (ValueError, TypeError):
                continue

    # Return top holdings sorted by allocation
    holdings.sort(key=lambda x: x["allocation_pct"], reverse=True)
    holdings = holdings[:20]  # Cap at top 20

    # Extraction logging
    logger.info(f"PDF EXTRACTION — holdings count: {len(holdings)}")
    logger.info(f"PDF EXTRACTION — top 5 holdings: {holdings[:5]}")

    return holdings


def _extract_sectors_from_tables(tables: list) -> list[dict]:
    """Extract sector allocations from tables."""
    sectors = []

    for table in tables:
        if not table or len(table) < 2:
            continue

        header = [str(cell).lower().strip() if cell else "" for cell in table[0]]

        # Look for sector-related headers
        sector_idx = None
        for i, h in enumerate(header):
            if any(kw in h for kw in ["sector", "industry", "segment"]):
                sector_idx = i
                break

        pct_idx = None
        for i, h in enumerate(header):
            if any(kw in h for kw in ["%", "allocation", "weight", "percentage"]):
                pct_idx = i
                break

        if sector_idx is None:
            continue

        if pct_idx is None and len(table[0]) >= 2:
            pct_idx = len(table[0]) - 1

        if pct_idx is None:
            continue

        for row in table[1:]:
            if not row or len(row) <= max(sector_idx, pct_idx):
                continue

            sector = str(row[sector_idx]).strip() if row[sector_idx] else ""
            pct_str = str(row[pct_idx]).strip() if row[pct_idx] else ""

            if not sector or sector.lower() in ["total", ""]:
                continue

            try:
                pct_val = float(re.sub(r"[%,]", "", pct_str))
                if 0 < pct_val <= 100:
                    sectors.append({
                        "sector_name": sector,
                        "allocation_pct": pct_val,
                    })
            except (ValueError, TypeError):
                continue

    sectors.sort(key=lambda x: x["allocation_pct"], reverse=True)

    # Extraction logging
    logger.info(f"PDF EXTRACTION — sectors count: {len(sectors)}")

    return sectors


def _assess_extraction_quality(scalar_fields: dict, holdings: list, sectors: list) -> dict:
    """Assess extraction quality and return metadata."""
    fund_name_found = scalar_fields.get("fund_name") is not None
    amc_found = scalar_fields.get("amc") is not None
    expense_ratio_found = scalar_fields.get("expense_ratio") is not None
    aum_found = scalar_fields.get("aum_cr") is not None
    holdings_count = len(holdings)
    sectors_count = len(sectors)

    # Determine overall quality
    all_scalars = fund_name_found and amc_found and expense_ratio_found and aum_found
    if all_scalars and holdings_count >= 5:
        overall = "GOOD"
    elif not fund_name_found or holdings_count == 0:
        overall = "POOR"
    else:
        overall = "PARTIAL"

    return {
        "fund_name_found": fund_name_found,
        "amc_found": amc_found,
        "expense_ratio_found": expense_ratio_found,
        "aum_found": aum_found,
        "holdings_count": holdings_count,
        "sectors_count": sectors_count,
        "overall": overall,
    }


async def extract_from_pdf(file_path: str, db: AsyncSession) -> dict:
    """
    Extract data from a factsheet PDF.

    Returns: {
        "extracted": {...},
        "matched_fund_id": uuid | null,
        "match_confidence": float,
        "extraction_quality": {...},
        "raw_text_preview": str
    }
    """
    # Try pdfplumber first
    text, tables = _extract_text_pdfplumber(file_path)

    # Fallback to PyPDF2 if pdfplumber yields nothing
    if not text.strip():
        logger.info("pdfplumber returned empty, falling back to PyPDF2")
        text = _extract_text_pypdf2(file_path)
        tables = []

    # Extract fields
    scalar_fields = _extract_scalar_fields(text)
    holdings = _extract_holdings_from_tables(tables)
    sectors = _extract_sectors_from_tables(tables)

    extracted = {
        **scalar_fields,
        "top_holdings": holdings,
        "sector_allocations": sectors,
    }

    # Assess extraction quality
    extraction_quality = _assess_extraction_quality(scalar_fields, holdings, sectors)

    # Fuzzy match fund name
    matched_fund_id = None
    match_confidence = 0.0

    if scalar_fields.get("fund_name"):
        matched_fund_id, match_confidence = await fuzzy_match_fund(
            scalar_fields["fund_name"], db
        )

    return {
        "extracted": extracted,
        "matched_fund_id": str(matched_fund_id) if matched_fund_id else None,
        "match_confidence": match_confidence,
        "extraction_quality": extraction_quality,
        "raw_text_preview": text[:500] if text else "",
    }


async def fuzzy_match_fund(
    extracted_name: str, db: AsyncSession
) -> tuple[Optional[uuid.UUID], float]:
    """
    Fuzzy-match an extracted fund name against all fund names in DB.
    Returns (matched_fund_id, confidence_score).
    Confidence >= 85 means auto-match; < 85 means manual confirmation needed.
    """
    from rapidfuzz import fuzz

    fund_repo = FundRepository(db)
    all_funds = await fund_repo.get_all_fund_names()

    if not all_funds:
        return None, 0.0

    best_match_id = None
    best_score = 0.0

    for fund_id, fund_name in all_funds:
        # Use token_sort_ratio for better matching with reordered words
        score = fuzz.token_sort_ratio(extracted_name.lower(), fund_name.lower())
        if score > best_score:
            best_score = score
            best_match_id = fund_id

    if best_score >= 85:
        return best_match_id, best_score
    elif best_score > 0:
        return None, best_score
    else:
        return None, 0.0


async def confirm_and_save(
    fund_id: uuid.UUID,
    extracted_data: dict,
    factsheet_date: date,
    db: AsyncSession,
) -> dict:
    """
    Confirm extracted data and save to DB.
    Upserts fund metadata, replaces holdings and sectors for the fund+date.
    """
    fund_repo = FundRepository(db)
    holdings_repo = HoldingsRepository(db)
    sector_repo = SectorRepository(db)

    # Update fund metadata
    update_fields = {}
    field_mapping = {
        "amc": "amc",
        "fund_manager": "fund_manager",
        "expense_ratio": "expense_ratio",
        "aum_cr": "aum_cr",
        "benchmark_index": "benchmark_index",
    }

    for extract_key, db_key in field_mapping.items():
        value = extracted_data.get(extract_key)
        if value is not None:
            update_fields[db_key] = value

    # Handle inception_date specially (needs date parsing)
    inception_str = extracted_data.get("inception_date")
    if inception_str:
        try:
            if isinstance(inception_str, str):
                update_fields["inception_date"] = date.fromisoformat(inception_str)
            elif isinstance(inception_str, date):
                update_fields["inception_date"] = inception_str
        except ValueError:
            logger.warning(f"Could not parse inception date: {inception_str}")

    if update_fields:
        await fund_repo.update(fund_id, **update_fields)
        logger.info(f"Updated fund {fund_id} with fields: {list(update_fields.keys())}")

    # Replace holdings
    holdings_data = extracted_data.get("top_holdings", [])
    if holdings_data:
        await holdings_repo.replace_holdings(fund_id, factsheet_date, holdings_data)
        logger.info(f"Saved {len(holdings_data)} holdings for fund {fund_id}")

    # Replace sector allocations
    sectors_data = extracted_data.get("sector_allocations", [])
    if sectors_data:
        await sector_repo.replace_sectors(fund_id, factsheet_date, sectors_data)
        logger.info(f"Saved {len(sectors_data)} sector allocations for fund {fund_id}")

    return {
        "fund_id": str(fund_id),
        "metadata_updated": bool(update_fields),
        "holdings_saved": len(holdings_data),
        "sectors_saved": len(sectors_data),
    }
