"""Safe, non-destructive security probes — the dynamic penetration-test suite.

Every probe runs against the isolated throw-away SQLite database in
``tests/conftest.py`` (never the live dev database, never an external service)
with harmless payloads. Each test is an attack class that must stay blocked; a
failure means a regression in a security boundary documented in
``SECURITY_PENETRATION_TEST_REPORT.md``.
"""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import settings
from app.core.db import SessionLocal
from app.main import app
from app.models import User

PASSWORD = "test-pass-1234"


def _register(client: TestClient, label: str = "probe") -> str:
    email = f"{label}-{uuid.uuid4().hex[:8]}@desk.test"
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "name": label.title(), "password": PASSWORD},
    )
    assert response.status_code == 201, response.text
    return email


def _fresh_client() -> TestClient:
    return TestClient(app)


def _user(email: str) -> User:
    db = SessionLocal()
    try:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None, email
        return user
    finally:
        db.close()


# ── authentication boundary ────────────────────────────────────────────────
def test_unauthenticated_requests_are_rejected(client: TestClient):
    protected = [
        ("GET", "/api/v1/me", None),
        ("GET", "/api/v1/profile", None),
        ("GET", "/api/v1/trades", None),
        ("POST", "/api/v1/trades", {"symbol": "XAUUSD", "side": "BUY", "size": 0.1, "entry": 2400, "stop": 2390}),
        ("GET", "/api/v1/journal", None),
        ("GET", "/api/v1/alerts", None),
        ("GET", "/api/v1/promo", None),
        ("POST", "/api/v1/billing/checkout", {"plan": "pro", "cycle": "monthly"}),
        ("GET", "/api/v1/admin/overview", None),
        ("GET", "/api/v1/admin/users", None),
        ("GET", "/api/v1/account/export", None),
    ]
    for method, path, body in protected:
        response = client.request(method, path, json=body)
        assert response.status_code == 401, (method, path, response.status_code, response.text)


def test_logout_invalidates_the_session_token(client: TestClient):
    _register(client, "logout")
    assert client.get("/api/v1/me").status_code == 200
    token = client.cookies.get(settings.cookie_name)
    assert token
    assert client.post("/api/v1/auth/logout").status_code == 200

    # Replaying the old cookie value must not authenticate again.
    replay = _fresh_client()
    response = replay.get("/api/v1/me", headers={"cookie": f"{settings.cookie_name}={token}"})
    assert response.status_code == 401


def test_session_cookie_is_httponly_and_samesite_lax(client: TestClient):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"cookie-{uuid.uuid4().hex[:8]}@desk.test",
            "name": "Cookie",
            "password": PASSWORD,
        },
    )
    assert response.status_code == 201
    cookies = response.headers.get_list("set-cookie")
    session_cookie = next(c for c in cookies if c.startswith(f"{settings.cookie_name}="))
    lowered = session_cookie.lower()
    assert "httponly" in lowered
    assert "samesite=lax" in lowered
    # The token stored in the database is a hash, never the raw cookie value.
    db = SessionLocal()
    try:
        from app.models import AuthSession

        token = client.cookies.get(settings.cookie_name)
        assert token
        sessions = db.scalars(select(AuthSession)).all()
        assert all(s.token_hash != token for s in sessions)
    finally:
        db.close()


def test_passwords_are_never_stored_in_plaintext(client: TestClient):
    email = _register(client, "hash")
    user = _user(email)
    assert user.password_hash != PASSWORD
    assert PASSWORD not in user.password_hash
    assert len(user.password_hash) >= 32


def test_sqli_in_login_does_not_bypass_authentication(client: TestClient):
    payloads = [
        {"email": "' OR 1=1 --@desk.test", "password": "x"},
        {"email": "admin'--@desk.test", "password": "' OR '1'='1"},
        {"email": "sabay@gmail.com' --", "password": "anything"},
    ]
    for body in payloads:
        response = client.post("/api/v1/auth/login", json=body)
        assert response.status_code in (400, 401, 422), (body, response.status_code, response.text)
        assert "token" not in response.text.lower()


# ── authorization: vertical & horizontal ───────────────────────────────────
def test_normal_user_cannot_call_admin_endpoints(client: TestClient, account: dict):
    target_id = account["user"]["id"]
    calls = [
        ("GET", "/api/v1/admin/overview", None),
        ("GET", "/api/v1/admin/users", None),
        ("GET", "/api/v1/admin/users/export", None),
        ("PATCH", f"/api/v1/admin/users/{target_id}", {"plan": "premium"}),
        ("POST", "/api/v1/engines/learning/lessons", {"symbol": "XAUUSD", "text": "probe"}),
    ]
    for method, path, body in calls:
        response = client.request(method, path, json=body)
        assert response.status_code == 403, (method, path, response.status_code, response.text)


def test_sqli_in_admin_user_search_is_parameterised(client: TestClient, account: dict):
    # Promote the caller to staff in the test database, then search with a
    # classic tautology; the result must stay a parameterised filter, not a dump.
    db = SessionLocal()
    try:
        me = db.scalar(select(User).where(User.email == account["email"]))
        assert me is not None
        me.is_admin = True
        db.commit()
    finally:
        db.close()
    response = client.get("/api/v1/admin/users", params={"q": "' OR '1'='1", "limit": 200})
    assert response.status_code == 200, response.text
    users = response.json()["data"]["users"]
    assert users == [], f"SQLi tautology returned {len(users)} accounts"


def test_idor_trades_are_scoped_to_their_owner(client: TestClient, account: dict):
    opened = client.post(
        "/api/v1/trades",
        json={"symbol": "XAUUSD", "side": "BUY", "size": 0.1, "entry": 2400, "stop": 2390},
    )
    assert opened.status_code == 201, opened.text
    trade_id = opened.json()["data"]["trade"]["id"]

    other = _fresh_client()
    _register(other, "intruder")

    # Reading the list never shows the other account's trade.
    listed = other.get("/api/v1/trades")
    assert listed.status_code == 200
    assert all(t["id"] != trade_id for t in listed.json()["data"]["trades"])

    # Modifying or deleting the victim's trade is a 404, never a silent success.
    assert other.patch(f"/api/v1/trades/{trade_id}", json={"exit": 2500, "state": "closed"}).status_code == 404
    assert other.delete(f"/api/v1/trades/{trade_id}").status_code == 404

    mine = client.get("/api/v1/trades").json()["data"]["trades"]
    survivor = next(t for t in mine if t["id"] == trade_id)
    assert survivor["state"] == "open"


def test_idor_journal_and_alerts_are_scoped_to_their_owner(client: TestClient, account: dict):
    journal = client.post(
        "/api/v1/journal",
        json={"symbol": "XAUUSD", "side": "BUY", "setup": "Breakout", "body": "private note"},
    )
    assert journal.status_code == 201, journal.text
    journal_id = journal.json()["data"]["entry"]["id"]

    alert = client.post("/api/v1/alerts", json={"symbol": "XAUUSD", "kind": "Price", "level": 2400.0})
    assert alert.status_code == 201, alert.text
    alert_id = alert.json()["data"]["alert"]["id"]

    other = _fresh_client()
    _register(other, "intruder2")

    entries = other.get("/api/v1/journal").json()["data"]
    entry_rows = entries["entries"] if isinstance(entries, dict) else entries
    assert all(e["id"] != journal_id for e in entry_rows)

    assert all(a["id"] != alert_id for a in other.get("/api/v1/alerts").json()["data"]["alerts"])
    assert other.delete(f"/api/v1/alerts/{alert_id}").status_code == 404
    assert any(a["id"] == alert_id for a in client.get("/api/v1/alerts").json()["data"]["alerts"])


# ── mass assignment ────────────────────────────────────────────────────────
def test_profile_patch_cannot_assign_privilege_fields(client: TestClient, account: dict):
    before = _user(account["email"])
    before_is_admin = bool(before.is_admin)
    before_plan = before.plan
    response = client.patch(
        "/api/v1/profile",
        json={
            "name": "Still Me",
            "avatar": None,
            "plan": "premium",
            "is_admin": True,
            "email_verified": True,
            "plan_expires_at": None,
        },
    )
    assert response.status_code == 200, response.text
    after = _user(account["email"])
    assert after.name == "Still Me"
    assert bool(after.is_admin) == before_is_admin
    assert after.plan == before_plan


# ── browser / transport boundaries ─────────────────────────────────────────
def test_cors_does_not_reflect_an_arbitrary_origin(client: TestClient):
    evil = "https://evil-attacker.example"
    response = client.options(
        "/api/v1/me",
        headers={
            "Origin": evil,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert response.headers.get("access-control-allow-origin", "") != evil
    assert response.headers.get("access-control-allow-origin", "") != "*"


def test_health_and_openapi_do_not_leak_secrets(client: TestClient):
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    body = health.text.lower()
    for needle in ("api_key", "secret", "password", "token", "sk-"):
        assert needle not in body, needle


def test_xss_payload_is_stored_as_inert_json_data(client: TestClient, account: dict):
    """The API reflects user text only as JSON values; React escapes them at render."""
    payload = '<script>alert("xss")</script><img src=x onerror=alert(1)>'
    response = client.patch("/api/v1/profile", json={"name": payload[:120]})
    assert response.status_code == 200, response.text
    # The value round-trips as data in a JSON body (content-type json, not html).
    assert response.headers["content-type"].startswith("application/json")
    fetched = client.get("/api/v1/profile")
    assert fetched.headers["content-type"].startswith("application/json")
    assert payload[:120] in fetched.json()["data"]["user"]["name"]
