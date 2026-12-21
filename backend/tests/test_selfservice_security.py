"""Self-service account security: password change/reset, weak-password flag
(RT-06), e-mail 2FA, expiry reminders, symbol validation and limiter pruning.
"""

from __future__ import annotations

import asyncio
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.db import SessionLocal
from app.core.security import hash_password, new_id
from app.core.timeutil import now_ms
from app.main import app
from app.models import AuditLog, User

PASSWORD = "test-pass-1234"
NEW_PASSWORD = "Str0ng-Pass-9876"


def _register(client: TestClient, password: str = PASSWORD) -> tuple[str, str]:
    email = f"self-{uuid.uuid4().hex[:8]}@desk.test"
    response = client.post("/api/v1/auth/register", json={"email": email, "name": "Self", "password": password})
    assert response.status_code == 201, response.text
    return email, password


def _promote(email: str) -> None:
    db = SessionLocal()
    try:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        user.is_admin = True
        db.commit()
    finally:
        db.close()


def _audit_actions(limit: int = 80) -> list[str]:
    db = SessionLocal()
    try:
        return [row.action for row in db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)).all()]
    finally:
        db.close()


def _insert_legacy_user(email: str, password: str) -> None:
    db = SessionLocal()
    try:
        now = now_ms()
        db.add(
            User(
                id=new_id("usr"),
                email=email,
                name="Legacy",
                password_hash=hash_password(password),
                plan="free",
                email_verified=True,
                created_at=now,
            )
        )
        db.commit()
    finally:
        db.close()


# ── password change ─────────────────────────────────────────────────────────
def test_password_change_revokes_other_sessions_and_requires_current(client: TestClient):
    email, _ = _register(client)
    second = TestClient(app)
    assert second.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD}).status_code == 200

    wrong = client.post(
        "/api/v1/auth/password/change",
        json={"current_password": "not-the-password", "new_password": NEW_PASSWORD},
    )
    assert wrong.status_code == 400, wrong.text

    weak = client.post(
        "/api/v1/auth/password/change",
        json={"current_password": PASSWORD, "new_password": "password1234"},
    )
    assert weak.status_code in (400, 422), weak.text

    changed = client.post(
        "/api/v1/auth/password/change",
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
    )
    assert changed.status_code == 200, changed.text
    # The current session survives; the other device is signed out.
    assert client.get("/api/v1/me").status_code == 200
    assert second.get("/api/v1/me").status_code == 401

    fresh = TestClient(app)
    assert fresh.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD}).status_code == 401
    assert fresh.post("/api/v1/auth/login", json={"email": email, "password": NEW_PASSWORD}).status_code == 200
    assert "password_changed" in _audit_actions()


# ── forgot / reset ──────────────────────────────────────────────────────────
def test_password_reset_flow_unknown_email_is_indistinguishable(client: TestClient):
    response = client.post("/api/v1/auth/password/forgot", json={"email": f"ghost-{uuid.uuid4().hex[:6]}@desk.test"})
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["requested"] is True
    assert "debug_code" not in data


def test_password_reset_with_emailed_code_revokes_sessions_and_consumes_code(client: TestClient):
    email, _ = _register(client)
    second = TestClient(app)
    assert second.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD}).status_code == 200

    forgot = client.post("/api/v1/auth/password/forgot", json={"email": email})
    assert forgot.status_code == 200, forgot.text
    code = forgot.json()["data"]["debug_code"]

    wrong = client.post(
        "/api/v1/auth/password/reset",
        json={"email": email, "code": "000000", "new_password": NEW_PASSWORD},
    )
    assert wrong.status_code == 400, wrong.text

    weak = client.post(
        "/api/v1/auth/password/reset",
        json={"email": email, "code": code, "new_password": "1234567890"},
    )
    assert weak.status_code in (400, 422), weak.text

    done = client.post(
        "/api/v1/auth/password/reset",
        json={"email": email, "code": code, "new_password": NEW_PASSWORD},
    )
    assert done.status_code == 200, done.text
    # Both old sessions are gone; old password refused, new password works.
    assert client.get("/api/v1/me").status_code == 401
    assert second.get("/api/v1/me").status_code == 401
    fresh = TestClient(app)
    assert fresh.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD}).status_code == 401
    assert fresh.post("/api/v1/auth/login", json={"email": email, "password": NEW_PASSWORD}).status_code == 200

    # The consumed code cannot be replayed.
    replay = client.post(
        "/api/v1/auth/password/reset",
        json={"email": email, "code": code, "new_password": "An0ther-Strong-77"},
    )
    assert replay.status_code == 400, replay.text
    assert "password_reset" in _audit_actions()


def test_password_reset_code_locks_after_five_wrong_attempts(client: TestClient):
    email, _ = _register(client)
    forgot = client.post("/api/v1/auth/password/forgot", json={"email": email})
    code = forgot.json()["data"]["debug_code"]
    wrong_code = "111111" if code != "111111" else "222222"
    for _ in range(5):
        bad = client.post(
            "/api/v1/auth/password/reset",
            json={"email": email, "code": wrong_code, "new_password": NEW_PASSWORD},
        )
        assert bad.status_code == 400, bad.text
    locked = client.post(
        "/api/v1/auth/password/reset",
        json={"email": email, "code": code, "new_password": NEW_PASSWORD},
    )
    assert locked.status_code == 429, locked.text


# ── RT-06 weak-password flag ────────────────────────────────────────────────
def test_legacy_weak_password_is_flagged_on_login_and_cleared_by_upgrade(client: TestClient):
    email = f"legacy-{uuid.uuid4().hex[:8]}@desk.test"
    _insert_legacy_user(email, "letmein1")

    login = client.post("/api/v1/auth/login", json={"email": email, "password": "letmein1"})
    assert login.status_code == 200, login.text
    assert login.json()["data"]["user"]["password_weak"] is True
    assert client.get("/api/v1/me").json()["data"]["user"]["password_weak"] is True
    assert client.get("/api/v1/profile").json()["data"]["user"]["password_weak"] is True

    changed = client.post(
        "/api/v1/auth/password/change",
        json={"current_password": "letmein1", "new_password": NEW_PASSWORD},
    )
    assert changed.status_code == 200, changed.text
    assert client.get("/api/v1/me").json()["data"]["user"]["password_weak"] is False


def test_strong_registration_is_not_flagged_weak(client: TestClient):
    email, _ = _register(client)
    login = TestClient(app).post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert login.status_code == 200
    assert login.json()["data"]["user"]["password_weak"] is False


# ── e-mail 2FA ──────────────────────────────────────────────────────────────
def test_two_factor_enrollment_and_login_challenge(client: TestClient):
    email, _ = _register(client)
    # Wrong code first.
    client.post("/api/v1/auth/2fa/send")
    bad = client.post("/api/v1/auth/2fa/confirm", json={"code": "000000"})
    assert bad.status_code == 400, bad.text

    sent = client.post("/api/v1/auth/2fa/send")
    assert sent.status_code == 200, sent.text
    code = sent.json()["data"]["debug_code"]
    confirmed = client.post("/api/v1/auth/2fa/confirm", json={"code": code})
    assert confirmed.status_code == 200, confirmed.text
    assert client.get("/api/v1/me").json()["data"]["user"]["two_factor_enabled"] is True

    client.post("/api/v1/auth/logout")
    fresh = TestClient(app)
    first = fresh.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert first.status_code == 200, first.text
    data = first.json()["data"]
    assert data["two_factor_required"] is True
    assert "user" not in data
    assert fresh.get("/api/v1/me").status_code == 401  # no session issued yet

    challenge = data["debug_code"]
    wrong = "123456" if challenge != "123456" else "654321"
    refused = fresh.post("/api/v1/auth/2fa/verify", json={"email": email, "code": wrong})
    assert refused.status_code == 400, refused.text

    done = fresh.post("/api/v1/auth/2fa/verify", json={"email": email, "code": challenge})
    assert done.status_code == 200, done.text
    assert fresh.get("/api/v1/me").status_code == 200
    assert "two_factor_enabled" in _audit_actions()
    assert "login_2fa" in _audit_actions()


def test_two_factor_disable_needs_the_password(client: TestClient):
    email, _ = _register(client)
    code = client.post("/api/v1/auth/2fa/send").json()["data"]["debug_code"]
    assert client.post("/api/v1/auth/2fa/confirm", json={"code": code}).status_code == 200

    wrong = client.post("/api/v1/auth/2fa/disable", json={"password": "wrong-pass-1"})
    assert wrong.status_code == 400, wrong.text
    off = client.post("/api/v1/auth/2fa/disable", json={"password": PASSWORD})
    assert off.status_code == 200, off.text
    assert client.get("/api/v1/me").json()["data"]["user"]["two_factor_enabled"] is False
    assert "two_factor_disabled" in _audit_actions()

    # Login is back to one step.
    client.post("/api/v1/auth/logout")
    direct = TestClient(app).post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert direct.status_code == 200
    assert "user" in direct.json()["data"]


def test_two_factor_verify_refuses_accounts_without_2fa(client: TestClient):
    email, _ = _register(client)
    response = TestClient(app).post("/api/v1/auth/2fa/verify", json={"email": email, "code": "123456"})
    assert response.status_code == 400, response.text


# ── expiry reminder sweep ───────────────────────────────────────────────────
def test_expiry_reminder_is_sent_once_and_reset_when_date_changes(client: TestClient, monkeypatch):
    from app.services import plan_expiry

    email, _ = _register(client)
    db = SessionLocal()
    try:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        user.plan = "pro"
        user.plan_expires_at = now_ms() + 2 * 86_400_000
        db.commit()

        sent: list[tuple[str, str]] = []
        monkeypatch.setattr(plan_expiry.mailer, "smtp_configured", lambda: True)
        monkeypatch.setattr(
            plan_expiry.mailer,
            "send_text",
            lambda to, subject, body: (sent.append((to, subject)) or (True, "sent")),
        )
        monkeypatch.setattr(plan_expiry.notify, "telegram_configured", lambda: False)

        first = asyncio.run(plan_expiry.sweep_reminders(db))
        assert first == 1
        assert sent and sent[0][0] == email and "ends soon" in sent[0][1]

        # Second run: the reminder stamp prevents a duplicate.
        assert asyncio.run(plan_expiry.sweep_reminders(db)) == 0
        db.expire_all()
        stamped = db.scalar(select(User).where(User.email == email))
        assert stamped is not None and stamped.plan_reminded_at is not None

        # A far-away expiry is not reminded.
        stamped.plan_expires_at = now_ms() + 20 * 86_400_000
        stamped.plan_reminded_at = None
        db.commit()
        assert plan_expiry.reminders_due(db) == []
    finally:
        db.close()


def test_admin_expiry_change_clears_the_reminder_stamp(client: TestClient):
    staff_email, _ = _register(client)
    trader_email, _ = _register(client)
    _promote(staff_email)
    staff = TestClient(app)
    assert staff.post("/api/v1/auth/login", json={"email": staff_email, "password": PASSWORD}).status_code == 200

    db = SessionLocal()
    try:
        trader = db.scalar(select(User).where(User.email == trader_email))
        assert trader is not None
        target_id = trader.id
        trader.plan_expires_at = now_ms() + 86_400_000
        trader.plan_reminded_at = now_ms() - 1_000
        db.commit()
    finally:
        db.close()

    patched = staff.patch(f"/api/v1/admin/users/{target_id}", json={"plan": "pro", "plan_expires_days": 6})
    assert patched.status_code == 200, patched.text
    db = SessionLocal()
    try:
        trader = db.get(User, target_id)
        assert trader is not None and trader.plan_reminded_at is None
    finally:
        db.close()


# ── hardening: symbol validation + limiter pruning ──────────────────────────
def test_unknown_symbol_is_a_400_on_public_market_routes(client: TestClient):
    for path in ("/api/v1/markets/candles?symbol=NOPE123", "/api/v1/markets/quotes?symbol=NOPE123"):
        response = client.get(path)
        assert response.status_code == 400, (path, response.status_code, response.text)
        assert response.json()["error"]["code"] == "bad_request"
    assert client.get("/api/v1/markets/candles?symbol=XAUUSD&count=60").status_code == 200
    assert client.get("/api/v1/markets/quotes?symbol=XAUUSD").status_code == 200


def test_rate_limit_bucket_prunes_expired_windows(monkeypatch):
    from app.core import deps

    monkeypatch.setattr(deps.settings, "env", "dev")
    now = now_ms()
    bucket = {f"old-{i}": (1, now - 1_000) for i in range(300)}
    bucket["live"] = (1, now + 60_000)
    deps.rate_limit(bucket, "new-key", 5, 60_000)
    assert "live" in bucket and "new-key" in bucket
    assert len(bucket) <= 3
