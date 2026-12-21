"""The profile endpoint: identity, account logo, today's usage.

The account logo is a **preset**, never an upload: nothing to store, nothing to
moderate, nothing to fetch. These tests hold the contract — a preset validates,
an unknown logo is refused, an explicit null resets, and an absent field leaves
the stored value alone.
"""

from __future__ import annotations


def test_profile_returns_identity_usage_and_presets(client, account):
    response = client.get("/api/v1/profile")
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["user"]["email"] == account["email"]
    assert data["user"]["avatar"] is None
    assert data["user"]["member_since"] > 0
    assert "signals" in data["usage"]
    assert "signals_per_day" in data["limits"]
    assert "gold" in data["avatar_presets"]["colors"]
    assert "candlestick" in data["avatar_presets"]["icons"]


def test_me_and_profile_carry_the_google_picture(client, account, db_session=None):
    """Password accounts have no Google photo; the field is None, not missing."""
    me = client.get("/api/v1/me").json()["data"]["user"]
    assert "google_picture" in me and me["google_picture"] is None
    profile = client.get("/api/v1/profile").json()["data"]["user"]
    assert "google_picture" in profile and profile["google_picture"] is None


def test_google_picture_shows_after_a_google_identity_is_linked(client, account):
    """A linked Gmail photo reaches /me and /profile for the same account."""
    from datetime import UTC, datetime

    from sqlalchemy import select

    from app.core.db import SessionLocal
    from app.core.security import new_token
    from app.models import GoogleIdentity, User

    db = SessionLocal()
    user = db.scalar(select(User).where(User.email == account["email"]))
    assert user is not None
    db.add(
        GoogleIdentity(
            sub=f"sub-{new_token()[:10]}",
            user_id=user.id,
            email=user.email,
            name="Browser Tester",
            picture="https://lh3.googleusercontent.com/a/photo.jpg",
            created_at=int(datetime.now(UTC).timestamp() * 1000),
            last_login_at=int(datetime.now(UTC).timestamp() * 1000),
        )
    )
    db.commit()
    db.close()

    me = client.get("/api/v1/me").json()["data"]["user"]
    assert me["google_picture"] == "https://lh3.googleusercontent.com/a/photo.jpg"
    profile = client.get("/api/v1/profile").json()["data"]["user"]
    assert profile["google_picture"] == "https://lh3.googleusercontent.com/a/photo.jpg"


def test_me_carries_the_avatar(client, account):
    assert "avatar" in client.get("/api/v1/me").json()["data"]["user"]


def test_patch_sets_a_valid_logo_and_name(client, account):
    response = client.patch("/api/v1/profile", json={"avatar": "jade/trending", "name": "  Vutha  "})
    assert response.status_code == 200, response.text
    data = response.json()["data"]["user"]
    assert data["avatar"] == "jade/trending"
    assert data["name"] == "Vutha"  # trimmed, not stored with padding

    me = client.get("/api/v1/me").json()["data"]["user"]
    assert me["avatar"] == "jade/trending"
    assert me["name"] == "Vutha"


def test_patch_refuses_a_logo_that_is_not_a_preset(client, account):
    response = client.patch("/api/v1/profile", json={"avatar": "https://evil.example/logo.png"})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "bad_request"


def test_explicit_null_resets_the_logo_but_absent_leaves_it(client, account):
    assert client.patch("/api/v1/profile", json={"avatar": "amber/zap"}).status_code == 200

    # Absent: untouched.
    untouched = client.patch("/api/v1/profile", json={"name": "Sok"}).json()["data"]["user"]
    assert untouched["avatar"] == "amber/zap"

    # Explicit null: back to the initials disc.
    reset = client.patch("/api/v1/profile", json={"avatar": None}).json()["data"]["user"]
    assert reset["avatar"] is None
    assert reset["name"] == "Sok"


def test_patch_refuses_an_empty_name(client, account):
    response = client.patch("/api/v1/profile", json={"name": "   "})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "bad_request"


def test_patch_refuses_a_name_longer_than_the_column(client, account):
    response = client.patch("/api/v1/profile", json={"name": "x" * 200})
    # Validation errors are enveloped as bad_request on this desk.
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "bad_request"
