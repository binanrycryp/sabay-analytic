"""Dormant Cloudflare Turnstile support: off without keys, enforced with them,
and fail-open when Cloudflare itself is unreachable.
"""

from __future__ import annotations

import uuid

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.services import turnstile

PASSWORD = "test-pass-1234"


def _register(client: TestClient) -> str:
    email = f"ts-{uuid.uuid4().hex[:8]}@desk.test"
    response = client.post("/api/v1/auth/register", json={"email": email, "name": "TS", "password": PASSWORD})
    assert response.status_code == 201, response.text
    return email


def test_turnstile_is_dormant_without_keys(client: TestClient):
    config = client.get("/api/v1/auth/turnstile")
    assert config.status_code == 200
    assert config.json()["data"] == {"configured": False, "site_key": ""}

    email = _register(client)
    login = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert login.status_code == 200, login.text


def test_turnstile_enabled_requires_a_valid_token(client: TestClient, monkeypatch):
    email = _register(client)  # account created while Turnstile is still off
    monkeypatch.setattr(settings, "turnstile_site_key", "public-site-key")
    monkeypatch.setattr(settings, "turnstile_secret", "private-secret")

    config = client.get("/api/v1/auth/turnstile").json()["data"]
    assert config == {"configured": True, "site_key": "public-site-key"}

    # Missing token: rejected before any password check.
    missing = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert missing.status_code == 400, missing.text
    assert missing.json()["error"]["code"] == "bad_request"
    assert "Human verification" in missing.json()["error"]["message"]

    # A token Cloudflare calls invalid: rejected.
    monkeypatch.setattr(turnstile, "verify_token", lambda token, remote_ip=None: (False, "rejected"))
    invalid = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD, "turnstile_token": "bad"})
    assert invalid.status_code == 400, invalid.text

    # Every public auth entry point enforces the token.
    for path, body in (
        ("/api/v1/auth/register", {"email": f"new-{uuid.uuid4().hex[:6]}@desk.test", "name": "N", "password": PASSWORD}),
        ("/api/v1/auth/password/forgot", {"email": email}),
        ("/api/v1/auth/password/reset", {"email": email, "code": "123456", "new_password": "N3w-Strong-Pass!"}),
    ):
        response = client.post(path, json=body)
        assert response.status_code == 400, (path, response.response.text if hasattr(response, "response") else response.text)

    # A valid token lets the sign-in through.
    seen: list[str] = []

    def accept(token: str, remote_ip: str | None = None) -> tuple[bool, str]:
        seen.append(token)
        return True, "ok"

    monkeypatch.setattr(turnstile, "verify_token", accept)
    ok = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD, "turnstile_token": "good"})
    assert ok.status_code == 200, ok.text
    assert seen == ["good"]


def test_verify_token_parses_cloudflare_and_fails_open_on_transport_error(monkeypatch):
    class FakeResponse:
        def __init__(self, payload: dict):
            self._payload = payload

        def json(self) -> dict:
            return self._payload

    monkeypatch.setattr(settings, "turnstile_site_key", "key")
    monkeypatch.setattr(settings, "turnstile_secret", "secret")

    monkeypatch.setattr(turnstile.httpx, "post", lambda *a, **k: FakeResponse({"success": True}))
    assert turnstile.verify_token("tok", "203.0.113.5") == (True, "ok")

    monkeypatch.setattr(turnstile.httpx, "post", lambda *a, **k: FakeResponse({"success": False}))
    assert turnstile.verify_token("tok") == (False, "rejected")

    def boom(*args, **kwargs):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(turnstile.httpx, "post", boom)
    assert turnstile.verify_token("tok") == (True, "unavailable")

    # No token at all never calls Cloudflare.
    called = False

    def should_not_run(*args, **kwargs):
        nonlocal called
        called = True
        return FakeResponse({"success": True})

    monkeypatch.setattr(turnstile.httpx, "post", should_not_run)
    assert turnstile.verify_token("") == (False, "missing")
    assert called is False


def test_configured_needs_both_keys(monkeypatch):
    monkeypatch.setattr(settings, "turnstile_site_key", "only-site-key")
    monkeypatch.setattr(settings, "turnstile_secret", "")
    assert turnstile.configured() is False
    assert turnstile.public_config()["site_key"] == ""

    monkeypatch.setattr(settings, "turnstile_site_key", "")
    monkeypatch.setattr(settings, "turnstile_secret", "only-secret")
    assert turnstile.configured() is False

    monkeypatch.setattr(settings, "turnstile_site_key", "key")
    assert turnstile.configured() is True
    assert turnstile.public_config() == {"configured": True, "site_key": "key"}


@pytest.fixture(autouse=True)
def _no_leftover_turnstile(monkeypatch):
    """Guarantee the default (off) state even if a test's monkeypatch is undone late."""
    monkeypatch.setattr(settings, "turnstile_site_key", "")
    monkeypatch.setattr(settings, "turnstile_secret", "")
