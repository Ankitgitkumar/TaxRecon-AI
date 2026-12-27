"""End-to-end smoke test against a running stack (docker compose up, or uvicorn locally).

Run from backend/:  python -m scripts.smoke_test [--base-url http://localhost:8000] [--timeout 600]
"""

import argparse
import sys
import time
import uuid
from collections.abc import Callable

import httpx

EXPECTED_TOTALS = {
    "itc_in_books": "16290.00",
    "itc_at_risk": "5040.00",
    "safe_to_claim": "11250.00",
    "unclaimed_itc": "720.00",
}
EXPECTED_BY_SUPPLIER = {
    "Patel Plastics": "2100.00",
    "Bose Packaging": "1320.00",
    "Kumar Components": "1080.00",
    "Reddy Wires Ltd": "360.00",
    "Singh Hardware": "180.00",
}


class SmokeFailure(Exception):
    pass


def check(condition: bool, message: str) -> None:
    if not condition:
        raise SmokeFailure(message)


def step(name: str, action: Callable[[], str | None]) -> None:
    try:
        detail = action()
    except (SmokeFailure, httpx.HTTPError, KeyError, ValueError) as exc:
        print(f"FAIL  {name}: {exc}")
        raise SystemExit(1) from exc
    print(f"PASS  {name}" + (f" ({detail})" if detail else ""))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--timeout", type=int, default=600, help="seconds to wait for processing")
    args = parser.parse_args()

    client = httpx.Client(base_url=f"{args.base_url.rstrip('/')}/api", timeout=120)
    state: dict = {}

    def health() -> str:
        body = client.get("/health").raise_for_status().json()
        check(body["status"] == "ok", f"unexpected health {body}")
        check(body["db"] == "ok", "database is down")
        return f"llm_provider={body['llm_provider']}"

    def register() -> str:
        email = f"smoke-{uuid.uuid4().hex[:12]}@example.com"
        me = client.post("/auth/register", json={"email": email, "password": "password123"}).raise_for_status().json()
        check(me["email"] == email, f"register returned {me}")
        return email

    def create_run() -> str:
        state["run_id"] = client.post("/runs/sample").raise_for_status().json()["run_id"]
        return state["run_id"]

    def wait_for_approval() -> str:
        deadline = time.monotonic() + args.timeout
        continued = False
        while time.monotonic() < deadline:
            run = client.get(f"/runs/{state['run_id']}").raise_for_status().json()
            if run["status"] == "AWAITING_REVIEW" and not continued:
                client.post(f"/runs/{state['run_id']}/continue").raise_for_status()
                continued = True
                continue
            if run["status"] == "AWAITING_APPROVAL":
                return f"{run['counts']['results']} results, {run['counts']['emails']} emails"
            check(run["status"] != "FAILED", f"run failed: {run['error']}")
            time.sleep(2)
        raise SmokeFailure(f"still processing after {args.timeout}s")

    def results() -> str:
        rows = client.get(f"/runs/{state['run_id']}/results").raise_for_status().json()
        check(len(rows) == 12, f"expected 12 results, got {len(rows)}")
        return "12 rows"

    def approve_all() -> str:
        emails = client.get(f"/runs/{state['run_id']}/emails").raise_for_status().json()
        check(len(emails) > 0, "no email drafts")
        for email in emails:
            approved = client.post(f"/emails/{email['id']}/approve").raise_for_status().json()
            check(approved["status"] == "APPROVED", f"email {email['id']} not approved")
        return f"{len(emails)} approved"

    def resume() -> str:
        run = client.post(f"/runs/{state['run_id']}/resume").raise_for_status().json()
        check(run["status"] == "COMPLETED", f"status after resume: {run['status']}")
        return "COMPLETED"

    def report() -> str:
        rep = client.get(f"/runs/{state['run_id']}/report").raise_for_status().json()
        for key, expected in EXPECTED_TOTALS.items():
            check(rep[key] == expected, f"{key} = {rep[key]}, expected {expected}")
        by_supplier = {s["supplier_name"]: s["itc_at_risk"] for s in rep["at_risk_by_supplier"]}
        check(by_supplier == EXPECTED_BY_SUPPLIER, f"at risk by supplier = {by_supplier}")
        return f"at risk Rs {rep['itc_at_risk']}"

    print(f"Smoke test against {args.base_url}")
    step("health", health)
    step("register", register)
    step("create sample run", create_run)
    step("processing reaches AWAITING_APPROVAL", wait_for_approval)
    step("12 results", results)
    step("approve all emails", approve_all)
    step("resume run", resume)
    step("report totals", report)
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
