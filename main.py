import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.api.routes import funds, nav, calculations, rankings, factsheets, nav_import, schemes

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: startup and shutdown events."""
    logger.info("Starting Mutual Fund Analysis API...")
    settings.ensure_upload_dirs()
    yield
    logger.info("Shutting down Mutual Fund Analysis API...")


app = FastAPI(
    title="Mutual Fund Analysis API",
    description="Personal mutual fund analysis tool — upload NAV data, calculate metrics, and rank funds by category.",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS — allow frontend dev server
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(funds.router, tags=["Funds"])
app.include_router(nav.router, tags=["NAV"])
app.include_router(calculations.router, tags=["Calculations"])
app.include_router(rankings.router, tags=["Rankings"])
app.include_router(factsheets.router, tags=["Factsheets"])
app.include_router(nav_import.router, tags=["NAV Import"])
app.include_router(schemes.router, tags=["Schemes"])


@app.get("/", tags=["Health"])
async def root():
    return {"status": "ok", "message": "Mutual Fund Analysis API is running"}
