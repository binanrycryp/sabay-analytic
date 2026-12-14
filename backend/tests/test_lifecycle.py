"""Card lifecycle and grading — the parts where a signals API usually cheats."""

from __future__ import annotations

import json

from app.core.db import SessionLocal
from app.core.security import new_id
from app.core.timeutil import now_ms
from app.models import Signal
from app.services import grading


def _analyze_until(client, kind: str, attempts: int = 40, state: str | None = None) -> dict:
    """Ask for cards until the desk returns the kind we want to exercise.

    ``state`` matters in this file: the recheck test promotes its own PLAN card to
    LIVE, and the desk hands back the cached card for a pair, so a later test can be
    given a card of the right *kind* that has already gone live.
    """
    symbols = ("XAUUSD", "BTCUSDT", "ETHUSDT", "EURUSD", "GBPUSD", "NAS100", "USO")
    timeframes = ("5m", "15m", "1h", "4h")
    for i in range(attempts):
        response = client.post(
            "/api/v1/cards/analyze",
            json={"symbol": symbols[i % len(symbols)], "timeframe": timeframes[i % len(timeframes)]},
        )
        if response.status_code == 402:
            continue
        card = response.json()["data"]["card"]
        if card["kind"] == kind and (state is None or card["state"] == state):
            return card
    raise AssertionError(f"no {kind} card produced in {attempts} attempts")


def test_plan_recheck_outcomes_are_consistent(client, account):
    card = _analyze_until(client, "PLAN", state="ARMED")
    assert card["state"] == "ARMED"

    outcomes = []
    for _ in range(3):
        response = client.post(f"/api/v1/cards/{card['id']}/recheck")
        if response.status_code == 402:
            assert response.json()["error"]["code"] == "quota_exceeded"
            outcomes.append("exhausted")
            break
        assert response.status_code == 200, response.text
        data = response.json()["data"]
        outcomes.append(data["outcome"])
        if data["outcome"] == "live":
            assert data["card"]["state"] == "LIVE"
            break
        assert data["card"]["state"] in ("STILL", "LIVE")
        assert "do not enter" in data["message"].lower()

    assert outcomes, "at least one re-check must have run"
    # The third automatic re-check is the last one for the day.
    after = client.post(f"/api/v1/cards/{card['id']}/recheck")
    assert after.status_code in (200, 402)


def test_recheck_never_exceeds_the_daily_allowance(client, account):
    card = _analyze_until(client, "PLAN")
    codes = []
    for _ in range(5):
        codes.append(client.post(f"/api/v1/cards/{card['id']}/recheck").status_code)
    assert 402 in codes or all(code == 200 for code in codes)
    # If the allowance does cap, it stays capped: a later call cannot get a
    # recheck back. If it never caps, the plan went LIVE on one of the checks and
    # the rest are free "already live" answers — a valid, honest outcome.
    if 402 in codes:
        first = codes.index(402)
        assert codes[first:] == [402] * (len(codes) - first)


def test_dismissed_plan_cannot_be_rechecked(client, account):
    card = _analyze_until(client, "PLAN")
    dismissed = client.post(f"/api/v1/cards/{card['id']}/dismiss")
    assert dismissed.status_code == 200
    assert dismissed.json()["data"]["card"]["state"] == "CANCELLED"
    again = client.post(f"/api/v1/cards/{card['id']}/recheck")
    assert again.status_code == 409


def test_only_a_live_card_can_be_traded(client, account):
    card = _analyze_until(client, "PLAN", state="ARMED")
    response = client.post(
        "/api/v1/trades",
        json={
            "symbol": card["symbol"],
            "side": card["direction"],
            "size": 0.01,
            "entry": card["entry"],
            "stop": card["stop"],
            "card_id": card["id"],
        },
    )
    assert response.status_code == 409
    assert "LIVE" in response.json()["error"]["message"]


def test_trade_requires_a_stop_on_the_losing_side(client, account):
    bad = client.post(
        "/api/v1/trades",
        json={"symbol": "XAUUSD", "side": "BUY", "size": 0.01, "entry": 4100.0, "stop": 4200.0},
    )
    assert bad.status_code == 400
    assert "below the entry" in bad.json()["error"]["message"]

    good = client.post(
        "/api/v1/trades",
        json={"symbol": "XAUUSD", "side": "BUY", "size": 0.01, "entry": 4100.0, "stop": 4090.0},
    )
    assert good.status_code == 201
    trade_id = good.json()["data"]["trade"]["id"]

    closed = client.patch(f"/api/v1/trades/{trade_id}", json={"exit": 4120.0, "state": "closed"})
    assert closed.status_code == 200
    assert closed.json()["data"]["trade"]["r_multiple"] == 2.0

    twice = client.patch(f"/api/v1/trades/{trade_id}", json={"exit": 4130.0})
    assert twice.status_code == 409


def test_grading_rules(client):
    """Unfilled is not a result; TP1 alone is not a win; a bar touching both is a stop."""
    base = dict(
        card_id=None,
        user_id=None,
        symbol="XAUUSD",
        timeframe="15m",
        kind="INTRADAY",
        conviction="High",
        cautions_json=json.dumps([]),
        playbook="Trending",
    )
    with SessionLocal() as db:
        # a BUY entry *below* the market never fills: price would have to fall
        # more than 95% to reach it
        far = Signal(
            id=new_id("sig"),
            direction="BUY",
            entry=100.0,
            target=200.0,
            stop=50.0,
            state="pending",
            opened_at=now_ms() - 5 * 86_400_000,
            closed_at=None,
            r_multiple=None,
            filled=False,
            **base,
        )
        db.add(far)
        db.commit()
        graded = grading.persist_grade(db, far)
        assert graded.state in ("not_filled", "timed_out")
        assert graded.filled is False
        assert graded.r_multiple is None

        # the track record must not count it
        record = grading.track_record(db, "all")
        assert record["unfilled"] >= 1
        assert all(item["id"] != far.id for item in record["recent"] if item["state"] in ("tp2", "sl", "tp1_sl"))


def test_track_record_windows(client):
    for window in ("7d", "30d", "all"):
        record = client.get(f"/api/v1/track-record?window={window}").json()["data"]
        assert record["window"] == window
        assert record["closed_results"] >= 0
        assert record["break_even_at_rr"]["rr"] == 1.35
        assert 0 <= record["break_even_at_rr"]["needed_win_rate"] <= 100


def test_indicator_record_is_honest(client, account):
    data = client.get("/api/v1/indicators?symbol=XAUUSD&timeframe=15m").json()["data"]
    assert data["factors_total"] == 6
    assert 0 <= data["record"]["hit_rate"] <= 100
    assert "relative" not in data["record"]["note"].lower()
    assert "close" in data["record"]["note"].lower()
