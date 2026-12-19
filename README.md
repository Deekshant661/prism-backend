# prism-backend

> Data engine and REST API for [Prism](https://github.com/Deekshant661/prism-web) — a personal mutual fund analytics platform for Indian markets.

---

## Overview

Prism's backend is a Python FastAPI service that ingests real NAV history from MFAPI, runs a multi-factor scoring model across 53+ Indian mutual funds, and exposes a clean REST API consumed by both the web dashboard and the Flutter mobile app.

It handles everything from raw NAV ingestion and PDF factsheet extraction to composite fund scoring, scheme-level plan/option architecture, and ranked fund comparisons.

---

## Tech Stack

| Layer | Technology |
|---|---|
| Framework | FastAPI (async) |
| Database | PostgreSQL 15 |
| ORM | SQLAlchemy 2.0 (async) |
| Migrations | Alembic |
| Data Processing | Pandas, NumPy |
| PDF Extraction | pdfplumber, PyPDF2 |
| Fuzzy Matching | RapidFuzz |
| HTTP Client | httpx |
| Server | Uvicorn |

---

## Features

- **Real NAV ingestion** — fetches full historical NAV data from MFAPI for 53 funds (138,000+ records)
- **Multi-factor ranking engine** — composite scoring across 5Y CAGR, 3Y CAGR, 1Y return, consistency score, downside protection and Sharpe ratio; all normalised within category before weighting
- **Advanced metrics** — Sharpe ratio, Sortino ratio, max drawdown, annualised volatility, rolling 1Y returns, fund age
- **PDF factsheet extraction** — uploads AMC factsheets, extracts holdings and sector allocations using pdfplumber with fuzzy fund matching
- **Scheme architecture** — separates fund identity from scheme variants (Direct/Regular, Growth/IDCW); rankings always use Direct Growth for fair comparison
- **Ranking eligibility** — funds with insufficient NAV history (< 750 records) are excluded from rankings but remain accessible
- **SIP calculation API** — future value calculations for monthly SIP inputs
- **Holdings overlap engine** — computes portfolio overlap % across up to 4 funds

---

## Architecture

```
app/
├── api/routes/          # FastAPI routers — entry points only, no logic
│   ├── funds.py
│   ├── rankings.py
│   ├── nav.py
│   ├── calculations.py
│   ├── factsheets.py
│   ├── nav_import.py
│   └── schemes.py
│
├── services/            # Business logic layer
│   ├── calculation_service.py   # Core scoring and metrics engine
│   ├── ranking_service.py       # Eligibility filtering and rank assignment
│   ├── mfapi_service.py         # MFAPI integration
│   ├── nav_import_service.py    # Bulk NAV import pipeline
│   ├── matching_service.py      # Fuzzy scheme matching
│   ├── scheme_discovery_service.py
│   ├── pdf_service.py           # Factsheet extraction
│   └── nav_service.py           # Manual CSV ingestion
│
├── repositories/        # Database query layer
│   ├── fund_repo.py
│   ├── nav_repo.py
│   ├── metrics_repo.py
│   └── scheme_repo.py
│
├── models/              # SQLAlchemy table definitions
├── schemas/             # Pydantic request/response schemas
├── database.py
└── config.py

alembic/                 # Database migrations
scripts/                 # One-off seed and migration scripts
uploads/                 # Uploaded factsheet PDFs and NAV CSVs
```

---

## Scoring Model

Funds are ranked within their category using a composite score:

```
Score = (0.25 × 5Y CAGR)
      + (0.20 × 3Y CAGR)
      + (0.15 × 1Y Return)
      + (0.20 × Consistency Score)
      + (0.10 × Downside Protection Score)
      + (0.10 × Sharpe Ratio)
```

All inputs are normalised to a 0–100 scale within the same category before weighting, making scores category-relative rather than absolute.

**Consistency Score** — percentage of rolling 1-year windows where the fund beat its category average return.

**Downside Protection Score** — derived from maximum drawdown across full NAV history.

Funds require a minimum of 750 NAV records (~3 years) to be ranking-eligible.

---

## Testing

Tests are offline: no database, network or API keys needed (the DB engine is created lazily and MFAPI calls are mocked).

```bash
pip install -r requirements.txt pytest pytest-asyncio httpx
python -m pytest -q
```

`httpx` is imported by the code and by FastAPI's test client but is not yet listed in `requirements.txt`, so install it explicitly. Tests live in `tests/`; `scripts/test_*.py` are manual scripts that need a running server and are not part of the suite.

---

## Key API Endpoints

```
GET  /rankings                     Ranked fund list, filterable by category
GET  /rankings/{category}          Category-specific rankings
GET  /funds                        All funds with metrics summary
GET  /funds/{id}                   Full fund detail with schemes, holdings, metrics
GET  /funds/{id}/nav               NAV history with date range support
POST /calculations/run-all         Recalculate metrics for all funds
POST /nav/import-all               Fetch NAV history from MFAPI for all funds
POST /nav/match-schemes            Fuzzy match funds to MFAPI scheme codes
POST /factsheets/upload            Extract data from uploaded PDF
POST /funds/holdings-overlap       Portfolio overlap analysis across selected funds
GET  /nav/status                   Per-fund data completeness and eligibility status
```

Full interactive documentation available at `/docs` (Swagger UI) when running locally.

---

## Getting Started

### Prerequisites

- Python 3.11+
- PostgreSQL 15+

### Setup

```bash
# Clone the repo
git clone https://github.com/Deekshant661/prism-backend
cd prism-backend

# Create virtual environment
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env and set DATABASE_URL
```

### Database

```bash
# Run migrations
alembic upgrade head

# Seed initial fund records (15 curated funds)
python scripts/seed_real_funds.py

# Seed expansion fund list (53 funds total)
python scripts/seed_expansion_funds.py
```

### Import Real Data

```bash
# Start the server
uvicorn main:app --reload

# Match funds to MFAPI scheme codes
curl -X POST http://localhost:8000/nav/match-schemes

# Import full NAV history (138,000+ records)
curl -X POST http://localhost:8000/nav/import-all

# Run calculations — generates all scores and rankings
curl -X POST http://localhost:8000/calculations/run-all
```

### Verify

```bash
# Should return a ranked list of real funds with real scores
curl http://localhost:8000/rankings?category=MID_CAP
```

```bash
# Get ranked mid-cap funds
curl http://localhost:8000/rankings?category=MID_CAP

# Get all funds
curl http://localhost:8000/funds

# Get rankings for a specific category
curl http://localhost:8000/rankings/LARGE_CAP
```


API docs: [http://localhost:8000/docs](http://localhost:8000/docs)

---

## Database Schema

```
funds               Core fund identity (name, category, AMC)
schemes             Plan/option variants per fund (Direct/Regular, Growth/IDCW)
nav_history         Daily NAV records linked to scheme_id
fund_metrics        All calculated metrics and ranks per fund
holdings            Top portfolio holdings from factsheet uploads
sector_allocations  Sector breakdown from factsheet uploads
```

---

## Environment Variables

```bash
DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/prism
UPLOAD_DIR=./uploads
LOG_LEVEL=INFO
```

---

## Related Repositories

- [prism-web](https://github.com/Deekshant661/prism-web) — React web dashboard
- [prism-app](https://github.com/Deekshant661/prism-app) — Flutter mobile app



