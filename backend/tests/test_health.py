import pytest
from fastapi.testclient import TestClient

from app.db import configure_engine


def test_health_with_db(client: TestClient) -> None:
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "db": "ok", "llm_provider": "mock"}


def test_health_db_down_still_200() -> None:
    from app.main import app

    configure_engine("postgresql+psycopg://gst:gst@127.0.0.1:1/none?connect_timeout=1")
    try:
        with TestClient(app) as c:
            resp = c.get("/api/health")
        assert resp.status_code == 200
        assert resp.json()["db"] == "down"
    finally:
        configure_engine()


@pytest.mark.needs_db
def test_health_postgres(pg_client: TestClient) -> None:
    assert pg_client.get("/api/health").json()["db"] == "ok"
