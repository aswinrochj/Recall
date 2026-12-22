"""Sign-in, sessions and roles through the HTTP API."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import auth
from app.models import Role, User
from tests.conftest import login


def test_me_requires_sign_in(client: TestClient) -> None:
    assert client.get("/auth/me").status_code == 401


def test_dev_login_creates_student_and_session(client: TestClient, db: Session) -> None:
    user = login(client, "Priya@College.edu", "Priya")
    assert user["email"] == "priya@college.edu"
    assert user["role"] == Role.student
    me = client.get("/auth/me")
    assert me.status_code == 200
    assert me.json()["id"] == user["id"]
    assert db.scalar(select(User).where(User.email == "priya@college.edu")) is not None


def test_dev_login_rejects_other_domains(client: TestClient) -> None:
    res = client.post("/auth/dev-login", json={"email": "someone@gmail.com"})
    assert res.status_code == 403


def test_admin_email_gets_admin_role(client: TestClient) -> None:
    assert login(client, "admin@college.edu")["role"] == Role.admin


def test_logout_clears_session(client: TestClient) -> None:
    login(client, "a@college.edu")
    assert client.post("/auth/logout").status_code == 204
    assert client.get("/auth/me").status_code == 401


def test_tampered_cookie_is_rejected(client: TestClient) -> None:
    login(client, "a@college.edu")
    real = client.cookies.get("recall_session")
    client.cookies.clear()
    # Change the signed payload's last characters: the signature no longer matches.
    client.cookies.set("recall_session", real[:-4] + ("AAAA" if real[-4:] != "AAAA" else "BBBB"))
    assert client.get("/auth/me").status_code == 401
    client.cookies.clear()
    client.cookies.set("recall_session", "forged-value")
    assert client.get("/auth/me").status_code == 401


def test_student_cannot_use_admin_routes(client: TestClient) -> None:
    login(client, "student@college.edu")
    assert client.get("/admin/users").status_code == 403


def test_admin_can_change_roles_but_not_demote_self(client: TestClient) -> None:
    student = login(client, "student@college.edu")
    admin = login(client, "admin@college.edu")  # same client: now signed in as admin
    res = client.patch(f"/admin/users/{student['id']}", json={"role": "admin"})
    assert res.status_code == 200 and res.json()["role"] == "admin"
    res = client.patch(f"/admin/users/{admin['id']}", json={"role": "student"})
    assert res.status_code == 400


def test_google_callback_checks_domain(client: TestClient, monkeypatch) -> None:
    """Simulate Google's answer: an outside account must not get a session."""

    async def fake_token(request):
        return {"userinfo": {"email": "x@gmail.com", "email_verified": True, "name": "X"}}

    monkeypatch.setattr(auth.oauth.google, "authorize_access_token", fake_token)
    res = client.get("/auth/callback", follow_redirects=False)
    assert res.status_code == 303
    assert res.headers["location"].endswith("/?error=domain")
    assert client.get("/auth/me").status_code == 401


def test_google_callback_signs_in_college_account(client: TestClient, monkeypatch) -> None:
    async def fake_token(request):
        return {"userinfo": {"email": "kavin@college.edu", "email_verified": True, "name": "Kavin"}}

    monkeypatch.setattr(auth.oauth.google, "authorize_access_token", fake_token)
    res = client.get("/auth/callback", follow_redirects=False)
    assert res.status_code == 303
    assert res.headers["location"].endswith("/dashboard")
    me = client.get("/auth/me").json()
    assert me["email"] == "kavin@college.edu" and me["name"] == "Kavin"


def test_google_login_503_when_not_configured(client: TestClient) -> None:
    # No GOOGLE_CLIENT_ID/SECRET in the test environment.
    assert client.get("/auth/login", follow_redirects=False).status_code == 503
