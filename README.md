# Mutual Fund Analysis — Backend MVP

A Python FastAPI backend for personal mutual fund analysis. Upload NAV history (CSV) and factsheet PDFs, calculate performance metrics, and get ranked fund lists by category.

## Prerequisites

- **Python 3.11+**
- **PostgreSQL 15+** running locally
- Create a database:
  ```sql
  CREATE DATABASE mf_analysis;
  ```

## Setup

### 1. Clone and install

```bash
# Create virtual environment
python -m venv venv

# Activate (Windows)
.\venv\Scripts\activate

# Activate (macOS/Linux)
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure environment

```bash
# Copy example env file
copy .env.example .env    # Windows
cp .env.example .env      # macOS/Linux

# Edit .env with your PostgreSQL credentials
# DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/mf_analysis
```

### 3. Run database migrations

```bash
# Generate initial migration (if not already present)
alembic revision --autogenerate -m "initial schema"

# Apply migrations
alembic upgrade head
```

### 4. Seed sample data

```bash
python seed.py
```

This creates 12 funds (5 mid-cap, 4 large-cap, 3 small-cap) with 5 years of synthetic NAV data and pre-calculated metrics.

### 5. Start the server

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

## API Documentation

Once the server is running, visit:

- **Swagger UI**: [http://localhost:8000/docs](http://localhost:8000/docs)
- **ReDoc**: [http://localhost:8000/redoc](http://localhost:8000/redoc)

## Quick Test

After seeding, try:

```bash
# Get ranked mid-cap funds
curl http://localhost:8000/rankings?category=MID_CAP

# Get all funds
curl http://localhost:8000/funds

# Get rankings for a specific category
curl http://localhost:8000/rankings/LARGE_CAP
```

## API Endpoints

### Funds
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/funds` | List all funds with metrics summary |
| POST | `/funds` | Create a new fund |
| GET | `/funds/{id}` | Fund detail with metrics + holdings |
| PUT | `/funds/{id}` | Update fund metadata |
| DELETE | `/funds/{id}` | Soft delete |

### NAV Data
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/funds/{id}/nav/upload` | Upload CSV (columns: date, nav_value) |
| POST | `/nav/bulk-upload` | Multi-fund CSV upload |
| GET | `/funds/{id}/nav` | NAV history (?from=&to=) |

### Calculations
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/calculations/run-all` | Recalculate all funds |
| POST | `/funds/{id}/calculate` | Recalculate one fund |

### Rankings
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/rankings` | Ranked list (with ?category, ?sort_by, ?order, ?limit, ?offset) |
| GET | `/rankings/{category}` | Rankings for one category |

### Factsheets
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/factsheets/upload` | Upload PDF, extract data |
| POST | `/factsheets/confirm` | Confirm and save extracted data |

## Project Structure

```
├── main.py                    # FastAPI application entry point
├── seed.py                    # Database seeding script
├── requirements.txt           # Python dependencies
├── alembic.ini               # Alembic configuration
├── alembic/                  # Database migrations
│   ├── env.py
│   └── versions/
├── app/
│   ├── config.py             # Settings (from .env)
│   ├── database.py           # Async SQLAlchemy setup
│   ├── api/routes/           # FastAPI route handlers
│   │   ├── funds.py
│   │   ├── nav.py
│   │   ├── calculations.py
│   │   ├── rankings.py
│   │   └── factsheets.py
│   ├── services/             # Business logic
│   │   ├── calculation_service.py
│   │   ├── ranking_service.py
│   │   ├── nav_service.py
│   │   └── pdf_service.py
│   ├── repositories/         # Data access layer
│   │   ├── fund_repo.py
│   │   ├── nav_repo.py
│   │   ├── metrics_repo.py
│   │   ├── holdings_repo.py
│   │   └── sector_repo.py
│   ├── models/               # SQLAlchemy ORM models
│   │   ├── enums.py
│   │   ├── fund.py
│   │   ├── nav_history.py
│   │   ├── fund_metrics.py
│   │   ├── holdings.py
│   │   └── sector_allocation.py
│   └── schemas/              # Pydantic request/response schemas
│       ├── fund_schema.py
│       ├── nav_schema.py
│       ├── metrics_schema.py
│       ├── ranking_schema.py
│       └── factsheet_schema.py
└── uploads/                  # Uploaded files (auto-created)
    ├── factsheets/
    └── nav_csvs/
```

## Tech Stack

- **Python 3.11** + **FastAPI**
- **SQLAlchemy 2.0** (async) + **Alembic**
- **PostgreSQL 15**
- **pdfplumber** / **PyPDF2** for PDF parsing
- **Pandas** + **NumPy** for calculations
- **rapidfuzz** for fuzzy name matching
