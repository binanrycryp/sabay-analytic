"""Google sign-in: config gating, consent redirect, state check, ticket exchange.

The network hop to Google is never made here — the tests stop at the edges the
app owns (building the consent URL, rejecting a forged callback, and burning a
handoff ticket once). That is exactly the surface where a regression would
silently let anyone in.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import settings
from app.core.db import SessionLocal
from app.core.security import new_token, token_hash
from app.core.timeutil import now_ms
from app.models import OAuthHandoff, User


@pytest.fixture()
def google_on():
    previous = (settings.google_client_id, settings.google_client_secret, settings.google_redirect_uri)
    settings.google_client_id = "test-client.apps.googleusercontent.com"
    settings.google_client_secret = "test-secret"
    # Empty on purpose: the derived value (web origin, not the API port) is the
    # shape a real checkout ships with.
    settings.google_redirect_uri = ""
    yield
    settings.google_client_id, settings.google_client_secret, settings.google_redirect_uri = previous


def _make_user(db) -> User:
    user = User(
        id=f"usr_{new_token()[:18]}",
        email=f"g-{new_token()[:8]}@desk.test",
        name="Google Tester",
        password_hash="google-oauth$no-password-set",
        plan="free",
        email_verified=True,
        created_at=now_ms(),
    )
    db.add(user)
    db.commit()
    return user


def test_status_reports_unconfigured(client: TestClient):
    settings.google_client_id = ""
    settings.google_client_secret = ""
    body = client.get("/api/v1/auth/google/status").json()
    assert body["data"]["configured"] is False


def test_status_reports_configured(client: TestClient, google_on):
    body = client.get("/api/v1/auth/google/status").json()
    assert body["data"] == {
        "configured": True,
        "redirect_uri": settings.google_callback_url,
    }
    assert body["data"]["redirect_uri"].endswith("/api/desk/auth/google/callback")


def test_start_bounces_to_frontend_when_unconfigured(client: TestClient):
    settings.google_client_id = ""
    settings.google_client_secret = ""
    response = client.get("/api/v1/auth/google/start", follow_redirects=False)
    assert response.status_code == 302
    assert "error=google_not_configured" in response.headers["location"]


def test_start_builds_consent_redirect(client: TestClient, google_on):
    response = client.get("/api/v1/auth/google/start?next=/terminal", follow_redirects=False)
    assert response.status_code == 302
    location = response.headers["location"]
    assert location.startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    assert "client_id=test-client" in location
    assert "state=" in location
    assert "scope=openid" in location
    # The chained return path is kept server-side in the cookie, never in the URL.
    assert "/terminal" not in location
    assert settings.cookie_name not in response.headers.get("set-cookie", "")


def test_state_cookie_is_site_wide(client: TestClient, google_on):
    """The browser only sees /api/desk/auth/google/* (proxied), so a cookie
    scoped to /api/v1/auth/google would never be sent back on the callback."""
    started = client.get("/api/v1/auth/google/start", follow_redirects=False)
    cookie = started.headers.get("set-cookie", "")
    assert "spt_oauth_state=" in cookie
    assert "Path=/;" in cookie or cookie.rstrip().endswith("Path=/")


def test_callback_url_defaults_to_the_web_origin():
    previous = settings.google_redirect_uri
    try:
        settings.google_redirect_uri = ""
        assert settings.google_callback_url == (
            f"{settings.frontend_url.rstrip('/')}/api/desk/auth/google/callback"
        )
    finally:
        settings.google_redirect_uri = previous


def test_consent_url_matches_the_registered_callback(client: TestClient, google_on):
    """Start and the token exchange must send Google the same redirect_uri, and
    it must be the web origin so the state cookie comes back with it."""
    from urllib.parse import parse_qs, urlparse

    started = client.get("/api/v1/auth/google/start", follow_redirects=False)
    query = parse_qs(urlparse(started.headers["location"]).query)
    assert query["redirect_uri"] == [settings.google_callback_url]
    assert query["redirect_uri"][0].endswith("/api/desk/auth/google/callback")


def test_callback_rejects_forged_state(client: TestClient, google_on):
    response = client.get(
        "/api/v1/auth/google/callback?code=abc&state=forged", follow_redirects=False
    )
    assert response.status_code == 302
    assert "error=google_state" in response.headers["location"]


def test_callback_reports_cancelled_consent(client: TestClient, google_on):
    response = client.get(
        "/api/v1/auth/google/callback?error=access_denied", follow_redirects=False
    )
    assert response.status_code == 302
    assert "error=google_cancelled" in response.headers["location"]


def test_exchange_burns_the_ticket(client: TestClient):
    db = SessionLocal()
    user = _make_user(db)
    ticket = new_token()
    db.add(
        OAuthHandoff(
            token_hash=token_hash(ticket),
            user_id=user.id,
            next_path="/terminal",
            created_at=now_ms(),
            expires_at=now_ms() + 60_000,
        )
    )
    db.commit()
    db.close()

    first = client.post("/api/v1/auth/google/exchange", json={"handoff": ticket})
    assert first.status_code == 200, first.text
    data = first.json()["data"]
    assert data["user"]["email"] == user.email
    assert data["next"] == "/terminal"
    assert "spt_session" in first.headers.get("set-cookie", "")

    # A replay must not mint a second session.
    second = TestClient(client.app).post("/api/v1/auth/google/exchange", json={"handoff": ticket})
    assert second.status_code == 401


def test_exchange_refuses_expired_ticket(client: TestClient):
    db = SessionLocal()
    user = _make_user(db)
    ticket = new_token()
    db.add(
        OAuthHandoff(
            token_hash=token_hash(ticket),
            user_id=user.id,
            next_path="/dashboard",
            created_at=now_ms() - 600_000,
            expires_at=now_ms() - 1,
        )
    )
    db.commit()
    db.close()

    response = client.post("/api/v1/auth/google/exchange", json={"handoff": ticket})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


def test_safe_next_never_leaves_the_site():
    from app.api.google import _safe_next

    assert _safe_next("//evil.example") == "/dashboard"
    assert _safe_next("https://evil.example") == "/dashboard"
    assert _safe_next(None) == "/dashboard"
    assert _safe_next("/terminal") == "/terminal"


def test_identity_table_is_wired():
    """A Google row must point at a real user; the FK is what makes that true."""
    db = SessionLocal()
    user = _make_user(db)
    from app.models import GoogleIdentity

    db.add(
        GoogleIdentity(
            sub=f"sub-{new_token()[:10]}",
            user_id=user.id,
            email=user.email,
            name=user.name,
            picture=None,
            created_at=now_ms(),
            last_login_at=now_ms(),
        )
    )
    db.commit()
    row = db.scalar(select(GoogleIdentity).where(GoogleIdentity.user_id == user.id))
    assert row is not None
    db.close()


def test_start_never_redirects_to_a_request_header_origin(client: TestClient):
    """F-01 regression: Origin/Referer are attacker-controlled. The redirect base
    is the configured frontend URL, never the browser's claimed origin."""
    settings.google_client_id = ""
    settings.google_client_secret = ""
    for headers in (
        {"Origin": "http://localhost:4321"},
        {"Referer": "http://evil.example/page"},
        {"Origin": "javascript:alert(1)"},
    ):
        response = client.get("/api/v1/auth/google/start", headers=headers, follow_redirects=False)
        assert response.status_code == 302
        assert response.headers["location"].startswith(settings.frontend_url.rstrip("/") + "/login?")


def test_callback_ignores_origin_headers_and_stored_origin(client: TestClient, google_on):
    """A spoofed origin at /start must not survive into the callback redirect."""
    started = client.get(
        "/api/v1/auth/google/start?next=/terminal",
        headers={"Origin": "http://evil.example", "Referer": "http://evil.example/x"},
        follow_redirects=False,
    )
    assert started.status_code == 302
    cookie = started.cookies.get("spt_oauth_state") or ""
    assert "evil.example" not in cookie.lower()
    state = (cookie.split(":")[0] if ":" in cookie else __import__("app.api.google", fromlist=["x"])._unpack_state(cookie)[0])
    assert state, "the state cookie must survive /start"

    cancelled = client.get(
        "/api/v1/auth/google/callback",
        params={"error": "access_denied", "state": state},
        headers={
            "Cookie": f"spt_oauth_state={cookie}",
            "Origin": "http://evil.example",
            "Referer": "http://evil.example/x",
        },
        follow_redirects=False,
    )
    assert cancelled.status_code == 302
    assert cancelled.headers["location"].startswith(settings.frontend_url.rstrip("/") + "/login?")
    assert "evil.example" not in cancelled.headers["location"]


def test_legacy_state_cookie_with_origin_field_is_ignored(client: TestClient, google_on):
    """Old cookies carried an `o` field; it must never choose the redirect host."""
    response = client.get(
        "/api/v1/auth/google/callback",
        params={"error": "access_denied"},
        headers={"Cookie": 'spt_oauth_state="eyJzIjoieCIsIm4iOiIvIiwibyI6Imh0dHA6Ly9ldmlsLmV4YW1wbGUifQ"'},
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert response.headers["location"].startswith(settings.frontend_url.rstrip("/") + "/login?")
    assert "evil.example" not in response.headers["location"]


def test_full_callback_round_trip_issues_a_handoff(client: TestClient, google_on, monkeypatch):
    """Start → Google → callback must work with a cookie the browser can hold.

    Regression: the state cookie used to be written as `state:next`, which the
    cookie layer quoted, and the quotes then failed the state comparison — so a
    correctly configured app still refused every real sign-in.
    """
    from app.services import google_oauth

    started = client.get(
        "/api/v1/auth/google/start?next=/terminal",
        headers={"Origin": "http://evil.example"},
        follow_redirects=False,
    )
    raw_cookie = started.cookies.get("spt_oauth_state") or ""
    from app.api.google import _unpack_state

    parsed_state, parsed_next, parsed_link = _unpack_state(raw_cookie)
    assert parsed_link is None
    assert parsed_state
    assert parsed_next == "/terminal"

    account = google_oauth.GoogleAccount(
        sub=f"sub-{new_token()[:10]}",
        email=f"oauth-{new_token()[:8]}@desk.test",
        email_verified=True,
        name="OAuth Tester",
        picture=None,
    )
    monkeypatch.setattr(google_oauth, "exchange_code", lambda code: account)

    callback = client.get(
        "/api/v1/auth/google/callback",
        params={"code": "auth-code", "state": parsed_state},
        headers={"Cookie": f"spt_oauth_state={raw_cookie}"},
        follow_redirects=False,
    )
    assert callback.status_code == 302, callback.text
    location = callback.headers["location"]
    assert location.startswith(settings.frontend_url.rstrip("/") + "/login?handoff=")
    assert "error=" not in location
    assert "evil.example" not in location
