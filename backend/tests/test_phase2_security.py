"""Phase 2 security regression tests: F-09, F-11, F-14, F-16.

Each test is the harmless proof of concept for an attack that must stay blocked
against the isolated test database with mocked external providers.
"""

from __future__ import annotations

import pathlib
import uuid
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import settings
from app.core.db import SessionLocal
from app.core.errors import ApiError
from app.core.timeutil import now_ms
from app.main import app
from app.models import EmailVerification, GoogleIdentity, Referral, User
from app.services import usage

PASSWORD = "test-pass-1234"


@pytest.fixture()
def google_on():
    previous = (settings.google_client_id, settings.google_client_secret, settings.google_redirect_uri)
    settings.google_client_id = "test-client.apps.googleusercontent.com"
    settings.google_client_secret = "test-secret"
    settings.google_redirect_uri = ""
    yield
    settings.google_client_id, settings.google_client_secret, settings.google_redirect_uri = previous


def _register(client: TestClient, label: str = "p2") -> str:
    email = f"{label}-{uuid.uuid4().hex[:8]}@desk.test"
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "name": label.title(), "password": PASSWORD},
    )
    assert response.status_code == 201, response.text
    return email


def _user(email: str) -> User:
    db = SessionLocal()
    try:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None, email
        return user
    finally:
        db.close()


def _verify(client: TestClient) -> None:
    sent = client.post("/api/v1/auth/verify/send")
    assert sent.status_code == 200, sent.text
    code = sent.json()["data"].get("debug_code")
    assert code, sent.text
    confirm = client.post("/api/v1/auth/verify/confirm", json={"code": code})
    assert confirm.status_code == 200, confirm.text


def _fresh() -> TestClient:
    return TestClient(app)


def _google_round_trip(
    client: TestClient,
    monkeypatch,
    *,
    email: str,
    sub: str | None = None,
    link: bool = False,
):
    """Run start → (mocked Google) → callback with the state cookie the app set."""
    from app.api.google import _unpack_state
    from app.services import google_oauth

    path = "/api/v1/auth/google/start?link=1" if link else "/api/v1/auth/google/start"
    started = client.get(path, follow_redirects=False)
    assert started.status_code == 302, started.text
    raw_cookie = started.cookies.get("spt_oauth_state") or ""
    state, _next, link_user = _unpack_state(raw_cookie)
    account = google_oauth.GoogleAccount(
        sub=sub or f"sub-{uuid.uuid4().hex[:12]}",
        email=email,
        email_verified=True,
        name="Google Tester",
        picture=None,
    )
    monkeypatch.setattr(google_oauth, "exchange_code", lambda code: account)
    callback = client.get(
        "/api/v1/auth/google/callback",
        params={"code": "auth-code", "state": state},
        headers={"Cookie": f"spt_oauth_state={raw_cookie}"},
        follow_redirects=False,
    )
    return callback, account, link_user


# ── F-09 ────────────────────────────────────────────────────────────────────
def test_f09_password_registration_is_unverified_until_confirmed(client: TestClient):
    email = _register(client, "verify")
    me = client.get("/api/v1/me").json()["data"]["user"]
    assert me["email_verified"] is False

    sent = client.post("/api/v1/auth/verify/send")
    assert sent.status_code == 200, sent.text
    data = sent.json()["data"]
    assert data["already_verified"] is False
    assert data["delivery"] in {"not_configured", "sent", "send_failed"}
    code = data["debug_code"]  # non-production only
    assert len(code) == 6

    wrong = "000000" if code != "000000" else "111111"
    refused = client.post("/api/v1/auth/verify/confirm", json={"code": wrong})
    assert refused.status_code == 400
    assert _user(email).email_verified is False

    ok = client.post("/api/v1/auth/verify/confirm", json={"code": code})
    assert ok.status_code == 200, ok.text
    assert client.get("/api/v1/me").json()["data"]["user"]["email_verified"] is True
    assert _user(email).email_verified is True

    # Already verified: a second request reports it and sends nothing.
    again = client.post("/api/v1/auth/verify/send")
    assert again.json()["data"]["already_verified"] is True


def test_f09_verification_code_locks_after_five_wrong_attempts(client: TestClient):
    email = _register(client, "lock")
    code = client.post("/api/v1/auth/verify/send").json()["data"]["debug_code"]
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        assert client.post("/api/v1/auth/verify/confirm", json={"code": wrong}).status_code == 400
    locked = client.post("/api/v1/auth/verify/confirm", json={"code": code})
    assert locked.status_code == 429
    assert locked.json()["error"]["code"] == "rate_limited"
    assert _user(email).email_verified is False


def test_f09_verification_code_expires(client: TestClient):
    email = _register(client, "expire")
    code = client.post("/api/v1/auth/verify/send").json()["data"]["debug_code"]
    db = SessionLocal()
    try:
        row = db.scalar(
            select(EmailVerification).where(EmailVerification.user_id == _user(email).id)
        )
        assert row is not None
        row.expires_at = now_ms() - 1
        db.commit()
    finally:
        db.close()
    expired = client.post("/api/v1/auth/verify/confirm", json={"code": code})
    assert expired.status_code == 400
    assert _user(email).email_verified is False


def test_f09_google_signin_refuses_to_link_an_unverified_password_account(
    client: TestClient, google_on, monkeypatch
):
    """Pre-hijack: attacker registers the victim's e-mail; Google must not link to it."""
    email = _register(client, "prehijack")
    assert _user(email).email_verified is False

    callback, account, _ = _google_round_trip(client, monkeypatch, email=email)
    assert callback.status_code == 302
    location = callback.headers["location"]
    assert "error=google_link_unverified" in location
    assert "handoff=" not in location

    db = SessionLocal()
    try:
        assert db.get(GoogleIdentity, account.sub) is None
        assert db.scalar(select(GoogleIdentity).where(GoogleIdentity.email == email)) is None
    finally:
        db.close()

    # Once the owner actually proves the mailbox, linking is allowed again.
    _verify(client)
    linked, _, _ = _google_round_trip(client, monkeypatch, email=email, sub=account.sub)
    assert linked.status_code == 302
    assert "handoff=" in linked.headers["location"]
    db = SessionLocal()
    try:
        identity = db.get(GoogleIdentity, account.sub)
        assert identity is not None
        assert identity.user_id == _user(email).id
    finally:
        db.close()


def test_f09_connect_google_requires_a_session_and_verifies_the_account(
    client: TestClient, google_on, monkeypatch
):
    anon = _fresh()
    refused = anon.get("/api/v1/auth/google/start?link=1", follow_redirects=False)
    assert refused.status_code == 302
    assert "error=google_link_login" in refused.headers["location"]
    assert "handoff=" not in refused.headers["location"]

    email = _register(client, "connect")
    callback, account, link_user = _google_round_trip(
        client, monkeypatch, email=f"google-{uuid.uuid4().hex[:6]}@desk.test", link=True
    )
    assert link_user == _user(email).id
    assert callback.status_code == 302
    assert "handoff=" in callback.headers["location"]
    db = SessionLocal()
    try:
        identity = db.get(GoogleIdentity, account.sub)
        assert identity is not None
        assert identity.user_id == _user(email).id
    finally:
        db.close()
    # Google proved the mailbox, so the account is now verified.
    assert _user(email).email_verified is True


def test_f09_connect_google_refuses_an_identity_owned_by_another_account(
    client: TestClient, google_on, monkeypatch
):
    first_email = _register(client, "owner")
    linked, account, _ = _google_round_trip(
        client, monkeypatch, email=f"shared-{uuid.uuid4().hex[:6]}@desk.test", link=True
    )
    assert "handoff=" in linked.headers["location"]

    thief = _fresh()
    _register(thief, "thief")
    stolen, _, _ = _google_round_trip(
        thief, monkeypatch, email=f"other-{uuid.uuid4().hex[:6]}@desk.test", sub=account.sub, link=True
    )
    assert "error=google_link_taken" in stolen.headers["location"]
    assert "handoff=" not in stolen.headers["location"]
    db = SessionLocal()
    try:
        identity = db.get(GoogleIdentity, account.sub)
        assert identity is not None
        assert identity.user_id == _user(first_email).id
    finally:
        db.close()


def test_f09_trial_and_referral_require_a_verified_email(client: TestClient):
    referrer = _fresh()
    ref_email = _register(referrer, "referrer")
    assert _user(ref_email).email_verified is False  # referrer unverified too
    code = referrer.get("/api/v1/promo").json()["data"]["referral"]["code"]
    assert code

    email = _register(client, "unverified")
    assert client.post("/api/v1/promo/trial").status_code == 403
    assert client.get("/api/v1/promo").json()["data"]["trial"]["available"] is False

    claim = client.post("/api/v1/promo/referral", json={"event": "signup", "code": code})
    assert claim.status_code == 403
    assert claim.json()["error"]["code"] == "forbidden"

    _verify(client)
    assert client.post("/api/v1/promo/referral", json={"event": "signup", "code": code}).status_code == 200
    assert client.post("/api/v1/promo/trial").status_code == 200
    assert _user(email).email_verified is True


# ── F-11 ────────────────────────────────────────────────────────────────────
def test_f11_get_promo_is_read_only_and_post_code_provisions_once(client: TestClient):
    email = _register(client, "promo")
    db = SessionLocal()
    try:
        uid = _user(email).id
        ref = db.scalar(select(Referral).where(Referral.user_id == uid))
        assert ref is not None  # provisioned on the registration POST
        db.delete(ref)
        db.commit()
    finally:
        db.close()

    for _ in range(2):
        promo = client.get("/api/v1/promo").json()["data"]
        assert promo["referral"]["code"] is None
        assert promo["referral"]["provisioned"] is False
    db = SessionLocal()
    try:
        assert db.scalar(select(Referral).where(Referral.user_id == uid)) is None, "GET must not create a Referral"
    finally:
        db.close()

    created = client.post("/api/v1/promo/code")
    assert created.status_code == 200, created.text
    code = created.json()["data"]["referral"]["code"]
    assert code and code == code.lower() and " " not in code
    again = client.post("/api/v1/promo/code")
    assert again.json()["data"]["referral"]["code"] == code
    assert client.get("/api/v1/promo").json()["data"]["referral"]["code"] == code


def test_f11_annotations_explain_is_a_post_not_a_get(client: TestClient, account: dict):
    before = client.get("/api/v1/me").json()["data"]["usage"]["credits"]["used"]
    polled = client.get(
        "/api/v1/charts/annotations",
        params={"symbol": "XAUUSD", "timeframe": "15m", "explain": "true"},
    )
    assert polled.status_code == 200, polled.text
    data = polled.json()["data"]
    assert "explanation" not in data
    after = client.get("/api/v1/me").json()["data"]["usage"]["credits"]["used"]
    assert after == before, "GET /charts/annotations must never spend credits"

    anon = _fresh()
    assert anon.post("/api/v1/charts/annotations/explain", json={"symbol": "XAUUSD", "timeframe": "15m"}).status_code == 401
    explained = client.post("/api/v1/charts/annotations/explain", json={"symbol": "XAUUSD", "timeframe": "15m"})
    assert explained.status_code == 200, explained.text
    assert "explanation" in explained.json()["data"]


def test_f11_learning_memory_refresh_is_a_post(client: TestClient, account: dict, monkeypatch):
    from app.engines.llm import memory as desk_memory

    calls: list[int] = []
    monkeypatch.setattr(desk_memory, "derive", lambda db: calls.append(1))

    polled = client.get("/api/v1/engines/learning/memory", params={"refresh": "true"})
    assert polled.status_code == 200, polled.text
    assert calls == [], "GET must not derive lessons"

    refreshed = client.post("/api/v1/engines/learning/memory/refresh")
    assert refreshed.status_code == 200, refreshed.text
    assert len(calls) == 1


# ── F-14 ────────────────────────────────────────────────────────────────────
def test_f14_api_responses_carry_security_headers(client: TestClient):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["x-frame-options"] == "DENY"


def test_f14_docs_are_only_served_outside_production(client: TestClient):
    from app.main import _docs_urls

    assert _docs_urls("prod") == (None, None, None)
    assert _docs_urls("dev") == ("/docs", "/redoc", "/openapi.json")
    # The test environment is not production, so docs stay reachable here.
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_f14_websocket_origin_is_validated():
    from app.smdi.gateway import _origin_allowed

    assert _origin_allowed(None) is True  # non-browser clients (no Origin header)
    assert _origin_allowed(settings.frontend_url) is True
    assert _origin_allowed("http://localhost:3100") is True
    assert _origin_allowed("https://evil-attacker.example") is False
    assert _origin_allowed("http://localhost:3100.evil.example") is False


def test_f14_job_errors_do_not_leak_exception_text():
    root = pathlib.Path(__file__).resolve().parents[1] / "app" / "api"
    desk = (root / "desk.py").read_text(encoding="utf-8")
    markets = (root / "markets.py").read_text(encoding="utf-8")
    for source in (desk, markets):
        assert "type(exc).__name__}: {exc}" not in source
    assert "The analysis could not finish" in desk
    assert "The panel could not finish" in markets


# ── F-16 ────────────────────────────────────────────────────────────────────
def test_f16_concurrent_credit_charges_never_overspend(client: TestClient):
    """8 parallel 5-credit charges against a 25-credit Free allowance: at most 5 win."""
    email = _register(client, "credits")
    uid = _user(email).id

    def charge(_: int) -> bool:
        db = SessionLocal()
        try:
            actor = SimpleNamespace(id=uid, plan="free", plan_expires_at=None)
            usage.charge_credits(db, actor, 5, "concurrency probe")
            db.commit()
            return True
        except ApiError:
            db.rollback()
            return False
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(charge, range(8)))

    from app.core.config import PLAN_LIMITS

    free_limit = PLAN_LIMITS["free"].chat_credits_per_day
    successes = sum(1 for ok in outcomes if ok)
    assert successes == free_limit // 5, outcomes
    db = SessionLocal()
    try:
        from app.core.deps import usage_for

        row = usage_for(db, SimpleNamespace(id=uid))  # type: ignore[arg-type]
        assert row.credits_used == free_limit
        assert row.credits_used <= free_limit
    finally:
        db.close()


def test_f16_same_bar_refresh_is_free_and_signal_cap_holds(client: TestClient):
    from app.core.config import PLAN_LIMITS

    email = _register(client, "signals")
    _verify(client)
    user = _user(email)
    db = SessionLocal()
    try:
        actor = db.get(User, user.id)
        assert actor is not None
        usage.consume_signal(db, actor, "XAUUSD:15m:bar-1")
        usage.consume_signal(db, actor, "XAUUSD:15m:bar-1")  # same bar: free
        assert usage.snapshot(db, actor).signals_used == 1
        for index in range(1, PLAN_LIMITS["free"].signals_per_day):
            usage.consume_signal(db, actor, f"XAUUSD:15m:bar-{index + 1}")
        assert usage.snapshot(db, actor).signals_used == PLAN_LIMITS["free"].signals_per_day
        with pytest.raises(ApiError) as excinfo:
            usage.consume_signal(db, actor, "XAUUSD:15m:bar-over")
        assert excinfo.value.code == "quota_exceeded"
        db.commit()
    finally:
        db.close()
