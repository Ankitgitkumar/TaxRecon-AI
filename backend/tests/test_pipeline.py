"""End-to-end: upload → AWAITING_REVIEW → continue → AWAITING_APPROVAL → approve → COMPLETED."""

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.db import SessionLocal
from app.services.rules_rag import ingest_rules
from tests.conftest import SAMPLE_DIR, register

EXPECTED_EMAIL_SUPPLIERS = {"Bose Packaging", "Singh Hardware", "Kumar Components", "Patel Plastics",
                            "Reddy Wires Ltd", "Sharma Traders"}


def _upload(c: TestClient) -> str:
    files = [("invoices", (p.name, p.read_bytes(), "application/pdf"))
             for p in sorted((SAMPLE_DIR / "invoices").glob("*.pdf"))]
    files.append(("gstr2b", ("gstr2b.json", (SAMPLE_DIR / "gstr2b.json").read_bytes(), "application/json")))
    resp = c.post("/api/runs", files=files)
    assert resp.status_code == 201, resp.text
    return resp.json()["run_id"]


def _full_flow(c: TestClient) -> None:
    with SessionLocal() as db:
        ingest_rules(db, settings.rules_dir)

    run_id = _upload(c)
    run = c.get(f"/api/runs/{run_id}").json()
    assert run["status"] == "AWAITING_REVIEW", run["error"]
    assert run["counts"]["results"] == 0
    assert c.post(f"/api/runs/{run_id}/resume").status_code == 409

    continued = c.post(f"/api/runs/{run_id}/continue")
    assert continued.status_code == 200, continued.text
    run = c.get(f"/api/runs/{run_id}").json()
    assert run["status"] == "AWAITING_APPROVAL", run["error"]
    assert run["counts"]["results"] == 12
    assert c.post(f"/api/runs/{run_id}/continue").status_code == 409

    # Resume is refused while drafts are pending.
    assert c.post(f"/api/runs/{run_id}/resume").status_code == 409

    emails = c.get(f"/api/runs/{run_id}/emails").json()
    assert {e["supplier_name"] for e in emails} == EXPECTED_EMAIL_SUPPLIERS
    for e in emails:
        assert e["body"].rstrip().endswith("Accounts Team, Diamond Electronics Pvt Ltd")
    kumar = next(e for e in emails if e["supplier_name"] == "Kumar Components")
    assert "KC/2026/051" in kumar["body"] and "KC/2026/045" not in kumar["body"]

    edited = c.put(f"/api/emails/{kumar['id']}", json={"subject": "Edited subject"}).json()
    assert edited["subject"] == "Edited subject"

    for e in emails:
        assert c.post(f"/api/emails/{e['id']}/approve").json()["status"] == "APPROVED"
    assert c.put(f"/api/emails/{kumar['id']}", json={"body": "late edit"}).status_code == 409

    resumed = c.post(f"/api/runs/{run_id}/resume")
    assert resumed.status_code == 200, resumed.text
    assert resumed.json()["status"] == "COMPLETED"
    assert c.post(f"/api/runs/{run_id}/resume").status_code == 409


def test_full_pipeline_sqlite(client: TestClient) -> None:
    _full_flow(client)


@pytest.mark.needs_db
def test_full_pipeline_postgres(pg_client: TestClient) -> None:
    _full_flow(pg_client)


@pytest.mark.needs_db
def test_full_pipeline_postgres_checkpointer(pg_db: None, monkeypatch: pytest.MonkeyPatch) -> None:
    """Same flow with the production LangGraph checkpointer (PostgresSaver)."""
    from app.agent import graph
    from app.main import app

    monkeypatch.setattr(settings, "CHECKPOINTER", "postgres")
    graph.reset_graph()
    try:
        with TestClient(app) as c:
            register(c)
            _full_flow(c)
        assert graph._pg_connection is not None  # PostgresSaver was really used
    finally:
        graph.reset_graph()


def test_continue_without_checkpoint(client: TestClient) -> None:
    """A lost checkpointer still matches the invoices already stored for the run."""
    from app.agent import graph

    run_id = _upload(client)
    graph.reset_graph()
    resp = client.post(f"/api/runs/{run_id}/continue")
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "AWAITING_APPROVAL"
    assert client.get(f"/api/runs/{run_id}/results").json()


def test_explanations_written(client: TestClient) -> None:
    run_id = _upload(client)
    continued = client.post(f"/api/runs/{run_id}/continue")
    assert continued.status_code == 200, continued.text
    with SessionLocal() as db:
        from sqlalchemy import select

        from app.models import MatchResult

        rows = list(db.scalars(select(MatchResult)))
    unexplained = [r.invoice_no for r in rows if r.status != "MATCHED" and not r.explanation]
    assert rows and not unexplained
    assert all(r.explanation is None for r in rows if r.status == "MATCHED")
    assert run_id


def test_llm_subject_line_is_stripped_from_email_body() -> None:
    from app.services.email_drafter import strip_subject_line

    assert strip_subject_line("Subject: Fix invoice\n\nDear team,\nThanks") == "Dear team,\nThanks"
    assert strip_subject_line("Dear team,\nSubject: stays") == "Dear team,\nSubject: stays"
