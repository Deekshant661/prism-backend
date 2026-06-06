import uuid
from datetime import date
from typing import Optional

from pydantic import BaseModel


class HoldingExtract(BaseModel):
    """Extracted holding from PDF."""
    company_name: str
    allocation_pct: float


class SectorExtract(BaseModel):
    """Extracted sector allocation from PDF."""
    sector_name: str
    allocation_pct: float


class ExtractedData(BaseModel):
    """Data extracted from a factsheet PDF."""
    fund_name: Optional[str] = None
    amc: Optional[str] = None
    fund_manager: Optional[str] = None
    expense_ratio: Optional[float] = None
    aum_cr: Optional[float] = None
    inception_date: Optional[str] = None
    benchmark_index: Optional[str] = None
    top_holdings: list[HoldingExtract] = []
    sector_allocations: list[SectorExtract] = []


class ExtractionQuality(BaseModel):
    """Quality assessment of PDF extraction."""
    fund_name_found: bool = False
    amc_found: bool = False
    expense_ratio_found: bool = False
    aum_found: bool = False
    holdings_count: int = 0
    sectors_count: int = 0
    overall: str = "POOR"  # GOOD, PARTIAL, POOR


class FactsheetExtractResponse(BaseModel):
    """Response from factsheet upload endpoint."""
    extracted: ExtractedData
    matched_fund_id: Optional[str] = None
    match_confidence: float = 0.0
    extraction_quality: Optional[ExtractionQuality] = None
    raw_text_preview: str = ""


class FactsheetConfirmRequest(BaseModel):
    """Request to confirm and save extracted factsheet data."""
    fund_id: uuid.UUID
    extracted_data: ExtractedData
    factsheet_date: date
