from fastapi.testclient import TestClient

from app.database import get_db
from main import app
from app.services import ranking_service


def test_root_health():
    with TestClient(app) as c:
        r = c.get("/")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_rankings_endpoint_uses_service(monkeypatch):
    async def fake_db():
        yield object()

    async def fake_rankings(db, category=None, **kw):
        return {"category": category.value if category else "ALL", "total": 0,
                "generated_at": "now", "funds": []}
    app.dependency_overrides[get_db] = fake_db
    monkeypatch.setattr(ranking_service, "get_rankings", fake_rankings)
    try:
        with TestClient(app) as c:
            ok = c.get("/rankings?category=MID_CAP")
            bad = c.get("/rankings?category=NOPE")
    finally:
        app.dependency_overrides.clear()
    assert ok.status_code == 200 and ok.json()["category"] == "MID_CAP"
    assert bad.status_code == 422


def test_pydantic_schema_defaults():
    from app.schemas.nav_schema import NAVUploadResponse
    assert NAVUploadResponse(inserted=1, updated=0, skipped=0).warnings == []
