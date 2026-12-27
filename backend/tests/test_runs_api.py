from fastapi.testclient import TestClient

from tests.conftest import SAMPLE_DIR


def _files(names: list[str] | None = None) -> list:
    pdfs = sorted((SAMPLE_DIR / "invoices").glob("*.pdf"))
    files = [("invoices", (p.name, p.read_bytes(), "application/pdf")) for p in pdfs]
    files.append(("gstr2b", ("gstr2b.json", (SAMPLE_DIR / "gstr2b.json").read_bytes(), "application/json")))
    return files


def test_upload_creates_run_and_extracts(client: TestClient) -> None:
    resp = client.post("/api/runs", files=_files())
    assert resp.status_code == 201, resp.text
    run_id = resp.json()["run_id"]
    detail = client.get(f"/api/runs/{run_id}").json()
    assert detail["period"] == "112026"
    assert detail["status"] == "AWAITING_REVIEW"
    assert detail["buyer_gstin"] == "20AAFCD1234K1Z5"
    assert detail["buyer_state_code"] == "20"
    assert detail["counts"]["invoices"] == 11
    assert detail["counts"]["extracted"] == 11
    assert detail["counts"]["gstr2b_entries"] == 11
    assert detail["counts"]["results"] == 0
    assert any(r["id"] == run_id for r in client.get("/api/runs").json())


def test_upload_rejects_bad_types(client: TestClient) -> None:
    files = [("invoices", ("a.txt", b"hello", "text/plain")),
             ("gstr2b", ("gstr2b.json", b"{}", "application/json"))]
    assert client.post("/api/runs", files=files).status_code == 400


def test_upload_rejects_bad_gstr2b(client: TestClient) -> None:
    files = [("invoices", ("a.pdf", b"%PDF-1.4", "application/pdf")),
             ("gstr2b", ("gstr2b.json", b"not json", "application/json"))]
    resp = client.post("/api/runs", files=files)
    assert resp.status_code == 400
    assert "not valid JSON" in resp.json()["detail"]


def test_broken_pdf_upload_marks_extraction_failed(client: TestClient) -> None:
    files = [("invoices", ("broken.pdf", b"%PDF-1.4 garbage", "application/pdf")),
             ("gstr2b", ("gstr2b.json", (SAMPLE_DIR / "gstr2b.json").read_bytes(), "application/json"))]
    run_id = client.post("/api/runs", files=files).json()["run_id"]
    counts = client.get(f"/api/runs/{run_id}").json()["counts"]
    assert counts["extraction_failed"] == 1


def test_unknown_run_404(client: TestClient) -> None:
    assert client.get("/api/runs/00000000-0000-0000-0000-000000000000").status_code == 404
