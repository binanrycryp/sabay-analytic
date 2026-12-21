"""Anti-automation (Phase 6): persistent progressive login lockout, spam caps,
honeypot rejection and the standard Retry-After header.

The in-memory minute limiters are disabled when SPT_ENV=test, so these tests
flip the environment to ``dev`` for their duration (and restore it after) —
the same way the red-team throttle test does.
"""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.api import auth as auth_api
from app.core.config import settings
from app.core.db import SessionLocal
from app.core.errors import ApiError
from app.core.timeutil import now_ms
from app.models import LoginThrottle
from app.services import login_throttle

PASSWORD = "test-pass-1234"


@pytest.fixture()
def live_limits(monkeypatch):
    """Turn the real limiters on for one test and clear their state after."""
    monkeypatch.setattr(settings, "env", "dev")
    auth_api._bucket.clear()
    db = SessionLocal()
    try:
        db.execute(delete(LoginThrottle))
        db.commit()
    finally:
        db.close()
    yield
    auth_api._bucket.clear()
    db = SessionLocal()
    try:
        db.execute(delete(LoginThrottle))
        db.commit()
    finally:
        db.close()


def _register(client: TestClient) -> str:
    email = f"lock-{uuid.uuid4().hex[:8]}@desk.test"
    response = client.post("/api/v1/auth/register", json={"email": email, "name": "Lock", "password": PASSWORD})
    assert response.status_code == 201, response.text
    return email


def test_ten_failed_logins_lock_the_account_across_the_minute_window(client: TestClient, live_limits):
    email = _register(client)
    auth_api._bucket.clear()  # ignore the registration's own bucket use

    for attempt in range(10):
        response = client.post("/api/v1/auth/login", json={"email": email, "password": f"wrong-guess-{attempt}"})
        assert response.status_code == 401, (attempt, response.text)

    db = SessionLocal()
    try:
        state = login_throttle.lock_state(db, login_throttle.email_key(email))
    finally:
        db.close()
    assert state["failures"] == 10
    assert state["strikes"] == 1
    assert state["locked_until"] > now_ms()

    # Next minute window: the per-minute limiter has reset, the DB lockout has not.
    auth_api._bucket.clear()
    blocked = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert blocked.status_code == 429, blocked.text
    body = blocked.json()["error"]
    assert body["code"] == "rate_limited"
    assert body["details"]["retry_in_ms"] > 60_000
    # Standard backoff hint (seconds, rounded up).
    assert int(blocked.headers["retry-after"]) >= 60

    # Simulate the lockout expiring (both the e-mail and the address key are
    # locked after 10 failures): a correct sign-in works and clears the e-mail row.
    db = SessionLocal()
    try:
        rows = db.scalars(select(LoginThrottle)).all()
        assert any(row.key == login_throttle.email_key(email) for row in rows)
        for row in rows:
            row.locked_until = 0
        db.commit()
    finally:
        db.close()
    auth_api._bucket.clear()
    ok = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert ok.status_code == 200, ok.text
    db = SessionLocal()
    try:
        assert login_throttle.lock_state(db, login_throttle.email_key(email))["failures"] == 0
    finally:
        db.close()


def test_unknown_email_gets_the_same_lockout_as_a_real_account(client: TestClient, live_limits):
    ghost = f"ghost-{uuid.uuid4().hex[:8]}@desk.test"
    auth_api._bucket.clear()
    for attempt in range(10):
        response = client.post("/api/v1/auth/login", json={"email": ghost, "password": f"guess-{attempt}-xx"})
        assert response.status_code == 401, response.text
    auth_api._bucket.clear()
    locked = client.post("/api/v1/auth/login", json={"email": ghost, "password": "guess-again-xx"})
    assert locked.status_code == 429, locked.text
    assert locked.json()["error"]["code"] == "rate_limited"


def test_lockout_escalates_and_caps_at_two_hours(live_limits):
    key = login_throttle.email_key("escalate@desk.test")
    db = SessionLocal()
    try:
        expected = [5 * 60_000, 10 * 60_000, 20 * 60_000, 40 * 60_000, 80 * 60_000, 120 * 60_000, 120 * 60_000]
        for strike, step_ms in enumerate(expected, start=1):
            for _ in range(login_throttle.FAILURE_THRESHOLD):
                login_throttle.record_failure(db, [key])
            row = db.get(LoginThrottle, key)
            assert row is not None
            assert row.strikes == strike
            remaining = row.locked_until - now_ms()
            assert abs(remaining - step_ms) < 5_000, (strike, remaining, step_ms)
            # Simulate the lock expiring without letting the counting window lapse.
            row.locked_until = 0
            db.commit()
    finally:
        db.close()


def test_honeypot_field_rejects_bots_on_public_auth_forms(client: TestClient, live_limits):
    email = _register(client)
    spam = {"website": "https://spam.example"}
    cases = [
        ("/api/v1/auth/login", {"email": email, "password": PASSWORD, **spam}),
        ("/api/v1/auth/register", {"email": f"bot-{uuid.uuid4().hex[:6]}@desk.test", "name": "Bot", "password": PASSWORD, **spam}),
        ("/api/v1/auth/password/forgot", {"email": email, **spam}),
        ("/api/v1/auth/password/reset", {"email": email, "code": "123456", "new_password": "N3w-Strong-Pass!", **spam}),
    ]
    for path, body in cases:
        response = client.post(path, json=body)
        assert response.status_code == 400, (path, response.status_code, response.text)
        assert response.json()["error"]["code"] == "bad_request"


def test_registration_is_capped_at_twenty_per_hour_per_address(client: TestClient, live_limits):
    email = _register(client)
    auth_api._bucket.clear()
    # Existing e-mail keeps each request cheap (conflict, no hashing); reset the
    # *minute* bucket between calls so the hourly cap is what actually trips.
    for _ in range(20):
        response = client.post("/api/v1/auth/register", json={"email": email, "name": "Dup", "password": PASSWORD})
        assert response.status_code == 409, response.text
        auth_api._bucket.pop("register:testclient", None)
    capped = client.post("/api/v1/auth/register", json={"email": email, "name": "Dup", "password": PASSWORD})
    assert capped.status_code == 429, capped.text
    assert capped.json()["error"]["code"] == "rate_limited"
    assert "retry-after" in {key.lower() for key in capped.headers}


def test_record_failure_survives_a_new_session(client: TestClient, live_limits):
    """Rows live in the database, not in process memory (restart-safe)."""
    key = login_throttle.ip_key("203.0.113.7")
    db = SessionLocal()
    try:
        for _ in range(10):
            login_throttle.record_failure(db, [key])
        db.commit()
    finally:
        db.close()

    fresh = SessionLocal()
    try:
        with pytest.raises(ApiError) as caught:
            login_throttle.check(fresh, [key])
        assert caught.value.code == "rate_limited"
        assert caught.value.details["retry_in_ms"] > 0
    finally:
        fresh.close()

    # And the lock cannot be dodged by an unrelated account name: the IP key stays.
    db = SessionLocal()
    try:
        other = login_throttle.email_key("other@desk.test")
        with pytest.raises(ApiError):
            login_throttle.check(db, [other, key])
    finally:
        db.close()
    # No raw IP is stored in the table:
    db = SessionLocal()
    try:
        row = db.get(LoginThrottle, key)
        assert row is not None and "203.0.113.7" not in row.key
    finally:
        db.close()
