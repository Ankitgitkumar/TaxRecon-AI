"""Shared fixtures. Tests always run with the offline mock LLM and an in-memory checkpointer."""

import os
import tempfile
import uuid
from collections.abc import Iterator
from pathlib import Path

# Must be set before any `app.` import so Settings picks them up.
os.environ["LLM_PROVIDER"] = "mock"
os.environ["CHECKPOINTER"] = "memory"
os.environ["UPLOAD_DIR"] = str(Path(tempfile.mkdtemp(prefix="gst-uploads-")))

import psycopg  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.config import settings  # noqa: E402
from app.db import configure_engine, init_db  # noqa: E402

PG_URL = os.environ.get("TEST_DATABASE_URL", settings.DATABASE_URL)
SAMPLE_DIR = settings.sample_dir


def _postgres_reachable() -> bool:
    try:
        dsn = PG_URL.replace("postgresql+psycopg://", "postgresql://")
        with psycopg.connect(dsn, connect_timeout=2):
            return True
    except Exception:  # noqa: BLE001
        return False


POSTGRES_UP = _postgres_reachable()


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if POSTGRES_UP:
        return
    if os.environ.get("REQUIRE_DB") == "1":  # CI: never skip DB tests silently
        pytest.exit(f"REQUIRE_DB=1 but PostgreSQL is not reachable at {PG_URL}", returncode=1)
    skip = pytest.mark.skip(reason="PostgreSQL is not reachable")
    for item in items:
        if "needs_db" in item.keywords:
            item.add_marker(skip)


def _reset_agent() -> None:
    """Drop the cached LangGraph graph so each test gets a fresh checkpointer."""
    try:
        from app.agent import graph
    except ImportError:
        return
    graph.reset_graph()


@pytest.fixture
def sqlite_db(tmp_path: Path) -> Iterator[None]:
    """A throwaway SQLite database (portable subset of the schema, no pgvector operators)."""
    engine = configure_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    assert init_db()
    _reset_agent()
    yield
    engine.dispose()
    configure_engine()


@pytest.fixture
def pg_db() -> Iterator[None]:
    engine = configure_engine(PG_URL)
    assert init_db()
    _reset_agent()
    yield
    engine.dispose()
    configure_engine()


def register(client: TestClient, email: str | None = None, password: str = "password123") -> dict:
    """Create an account. The TestClient keeps the gst_session cookie."""
    email = email or f"user-{uuid.uuid4().hex[:12]}@example.com"
    resp = client.post("/api/auth/register", json={"email": email, "password": password})
    assert resp.status_code == 201, resp.text
    return resp.json()


@pytest.fixture
def client(sqlite_db: None) -> Iterator[TestClient]:
    from app.main import app

    with TestClient(app) as c:
        register(c)
        yield c


@pytest.fixture
def pg_client(pg_db: None) -> Iterator[TestClient]:
    from app.main import app

    with TestClient(app) as c:
        register(c)
        yield c
