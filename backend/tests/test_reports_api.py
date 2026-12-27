import csv
import io

from fastapi.testclient import TestClient


def _sample_run(c: TestClient) -> str:
    resp = c.post("/api/runs/sample")
    assert resp.status_code == 201, resp.text
    run_id = resp.json()["run_id"]
    continued = c.post(f"/api/runs/{run_id}/continue")
    assert continued.status_code == 200, continued.text
    assert continued.json()["status"] == "AWAITING_APPROVAL"
    return run_id


def test_results_rows(client: TestClient) -> None:
    run_id = _sample_run(client)
    rows = client.get(f"/api/runs/{run_id}/results").json()
    assert len(rows) == 12
    sh = next(r for r in rows if r["invoice_no"] == "SH-5520")
    assert sh["status"] == "AMOUNT_MISMATCH"
    assert sh["total_tax"] == "1620.00" and sh["itc_at_risk"] == "180.00"
    assert sh["issues"][0]["code"] == "AMOUNT_MISMATCH"
    assert sh["explanation"]
    missing = next(r for r in rows if r["status"] == "MISSING_IN_BOOKS")
    assert missing["total_tax"] == "720.00" and missing["unclaimed_itc"] == "720.00"


def test_report_totals(client: TestClient) -> None:
    run_id = _sample_run(client)
    rep = client.get(f"/api/runs/{run_id}/report").json()
    assert rep["itc_in_books"] == "16290.00"
    assert rep["itc_at_risk"] == "5040.00"
    assert rep["safe_to_claim"] == "11250.00"
    assert rep["unclaimed_itc"] == "720.00"
    assert [(s["supplier_name"], s["itc_at_risk"]) for s in rep["at_risk_by_supplier"]] == [
        ("Patel Plastics", "2100.00"), ("Bose Packaging", "1320.00"), ("Kumar Components", "1080.00"),
        ("Reddy Wires Ltd", "360.00"), ("Singh Hardware", "180.00"),
    ]
    assert rep["at_risk_by_status"]["MISSING_IN_2B"] == "1320.00"
    assert rep["counts_by_status"]["MATCHED"] == 5
    assert sum(rep["counts_by_status"].values()) == 12


def test_report_csv(client: TestClient) -> None:
    run_id = _sample_run(client)
    resp = client.get(f"/api/runs/{run_id}/report.csv")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/csv")
    rows = list(csv.DictReader(io.StringIO(resp.text)))
    assert len(rows) == 12
    assert {"invoice_no", "status", "itc_at_risk"} <= set(rows[0])


def test_report_unknown_run(client: TestClient) -> None:
    assert client.get("/api/runs/00000000-0000-0000-0000-000000000000/report").status_code == 404
