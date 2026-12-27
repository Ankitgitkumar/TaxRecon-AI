"""Settings and wiring used by the single-container cloud deploy."""

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import serve_frontend


@pytest.mark.parametrize("url", [
    "postgres://u:p@ep-x.neon.tech/neondb?sslmode=require",
    "postgresql://u:p@ep-x.neon.tech/neondb?sslmode=require",
    "postgresql+psycopg://u:p@ep-x.neon.tech/neondb?sslmode=require",
])
def test_database_url_gets_psycopg_driver(url: str) -> None:
    assert Settings(DATABASE_URL=url).DATABASE_URL == "postgresql+psycopg://u:p@ep-x.neon.tech/neondb?sslmode=require"


@pytest.mark.parametrize("llm,embedding,expected", [
    ("mock", "", "hash"), ("groq", "", "local"), ("groq", "hash", "hash"), ("mock", "LOCAL", "local"),
])
def test_embedding_provider(llm: str, embedding: str, expected: str) -> None:
    assert Settings(LLM_PROVIDER=llm, EMBEDDING_PROVIDER=embedding).embedding_provider == expected


def test_serve_frontend_spa_fallback(tmp_path: Path) -> None:
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<html>app</html>", encoding="utf-8")
    (tmp_path / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path.parent / "secret.txt").write_text("nope", encoding="utf-8")

    app = FastAPI()

    @app.get("/api/ping")
    def ping() -> dict:
        return {"ok": True}

    serve_frontend(app, tmp_path)
    c = TestClient(app)
    assert c.get("/api/ping").json() == {"ok": True}
    assert c.get("/assets/app.js").text == "console.log(1)"
    assert "app" in c.get("/").text
    assert "app" in c.get("/runs/123/report").text  # client-side route
    assert c.get("/api/unknown").status_code == 404
    assert "nope" not in c.get("/../secret.txt").text
