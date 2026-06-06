from datetime import date
from typing import Optional

from pydantic import BaseModel


class NAVRecord(BaseModel):
    """Single NAV data point."""
    nav_date: date
    nav_value: float

    model_config = {"from_attributes": True}


class NAVUploadResponse(BaseModel):
    """Response from NAV upload endpoint."""
    inserted: int
    updated: int
    skipped: int
    warnings: list[str] = []
