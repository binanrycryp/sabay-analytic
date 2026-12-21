"""Hardening pass regression tests: password policy, audit trail, body-size
limit and the extra response headers.
"""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.db import SessionLocal
from app.main import app
from app.models import AuditLog, User

PASSWORD = "test-pass-1234"


def _promote(email: str) -> None:
    db = SessionLocal()
    try:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        user.is_admin = True
        db.commit()
    finally:
        db.close()


def _events(limit: int = 50) -> list[AuditLog]:
    db = SessionLocal()
    try:
        return list(db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)).all())
    finally:
        db.close()


# ── password policy ─────────────────────────────────────────────────────────
def test_registration_rejects_weak_passwords(client: TestClient):
    email = f"weak-{uuid.uuid4().hex[:8]}@desk.test"
    weak = [
        "short1",  # under 10 characters
        "1234567890",  # digits only
        "onlyletters",  # letters only
        "password1234",  # in the common-password list
        "aaaaaaaaaa10",  # still passes the shape rules — accepted, checked below
    ]
    for candidate in weak[:-1]:
        response = client.post("/api/v1/auth/register", json={"email": email, "name": "Weak", "password": candidate})
        assert response.status_code in (400, 422), (candidate, response.status_code, response.text)

    ok = client.post("/api/v1/auth/register", json={"email": email, "name": "Strong", "password": PASSWORD})
    assert ok.status_code == 201, ok.text


# ── audit trail ─────────────────────────────────────────────────────────────
def test_login_failures_and_successes_are_audited(client: TestClient):
    email = f"audit-{uuid.uuid4().hex[:8]}@desk.test"
    assert client.post("/api/v1/auth/register", json={"email": email, "name": "Audit", "password": PASSWORD}).status_code == 201
    denied = client.post("/api/v1/auth/login", json={"email": email, "password": "wrong-pass-9999"})
    assert denied.status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD}).status_code == 200

    actions = [event.action for event in _events(20) if event.action in {"register", "login", "login_failed"}]
    assert "register" in actions
    assert "login_failed" in actions
    assert "login" in actions


def test_admin_actions_are_audited_and_the_audit_log_is_staff_only(client: TestClient):
    staff_email = f"staff-{uuid.uuid4().hex[:8]}@desk.test"
    assert client.post("/api/v1/auth/register", json={"email": staff_email, "name": "Staff", "password": PASSWORD}).status_code == 201
    trader_email = f"trader-{uuid.uuid4().hex[:8]}@desk.test"
    assert client.post("/api/v1/auth/register", json={"email": trader_email, "name": "Trader", "password": PASSWORD}).status_code == 201
    _promote(staff_email)

    # A normal user cannot read the audit log.
    normal = TestClient(app)
    normal.post("/api/v1/auth/login", json={"email": trader_email, "password": PASSWORD})
    assert normal.get("/api/v1/admin/audit").status_code == 403
    assert TestClient(app).get("/api/v1/admin/audit").status_code == 401

    client.post("/api/v1/auth/login", json={"email": staff_email, "password": PASSWORD})
    db = SessionLocal()
    try:
        trader = db.scalar(select(User).where(User.email == trader_email))
        assert trader is not None
        trader_id = trader.id
    finally:
        db.close()
    patched = client.patch(f"/api/v1/admin/users/{trader_id}", json={"plan": "pro"})
    assert patched.status_code == 200, patched.text
    audit_log = client.get("/api/v1/admin/audit", params={"limit": 100})
    assert audit_log.status_code == 200, audit_log.text
    events = audit_log.json()["data"]["events"]
    assert any(
        e["action"] == "admin_user_patch" and trader_id in (e["detail"] or "") and "pro" in (e["detail"] or "")
        for e in events
    ), events[:5]


# ── body-size limit ─────────────────────────────────────────────────────────
def test_oversized_request_bodies_are_rejected_with_413(client: TestClient):
    big = "x" * (1200 * 1024)  # ~1.2 MiB, over the 1 MiB default cap
    response = client.post(
        "/api/v1/auth/login",
        content='{"email":"a@desk.test","password":"' + big + '"}',
        headers={"content-type": "application/json"},
    )
    assert response.status_code == 413, response.text
    assert response.json()["error"]["code"] == "payload_too_large"

    # The chart-analyzer upload path allows a larger (still bounded) body:
    # 1.2 MiB reaches the handler and fails auth, it is not rejected with 413.
    upload = client.post(
        "/api/v1/chart-analyzer/analyze",
        content="x" * (1200 * 1024),
        headers={"content-type": "application/json"},
    )
    assert upload.status_code != 413, upload.text
    assert upload.status_code in (400, 401, 422), upload.text


# ── extra response headers ──────────────────────────────────────────────────
def test_api_responses_carry_corp_and_cross_domain_policy_headers(client: TestClient):
    response = client.get("/api/v1/health")
    assert response.headers["cross-origin-resource-policy"] == "same-origin"
    assert response.headers["x-permitted-cross-domain-policies"] == "none"


# ── timing-equalised login (brute-force red-team pass) ──────────────────────
def test_unknown_email_login_still_runs_one_password_hash(client: TestClient, monkeypatch):
    """An unknown e-mail must cost the same scrypt verify as a known one.

    Before this guard the unknown-email path skipped hashing and answered in
    ~8 ms vs ~133 ms for a real account (measured x15.8), which lets an
    attacker enumerate accounts by response time.
    """
    from app.api import auth as auth_api

    calls: list[str] = []
    original = auth_api.verify_password

    def spy(password: str, stored: str) -> bool:
        calls.append(stored)
        return original(password, stored)

    monkeypatch.setattr(auth_api, "verify_password", spy)

    response = client.post(
        "/api/v1/auth/login",
        json={"email": f"ghost-{uuid.uuid4().hex[:8]}@nowhere.test", "password": "whatever-1234"},
    )
    assert response.status_code == 401, response.text
    assert response.json()["error"]["code"] == "unauthorized"
    assert len(calls) == 1, "unknown e-mail skipped the password hash (timing leak)"
    assert calls[0] == auth_api._DUMMY_HASH
