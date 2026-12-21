"""Lane benching and the honest win-rate classification."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.services.grading import track_record
from app.services.lanes import (
    BENCH_EXPECTANCY_R,
    BENCH_WIN_RATE,
    MIN_LANE_SAMPLE,
    lane_key,
    table,
    verdict_for,
)


@dataclass
class Row:
    """The fields track_record reads off a graded signal.

    ``kind`` is "signal" (the legacy TRADE_NOW kind) because the plan split in
    track_record routes PLAN/RESTING rows away from the headline; a stub without
    the field would crash that filter.
    """

    timeframe: str
    playbook: str
    state: str
    r_multiple: float | None
    kind: str = "signal"
    filled: bool = True
    closed_at: int = 0
    opened_at: int = 0
    symbol: str = "BTCUSDT"
    direction: str = "BUY"
    entry: float = 1.0
    target: float = 2.0
    stop: float = 0.5
    id: str = "sig"
    #: Provenance: these fixtures are live rows, not demo history.
    source: str | None = "live"


def rows(timeframe: str, playbook: str, results: list[str], r: float) -> list[Row]:
    return [Row(timeframe=timeframe, playbook=playbook, state=state, r_multiple=r) for state in results]


def test_lane_key_is_stable():
    assert lane_key("4h", "Trending") == "4h|Trending"
    assert lane_key(None, None) == "?|?"


def test_a_losing_lane_is_benched_only_with_enough_sample():
    losing = rows("4h", "Trending", ["sl"] * (MIN_LANE_SAMPLE - 1), -1.0)
    assert table(losing)["4h|Trending"]["benched"] is False

    enough = rows("4h", "Trending", ["sl"] * MIN_LANE_SAMPLE, -1.0)
    verdict = table(enough)["4h|Trending"]
    assert verdict["benched"] is True
    assert "floor" in verdict["reason"]


def test_a_profitable_lane_is_never_benched():
    winning = rows("15m", "Breakdown attempt", ["tp2"] * 12, 1.55)

    assert table(winning)["15m|Breakdown attempt"]["benched"] is False


def test_a_lane_loses_its_bench_as_soon_as_the_record_clears():
    losing = rows("4h", "Trending", ["sl"] * 6, -1.0)
    assert table(losing)["4h|Trending"]["benched"] is True

    recovering = losing + rows("4h", "Trending", ["tp2"] * 8, 2.0)
    assert table(recovering)["4h|Trending"]["benched"] is False


def test_partial_wins_pull_a_lane_off_the_bench():
    # +0.39R partial wins are wins: eight of them against four stops still averages
    # positive, and counting them as losses would have benched a working lane.
    mixed = rows("4h", "Trending", ["tp1_sl"] * 8, 0.39) + rows(
        "4h", "Trending", ["sl"] * 4, -1.0
    )
    verdict = table(mixed)["4h|Trending"]

    assert verdict["expectancy_r"] > BENCH_EXPECTANCY_R
    assert verdict["benched"] is False


def test_thresholds_are_the_documented_ones():
    assert MIN_LANE_SAMPLE == 6
    assert BENCH_EXPECTANCY_R == -0.10
    assert BENCH_WIN_RATE == 0.40


def test_a_high_hit_rate_with_negative_expectancy_is_not_benched_on_rate_alone():
    # 5 wins of +0.2R and 5 losses of -1R: hit rate 50%, expectancy -0.4R. The rate
    # is above the floor, so the lane is judged on expectancy — and loses.
    rows_mixed = rows("1h", "Trending", ["tp1_sl"] * 5, 0.2) + rows(
        "1h", "Trending", ["sl"] * 5, -1.0
    )
    verdict = table(rows_mixed)["1h|Trending"]

    assert verdict["win_rate"] >= BENCH_WIN_RATE
    assert verdict["expectancy_r"] < BENCH_EXPECTANCY_R
    assert verdict["benched"] is False


def test_verdict_for_an_unknown_lane_is_permissive():
    verdict = verdict_for([], "4h", "Trending")

    assert verdict["benched"] is False
    assert verdict["trades"] == 0


def test_verdict_for_survives_a_broken_source():
    verdict = verdict_for(object(), "4h", "Trending")

    assert verdict["benched"] is False


class _StubDB:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def scalars(self, *_: Any, **__: Any) -> Any:
        return _Rows(self._rows)


class _Rows:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def all(self) -> list[Any]:
        return self._rows


def test_track_record_counts_a_partial_win_as_a_win():
    rows_in = [
        *rows("15m", "Trending", ["tp2"] * 3, 1.55),
        *rows("15m", "Trending", ["tp1_sl"] * 4, 0.39),
        *rows("15m", "Trending", ["sl"] * 3, -1.0),
    ]
    payload = track_record(_StubDB(rows_in))

    assert payload["closed_results"] == 10
    assert payload["wins"] == 7
    assert payload["losses"] == 3
    assert payload["win_rate"] == 70.0
    # The full-target rate is reported separately, so "39%" can never again be
    # mistaken for the hit rate.
    assert payload["full_targets"] == 3
    assert payload["full_target_rate"] == 30.0
    assert payload["by_lane"][0]["lane"] == "15m|Trending"


def _seed(
    client,
    *,
    timeframe: str,
    playbook: str,
    results: list[tuple[str, float]],
    user_id: str | None = None,
) -> None:
    """Insert graded signals straight into the test database."""
    from app.core.db import SessionLocal
    from app.models import Signal

    db = SessionLocal()
    try:
        for index, (state, r) in enumerate(results):
            db.add(
                Signal(
                    id=f"sig-{timeframe}-{playbook}-{index}-{r}",
                    card_id=f"card-{index}",
                    user_id=user_id,
                    symbol="BTCUSDT",
                    timeframe=timeframe,
                    kind="TRADE_NOW",
                    direction="BUY",
                    entry=100.0,
                    target=110.0,
                    stop=95.0,
                    conviction="High",
                    playbook=playbook,
                    source="live",
                    state=state,
                    opened_at=1_700_000_000_000 + index,
                    closed_at=1_700_000_100_000 + index,
                    r_multiple=r,
                    filled=True,
                )
            )
        db.commit()
    finally:
        db.close()


def test_a_benched_lane_is_not_published(client, account, monkeypatch):
    """A TRADE_NOW card on a losing lane returns the plan but stores no signal."""
    from app.services import engine, plans

    me = client.get("/api/v1/me").json()["data"]
    user_id = (me.get("user") or {}).get("id") or me.get("id")
    _seed(client, timeframe="4h", playbook="Trending", results=[("sl", -1.0)] * 6, user_id=user_id)

    real_analyze = engine.analyze

    def forced_trade_now(*args: Any, **kwargs: Any) -> Any:
        card = real_analyze(*args, **kwargs)
        card.kind = "TRADE_NOW"
        card.trade_ready = True  # the stub forces the kind regardless of the strength filter
        return card

    monkeypatch.setattr(plans.engine, "analyze", forced_trade_now)
    # This test is about the lane, so the strategy agreement gate is held neutral.
    monkeypatch.setattr(plans, "_strategy_verdict", lambda *a, **k: None)

    from sqlalchemy import select

    from app.core.db import SessionLocal
    from app.models import Signal

    db = SessionLocal()
    try:
        before = len(db.scalars(select(Signal)).all())
    finally:
        db.close()

    response = client.post(
        "/api/v1/cards/analyze",
        json={
            "symbol": "BTCUSDT",
            "timeframe": "4h",
            "playbook": "Trending",
            "mode": "Scalping",
            "risk": "High",
        },
    )
    assert response.status_code == 200, response.text
    card = response.json()["data"]["card"]

    db = SessionLocal()
    try:
        stored = db.scalars(select(Signal)).all()
    finally:
        db.close()

    # The rule changed: a benched lane is recorded, but as a PLAN — the trader
    # still sees the terminal's read in the feed, and the track record never
    # counts it as a published trade. What must never happen is a TRADE_NOW row.
    assert len(stored) == before + 1, "a benched lane is recorded as a plan row"
    assert stored[-1].kind == "PLAN", f"expected PLAN, got {stored[-1].kind}"
    assert (card.get("lane_bench") or {}).get("benched") is True
    assert any("Lane benched" in str(caution) for caution in card.get("cautions") or [])


def test_a_card_whose_cycle_disagrees_is_not_trade_now(client, account, monkeypatch):
    """TRADE NOW requires the card engine and the strategy cycle to agree."""
    from app.services import engine, plans

    real_analyze = engine.analyze

    def forced_trade_now(*args: Any, **kwargs: Any) -> Any:
        card = real_analyze(*args, **kwargs)
        card.kind = "TRADE_NOW"
        card.trade_ready = True  # the stub forces the kind regardless of the strength filter
        return card

    monkeypatch.setattr(plans.engine, "analyze", forced_trade_now)
    monkeypatch.setattr(
        plans,
        "_strategy_verdict",
        lambda symbol, timeframe: {"available": True, "decision": "NO_SETUP"},
    )

    response = client.post(
        "/api/v1/cards/analyze",
        json={"symbol": "BTCUSDT", "timeframe": "15m", "playbook": "Trending", "mode": "Intraday"},
    )
    assert response.status_code == 200, response.text
    card = response.json()["data"]["card"]

    assert card["kind"] == "PLAN"
    assert card["strategy_check"] == "NO_SETUP"
    assert any("withheld" in str(caution) for caution in card.get("cautions") or [])


def test_agreement_publishes_normally(client, account, monkeypatch):
    """A matching side keeps TRADE NOW, so the gate is not a blanket refusal."""
    from app.services import engine, plans

    real_analyze = engine.analyze
    seen: dict[str, Any] = {}

    def forced_trade_now(*args: Any, **kwargs: Any) -> Any:
        card = real_analyze(*args, **kwargs)
        seen["direction"] = card.direction
        card.kind = "TRADE_NOW"
        card.trade_ready = True  # the stub forces the kind regardless of the strength filter
        return card

    monkeypatch.setattr(plans.engine, "analyze", forced_trade_now)
    # The verdict tracks whatever side the card actually took.
    monkeypatch.setattr(
        plans,
        "_strategy_verdict",
        lambda *a, **k: {"available": True, "decision": seen.get("direction")},
    )

    response = client.post(
        "/api/v1/cards/analyze",
        json={"symbol": "BTCUSDT", "timeframe": "15m", "playbook": "Trending", "mode": "Intraday"},
    )
    assert response.status_code == 200, response.text
    card = response.json()["data"]["card"]

    assert card["kind"] == "TRADE_NOW"
    assert card["strategy_check"] is None
