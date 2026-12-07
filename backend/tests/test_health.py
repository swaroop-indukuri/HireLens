from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.main import app

ORIGIN = get_settings().frontend_origin


class BrokenSession(Session):
    def execute(self, *args, **kwargs):
        raise RuntimeError("database down")


def broken_db():
    yield BrokenSession()


def test_health_ok():
    r = TestClient(app).get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.json()["database"] == "ok"


def test_health_reports_database_down():
    app.dependency_overrides[get_db] = broken_db
    try:
        r = TestClient(app).get("/health")
    finally:
        app.dependency_overrides.clear()
    assert r.status_code == 503
    assert r.json()["database"] == "error"


def test_cors_allows_frontend_origin():
    r = TestClient(app).get("/health", headers={"Origin": ORIGIN})
    assert r.headers.get("access-control-allow-origin") == ORIGIN


def test_cors_blocks_other_origin():
    r = TestClient(app).get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in r.headers


def test_api_starts_even_if_the_queue_worker_cannot(monkeypatch):
    """Missing storage keys must not stop /health from answering."""
    from fastapi.testclient import TestClient

    import app.main as main
    from app.config import Settings

    monkeypatch.setattr(
        main,
        "settings",
        Settings(worker_enabled=True, storage_backend="supabase", database_url="sqlite://"),
    )
    with TestClient(main.app) as client:
        assert main.app.state.worker is None
        assert client.get("/health").status_code in (200, 503)
