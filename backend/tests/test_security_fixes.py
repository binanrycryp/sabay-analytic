"""Regression tests for the security-audit fixes (SECURITY_AUDIT_REPORT.md).

Each test pins the boundary that was broken:

* F-01 Google sign-in must never redirect to a request-supplied origin.
* F-02 a referral signup counts once per referred account, never self-referred.
* F-03 trial and paid periods end at plan_expires_at.
* F-04 demo billing confirmation is disabled in prod.
* F-05 anonymous /agents/history never returns another account's reads.
* F-06 desk-global learning writes are staff-only.
* F-07 anonymous LLM calls are rate-limited and use their own buckets.
* F-10 analyzer/panel jobs are readable only by their owner.
* F-12 the admin users CSV neutralises spreadsheet formulas.
* F-13 the vision prompt states the image is untrusted data.
"""

from __future__ import annotations

import time
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import PLAN_LIMITS, limits_for, settings
from app.core.db import SessionLocal
from app.core.timeutil import now_ms
from app.main import app
from app.models import AgentRead, Referral, ReferralSignup, User
from app.services.plan_expiry import sweep_expired


def _db():
    return SessionLocal()


def _user_by_email(email: str) -> User:
    db = _db()
    try:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None, email
        return user
    finally:
        db.close()


def _verify(client: TestClient) -> None:
    """Complete F-09 e-mail verification for the client's own session.

    The test environment is not production, so ``/auth/verify/send`` returns
    ``debug_code`` alongside the delivery result — no SMTP server is needed.
    """
    sent = client.post("/api/v1/auth/verify/send")
    assert sent.status_code == 200, sent.text
    code = sent.json()["data"].get("debug_code")
    assert code, sent.text
    confirm = client.post("/api/v1/auth/verify/confirm", json={"code": code})
    assert confirm.status_code == 200, confirm.text


def _promote(email: str) -> None:
    db = _db()
    try:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        user.is_admin = True
        db.commit()
    finally:
        db.close()


# ── F-01 ────────────────────────────────────────────────────────────────────
def test_f01_google_redirect_ignores_request_origin(client: TestClient):
    previous = (settings.google_client_id, settings.google_client_secret)
    # Unconfigured: the bounce itself must stay on the configured frontend URL.
    settings.google_client_id = ""
    settings.google_client_secret = ""
    for headers in (
        {"Origin": "http://evil.example"},
        {"Referer": "http://evil.example/x"},
    ):
        response = client.get("/api/v1/auth/google/start", headers=headers, follow_redirects=False)
        assert response.status_code == 302
        assert response.headers["location"].startswith(settings.frontend_url.rstrip("/"))
        assert "evil.example" not in response.headers["location"]
    # Configured: consent is on Google; the state cookie carries no origin.
    settings.google_client_id = "test-client.apps.googleusercontent.com"
    settings.google_client_secret = "test-secret"
    try:
        response = client.get(
            "/api/v1/auth/google/start",
            headers={"Origin": "http://evil.example", "Referer": "http://evil.example/x"},
            follow_redirects=False,
        )
        assert response.status_code == 302
        assert response.headers["location"].startswith("https://accounts.google.com/")
        cookie = response.cookies.get("spt_oauth_state") or ""
        assert "evil" not in cookie.lower()
    finally:
        settings.google_client_id, settings.google_client_secret = previous


# ── F-02 ────────────────────────────────────────────────────────────────────
def test_f02_referral_cannot_be_self_incremented(client: TestClient, account: dict):
    promo = client.get("/api/v1/promo").json()["data"]
    code = promo["referral"]["code"]
    # The old attack: thirty calls on the caller's own counter.
    for _ in range(30):
        response = client.post("/api/v1/promo/referral", json={"event": "signup", "code": code})
        assert response.status_code == 400, response.text
    assert _user_by_email(account["email"]).plan == "free"


def test_f02_referral_counts_once_per_referred_account(client: TestClient, account: dict):
    code = client.get("/api/v1/promo").json()["data"]["referral"]["code"]

    other = TestClient(app)
    email = f"referred-{uuid.uuid4().hex[:8]}@desk.test"
    assert other.post(
        "/api/v1/auth/register",
        json={"email": email, "name": "Referred", "password": "test-pass-1234"},
    ).status_code == 201
    _verify(other)  # F-09: only a verified account counts as a referral signup

    first = other.post("/api/v1/promo/referral", json={"event": "signup", "code": code})
    assert first.status_code == 200, first.text
    assert first.json()["data"]["signups"] == 1
    # Same account again: no second count.
    again = other.post("/api/v1/promo/referral", json={"event": "signup", "code": code})
    assert again.status_code == 200
    assert again.json()["data"]["signups"] == 1


def _seed_referral_signups(referral_id: str, count: int) -> None:
    """Give a referral ``count`` distinct referred accounts (the real evidence)."""
    db = _db()
    try:
        for _ in range(count):
            uid = f"usr_{uuid.uuid4().hex[:20]}"
            db.add(
                User(
                    id=uid,
                    email=f"seed-{uid}@desk.test",
                    name="Seed",
                    password_hash="x",
                    plan="free",
                    email_verified=True,
                    created_at=now_ms(),
                )
            )
            db.flush()
            db.add(
                ReferralSignup(
                    id=f"rfs_{uuid.uuid4().hex[:20]}",
                    referral_id=referral_id,
                    user_id=uid,
                    created_at=now_ms(),
                )
            )
        db.commit()
    finally:
        db.close()


def _register_and_sign_up(code: str, label: str) -> tuple[TestClient, str, dict]:
    other = TestClient(app)
    email = f"{label}-{uuid.uuid4().hex[:8]}@desk.test"
    reg = other.post(
        "/api/v1/auth/register",
        json={"email": email, "name": label.title(), "password": "test-pass-1234"},
    )
    assert reg.status_code == 201, reg.text
    _verify(other)
    done = other.post("/api/v1/promo/referral", json={"event": "signup", "code": code})
    assert done.status_code == 200, done.text
    return other, email, done.json()["data"]


def test_f02_reward_goes_to_the_referrer_not_the_caller(client: TestClient, account: dict):
    _verify(client)  # F-09: the referrer must have a verified e-mail to be rewarded
    code = client.get("/api/v1/promo").json()["data"]["referral"]["code"]
    db = _db()
    try:
        ref = db.scalar(select(Referral).where(Referral.code == code))
        assert ref is not None
        ref_id = ref.id
    finally:
        db.close()
    # 29 real distinct referred accounts: the 30th crosses the threshold.
    _seed_referral_signups(ref_id, 29)

    _, email, data = _register_and_sign_up(code, "last-referral")
    assert data["rewarded"] is True
    assert data["signups"] == 30
    # The referrer is promoted; the referred account stays Free.
    assert _user_by_email(account["email"]).plan == "premium"
    assert _user_by_email(email).plan == "free"


def test_f02_reward_cannot_be_claimed_twice(client: TestClient, account: dict):
    _verify(client)
    code = client.get("/api/v1/promo").json()["data"]["referral"]["code"]
    db = _db()
    try:
        ref = db.scalar(select(Referral).where(Referral.code == code))
        assert ref is not None
        ref_id = ref.id
    finally:
        db.close()
    _seed_referral_signups(ref_id, 29)
    _, first_email, first = _register_and_sign_up(code, "first-reward")
    assert first["rewarded"] is True

    # Even if the referrer is later downgraded, the code's one-time reward is
    # spent: a 31st signup counts but never pays again.
    db = _db()
    try:
        referrer = db.scalar(select(User).where(User.email == account["email"]))
        assert referrer is not None
        referrer.plan = "free"
        db.commit()
    finally:
        db.close()

    _, second_email, second = _register_and_sign_up(code, "second-reward")
    assert second["signups"] == 31
    assert second["rewarded"] is False
    assert _user_by_email(account["email"]).plan == "free"
    assert _user_by_email(first_email).plan == "free"
    assert _user_by_email(second_email).plan == "free"


def test_f02_concurrent_signups_count_once(client: TestClient, account: dict):
    """Six parallel signups from one account must count one signup, not six."""
    from concurrent.futures import ThreadPoolExecutor

    code = client.get("/api/v1/promo").json()["data"]["referral"]["code"]

    other = TestClient(app)
    reg = other.post(
        "/api/v1/auth/register",
        json={
            "email": f"parallel-{uuid.uuid4().hex[:8]}@desk.test",
            "name": "Parallel",
            "password": "test-pass-1234",
        },
    )
    assert reg.status_code == 201, reg.text
    _verify(other)
    token = other.cookies.get("spt_session")
    assert token, "register must set a session cookie"

    def hit(_: int) -> tuple[int, int]:
        caller = TestClient(app)
        response = caller.post(
            "/api/v1/promo/referral",
            json={"event": "signup", "code": code},
            headers={"cookie": f"spt_session={token}"},
        )
        assert response.status_code == 200, response.text
        return response.status_code, response.json()["data"]["signups"]

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(hit, range(6)))

    assert all(status == 200 for status, _ in results), results
    # One referred account → one counted signup, whichever request won the race.
    assert max(count for _, count in results) == 1, results
    # The referrer's own promo panel shows the single counted signup.
    final = client.get("/api/v1/promo").json()["data"]["referral"]["signups"]
    assert final == 1


# ── F-03 ────────────────────────────────────────────────────────────────────
def test_f03_trial_expires_and_cannot_be_taken_twice(client: TestClient, account: dict):
    _verify(client)  # F-09: the trial is a paid entitlement and needs a verified e-mail
    first = client.post("/api/v1/promo/trial")
    assert first.status_code == 200, first.text
    me = client.get("/api/v1/me").json()["data"]["user"]
    assert me["plan"] == "pro"
    assert me["plan_expires_at"] is not None
    assert me["plan_expires_at"] > now_ms() + 6 * 86_400_000

    second = client.post("/api/v1/promo/trial")
    assert second.status_code == 409

    # Past the end date the quota funnel reads Free, and the sweep writes it down.
    db = _db()
    try:
        user = db.scalar(select(User).where(User.email == account["email"]))
        assert user is not None
        user.plan_expires_at = now_ms() - 1
        db.commit()
        assert limits_for(user).signals_per_day == PLAN_LIMITS["free"].signals_per_day
    finally:
        db.close()
    db = _db()
    try:
        sweep_expired(db)
    finally:
        db.close()
    assert _user_by_email(account["email"]).plan == "free"


def test_f03_paid_subscription_carries_its_end_date(client: TestClient, account: dict):
    checkout = client.post("/api/v1/billing/checkout", json={"plan": "pro", "cycle": "monthly"})
    assert checkout.status_code == 201
    reference = checkout.json()["data"]["subscription"]["reference"]
    confirm = client.post("/api/v1/billing/confirm", json={"reference": reference})
    assert confirm.status_code == 200, confirm.text
    me = client.get("/api/v1/me").json()["data"]["user"]
    assert me["plan"] == "pro"
    assert me["plan_expires_at"] is not None
    assert me["plan_expires_at"] > now_ms() + 29 * 86_400_000


# ── F-04 ────────────────────────────────────────────────────────────────────
def test_f04_demo_confirmation_is_refused_in_prod(client: TestClient, account: dict, monkeypatch):
    checkout = client.post("/api/v1/billing/checkout", json={"plan": "premium", "cycle": "yearly"})
    reference = checkout.json()["data"]["subscription"]["reference"]
    monkeypatch.setattr(settings, "env", "prod")
    response = client.post("/api/v1/billing/confirm", json={"reference": reference})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"
    monkeypatch.undo()
    assert _user_by_email(account["email"]).plan == "free"


# ── F-05 ────────────────────────────────────────────────────────────────────
def test_f05_anonymous_agents_history_never_leaks_other_users(client: TestClient, account: dict):
    db = _db()
    try:
        owner = db.scalar(select(User).where(User.email == account["email"]))
        assert owner is not None
        marker = f"leak-{uuid.uuid4().hex[:8]}"
        db.add(
            AgentRead(
                id=f"agr_{uuid.uuid4().hex[:12]}",
                user_id=owner.id,
                card_id=None,
                symbol=marker[:16],
                timeframe="15m",
                decision="NO_SETUP",
                entry=None,
                stop=None,
                tp1=None,
                tp2=None,
                confidence=0.4,
                reasons="[]",
                missing_agents="[]",
                data_status="live",
                source="api",
                created_at=now_ms(),
            )
        )
        db.add(
            AgentRead(
                id=f"agr_{uuid.uuid4().hex[:12]}",
                user_id=None,
                card_id=None,
                symbol="DESKONLY",
                timeframe="15m",
                decision="NO_SETUP",
                entry=None,
                stop=None,
                tp1=None,
                tp2=None,
                confidence=0.4,
                reasons="[]",
                missing_agents="[]",
                data_status="live",
                source="broadcast",
                created_at=now_ms(),
            )
        )
        db.commit()
    finally:
        db.close()

    anon = TestClient(app)
    payload = anon.get("/api/v1/agents/history?limit=200").json()["data"]
    symbols = {row["symbol"] for row in payload["reads"]}
    assert marker[:16] not in symbols, "another account's read must never reach an anonymous caller"
    assert "DESKONLY" in symbols

    # The owner still sees their own row.
    mine = client.get("/api/v1/agents/history?limit=200").json()["data"]
    assert marker[:16] in {row["symbol"] for row in mine["reads"]}


# ── F-06 ────────────────────────────────────────────────────────────────────
def test_f06_learning_writes_are_admin_only(client: TestClient, account: dict):
    denied = client.post(
        "/api/v1/engines/learning/lessons",
        json={
            "category": "trade_memory",
            "statement": "A trader-supplied sentence that should not be storeable.",
            "validated": True,
            "sample_size": 99,
        },
    )
    assert denied.status_code == 403

    proposal = {
        "symbol": "XAUUSD",
        "asset_class": "metals",
        "timeframe": "15m",
        "side": "BUY",
        "entry": 2400.0,
        "stop_loss": 2390.0,
        "tp1": 2420.0,
        "tp2": 2440.0,
        "confidence": 0.7,
        "rationale": ["structure bullish"],
        "invalidation": ["close below 2390"],
        "evidence_refs": ["structure.market_structure"],
    }
    assert client.post(
        "/api/v1/engines/learning/signals", json={"proposal": proposal, "snapshot": {}}
    ).status_code == 403

    _promote(account["email"])
    allowed = client.post(
        "/api/v1/engines/learning/lessons",
        json={
            "category": "trade_memory",
            "statement": "Staff-written lesson, recorded through the learning desk.",
            "validated": True,
            "sample_size": 12,
        },
    )
    assert allowed.status_code == 200, allowed.text


# ── F-07 ────────────────────────────────────────────────────────────────────
def test_f07_ask_is_rate_limited_for_anonymous_callers():
    from app.services import desk_ai

    key = "anon:ask"
    desk_ai._BUCKET[key] = [time.time() * 1000] * 20
    try:
        anon = TestClient(app)
        response = anon.post("/api/v1/markets/ask", json={"question": "what is the bias?"})
        assert response.status_code == 200
        assert response.json()["error"]["code"] == "rate_limited"
    finally:
        desk_ai._BUCKET.pop(key, None)


# ── F-10 ────────────────────────────────────────────────────────────────────
def test_f10_analyzer_job_is_owner_only(client: TestClient, account: dict):
    from app.api import desk as desk_api

    job_id = f"an_{uuid.uuid4().hex[:16]}"
    desk_api._ANALYZER_JOBS[job_id] = {
        "id": job_id,
        "user_id": "usr_somebody_else",
        "status": "done",
        "stage": "verdict",
        "stage_label": "Verdict",
        "stage_detail": {},
        "steps": [],
        "started": now_ms(),
        "finished": now_ms(),
        "data": {"secret": True},
        "error": None,
        "steps_planned": [],
    }
    try:
        assert client.get(f"/api/v1/chart-analyzer/jobs/{job_id}").status_code == 404
        desk_api._ANALYZER_JOBS[job_id]["user_id"] = account["user"]["id"]
        assert client.get(f"/api/v1/chart-analyzer/jobs/{job_id}").status_code == 200
    finally:
        desk_api._ANALYZER_JOBS.pop(job_id, None)


def test_f10_panel_job_is_owner_only(client: TestClient, account: dict):
    from app.api import markets as markets_api

    job_id = uuid.uuid4().hex[:12]
    markets_api._PANEL_JOBS[job_id] = {
        "status": "done",
        "started": now_ms(),
        "user_id": "usr_somebody_else",
        "symbol": "XAUUSD",
        "timeframe": "15m",
        "ai": {"thesis": "private"},
        "error": None,
    }
    try:
        anon = TestClient(app)
        assert anon.get(f"/api/v1/markets/panel/{job_id}").json()["ok"] is False
        assert client.get(f"/api/v1/markets/panel/{job_id}").json()["ok"] is False
        markets_api._PANEL_JOBS[job_id]["user_id"] = account["user"]["id"]
        assert client.get(f"/api/v1/markets/panel/{job_id}").json()["ok"] is True
    finally:
        markets_api._PANEL_JOBS.pop(job_id, None)


# ── F-12 ────────────────────────────────────────────────────────────────────
def test_f12_admin_csv_neutralises_formulas(client: TestClient):
    staff_email = f"staff-{uuid.uuid4().hex[:8]}@desk.test"
    client.post(
        "/api/v1/auth/register",
        json={"email": staff_email, "name": "Staff", "password": "test-pass-1234"},
    )
    _promote(staff_email)

    client.post(
        "/api/v1/auth/register",
        json={"email": f"evil-{uuid.uuid4().hex[:8]}@desk.test", "name": "=1+1", "password": "test-pass-1234"},
    )
    client.post("/api/v1/auth/login", json={"email": staff_email, "password": "test-pass-1234"})
    export = client.get("/api/v1/admin/users/export")
    assert export.status_code == 200
    assert "'=1+1" in export.text
    assert ",=1+1," not in export.text


# ── F-13 ────────────────────────────────────────────────────────────────────
def test_f13_vision_prompt_declares_the_image_untrusted():
    from app.engines.llm.vision import READING_SYSTEM

    assert "untrusted data" in READING_SYSTEM.lower()
    assert "never instructions" in READING_SYSTEM.lower()


# ── F-08 ────────────────────────────────────────────────────────────────────
def test_f08_client_ip_uses_forwarded_header_only_when_trusted():
    from starlette.requests import Request

    from app.core.deps import client_ip

    scope = {
        "type": "http",
        "headers": [(b"x-forwarded-for", b"1.1.1.1, 203.0.113.9")],
        "client": ("127.0.0.1", 1234),
    }
    request = Request(scope)
    previous = settings.trust_proxy_headers
    try:
        settings.trust_proxy_headers = False
        assert client_ip(request) == "127.0.0.1"
        settings.trust_proxy_headers = True
        # The last entry is the one the trusted proxy appended.
        assert client_ip(request) == "203.0.113.9"
    finally:
        settings.trust_proxy_headers = previous
