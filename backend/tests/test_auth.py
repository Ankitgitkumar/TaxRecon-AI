"""Accounts and sessions. Runs and emails belong to the logged-in user."""

from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import SAMPLE_DIR, register


def test_register_login_logout_and_me(client: TestClient) -> None:
    me = client.get("/api/me")
    assert me.status_code == 200
    email = me.json()["email"]

    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/me").status_code == 401

    logged_in = client.post("/api/auth/login", json={"email": email.upper(), "password": "password123"})
    assert logged_in.status_code == 200
    assert logged_in.json()["email"] == email
    assert client.get("/api/me").json()["email"] == email

    assert client.post("/api/auth/login", json={"email": email, "password": "wrong-password"}).status_code == 401
    assert client.post("/api/auth/register", json={"email": email, "password": "password123"}).status_code == 409


def test_bearer_token_and_anonymous_401(client: TestClient) -> None:
    token = client.cookies.get("gst_session")
    assert token
    with TestClient(app) as anon:
        assert anon.get("/api/health").status_code == 200
        assert anon.get("/api/me").status_code == 401
        assert anon.get("/api/runs").status_code == 401
        authed = anon.get("/api/me", headers={"Authorization": f"Bearer {token}"})
        assert authed.status_code == 200


def test_other_user_cannot_see_run_or_email(client: TestClient) -> None:
    files = [("invoices", ("a.pdf", b"%PDF-1.4 garbage", "application/pdf")),
             ("gstr2b", ("gstr2b.json", (SAMPLE_DIR / "gstr2b.json").read_bytes(), "application/json"))]
    run_id = client.post("/api/runs", files=files).json()["run_id"]

    with TestClient(app) as other:
        register(other, password="password123")
        assert other.get(f"/api/runs/{run_id}").status_code == 404
        assert other.get(f"/api/runs/{run_id}/invoices").status_code == 404
        assert other.get(f"/api/runs/{run_id}/results").status_code == 404
        assert other.get(f"/api/runs/{run_id}/emails").status_code == 404
        assert other.post(f"/api/runs/{run_id}/continue").status_code == 404

    assert any(row["id"] == run_id for row in client.get("/api/runs").json())
