
### Mutual Fund Analysis Platform

**Project Summary**

A personal-use web application to upload Indian mutual fund factsheets (PDF), ingest NAV history (CSV), calculate performance metrics, and display a ranked list of funds by category. No authentication. No automation yet — all data is uploaded manually. The goal of Phase 1 is: upload data → see a ranked list.

---

**Tech Stack**

| Layer | Choice | Reason |
|---|---|---|
| Backend | Python 3.11 + FastAPI | Async, auto Swagger, fast |
| ORM | SQLAlchemy 2.0 | Type-safe, async support |
| Migrations | Alembic | Schema version control |
| Database | PostgreSQL 15 | Relational, handles time-series well |
| PDF parsing | pdfplumber (primary), PyPDF2 (fallback) | Best for text-heavy factsheets |
| Data processing | Pandas + NumPy | Industry standard for financial calcs |
| Frontend | React 18 + TypeScript + Vite | Fast, typed |
| Styling | TailwindCSS | Utility-first, fast to build |
| Charts | Recharts | Best React-native chart library |
| Config | python-dotenv + .env | Simple env management |

---

**Phase 1 — Core Data Platform (MVP)**

**1. Database Schema**

```sql
funds
  id, name, category, amc, fund_manager,
  expense_ratio, aum, inception_date, created_at

nav_history
  id, fund_id (FK), nav_date, nav_value
  UNIQUE(fund_id, nav_date)

fund_metrics
  fund_id (FK, PK), one_month_return, three_month_return,
  six_month_return, one_year_return, three_year_cagr,
  five_year_cagr, consistency_score, downside_protection_score,
  composite_score, rank_within_category, updated_at

holdings
  id, fund_id (FK), company_name, allocation_pct

sector_allocations
  id, fund_id (FK), sector_name, allocation_pct
```

Categories enum: `LARGE_CAP, MID_CAP, SMALL_CAP, FLEXI_CAP, ELSS, INDEX, DEBT`

**2. NAV Ingestion Service**

- Accept CSV with columns: `date, nav` or `date, scheme_code, nav`
- Parse dates flexibly (DD-MM-YYYY, YYYY-MM-DD, DD/MM/YYYY)
- Upsert on `(fund_id, nav_date)` — no duplicates
- Validate: no future dates, no negative NAVs, no gaps > 10 business days (warn, don't block)
- Endpoint: `POST /funds/{fund_id}/nav/upload`
- Also support: `POST /nav/bulk-upload` (CSV with scheme_code column, auto-matches to funds)

**3. Financial Calculations**

All calculations triggered via: `POST /funds/{fund_id}/calculate` or `POST /calculations/run-all`

*Absolute Return:*
```
return = (end_nav - start_nav) / start_nav × 100
```

*CAGR:*
```
cagr = ((end_nav / start_nav) ^ (1 / years)) - 1
```
For 1M, 3M, 6M: use absolute return (not CAGR — too short a period).
For 1Y, 3Y, 5Y: use CAGR.

*Consistency Score (0–100):*
- Generate all rolling 1-year windows (252 trading days) over the fund's full history
- For each window, check if that window's return beats the average 1Y return of all funds in the same category
- Score = (windows where fund beat category average) / (total windows) × 100
- Minimum 2 years of data required to calculate this

*Downside Protection Score (0–100):*
- Calculate maximum drawdown: largest peak-to-trough decline in NAV history
- Score = 100 - abs(max_drawdown_pct)
- Also calculate: Sortino ratio = (annualised return - risk_free_rate) / downside_deviation
  - Use risk_free_rate = 6.5% (Indian repo rate)
  - Downside deviation = std dev of only negative daily returns × √252

*Composite Ranking Score:*
```
raw_score = (0.30 × 5Y_CAGR)
          + (0.20 × 3Y_CAGR)
          + (0.20 × 1Y_return)
          + (0.20 × consistency_score)
          + (0.10 × downside_protection_score)
```
- Normalize all inputs to 0–100 scale within the same category before applying weights
- This makes scores comparable across categories
- Store both raw_score and normalized composite_score

*Handling missing data:*
- If fund has < 1Y data: calculate only available metrics, leave others NULL
- If fund has < 3Y data: skip 3Y/5Y CAGR, use available
- Never fail silently — log what was skipped and why

**4. API Endpoints — Phase 1**

```
# Fund management
GET    /funds                          → list all funds (with latest metrics)
POST   /funds                          → create fund record
GET    /funds/{id}                     → fund detail
PUT    /funds/{id}                     → update fund metadata
DELETE /funds/{id}                     → soft delete

# NAV
POST   /funds/{id}/nav/upload          → upload CSV for one fund
POST   /nav/bulk-upload                → upload CSV with multiple funds
GET    /funds/{id}/nav                 → NAV history (date range optional)

# Calculations
POST   /calculations/run-all           → recalculate all funds
POST   /funds/{id}/calculate           → recalculate one fund

# Rankings (the main list)
GET    /rankings                       → all funds ranked, filterable
  query params: category, sort_by (score|1y|3y|5y), order (asc|desc), limit, offset
GET    /rankings/{category}            → ranked list for one category

# Factsheets (Phase 2 endpoint stub)
POST   /factsheets/upload              → upload PDF (returns extracted JSON)
```

**Response schema for /rankings:**
```json
{
  "category": "MID_CAP",
  "total": 24,
  "funds": [
    {
      "rank": 1,
      "fund_id": "...",
      "fund_name": "Nippon India Mid Cap Fund",
      "amc": "Nippon",
      "expense_ratio": 1.62,
      "aum_cr": 28400,
      "one_year_return": 41.2,
      "three_year_cagr": 27.8,
      "five_year_cagr": 22.1,
      "consistency_score": 78,
      "composite_score": 84.3
    }
  ]
}
```

---

**Phase 2 — Factsheet PDF Processing**

**5. PDF Upload & Extraction**

- `POST /factsheets/upload` — accepts multipart PDF, stores in `/uploads/factsheets/`
- Extract using pdfplumber, fall back to PyPDF2
- Return structured JSON immediately (no async queue needed for MVP)

**Fields to extract:**
```
fund_name, amc, fund_manager, inception_date,
expense_ratio (%), aum (₹ crores),
top_holdings: [{company, allocation_pct}],
sector_allocations: [{sector, allocation_pct}],
benchmark_index
```

**Extraction strategy:**
- Use regex patterns for numeric fields (expense ratio, AUM)
- Use table extraction (pdfplumber's `.extract_tables()`) for holdings tables
- Fuzzy-match extracted fund name against existing funds table
- If match confidence > 85%: auto-link to fund and update metadata
- If < 85%: return extracted data with `matched_fund_id: null` and let user confirm via UI

**6. Holdings & Sector Storage**

- On confirmed match: upsert holdings and sector_allocations for that fund
- Delete old records for that fund before inserting new ones (factsheet is point-in-time)
- Store `factsheet_date` so you know which month's data it reflects

---

**Phase 3 — Frontend**

**Pages to build:**

*Dashboard (`/`)*
- Cards grid: one card per category (Large Cap, Mid Cap, Small Cap, Flexi Cap, ELSS, Index, Debt)
- Each card: fund count, avg 1Y return, avg score, top fund name
- Click card → goes to category page

*Category Page (`/category/:slug`)*
- Sortable table: Rank, Fund Name, AMC, Expense Ratio, 1Y Return, 3Y CAGR, 5Y CAGR, Score
- Default sort: composite score descending
- Column header click to sort
- Row click → fund detail

*Fund Detail Page (`/funds/:id`)*
- Header: name, AMC, category badge, AUM, expense ratio
- Metrics row: 1M / 3M / 6M / 1Y / 3Y CAGR / 5Y CAGR with colour coding (green if positive)
- NAV chart: line chart, Recharts, date range selector (1Y / 3Y / 5Y / Max)
- Holdings table: top 10, sorted by allocation %
- Sector pie chart: Recharts PieChart

*Comparison Page (`/compare`)*
- Multi-select up to 4 funds (search by name)
- Side-by-side metrics table
- Overlaid NAV line chart (one line per fund, different colors)
- Holdings overlap: which companies appear in multiple funds

---

**Project Structure**

```
/backend
  /app
    /api          → FastAPI routers
    /services     → calculation logic, PDF parsing
    /repositories → database query layer
    /models       → SQLAlchemy models
    /schemas      → Pydantic request/response schemas
  /alembic        → migrations
  main.py
  requirements.txt
  .env.example

/frontend
  /src
    /pages
    /components
    /hooks
    /api          → typed API client
  vite.config.ts
  tailwind.config.ts

README.md         → setup instructions
seed_data.sql     → 5–10 sample funds with NAV history
```

---

**Development Sequence (build in this order)**

1. Set up PostgreSQL + run Alembic migrations
2. Build fund CRUD endpoints
3. Build NAV ingestion (CSV upload + upsert)
4. Build calculation service (returns, CAGR, consistency, composite score)
5. Build `/rankings` endpoint — **this is the MVP milestone. When this returns data, Phase 1 is done.**
6. Build PDF extraction service
7. Build frontend (dashboard → category page → fund detail)
8. Build comparison page last

---

**Seed Data Requirements**

Include at minimum:
- 5 mid-cap funds, 5 large-cap funds, 3 small-cap funds
- 5 years of NAV history per fund (can be synthetic but realistic — typical large-cap grows ~14% CAGR with realistic daily volatility)
- Pre-calculated metrics so the UI shows data immediately on first run

---

**Non-goals for this version**

- Authentication / multi-user
- Automated scraping or scheduled data fetches
- Email alerts or notifications
- Mobile app (build the React web app first; mobile can share the same API later)
- Docker (unnecessary complexity for personal use MVP)

---

## Why This Scoring Formula Is Better

Your original used 40% Five-Year CAGR as the top weight. That's too backward-looking. I've redistributed it for these reasons:

**30% Five-Year CAGR** — still the most important, reflects long-term compounding ability, but reduced from 40% because funds under 5 years would always get penalized unfairly.

**20% Three-Year CAGR** — captures more recent performance cycle, important because fund managers change.

**20% One-Year Return** — captures current momentum. Useful for spotting funds that are accelerating.

**20% Consistency Score** — this is the most underrated metric. A fund that returns 18% every year beats a fund that returns 40% one year and loses 10% the next, *especially for SIP investors*. ValueResearch ignores this. You won't.

**10% Downside Protection** — max drawdown and Sortino ratio. Tells you how badly a fund bleeds in a bad market (like March 2020 or 2022). Critical for risk management.

The normalization step (ranking inputs 0–100 within category before weighting) is crucial — without it, a 5Y CAGR of 22% would dominate a consistency score of 78 just because the units are different.
