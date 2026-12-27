"""Review pause, invoice corrections, and the buyer GSTIN chosen at upload."""

from fastapi.testclient import TestClient

from app.services.buyer import resolve_buyer
from tests.conftest import SAMPLE_DIR


def _gstr2b() -> bytes:
    return (SAMPLE_DIR / "gstr2b.json").read_bytes()


def test_buyer_resolution_rules() -> None:
    assert resolve_buyer("20aafcd1234k1z5") == ("20AAFCD1234K1Z5", "20")
    assert resolve_buyer("20AAFCD1234K1Z5", "27AAPFU0939F1ZV", None) == ("27AAPFU0939F1ZV", "27")
    assert resolve_buyer("20AAFCD1234K1Z5", None, "29") == ("20AAFCD1234K1Z5", "29")
    assert resolve_buyer(None, None, None) == (None, None)
    assert resolve_buyer("not-a-gstin") == ("NOT-A-GSTIN", None)


def test_upload_buyer_override_and_rejection(client: TestClient) -> None:
    pdf = ("invoices", ("a.pdf", b"%PDF-1.4", "application/pdf"))
    gstr = ("gstr2b", ("gstr2b.json", _gstr2b(), "application/json"))
    ok = client.post(
        "/api/runs",
        files=[pdf, gstr],
        data={"buyer_gstin": "27AAPFU0939F1ZV", "buyer_state_code": "27"},
    )
    assert ok.status_code == 201, ok.text
    detail = client.get(f"/api/runs/{ok.json()['run_id']}").json()
    assert detail["buyer_gstin"] == "27AAPFU0939F1ZV"
    assert detail["buyer_state_code"] == "27"

    bad_gstin = client.post("/api/runs", files=[pdf, gstr], data={"buyer_gstin": "SHORT"})
    assert bad_gstin.status_code == 400
    bad_state = client.post("/api/runs", files=[pdf, gstr], data={"buyer_state_code": "7"})
    assert bad_state.status_code == 400


def test_review_edits_then_locks(client: TestClient) -> None:
    files = [("invoices", ("broken.pdf", b"%PDF-1.4 garbage", "application/pdf")),
             ("gstr2b", ("gstr2b.json", _gstr2b(), "application/json"))]
    run_id = client.post("/api/runs", files=files).json()["run_id"]
    assert client.get(f"/api/runs/{run_id}/results").json() == []

    invoices = client.get(f"/api/runs/{run_id}/invoices").json()
    assert len(invoices) == 1
    assert invoices[0]["extraction_status"] == "EXTRACTION_FAILED"
    invoice_id = invoices[0]["id"]

    fixed = client.patch(f"/api/runs/{run_id}/invoices/{invoice_id}", json={
        "supplier_name": "Fixed Supplier",
        "supplier_gstin": "20AABCU9603R1ZM",
        "invoice_no": "FIX-1",
        "invoice_date": "01-11-2026",
        "taxable_value": "1000",
        "cgst": "90",
        "sgst": "90",
        "igst": "0",
        "rate": "18",
        "total": "1180",
    })
    assert fixed.status_code == 200, fixed.text
    body = fixed.json()
    assert body["extraction_status"] == "EXTRACTED"
    assert body["extraction_error"] is None
    assert body["taxable_value"] == "1000.00"
    assert body["invoice_date"] == "2026-11-01"

    blank = client.patch(f"/api/runs/{run_id}/invoices/{invoice_id}", json={"supplier_name": "  "})
    assert blank.status_code == 200
    assert blank.json()["extraction_status"] == "EXTRACTION_FAILED"

    continued = client.post(f"/api/runs/{run_id}/continue")
    assert continued.status_code == 200, continued.text
    assert continued.json()["status"] == "AWAITING_APPROVAL"
    locked = client.patch(f"/api/runs/{run_id}/invoices/{invoice_id}", json={"invoice_no": "TOO-LATE"})
    assert locked.status_code == 409
    assert client.post(f"/api/runs/{run_id}/continue").status_code == 409
