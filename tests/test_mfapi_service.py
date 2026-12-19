import httpx
import pytest

from app.services import mfapi_service as mf


@pytest.fixture(autouse=True)
def reset_cache():
    mf._scheme_cache = None
    yield
    mf._scheme_cache = None


async def test_fetch_nav_history_parses_sorts_and_skips_bad(monkeypatch):
    async def fake(url):
        return {"data": [
            {"date": "03-01-2024", "nav": "12.5"},
            {"date": "01-01-2024", "nav": "10.0"},
            {"date": "02-01-2024", "nav": "0"},        # non-positive
            {"date": "bad", "nav": "5"},               # bad date
            {"date": "04-01-2024", "nav": "N.A."},     # bad nav
        ]}
    monkeypatch.setattr(mf, "_request_with_retry", fake)
    recs = await mf.fetch_nav_history("123")
    assert [r["nav_value"] for r in recs] == [10.0, 12.5]
    assert recs[0]["nav_date"].isoformat() == "2024-01-01"


async def test_fetch_all_schemes_normalises_and_caches(monkeypatch):
    calls = []

    async def fake(url):
        calls.append(url)
        return [{"schemeCode": 100033, "schemeName": "Fund A"}]
    monkeypatch.setattr(mf, "_request_with_retry", fake)
    first = await mf.fetch_all_schemes()
    second = await mf.fetch_all_schemes()
    assert first == [{"scheme_code": "100033", "scheme_name": "Fund A"}]
    assert first is second and len(calls) == 1


async def test_search_schemes_ranks_best_first(monkeypatch):
    async def fake(url):
        return [{"schemeCode": 1, "schemeName": "Axis Bluechip Fund"},
                {"schemeCode": 2, "schemeName": "Nippon Small Cap Fund"}]
    monkeypatch.setattr(mf, "_request_with_retry", fake)
    res = await mf.search_schemes("Axis Bluechip Fund")
    assert res[0]["scheme_code"] == "1" and res[0]["score"] == 100.0


async def test_retry_gives_up_after_max_attempts(monkeypatch):
    async def no_sleep(_):
        pass
    monkeypatch.setattr(mf.asyncio, "sleep", no_sleep)
    transport = httpx.MockTransport(lambda req: httpx.Response(503))
    real = httpx.AsyncClient
    monkeypatch.setattr(mf.httpx, "AsyncClient", lambda **kw: real(transport=transport, **kw))
    with pytest.raises(httpx.HTTPStatusError):
        await mf._request_with_retry("https://example.test/mf")


async def test_retry_succeeds_after_transient_failure(monkeypatch):
    async def no_sleep(_):
        pass
    monkeypatch.setattr(mf.asyncio, "sleep", no_sleep)
    state = {"n": 0}

    def handler(req):
        state["n"] += 1
        return httpx.Response(500) if state["n"] < 2 else httpx.Response(200, json={"ok": 1})
    real = httpx.AsyncClient
    monkeypatch.setattr(mf.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    assert await mf._request_with_retry("https://example.test/mf") == {"ok": 1}
    assert state["n"] == 2
