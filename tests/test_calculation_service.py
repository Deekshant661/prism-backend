import math

import pandas as pd
import pytest

from app.models.enums import DataSufficiency
from app.services import calculation_service as cs


def make_df(values, start="2020-01-01", freq="D"):
    dates = pd.date_range(start, periods=len(values), freq=freq)
    return pd.DataFrame({"nav_date": dates, "nav_value": [float(v) for v in values]})


def test_clean_metric():
    assert cs._clean_metric(None) is None
    assert cs._clean_metric(float("nan")) is None
    assert cs._clean_metric(float("inf")) is None
    assert cs._clean_metric(1.234567) == 1.2346


def test_min_max_normalize():
    assert cs._min_max_normalize([0, 5, 10]) == [0.0, 50.0, 100.0]
    assert cs._min_max_normalize([None, 1, 3]) == [None, 0.0, 100.0]
    # fewer than 2 valid values or all equal -> neutral 50
    assert cs._min_max_normalize([7, None]) == [50.0, None]
    assert cs._min_max_normalize([4, 4, 4]) == [50.0, 50.0, 50.0]


def test_data_sufficiency_thresholds():
    assert cs.determine_data_sufficiency(make_df([])) == DataSufficiency.INSUFFICIENT
    assert cs.determine_data_sufficiency(make_df([1])) == DataSufficiency.INSUFFICIENT
    assert cs.determine_data_sufficiency(make_df(range(1, 201))) == DataSufficiency.INSUFFICIENT
    assert cs.determine_data_sufficiency(make_df([1] * 400)) == DataSufficiency.PARTIAL
    assert cs.determine_data_sufficiency(make_df([1] * 1900)) == DataSufficiency.FULL


def test_max_drawdown():
    assert cs.calculate_max_drawdown(make_df([100, 120, 90, 110])) == -25.0
    assert cs.calculate_max_drawdown(make_df([1, 2, 3])) == 0.0
    assert cs.calculate_max_drawdown(make_df([5])) is None


def test_downside_protection_score():
    assert cs.calculate_downside_protection_score(None) is None
    assert cs.calculate_downside_protection_score(-25.0) == 75.0
    assert cs.calculate_downside_protection_score(-150.0) == 0


def test_fund_age():
    df = make_df([1] * 366)  # 365 day span
    age = cs.calculate_fund_age(df)
    assert age["fund_age_days"] == 365
    assert age["fund_age_years"] == 1.0
    assert cs.calculate_fund_age(make_df([]))["fund_age_days"] is None


def test_calculate_returns_flat_growth():
    # NAV doubles every year-ish: simple monotonic series over ~2 years
    n = 731
    df = make_df([100 + i * 0.1 for i in range(n)])
    r = cs.calculate_returns(df)
    assert r["one_month_return"] > 0
    assert r["one_year_return"] > 0
    # ~2Y of history does not cover 3Y/5Y windows
    assert r["three_year_cagr"] is None
    assert r["five_year_cagr"] is None


def test_calculate_returns_long_history_fills_cagr():
    df = make_df([100 + i * 0.1 for i in range(365 * 6)])
    r = cs.calculate_returns(df)
    assert r["three_year_cagr"] > 0
    assert r["five_year_cagr"] > 0


def test_composite_scores_tolerate_none_cagr():
    out = cs.calculate_composite_scores([
        {"one_year_return": 5.0, "three_year_cagr": None, "five_year_cagr": None},
        {"one_year_return": 1.0, "three_year_cagr": 9.0, "five_year_cagr": None},
    ])
    assert all(o["composite_score"] is not None for o in out)


def test_calculate_returns_empty():
    assert all(v is None for v in cs.calculate_returns(make_df([])).values())


def test_ten_year_cagr_requires_history():
    assert cs.calculate_ten_year_cagr(make_df([1] * 400)) is None


def test_sharpe_sortino_vol_need_30_points():
    short = make_df([100 + i for i in range(10)])
    assert cs.calculate_sharpe_ratio(short) is None
    assert cs.calculate_sortino_ratio(short) is None
    assert cs.calculate_annualised_volatility(short) is None


def test_zero_volatility_gives_no_sharpe():
    flat = make_df([100] * 60)
    assert cs.calculate_sharpe_ratio(flat) is None
    assert cs.calculate_annualised_volatility(flat) == 0.0


def test_sortino_none_without_negative_days():
    up = make_df([100 + i for i in range(60)])
    assert cs.calculate_sortino_ratio(up) is None


def test_volatility_and_sharpe_on_alternating_series():
    vals = [100, 101, 100.5, 102, 100] * 12
    df = make_df(vals)
    vol = cs.calculate_annualised_volatility(df)
    assert vol is not None and vol > 0
    assert cs.calculate_sharpe_ratio(df) is not None
    assert cs.calculate_sortino_ratio(df) is not None


def test_rolling_returns():
    assert cs.calculate_rolling_returns(make_df([1] * 100))["rolling_1y_min"] is None
    df = make_df([100.0 * (1.001 ** i) for i in range(400)])
    r = cs.calculate_rolling_returns(df)
    expected = ((1.001 ** 252) - 1) * 100
    assert math.isclose(r["rolling_1y_mean"], expected, rel_tol=1e-3)
    assert r["rolling_1y_std"] < 0.01


def test_consistency_score_needs_two_years():
    df = make_df([100] * 400)
    assert cs.calculate_consistency_score(df, {}) is None


def test_consistency_score_beats_category():
    n = 900
    good = make_df([100 * 1.001 ** i for i in range(n)])
    bad = make_df([100 * 1.0002 ** i for i in range(n)])
    cat = {"g": good, "b": bad}
    assert cs.calculate_consistency_score(good, cat) == 100.0
    assert cs.calculate_consistency_score(bad, cat) == 0.0


def test_composite_scores_weighted_and_normalised():
    keys = list(cs.WEIGHTS)
    best = {k: 10.0 for k in keys}
    worst = {k: 0.0 for k in keys}
    out = cs.calculate_composite_scores([best, worst])
    assert out[0]["composite_score"] == 100.0
    assert out[1]["composite_score"] == 0.0
    assert math.isclose(sum(cs.WEIGHTS.values()), 1.0)


def test_composite_scores_missing_metrics_are_reweighted():
    out = cs.calculate_composite_scores([{"one_year_return": 5.0}, {"one_year_return": 1.0}])
    assert out[0]["composite_score"] == 100.0
    out = cs.calculate_composite_scores([{}])
    assert out[0]["composite_score"] is None
    assert cs.calculate_composite_scores([]) == []


def test_ranking_eligibility():
    ok = {"data_sufficiency": DataSufficiency.FULL, "one_year_return": 1, "composite_score": 1}
    assert cs.determine_ranking_eligibility(ok, 800) == (True, None)
    elig, reason = cs.determine_ranking_eligibility(ok, 749)
    assert not elig and "749" in reason
    assert not cs.determine_ranking_eligibility({**ok, "data_sufficiency": DataSufficiency.INSUFFICIENT}, 800)[0]
    assert not cs.determine_ranking_eligibility({**ok, "one_year_return": None}, 800)[0]
    assert not cs.determine_ranking_eligibility({**ok, "composite_score": None}, 800)[0]


def test_nav_to_dataframe_sorts():
    from datetime import date
    from types import SimpleNamespace as NS
    recs = [NS(nav_date=date(2020, 1, 3), nav_value=3), NS(nav_date=date(2020, 1, 1), nav_value=1)]
    df = cs._nav_to_dataframe(recs)
    assert list(df["nav_value"]) == [1, 3]
    assert cs._nav_to_dataframe([]).empty
