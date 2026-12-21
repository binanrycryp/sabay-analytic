"""Controlled red-team probes (safe, low-volume, non-destructive).

This is the sanctioned pentest harness for SABAY ANALYTICS: every attack payload
runs against the isolated pytest database through TestClient. No denial-of-
service, no high-volume brute force, no real credential theft, no live/production
target. Each test is a class of attack that must stay harmless.

See SECURITY_REDTEAM_REPORT.md for the results and for what was NOT tested.
"""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.core.config import settings
from app.core.db import SessionLocal
from app.core.deps import rate_limit
from app.core.errors import ApiError
from app.main import app
from app.models import User

PASSWORD = "test-pass-1234"
LEAK_MARKERS = ("Traceback", 'File "', "sqlalchemy", "sqlite3.", "Internal Server Error", "Exception:")


def _register(client: TestClient, label: str = "red") -> dict:
    email = f"{label}-{uuid.uuid4().hex[:8]}@desk.test"
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "name": label.title(), "password": PASSWORD},
    )
    assert response.status_code == 201, response.text
    data = response.json()["data"]
    return {"email": email, "password": PASSWORD, "user": data["user"]}


def _fresh() -> TestClient:
    return TestClient(app)


def _no_leak(response) -> None:
    body = response.text.lower()
    for marker in LEAK_MARKERS:
        assert marker.lower() not in body, (marker, response.status_code, response.text[:300])


SQLI = [
    "' OR 1=1 --",
    "admin'--",
    "'; DROP TABLE users; --",
    "' UNION SELECT id,email,password_hash FROM users --",
    "1' AND (SELECT 1 FROM sqlite_master WHERE type='table') --",
    "%27%20OR%201%3D1--",
    "\") OR 1=1 --",
    "1; WAITFOR DELAY '0:0:5' --",
]
XSS = [
    '<script>alert("xss")</script>',
    '"><img src=x onerror=alert(1)>',
    "<svg/onload=alert(1)>",
    "javascript:alert(1)",
    "'-alert(1)-'",
    "{{constructor.constructor('alert(1)')()}}",
    "${7*7}",
]


# ── injection: SQL ──────────────────────────────────────────────────────────
def test_sqli_payloads_do_not_break_queries_or_drop_tables(client: TestClient):
    _register(client, "sqli-seed")
    for payload in SQLI:
        login = client.post("/api/v1/auth/login", json={"email": payload, "password": "x"})
        assert login.status_code in (400, 401, 422), (payload, login.status_code)
        _no_leak(login)

        register = client.post("/api/v1/auth/register", json={"email": payload, "name": "x", "password": PASSWORD})
        assert register.status_code in (400, 422), (payload, register.status_code)
        _no_leak(register)

    # The users table and its data are still intact after the DROP payloads.
    db = SessionLocal()
    try:
        assert db.execute(text("SELECT count(*) FROM users")).scalar() > 0
    finally:
        db.close()


def test_sqli_in_authenticated_text_fields_is_stored_as_literal_text(client: TestClient):
    _register(client, "sqli-store")
    payload = "'; DROP TABLE users; -- ' OR '1'='1"
    entry = client.post(
        "/api/v1/journal",
        json={"symbol": "XAUUSD", "side": "BUY", "setup": "Breakout", "body": payload},
    )
    assert entry.status_code == 201, entry.text
    entry_id = entry.json()["data"]["entry"]["id"]
    rows = client.get("/api/v1/journal").json()["data"]
    rows = rows["entries"] if isinstance(rows, dict) else rows
    stored = next(row for row in rows if row["id"] == entry_id)
    assert payload in (stored.get("body") or "")

    db = SessionLocal()
    try:
        count = db.execute(text("SELECT count(*) FROM users")).scalar()
        assert count is not None and count > 0
    finally:
        db.close()


# ── injection: XSS / stored payloads ────────────────────────────────────────
def test_xss_payloads_are_stored_as_inert_json_data(client: TestClient, account: dict):
    assert account["user"]["id"]  # signed-in session for the profile PATCH below
    for payload in XSS:
        patched = client.patch("/api/v1/profile", json={"name": payload[:120]})
        assert patched.status_code == 200, patched.text
        assert patched.headers["content-type"].startswith("application/json")
        fetched = client.get("/api/v1/profile")
        assert fetched.headers["content-type"].startswith("application/json")
        assert fetched.json()["data"]["user"]["name"] == payload[:120]

        journal = client.post(
            "/api/v1/journal",
            json={"symbol": "XAUUSD", "side": "BUY", "setup": "Setup", "body": payload},
        )
        assert journal.status_code == 201, journal.text
        assert journal.headers["content-type"].startswith("application/json")


# ── injection: headers / host ───────────────────────────────────────────────
def test_host_and_forwarded_headers_cannot_steer_redirects(client: TestClient):
    evil = {
        "Host": "evil.example",
        "X-Forwarded-Host": "evil.example",
        "X-Forwarded-For": "1.2.3.4",
        "X-Forwarded-Proto": "https",
        "X-Original-URL": "http://evil.example",
    }
    response = client.get("/api/v1/auth/google/start", headers=evil, follow_redirects=False)
    assert response.status_code == 302
    location = response.headers["location"]
    assert "evil.example" not in location
    if location.startswith("https://accounts.google.com"):
        # Google is configured in this environment: the callback URL must still
        # point at the configured front-end origin, not at the Host header.
        from urllib.parse import parse_qs, urlparse

        redirect_uri = parse_qs(urlparse(location).query)["redirect_uri"][0]
        assert urlparse(redirect_uri).netloc == urlparse(settings.frontend_url).netloc
    else:
        assert location.startswith(settings.frontend_url.rstrip("/"))


def test_authentication_headers_and_cookies_cannot_be_forged(client: TestClient, account: dict):
    victim_id = account["user"]["id"]
    db = SessionLocal()
    try:
        other = db.scalar(select(User).where(User.email == account["email"]))
        assert other is not None
        other_id = other.id
    finally:
        db.close()

    fake_headers = {
        "Authorization": "Bearer null",
        "X-Admin": "true",
        "X-User-Id": victim_id,
        "X-User": victim_id,
        "X-Forwarded-User": victim_id,
        "X-Remote-User": victim_id,
    }
    anon = _fresh()
    assert anon.get("/api/v1/me", headers=fake_headers).status_code == 401
    assert anon.get("/api/v1/admin/users", headers=fake_headers).status_code == 401
    assert anon.get("/api/v1/admin/overview", headers=fake_headers).status_code == 401

    # Random/forged session tokens are rejected, and never resolve to a user.
    for token in ("attacker-chosen", "null", "undefined", "eyJhbGciOiJub25lIn0.", "x" * 500):
        forged = _fresh()
        response = forged.get("/api/v1/me", headers={"cookie": f"spt_session={token}", "authorization": f"Bearer {token}"})
        assert response.status_code == 401, token

    # Session fixation: a cookie chosen by the attacker before login must not
    # survive login — the server issues its own fresh token.
    fixating = _fresh()
    login = fixating.post(
        "/api/v1/auth/login",
        json={"email": account["email"], "password": PASSWORD},
        headers={"cookie": f"{settings.cookie_name}=attacker-chosen-session"},
    )
    assert login.status_code == 200, login.text
    issued = [c for c in login.headers.get_list("set-cookie") if c.startswith(f"{settings.cookie_name}=")]
    assert issued, "login must set a fresh session cookie"
    assert "attacker-chosen-session" not in issued[0]
    assert fixating.get("/api/v1/me").json()["data"]["user"]["id"] == other_id


# ── IDOR sweep ──────────────────────────────────────────────────────────────
def test_idor_sweep_cards_trades_journal_alerts(client: TestClient, account: dict):
    owner_id = account["user"]["id"]

    # One card owned by the victim.
    analyzed = client.post("/api/v1/cards/analyze", json={"symbol": "XAUUSD", "timeframe": "15m"})
    assert analyzed.status_code == 200, analyzed.text[:300]
    card_id = analyzed.json()["data"]["card"]["id"]

    trade = client.post(
        "/api/v1/trades",
        json={"symbol": "XAUUSD", "side": "BUY", "size": 0.1, "entry": 2400, "stop": 2390},
    )
    assert trade.status_code == 201, trade.text
    trade_id = trade.json()["data"]["trade"]["id"]

    alert = client.post("/api/v1/alerts", json={"symbol": "XAUUSD", "kind": "Price", "level": 2400.0})
    assert alert.status_code == 201, alert.text
    alert_id = alert.json()["data"]["alert"]["id"]

    intruder = _fresh()
    _register(intruder, "intruder")

    # Cards: read, recheck, dismiss — all owner-only.
    assert intruder.get(f"/api/v1/cards/{card_id}").status_code == 404
    assert intruder.post(f"/api/v1/cards/{card_id}/recheck").status_code == 404
    assert intruder.post(f"/api/v1/cards/{card_id}/dismiss").status_code == 404
    assert client.get(f"/api/v1/cards/{card_id}").status_code == 200

    # Trades: list scoped, patch/delete 404.
    assert all(t["id"] != trade_id for t in intruder.get("/api/v1/trades").json()["data"]["trades"])
    assert intruder.patch(f"/api/v1/trades/{trade_id}", json={"exit": 2500, "state": "closed"}).status_code == 404
    assert intruder.delete(f"/api/v1/trades/{trade_id}").status_code == 404

    # Alerts: list scoped, delete 404.
    assert all(a["id"] != alert_id for a in intruder.get("/api/v1/alerts").json()["data"]["alerts"])
    assert intruder.delete(f"/api/v1/alerts/{alert_id}").status_code == 404

    # Victim's records are untouched.
    assert client.get(f"/api/v1/cards/{card_id}").status_code == 200
    assert any(t["id"] == trade_id and t["state"] == "open" for t in client.get("/api/v1/trades").json()["data"]["trades"])
    assert any(a["id"] == alert_id for a in client.get("/api/v1/alerts").json()["data"]["alerts"])
    assert owner_id


# ── traversal, methods, content types ───────────────────────────────────────
def test_path_traversal_and_weird_paths_do_not_leak_or_500(client: TestClient):
    weird = [
        "/api/v1/%2e%2e/%2e%2e/etc/passwd",
        "/api/v1/charts/annotations?symbol=../../../etc/passwd",
        "/api/v1/markets/candles?symbol=../../../../etc/hosts",
        "/api/v1/markets/quotes?symbol=%2e%2e%2f%2e%2e%2fetc%2fpasswd",
        "/api/v1/../../../etc/passwd",
        "/%2e%2e/%2e%2e/windows/win.ini",
    ]
    for path in weird:
        response = client.get(path)
        if response.status_code == 200 and "/markets/" in path and "symbol=" in path:
            # Unknown symbol → the desk falls back to its default instrument;
            # the payload must never surface as data or reach the filesystem.
            known = {"XAUUSD", "BTCUSDT", "ETHUSDT", "EURUSD", "GBPUSD", "NAS100", "USO"}
            data = response.json().get("data") or {}
            if "/quotes" in path:
                # The quotes endpoint takes no symbol filter; it must simply list
                # the desk's own instruments and nothing from the payload.
                symbols = data.get("symbols") or []
                assert symbols and all(item.get("id") in known for item in symbols)
            else:
                assert data.get("symbol") in known, data.get("symbol")
        else:
            assert response.status_code in (400, 401, 404, 405, 422), (path, response.status_code)
        _no_leak(response)
        assert "root:x:0:0" not in response.text
        assert "[fonts]" not in response.text.lower()


def test_method_override_and_unexpected_methods_are_not_honoured(client: TestClient, account: dict):
    target_id = account["user"]["id"]
    response = client.post(
        f"/api/v1/admin/users/{target_id}",
        headers={"X-HTTP-Method-Override": "PATCH", "X-Method-Override": "PATCH"},
        json={"plan": "premium"},
    )
    assert response.status_code in (403, 404, 405), response.status_code
    assert client.post("/api/v1/auth/logout", headers={"X-HTTP-Method-Override": "GET"}).status_code in (200, 405)

    for method in ("TRACE", "CONNECT"):
        probe = _fresh().request(method, "/api/v1/health")
        assert probe.status_code in (400, 405, 501), (method, probe.status_code)
    _no_leak(response)


def test_content_type_confusion_and_malformed_json_never_500(client: TestClient):
    cases = [
        ("application/x-www-form-urlencoded", "email=a@desk.test&password=test-pass-1234"),
        ("text/plain", '{"email":"a@desk.test","password":"x"}'),
        ("application/xml", "<login><email>a@desk.test</email></login>"),
        ("application/json", "{not valid json"),
        ("application/json", "[]"),
        ("application/json", '"just a string"'),
        ("application/json", "null"),
    ]
    for content_type, body in cases:
        response = client.post("/api/v1/auth/login", content=body, headers={"content-type": content_type})
        assert response.status_code in (400, 415, 422), (content_type, response.status_code, response.text[:200])
        _no_leak(response)


def test_deep_json_and_very_long_inputs_are_rejected_cleanly(client: TestClient):
    nested = "[" * 1500 + "]" * 1500
    response = client.post("/api/v1/auth/login", content=nested, headers={"content-type": "application/json"})
    assert response.status_code in (400, 413, 422), (response.status_code, response.text[:200])
    _no_leak(response)

    long_email = ("a" * 400) + "@desk.test"
    register = client.post("/api/v1/auth/register", json={"email": long_email, "name": "x", "password": PASSWORD})
    assert register.status_code in (400, 422)
    _no_leak(register)

    register_ok = _register(client, "longfield")
    assert register_ok
    too_long_journal = client.post(
        "/api/v1/journal",
        json={"symbol": "XAUUSD", "side": "BUY", "setup": "Setup", "body": "x" * 5000},
    )
    assert too_long_journal.status_code in (400, 422)
    _no_leak(too_long_journal)


def test_null_bytes_are_handled_without_crashing(client: TestClient, account: dict):
    response = client.patch("/api/v1/profile", json={"name": "bad\u0000name"})
    assert response.status_code in (200, 400, 422), response.status_code
    _no_leak(response)
    restore = client.patch("/api/v1/profile", json={"name": "Tester"})
    assert restore.status_code == 200, restore.text


def test_settings_and_profile_mass_assignment_variants_cannot_change_privileges(client: TestClient, account: dict):
    for body in (
        {"symbol": "XAUUSD", "plan": "premium", "is_admin": True},
        {"symbol": "XAUUSD", "email_verified": False, "credits_used": 0},
        {"symbol": "XAUUSD", "user_id": "usr_other", "plan_expires_at": 9999999999999},
    ):
        response = client.patch("/api/v1/settings", json=body)
        assert response.status_code == 200, response.text

    duplicate_key = '{"name": "First", "name": "Second", "plan": "premium"}'
    patched = client.patch("/api/v1/profile", content=duplicate_key, headers={"content-type": "application/json"})
    assert patched.status_code == 200, patched.text
    assert patched.json()["data"]["user"]["name"] in ("First", "Second")

    db = SessionLocal()
    try:
        user = db.scalar(select(User).where(User.email == account["email"]))
        assert user is not None
        assert user.plan == "free"
        assert bool(user.is_admin) is False
    finally:
        db.close()


# ── brute-force throttle (low-volume simulation) ────────────────────────────
def test_login_is_throttled_after_ten_failures_for_one_email(client: TestClient):
    """Low-volume check of the per-email brute-force guard (11 requests, not a brute force).

    The limiter is disabled while SPT_ENV=test, so this flips the env to dev for
    the duration of the check and restores it afterwards.
    """
    from sqlalchemy import delete

    from app.api import auth as auth_api
    from app.core.db import SessionLocal
    from app.models import LoginThrottle

    # Phase 6 persistent lockout rows are shared state: start from a clean slate
    # (another test may have logged in while SPT_ENV was dev/prod).
    db = SessionLocal()
    try:
        db.execute(delete(LoginThrottle))
        db.commit()
    finally:
        db.close()

    email = f"throttle-{uuid.uuid4().hex[:8]}@desk.test"
    assert client.post("/api/v1/auth/register", json={"email": email, "name": "T", "password": PASSWORD}).status_code == 201
    client.cookies.clear()
    previous = settings.env
    saved_bucket = dict(auth_api._bucket)
    client_ip = "testclient"
    try:
        settings.env = "dev"
        auth_api._bucket.clear()
        auth_api._bucket[f"login:{client_ip}"] = (0, 0)  # isolate from other tests
        statuses = []
        for _ in range(11):
            body = {"email": email, "password": "wrong-pass-9999"}
            statuses.append(client.post("/api/v1/auth/login", json=body).status_code)
        assert statuses[:10] == [401] * 10, statuses
        assert statuses[10] == 429, statuses
    finally:
        settings.env = previous
        auth_api._bucket.clear()
        auth_api._bucket.update(saved_bucket)
        db = SessionLocal()
        try:
            db.execute(delete(LoginThrottle))
            db.commit()
        finally:
            db.close()


def test_rate_limit_helper_enforces_window_and_reports_retry():
    previous = settings.env
    try:
        settings.env = "dev"
        bucket: dict[str, tuple[int, int]] = {}
        rate_limit(bucket, "probe", 2, 60_000)
        rate_limit(bucket, "probe", 2, 60_000)
        try:
            rate_limit(bucket, "probe", 2, 60_000)
        except ApiError as exc:
            assert exc.code == "rate_limited"
            assert exc.details["retry_in_ms"] >= 0
        else:  # pragma: no cover
            raise AssertionError("third call should have been rate limited")
    finally:
        settings.env = previous
