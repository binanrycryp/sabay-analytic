"""Phase 3 security regression tests: demo-credential lockdown (F-17),
dependency/parser hardening (N-03, N-05) and stream limits (N-06).
"""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import settings
from app.core.db import SessionLocal
from app.core.security import hash_password, verify_password
from app.core.timeutil import now_ms
from app.models import User
from app.services import news, positioning
from app.services import seed as seed_service

PASSWORD = "test-pass-1234"


def _restore_settings(**values: object) -> None:
    for key, value in values.items():
        setattr(settings, key, value)


# ── F-17: the public demo password must never open a live site ──────────────
def test_demo_seed_is_auto_off_in_production():
    previous = (settings.env, settings.seed_demo, settings.demo_password)
    try:
        settings.seed_demo = None
        settings.demo_password = ""

        settings.env = "dev"
        assert seed_service.demo_seed_enabled() is True
        assert seed_service._demo_password() == seed_service.DEMO_PASSWORD

        settings.env = "prod"
        assert seed_service.demo_seed_enabled() is False
        assert seed_service._demo_password() is None, "public default password must not exist in prod"

        settings.seed_demo = True
        assert seed_service.demo_seed_enabled() is True
        settings.demo_password = "Private-Demo-Pass-2026"
        assert seed_service._demo_password() == "Private-Demo-Pass-2026"

        settings.seed_demo = False
        assert seed_service.demo_seed_enabled() is False
    finally:
        _restore_settings(env=previous[0], seed_demo=previous[1], demo_password=previous[2])


def test_lock_default_demo_login_disables_the_public_password(client: TestClient):
    """An existing demo account on a prod database is locked or rotated on boot."""
    previous = (settings.env, settings.seed_demo, settings.demo_password)
    email = seed_service.DEMO_EMAIL
    db = SessionLocal()
    try:
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(
                id=f"usr_{uuid.uuid4().hex[:18]}",
                email=email,
                name="Demo",
                password_hash=hash_password(seed_service.DEMO_PASSWORD),
                plan="vip",
                email_verified=True,
                created_at=now_ms(),
            )
            db.add(user)
        else:
            user.password_hash = hash_password(seed_service.DEMO_PASSWORD)
        db.commit()
    finally:
        db.close()

    try:
        settings.env = "prod"
        settings.seed_demo = None
        settings.demo_password = ""

        seed_service.lock_default_demo_login()

        assert client.post("/api/v1/auth/login", json={"email": email, "password": seed_service.DEMO_PASSWORD}).status_code == 401
        db = SessionLocal()
        try:
            row = db.scalar(select(User).where(User.email == email))
            assert row is not None
            assert not verify_password(seed_service.DEMO_PASSWORD, row.password_hash)
        finally:
            db.close()

        # With an operator-supplied password the demo login works again — and only with it.
        settings.demo_password = "Private-Demo-Pass-2026"
        seed_service.lock_default_demo_login()
        denied = client.post("/api/v1/auth/login", json={"email": email, "password": seed_service.DEMO_PASSWORD})
        assert denied.status_code == 401
        allowed = client.post("/api/v1/auth/login", json={"email": email, "password": "Private-Demo-Pass-2026"})
        assert allowed.status_code == 200, allowed.text
    finally:
        _restore_settings(env=previous[0], seed_demo=previous[1], demo_password=previous[2])


# ── N-03: untrusted RSS XML ─────────────────────────────────────────────────
def test_news_parser_refuses_entity_expansion_and_parses_normal_feeds():
    feed = news.Feed("Test Wire", "https://example.test/rss", "Commodities", ("gold",))

    bomb = """<?xml version="1.0"?>
<!DOCTYPE lolz [
 <!ENTITY lol "lol">
 <!ENTITY lol1 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">
 <!ENTITY lol2 "&lol1;&lol1;&lol1;&lol1;&lol1;&lol1;&lol1;&lol1;&lol1;&lol1;">
 <!ENTITY lol3 "&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;">
]>
<rss version="2.0"><channel><item>
  <title>&lol3;</title><link>https://example.test/a</link>
  <description>gold</description><pubDate>Wed, 17 Dec 2026 10:00:00 GMT</pubDate>
</item></channel></rss>"""
    assert news.parse_feed(bomb, feed) == []

    ok = """<?xml version="1.0"?>
<rss version="2.0"><channel><item>
  <title>Gold price rallies on safe-haven demand</title>
  <link>https://example.test/gold</link>
  <description>Gold moved higher.</description>
  <pubDate>Wed, 17 Dec 2026 10:00:00 GMT</pubDate>
  <source>Test Wire</source>
</item></channel></rss>"""
    parsed = news.parse_feed(ok, feed)
    assert len(parsed) == 1
    assert parsed[0]["headline_en"].startswith("Gold price rallies")


# ── N-05: provider URLs are https-only ──────────────────────────────────────
def test_provider_fetch_refuses_non_https_urls():
    for url in ("file:///etc/passwd", "http://example.test/data", "ftp://example.test/x"):
        try:
            positioning._get(url)
        except ValueError as exc:
            assert "https" in str(exc)
        else:  # pragma: no cover - the guard must raise
            raise AssertionError(f"{url} was not refused")


# ── N-06: anonymous SSE stream cap ──────────────────────────────────────────
def test_sse_stream_connections_are_capped_per_client_and_overall():
    from app.api import markets as markets_api

    markets_api._ACTIVE_STREAMS.clear()
    try:
        ip = "203.0.113.7"
        for _ in range(markets_api.MAX_STREAMS_PER_IP):
            assert markets_api._reserve_stream(ip) is True
        assert markets_api._reserve_stream(ip) is False, "one client cannot hold the stream slot open forever"
        markets_api._release_stream(ip)
        assert markets_api._reserve_stream(ip) is True
        for _ in range(markets_api.MAX_STREAMS_PER_IP):
            markets_api._release_stream(ip)
        assert markets_api._ACTIVE_STREAMS == {}

        # Overall cap across different clients.
        for index in range(markets_api.MAX_STREAMS_TOTAL):
            assert markets_api._reserve_stream(f"198.51.100.{index}") is True
        assert markets_api._reserve_stream("203.0.113.250") is False
    finally:
        markets_api._ACTIVE_STREAMS.clear()
