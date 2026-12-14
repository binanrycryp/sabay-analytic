"""Plans, entitlements and the staff console.

The product promise is specific — Free 3 signals, Plus 10, Pro 25 plus the analysis
desks, Premium unlimited — so the tests check the exact numbers and the exact
surfaces each plan may open.
"""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from app.core.db import SessionLocal
from app.models import User


def _register(client: TestClient) -> dict:
    email = f"plan-{uuid.uuid4().hex[:8]}@desk.test"
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "name": "Plan Tester", "password": "test-pass-1234"},
    )
    assert response.status_code == 201, response.text
    return {"email": email, "password": "test-pass-1234", "user": response.json()["data"]["user"]}


def _buy(client: TestClient, plan: str) -> None:
    checkout = client.post("/api/v1/billing/checkout", json={"plan": plan, "cycle": "monthly"})
    assert checkout.status_code == 201, checkout.text
    reference = checkout.json()["data"]["subscription"]["reference"]
    assert client.post("/api/v1/billing/confirm", json={"reference": reference}).status_code == 200


def _make_admin(email: str) -> None:
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email).one()
        user.is_admin = True
        db.commit()
    finally:
        db.close()


def test_catalogue_is_four_plans_with_real_prices(client: TestClient):
    data = client.get("/api/v1/billing/plans").json()["data"]
    plans = {row["id"]: row for row in data["plans"]}
    assert list(plans) == ["free", "plus", "pro", "premium"]
    assert plans["free"]["price"] == 0
    assert plans["plus"]["price"] == 15
    assert plans["pro"]["price"] == 25
    assert plans["premium"]["price"] == 50
    assert plans["free"]["signals_per_day"] == 3
    assert plans["plus"]["signals_per_day"] == 10
    assert plans["pro"]["signals_per_day"] == 25
    assert plans["premium"]["unlimited"] is True
    assert plans["free"]["features"] == ["terminal"]
    assert set(plans["pro"]["features"]) == {"terminal", "chart_analyzer", "signals", "news", "backtest"}


def test_free_is_terminal_only(client: TestClient):
    _register(client)
    me = client.get("/api/v1/me").json()["data"]
    assert me["plan"] == {"id": "free", "features": ["terminal"], "is_admin": False}

    for path in ("/api/v1/news", "/api/v1/signals", "/api/v1/performance"):
        response = client.get(path)
        assert response.status_code == 402, path
        error = response.json()["error"]
        assert error["details"]["reason"] == "plan_locked"

    backtest = client.post("/api/v1/backtest", json={"symbol": "XAUUSD", "timeframe": "15m", "bars": 100, "rr": 1.6})
    assert backtest.status_code == 402


def test_plus_buys_more_signals_not_more_desks(client: TestClient):
    _register(client)
    _buy(client, "plus")
    me = client.get("/api/v1/me").json()["data"]
    assert me["plan"]["id"] == "plus"
    assert me["usage"]["signals"]["limit"] == 10
    assert me["plan"]["features"] == ["terminal"]
    assert client.get("/api/v1/signals").status_code == 402


def test_pro_opens_the_desks(client: TestClient):
    _register(client)
    _buy(client, "pro")
    me = client.get("/api/v1/me").json()["data"]
    assert me["plan"]["id"] == "pro"
    assert set(me["plan"]["features"]) == {"terminal", "chart_analyzer", "signals", "news", "backtest"}
    assert me["usage"]["signals"]["limit"] == 25
    assert me["usage"]["analyzer"]["limit"] == 3
    assert client.get("/api/v1/news").status_code == 200
    assert client.get("/api/v1/signals").status_code == 200


def test_premium_removes_the_ceiling(client: TestClient):
    _register(client)
    _buy(client, "premium")
    me = client.get("/api/v1/me").json()["data"]
    assert me["plan"]["id"] == "premium"
    assert me["usage"]["signals"]["limit"] >= 100_000
    assert me["usage"]["analyzer"]["limit"] >= 100
    assert client.get("/api/v1/news").status_code == 200


def test_legacy_vip_plan_reads_as_premium(client: TestClient):
    account = _register(client)
    db = SessionLocal()
    try:
        db.query(User).filter(User.email == account["email"]).one().plan = "vip"
        db.commit()
    finally:
        db.close()
    me = client.get("/api/v1/me").json()["data"]
    assert me["plan"]["id"] == "premium"


def test_admin_console_is_staff_only(client: TestClient):
    _register(client)
    assert client.get("/api/v1/admin/overview").status_code == 403
    assert client.get("/api/v1/admin/users").status_code == 403


def test_admin_can_move_a_trader_between_plans(client: TestClient):
    # The trader is created first, then staff: registering replaces the session
    # cookie, so the last account made is the one making the admin calls.
    trader = _register(client)
    admin = _register(client)
    _make_admin(admin["email"])

    overview = client.get("/api/v1/admin/overview")
    assert overview.status_code == 200
    assert overview.json()["data"]["plans"][0]["id"] == "free"

    trader_id = trader["user"]["id"]
    patched = client.patch(f"/api/v1/admin/users/{trader_id}", json={"plan": "pro"})
    assert patched.status_code == 200, patched.text
    assert patched.json()["data"]["user"]["plan"] == "pro"

    listed = client.get(f"/api/v1/admin/users?q={trader['email']}").json()["data"]
    assert listed["users"][0]["plan"] == "pro"


def test_admin_cannot_demote_themselves(client: TestClient):
    admin = _register(client)
    _make_admin(admin["email"])
    response = client.patch(f"/api/v1/admin/users/{admin['user']['id']}", json={"is_admin": False})
    assert response.status_code == 409


@pytest.mark.parametrize("plan", ["free", "plus", "pro", "premium"])
def test_every_plan_opens_the_terminal(client: TestClient, plan: str):
    _register(client)
    if plan != "free":
        _buy(client, plan)
    me = client.get("/api/v1/me").json()["data"]
    assert "terminal" in me["plan"]["features"]
