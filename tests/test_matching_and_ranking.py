import pytest

from app.services import matching_service as ms
from app.services import ranking_service as rs

SCHEMES = [
    {"scheme_code": "1", "scheme_name": "HDFC Mid Cap Opportunities Fund - Regular Plan - Growth"},
    {"scheme_code": "2", "scheme_name": "HDFC Mid Cap Opportunities Fund - Direct Plan - Growth"},
    {"scheme_code": "3", "scheme_name": "Axis Bluechip Fund - Direct Plan - Growth"},
]


def test_clean_scheme_name_strips_plan_suffix():
    assert ms._clean_scheme_name("HDFC Mid Cap Fund - Direct Plan - Growth") == "hdfc mid cap fund"
    assert ms._clean_scheme_name("  Some Fund - Growth ") == "some fund"


def test_is_direct_growth():
    assert ms._is_direct_growth("X - Direct Plan - Growth")
    assert not ms._is_direct_growth("X - Regular Plan - Growth")
    assert not ms._is_direct_growth("X - Direct Plan - IDCW")


async def test_match_prefers_direct_growth():
    m = await ms.match_fund_to_scheme("HDFC Mid Cap Opportunities Fund", SCHEMES)
    assert m["scheme_code"] == "2"
    assert m["confidence"] >= 80


async def test_match_returns_none_below_threshold():
    assert await ms.match_fund_to_scheme("Totally Unrelated Name", SCHEMES) is None


async def test_match_empty_scheme_list():
    assert await ms.match_fund_to_scheme("anything", []) is None


@pytest.mark.parametrize("age,expected", [
    (None, None), (0.5, "6 months"), (0.08, "0 months"), (0.09, "1 month"),
    (1.0, "1.0 years"), (3.46, "3.5 years"),
])
def test_format_fund_age(age, expected):
    assert rs._format_fund_age(age) == expected


def test_category_to_fund_type_covers_all_categories():
    from app.models.enums import FundCategory
    assert {c.value for c in FundCategory} == set(rs.CATEGORY_TO_FUND_TYPE)
