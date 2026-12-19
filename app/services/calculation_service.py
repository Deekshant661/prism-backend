"""
Calculation service — computes all performance metrics for mutual funds.

Implements:
- Absolute returns (1M, 3M, 6M)
- CAGR (1Y, 3Y, 5Y, 10Y)
- Max drawdown
- Sharpe ratio
- Sortino ratio
- Annualised volatility
- Rolling 1Y returns (min, max, mean, std)
- Downside protection score
- Consistency score (rolling 1Y windows vs category mean)
- Composite score (weighted, category-normalized)
- Ranking within category
- Fund age (from NAV history span)
- Ranking eligibility (min 750 records, non-NULL metrics)
- Return-based sub-ranks (1Y, 5Y, 10Y within category)

Never raises exceptions on missing data — logs warnings and continues.
"""

import logging
import uuid
from datetime import date, timedelta
from typing import Optional
import math

import numpy as np
import pandas as pd
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import DataSufficiency, FundCategory
from app.repositories.fund_repo import FundRepository
from app.repositories.metrics_repo import MetricsRepository
from app.repositories.nav_repo import NAVRepository

logger = logging.getLogger(__name__)

# Risk-free rate (6.5% annualized — Indian 10Y government bond)
RISK_FREE_RATE = 0.065

# Composite score weights (updated with sharpe ratio)
WEIGHTS = {
    "five_year_cagr": 0.25,
    "three_year_cagr": 0.20,
    "one_year_return": 0.15,
    "consistency_score": 0.20,
    "downside_protection_score": 0.10,
    "sharpe_ratio": 0.10,
}

# Minimum NAV records for ranking eligibility (~3 years of trading days)
MIN_NAV_RECORDS = 750

def _clean_metric(value):
    if value is None:
        return None

    if math.isnan(value):
        return None

    if math.isinf(value):
        return None

    return round(float(value), 4)

def _nav_to_dataframe(nav_records) -> pd.DataFrame:
    """Convert NAV records to a sorted pandas DataFrame."""
    if not nav_records:
        return pd.DataFrame(columns=["nav_date", "nav_value"])

    data = [{"nav_date": r.nav_date, "nav_value": r.nav_value} for r in nav_records]
    df = pd.DataFrame(data)
    df["nav_date"] = pd.to_datetime(df["nav_date"])
    df = df.sort_values("nav_date").reset_index(drop=True)
    return df


def _get_nav_at_date(df: pd.DataFrame, target_date: date) -> Optional[float]:
    """Get NAV value at or closest before the target date."""
    if df.empty:
        return None
    target = pd.Timestamp(target_date)
    mask = df["nav_date"] <= target
    if mask.any():
        return float(df.loc[mask, "nav_value"].iloc[-1])
    return None


def _get_nav_on_or_after(df: pd.DataFrame, target_date: date) -> Optional[float]:
    """Get NAV value at or closest after the target date."""
    if df.empty:
        return None
    target = pd.Timestamp(target_date)
    mask = df["nav_date"] >= target
    if mask.any():
        return float(df.loc[mask, "nav_value"].iloc[0])
    return None


def determine_data_sufficiency(df: pd.DataFrame) -> DataSufficiency:
    """Classify data sufficiency based on NAV history length."""
    if df.empty or len(df) < 2:
        return DataSufficiency.INSUFFICIENT

    first_date = df["nav_date"].iloc[0]
    last_date = df["nav_date"].iloc[-1]
    history_days = (last_date - first_date).days

    if history_days >= 365 * 5:
        return DataSufficiency.FULL
    elif history_days >= 365:
        return DataSufficiency.PARTIAL
    else:
        return DataSufficiency.INSUFFICIENT


def calculate_returns(df: pd.DataFrame) -> dict:
    """
    Calculate absolute returns (1M, 3M, 6M) and CAGR (1Y, 3Y, 5Y).
    Uses exact calendar days, not fixed trading-day assumptions.
    """
    results = {
        "one_month_return": None,
        "three_month_return": None,
        "six_month_return": None,
        "one_year_return": None,
        "three_year_cagr": None,
        "five_year_cagr": None,
    }

    if df.empty or len(df) < 2:
        return results

    end_date = df["nav_date"].iloc[-1].date() if isinstance(df["nav_date"].iloc[-1], pd.Timestamp) else df["nav_date"].iloc[-1]
    end_nav = float(df["nav_value"].iloc[-1])

    # Absolute returns: (end - start) / start * 100
    periods_abs = {
        "one_month_return": timedelta(days=30),
        "three_month_return": timedelta(days=90),
        "six_month_return": timedelta(days=180),
    }
    for key, delta in periods_abs.items():
        start_date = end_date - delta
        start_nav = _get_nav_on_or_after(df, start_date)
        if start_nav and start_nav > 0:
            results[key] = round(((end_nav - start_nav) / start_nav) * 100, 4)

    # CAGR: ((end/start)^(1/years) - 1) * 100
    periods_cagr = {
        "one_year_return": 1,
        "three_year_cagr": 3,
        "five_year_cagr": 5,
    }
    for key, years in periods_cagr.items():
        start_date = end_date - timedelta(days=int(365.25 * years))
        # History must cover the whole window; otherwise leave None
        if df["nav_date"].iloc[0] > pd.Timestamp(start_date):
            continue
        start_nav = _get_nav_on_or_after(df, start_date)
        if start_nav and start_nav > 0:
            # Use exact calendar days for precision
            actual_start_row = df[df["nav_date"] >= pd.Timestamp(start_date)]
            if actual_start_row.empty:
                continue
            actual_start_date = actual_start_row["nav_date"].iloc[0]
            actual_days = (df["nav_date"].iloc[-1] - actual_start_date).days
            actual_years = actual_days / 365.25
            if actual_years > 0:
                cagr = (((end_nav / start_nav) ** (1 / actual_years)) - 1) * 100
                results[key] = round(cagr, 4)

    return results


def calculate_ten_year_cagr(df: pd.DataFrame) -> Optional[float]:
    """
    Calculate 10-year CAGR. Returns None if fund has < 10 years of history.
    """
    if df.empty or len(df) < 2:
        return None

    end_date = df["nav_date"].iloc[-1].date() if isinstance(df["nav_date"].iloc[-1], pd.Timestamp) else df["nav_date"].iloc[-1]
    end_nav = float(df["nav_value"].iloc[-1])

    start_date = end_date - timedelta(days=int(365.25 * 10))
    start_nav = _get_nav_on_or_after(df, start_date)

    if not start_nav or start_nav <= 0:
        return None

    actual_start_row = df[df["nav_date"] >= pd.Timestamp(start_date)]
    if actual_start_row.empty:
        return None

    actual_start_date = actual_start_row["nav_date"].iloc[0]
    actual_days = (df["nav_date"].iloc[-1] - actual_start_date).days
    actual_years = actual_days / 365.25

    # Only return if we actually have ~10 years of data
    if actual_years < 9.5:
        return None

    cagr = (((end_nav / start_nav) ** (1 / actual_years)) - 1) * 100
    return _clean_metric(cagr)


def calculate_fund_age(df: pd.DataFrame) -> dict:
    """Calculate fund age from NAV history span."""
    if df.empty or len(df) < 2:
        return {"fund_age_days": None, "fund_age_years": None}

    first_date = df["nav_date"].iloc[0]
    last_date = df["nav_date"].iloc[-1]
    days = (last_date - first_date).days
    return {
        "fund_age_days": int(days),
        "fund_age_years": round(days / 365.25, 1),
    }


def determine_ranking_eligibility(
    metrics: dict, nav_count: int
) -> tuple[bool, Optional[str]]:
    """
    Determine if a fund is eligible to appear in rankings.
    Returns (is_eligible, reason_if_not).
    """
    if nav_count < MIN_NAV_RECORDS:
        return False, f"Insufficient NAV history ({nav_count} records, minimum {MIN_NAV_RECORDS})"
    if metrics.get("data_sufficiency") == DataSufficiency.INSUFFICIENT:
        return False, "data_sufficiency is INSUFFICIENT"
    if metrics.get("one_year_return") is None:
        return False, "one_year_return is NULL"
    if metrics.get("composite_score") is None:
        return False, "composite_score is NULL"
    return True, None


def calculate_max_drawdown(df: pd.DataFrame) -> Optional[float]:
    """
    Calculate maximum drawdown (peak-to-trough % decline).
    Returns a negative percentage (e.g., -25.0 means 25% drawdown).
    """
    if df.empty or len(df) < 2:
        return None

    nav_values = df["nav_value"].values
    peak = nav_values[0]
    max_dd = 0.0

    for nav in nav_values:
        if nav > peak:
            peak = nav
        drawdown = (nav - peak) / peak * 100
        if drawdown < max_dd:
            max_dd = drawdown

    return round(max_dd, 4)


def calculate_sharpe_ratio(df: pd.DataFrame) -> Optional[float]:
    """
    Sharpe ratio = (annualised_return - risk_free_rate) / annualised_volatility.
    """
    if df.empty or len(df) < 30:
        return None

    daily_returns = df["nav_value"].pct_change().dropna()
    if daily_returns.empty:
        return None

    annualised_return = float(daily_returns.mean() * 252)
    annualised_vol = float(daily_returns.std() * np.sqrt(252))

    if (
        annualised_vol == 0
        or math.isnan(annualised_vol)
        or math.isinf(annualised_vol)
    ):
        return None

    sharpe = (annualised_return - RISK_FREE_RATE) / annualised_vol

    return _clean_metric(sharpe)


def calculate_sortino_ratio(df: pd.DataFrame) -> Optional[float]:
    """
    Sortino ratio = (annualised_return - risk_free_rate) / downside_deviation.
    Only considers negative returns for the denominator.

    Returns None (ratio undefined) when there are fewer than 30 points, no
    down days, or the downside deviation is 0/NaN/inf (e.g. a single down day,
    or identical down days, gives no measurable spread).
    """
    if df.empty or len(df) < 30:
        return None

    daily_returns = df["nav_value"].pct_change().dropna()
    if daily_returns.empty:
        return None

    annualised_return = float(daily_returns.mean() * 252)
    downside_returns = daily_returns[daily_returns < 0]

    if downside_returns.empty:
        return None

    downside_deviation = float(
    downside_returns.std() * np.sqrt(252)
    )

    if (
        downside_deviation == 0
        or math.isnan(downside_deviation)
        or math.isinf(downside_deviation)
    ):
        return None

    sortino = (
        annualised_return - RISK_FREE_RATE
    ) / downside_deviation

    return _clean_metric(sortino)


def calculate_annualised_volatility(df: pd.DataFrame) -> Optional[float]:
    """
    Annualised volatility = daily_return_std * sqrt(252) * 100 (expressed as %).
    """
    if df.empty or len(df) < 30:
        return None

    daily_returns = df["nav_value"].pct_change().dropna()
    if daily_returns.empty:
        return None

    volatility = float(
        daily_returns.std() * np.sqrt(252) * 100
    )

    return _clean_metric(volatility)


def calculate_rolling_returns(df: pd.DataFrame) -> dict:
    """
    Generate all rolling 1Y windows (252 trading days).
    Returns min, max, mean, std of all rolling 1Y returns.
    """
    result = {
        "rolling_1y_min": None,
        "rolling_1y_max": None,
        "rolling_1y_mean": None,
        "rolling_1y_std": None,
    }

    if df.empty or len(df) < 252:
        return result

    nav_values = df["nav_value"].values
    rolling_returns = []

    for i in range(len(nav_values) - 252):
        start_nav = nav_values[i]
        end_nav = nav_values[i + 252]
        if start_nav <= 0 or end_nav <= 0:
            continue
        ret = ((end_nav - start_nav) / start_nav) * 100
        rolling_returns.append(ret)

    if not rolling_returns:
        return result

    result["rolling_1y_min"] = round(float(np.min(rolling_returns)), 4)
    result["rolling_1y_max"] = round(float(np.max(rolling_returns)), 4)
    result["rolling_1y_mean"] = round(float(np.mean(rolling_returns)), 4)
    result["rolling_1y_std"] = round(float(np.std(rolling_returns)), 4)

    return result


def calculate_downside_protection_score(max_drawdown_pct: Optional[float]) -> Optional[float]:
    """Score = 100 - abs(max_drawdown_pct), clipped to [0, 100]."""
    if max_drawdown_pct is None:
        return None
    score = 100 - abs(max_drawdown_pct)
    return round(max(0, min(100, score)), 4)


def calculate_consistency_score(
    fund_nav_df: pd.DataFrame,
    category_nav_dfs: dict[uuid.UUID, pd.DataFrame],
) -> Optional[float]:
    """
    Consistency Score:
    - Generate all rolling 1-year windows across full NAV history
    - For each window, check if the fund's 1Y return beats the mean 1Y return
      of all funds in the same category (for that same window)
    - Score = (windows beating category average / total windows) * 100
    - Requires minimum 2 years of data
    """
    if fund_nav_df.empty or len(fund_nav_df) < 2:
        return None

    first_date = fund_nav_df["nav_date"].iloc[0]
    last_date = fund_nav_df["nav_date"].iloc[-1]
    history_days = (last_date - first_date).days

    if history_days < 730:  # < 2 years
        return None

    # Generate monthly rolling windows (step by ~30 days for efficiency)
    windows_beating = 0
    total_windows = 0

    # Use monthly steps for rolling windows
    current_start = first_date
    one_year = pd.Timedelta(days=365)

    while current_start + one_year <= last_date:
        window_end = current_start + one_year

        # Fund's return for this window
        fund_start_nav = _get_nav_on_or_after(fund_nav_df, current_start.date() if isinstance(current_start, pd.Timestamp) else current_start)
        fund_end_nav = _get_nav_at_date(fund_nav_df, window_end.date() if isinstance(window_end, pd.Timestamp) else window_end)

        if fund_start_nav and fund_end_nav and fund_start_nav > 0:
            fund_return = ((fund_end_nav - fund_start_nav) / fund_start_nav) * 100

            # Category mean return for this window
            cat_returns = []
            for fid, cat_df in category_nav_dfs.items():
                cat_start = _get_nav_on_or_after(cat_df, current_start.date() if isinstance(current_start, pd.Timestamp) else current_start)
                cat_end = _get_nav_at_date(cat_df, window_end.date() if isinstance(window_end, pd.Timestamp) else window_end)
                if cat_start and cat_end and cat_start > 0:
                    cat_returns.append(((cat_end - cat_start) / cat_start) * 100)

            if cat_returns:
                category_mean = np.mean(cat_returns)
                total_windows += 1
                if fund_return > category_mean:
                    windows_beating += 1

        current_start += pd.Timedelta(days=30)  # Monthly step

    if total_windows == 0:
        return None

    score = (windows_beating / total_windows) * 100
    return round(score, 4)


def _min_max_normalize(values: list[Optional[float]]) -> list[Optional[float]]:
    """Min-max normalize a list of values to [0, 100]. None values stay None."""
    valid_vals = [
        v for v in values
        if v is not None
        and not math.isnan(v)
        and not math.isinf(v)
    ]
    if len(valid_vals) < 2:
        # Can't normalize with fewer than 2 values
        return [50.0 if v is not None else None for v in values]

    min_val = min(valid_vals)
    max_val = max(valid_vals)

    if max_val == min_val:
        return [50.0 if v is not None else None for v in values]

    result = []
    for v in values:
        if v is None:
            result.append(None)
        else:
            result.append(round(((v - min_val) / (max_val - min_val)) * 100, 4))
    return result


def calculate_composite_scores(
    category_metrics: list[dict],
) -> list[dict]:
    """
    Calculate composite scores for all funds in a category.
    Normalizes each input metric to 0-100 within the category (min-max scaling),
    then applies weights.
    """
    if not category_metrics:
        return []

    # Extract raw values for normalization
    metric_keys = list(WEIGHTS.keys())
    raw_values = {key: [m.get(key) for m in category_metrics] for key in metric_keys}

    # Normalize each metric within category
    normalized = {key: _min_max_normalize(raw_values[key]) for key in metric_keys}

    # Calculate weighted composite score
    for i, metrics in enumerate(category_metrics):
        weighted_sum = 0.0
        weight_sum = 0.0

        for key, weight in WEIGHTS.items():
            norm_val = normalized[key][i]
            if norm_val is not None:
                weighted_sum += weight * norm_val
                weight_sum += weight

        if weight_sum > 0:
            score = weighted_sum / weight_sum

            if math.isnan(score) or math.isinf(score):
                metrics["composite_score"] = None
            else:
                metrics["composite_score"] = round(score, 4)
        else:
            metrics["composite_score"] = None

    return category_metrics


async def run_for_fund(
    fund_id: uuid.UUID,
    db: AsyncSession,
    category_nav_dfs: Optional[dict[uuid.UUID, pd.DataFrame]] = None,
) -> dict:
    """
    Calculate all metrics for a single fund.
    If category_nav_dfs is provided, uses it for consistency score.
    Otherwise, fetches category data from DB.
    """
    nav_repo = NAVRepository(db)
    fund_repo = FundRepository(db)

    fund = await fund_repo.get_by_id(fund_id)
    if fund is None:
        logger.warning(f"Fund {fund_id} not found, skipping calculations")
        return {}

    nav_records = await nav_repo.get_nav_history(fund_id)
    df = _nav_to_dataframe(nav_records)

    # Determine data sufficiency
    sufficiency = determine_data_sufficiency(df)
    metrics = {"fund_id": fund_id, "data_sufficiency": sufficiency}

    # Fund age — always calculated, even for insufficient data
    age = calculate_fund_age(df)
    metrics.update(age)

    if sufficiency == DataSufficiency.INSUFFICIENT:
        logger.warning(f"Fund {fund.name} ({fund_id}): insufficient data (<1Y), skipping calculations")
        metrics["ranking_eligible"] = False
        metrics["ineligibility_reason"] = "data_sufficiency is INSUFFICIENT"
        return metrics

    # Calculate returns
    returns = calculate_returns(df)
    metrics.update(returns)

    # 10-Year CAGR
    metrics["ten_year_cagr"] = calculate_ten_year_cagr(df)

    # Calculate risk metrics
    max_dd = calculate_max_drawdown(df)
    metrics["max_drawdown"] = max_dd

    downside_score = calculate_downside_protection_score(max_dd)
    metrics["downside_protection_score"] = downside_score

    # Advanced analytics
    metrics["sharpe_ratio"] = calculate_sharpe_ratio(df)
    metrics["sortino_ratio"] = calculate_sortino_ratio(df)
    metrics["annualised_volatility"] = calculate_annualised_volatility(df)

    # Rolling returns
    rolling = calculate_rolling_returns(df)
    metrics.update(rolling)

    # Calculate consistency score (needs category data)
    if category_nav_dfs is None:
        # Fetch category data
        category_funds = await fund_repo.get_by_category(fund.category)
        cat_fund_ids = [f.id for f in category_funds]
        cat_nav_records = await nav_repo.get_all_nav_for_category_funds(cat_fund_ids)

        category_nav_dfs = {}
        for record in cat_nav_records:
            if record.fund_id not in category_nav_dfs:
                category_nav_dfs[record.fund_id] = []
            category_nav_dfs[record.fund_id].append(record)

        category_nav_dfs = {
            fid: _nav_to_dataframe(records)
            for fid, records in category_nav_dfs.items()
        }

    consistency = calculate_consistency_score(df, category_nav_dfs)
    metrics["consistency_score"] = consistency

    logger.info(
        f"Calculated metrics for {fund.name}: "
        f"1Y={returns.get('one_year_return')}, "
        f"3Y={returns.get('three_year_cagr')}, "
        f"5Y={returns.get('five_year_cagr')}, "
        f"10Y={metrics.get('ten_year_cagr')}, "
        f"sharpe={metrics.get('sharpe_ratio')}, "
        f"sortino={metrics.get('sortino_ratio')}, "
        f"volatility={metrics.get('annualised_volatility')}, "
        f"consistency={consistency}, "
        f"downside={downside_score}, "
        f"age={age.get('fund_age_years')}yrs"
    )

    return metrics


async def run_for_all(db: AsyncSession) -> dict:
    """
    Recalculate metrics for every non-deleted fund, then rank within each category.
    Returns summary of what was calculated.
    """
    fund_repo = FundRepository(db)
    nav_repo = NAVRepository(db)
    metrics_repo = MetricsRepository(db)

    all_funds = await fund_repo.list_all()
    logger.info(f"Running calculations for {len(all_funds)} funds")

    # Group funds by category
    category_funds: dict[FundCategory, list] = {}
    for fund in all_funds:
        category_funds.setdefault(fund.category, []).append(fund)

    summary = {"total_funds": len(all_funds), "categories": {}}

    for category, funds in category_funds.items():
        logger.info(f"Processing category {category.value}: {len(funds)} funds")

        # Pre-fetch all NAV data for this category
        cat_fund_ids = [f.id for f in funds]
        cat_nav_records = await nav_repo.get_all_nav_for_category_funds(cat_fund_ids)

        # Group by fund
        nav_by_fund: dict[uuid.UUID, list] = {}
        for record in cat_nav_records:
            nav_by_fund.setdefault(record.fund_id, []).append(record)

        category_nav_dfs = {
            fid: _nav_to_dataframe(records)
            for fid, records in nav_by_fund.items()
        }

        # Calculate metrics for each fund
        category_metrics_list = []
        nav_counts = {}  # fund_id -> nav record count
        for fund in funds:
            metrics = await run_for_fund(fund.id, db, category_nav_dfs)
            if metrics:
                # Track NAV count from the DataFrame we already built
                nav_count = len(nav_by_fund.get(fund.id, []))
                nav_counts[fund.id] = nav_count
                category_metrics_list.append(metrics)

        # Calculate composite scores (needs category-level normalization)
        category_metrics_list = calculate_composite_scores(category_metrics_list)

        # Set ranking eligibility AFTER composite scores are calculated
        eligible_count = 0
        for metrics in category_metrics_list:
            fund_id = metrics["fund_id"]
            nav_count = nav_counts.get(fund_id, 0)
            eligible, reason = determine_ranking_eligibility(metrics, nav_count)
            metrics["ranking_eligible"] = eligible
            metrics["ineligibility_reason"] = reason
            if eligible:
                eligible_count += 1

        # Save metrics
        for metrics in category_metrics_list:
            await metrics_repo.upsert(metrics)
        # Flush to ensure all upserted data is visible to rank queries
        await db.flush()

        # Update ranks within category (eligible only)
        await metrics_repo.update_ranks(category)

        # Update return-based sub-ranks (eligible only)
        await metrics_repo.update_return_ranks(category)

        summary["categories"][category.value] = {
            "funds_processed": len(category_metrics_list),
            "funds_with_data": sum(
                1 for m in category_metrics_list
                if m.get("data_sufficiency") != DataSufficiency.INSUFFICIENT
            ),
            "ranking_eligible": eligible_count,
        }

    logger.info(f"Calculation complete: {summary}")
    return summary
