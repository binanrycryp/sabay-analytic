"""Terminal Analyze must reach the Signals feed.

The terminal page calls ``POST /cards/analyze`` after a tradeable read. That call is
the only path from the terminal to a Signal row, so it is pinned here: one press makes
one card, the card makes one signal, and pressing again on the same bar adds nothing.
"""

from __future__ import annotations

from fastapi.testclient import TestClient


def _feed(client: TestClient) -> list[dict]:
    return client.get("/api/v1/signals?limit=100").json()["data"]["signals"]


def _by_card(rows: list[dict]) -> list[dict]:
    return [row for row in rows if row["kind"] in {"TRADE_NOW", "PLAN", "RESTING"}]


def test_analyze_from_the_terminal_lands_in_the_signals_feed(client: TestClient, pro_account):
    before = len(_by_card(_feed(client)))

    response = client.post("/api/v1/cards/analyze", json={"symbol": "XAUUSD", "timeframe": "15m"}).json()
    assert response["ok"] is True
    card = response["data"]["card"]
    assert card["direction"] in {"BUY", "SELL"}

    rows = _by_card(_feed(client))
    assert len(rows) == before + 1
    row = rows[0]  # newest first
    assert row["symbol"] == "XAUUSD"
    assert row["timeframe"] == "15m"
    assert row["kind"] == card["kind"]
    assert row["direction"] == card["direction"]
    assert row["entry"] == card["entry"]
    assert row["stop"] == card["stop"]
    # The tier the desk published at travels with the row.
    assert row["cautions"]
    assert any(
        word in c.lower()
        for c in row["cautions"]
        for word in ("setup", "timeframe", "fallback", "pullback", "gated", "momentum")
    )


def test_analyzing_again_on_the_same_bar_does_not_duplicate_the_signal(client: TestClient, pro_account):
    client.post("/api/v1/cards/analyze", json={"symbol": "XAUUSD", "timeframe": "15m"})
    once = len(_by_card(_feed(client)))
    client.post("/api/v1/cards/analyze", json={"symbol": "XAUUSD", "timeframe": "15m"})
    assert len(_by_card(_feed(client))) == once


def test_a_plan_in_the_feed_is_never_counted_as_a_published_trade(client: TestClient, pro_account):
    client.post("/api/v1/cards/analyze", json={"symbol": "XAUUSD", "timeframe": "15m"})
    record = client.get("/api/v1/track-record").json()["data"]
    # The headline is published trades only; plans live beside it.
    assert record["closed_results"] == record["wins"] + record["losses"]
    assert set(record["plans"]) >= {"closed_results", "wins", "losses", "win_rate", "total_r"}
