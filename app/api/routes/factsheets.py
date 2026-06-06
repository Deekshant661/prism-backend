"""Factsheet upload and confirmation endpoints."""

import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.repositories.fund_repo import FundRepository
from app.schemas.factsheet_schema import FactsheetConfirmRequest, FactsheetExtractResponse
from app.services import pdf_service

router = APIRouter()


@router.post("/factsheets/upload")
async def upload_factsheet(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    """
    Upload a factsheet PDF, extract data, and return extracted fields
    with optional fuzzy-matched fund_id.
    """
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are accepted")

    # Save uploaded file
    settings.ensure_upload_dirs()
    file_id = str(uuid.uuid4())
    file_path = Path(settings.factsheets_dir) / f"{file_id}.pdf"

    with open(file_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    try:
        result = await pdf_service.extract_from_pdf(str(file_path), db)
        return result
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"PDF extraction failed: {str(e)}",
        )


@router.post("/factsheets/confirm")
async def confirm_factsheet(
    request: FactsheetConfirmRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Confirm extracted data and save to DB.
    Upserts fund metadata, replaces holdings and sectors.
    """
    # Verify fund exists
    fund_repo = FundRepository(db)
    fund = await fund_repo.get_by_id(request.fund_id)
    if fund is None:
        raise HTTPException(status_code=404, detail="Fund not found")

    result = await pdf_service.confirm_and_save(
        fund_id=request.fund_id,
        extracted_data=request.extracted_data.model_dump(),
        factsheet_date=request.factsheet_date,
        db=db,
    )

    return {
        "status": "confirmed",
        **result,
    }
