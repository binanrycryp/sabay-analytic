"""The chart sweep: every pair, cached by closed bar, budgeted, rotating.

The chart page is unattended, so these rules are load-bearing:

* a pair is re-analysed once per **closed bar**, not once per poll;
* a pair with no data is reported BLOCKED, never invented;
* a trade is only marked ``drawable`` when the cycle actually produced a side and
  the three prices a chart needs;
* the sweep budget rotates, so a tight budget cannot starve the last symbol.
"""

from __future__ import annotations

import pytest

from app.engines.strategies import scan as sweep

BAR = 1_700_000_000_000


class _Regime:
    regime = "TRENDING_DOWN"


class _Outcome:
    """Just enough of UnifiedOutcome for the row builder."""

    def __init__(self, decision: str, proposals: list[dict]) -> None:
        self.decision = decision
        self.status = "OK"
        self.regime = _Regime()
        self.candidates = [_Proposal(row) for row in proposals]


class _Proposal:
    def __init__(self, row: dict) -> None:
        self.row = row
        self.strategies = ["sma_cross"]

    def to_dict(self) -> dict:
        return dict(self.row)


def _ctx(price: float = 100.0, bar: int = BAR) -> dict:
    return {
        "symbol": "BTCUSDT",
        "timeframe": "15m",
        "asset_class": "crypto",
        "bars": [{"t": bar, "o": 99.0, "h": 101.0, "l": 98.0, "c": price}],
        "spread": 0.1,
        "data_status": "LIVE",
        "as_of_ms": bar,
    }


@pytest.fixture(autouse=True)
def clean() -> None:
    sweep.reset()
    yield
    sweep.reset()


def test_row_is_drawable_only_with_side_and_prices() -> None:
    full = {
        "family_id": "trend_following",
        "side": "SELL",
        "entry": 100.0,
        "stop_loss": 101.0,
        "tp1": 98.0,
        "tp2": 96.0,
        "reward_risk": 2.0,
        "score": 0.7,
        "validated": True,
    }
    row = sweep._row("BTCUSDT", "15m", _ctx(), _Outcome("SELL", [full]))
    assert row["drawable"] is True
    assert row["side"] == "SELL"
    assert row["price"] == 100.0
    assert row["bar_ms"] == BAR

    # A plan-level decision is reported but never painted as a trade.
    plan = sweep._row("BTCUSDT", "15m", _ctx(), _Outcome("PLAN", [full]))
    assert plan["drawable"] is False
    assert plan["decision"] == "PLAN"

    # No proposal at all: nothing to draw, nothing invented.
    empty = sweep._row("BTCUSDT", "15m", _ctx(), _Outcome("NO_SETUP", []))
    assert empty["drawable"] is False
    assert empty["entry"] is None


def test_no_data_pair_is_blocked_not_faked(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sweep, "context_for", lambda *a, **k: None)
    result = sweep.scan(["BTCUSDT"], ["15m"], budget_seconds=1.0)
    row = result["rows"][0]
    assert row["decision"] == "BLOCKED"
    assert row["drawable"] is False
    assert "entry" not in row


def test_second_sweep_is_free(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def fake_cycle(ctx, **kwargs):
        calls.append(ctx["timeframe"])
        return _Outcome(
            "BUY",
            [
                {
                    "family_id": "breakout",
                    "side": "BUY",
                    "entry": 100.0,
                    "stop_loss": 99.0,
                    "tp1": 102.0,
                    "tp2": 103.0,
                    "reward_risk": 2.0,
                    "score": 0.8,
                    "validated": True,
                }
            ],
        )

    monkeypatch.setattr(sweep, "context_for", lambda *a, **k: _ctx())
    monkeypatch.setattr(sweep, "run_cycle", fake_cycle)

    first = sweep.scan(["BTCUSDT"], ["15m"], budget_seconds=5.0)
    assert first["analysed"] == 1
    second = sweep.scan(["BTCUSDT"], ["15m"], budget_seconds=5.0)
    assert second["analysed"] == 0, "same closed bar must not be re-analysed"
    assert len(calls) == 1
    assert second["rows"][0]["entry"] == 100.0


def test_new_bar_triggers_one_reanalysis(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[int] = []
    state = {"bar": BAR}

    def fake_cycle(ctx, **kwargs):
        calls.append(ctx["bars"][-1]["t"])
        return _Outcome("NO_SETUP", [])

    monkeypatch.setattr(sweep, "run_cycle", fake_cycle)
    monkeypatch.setattr(sweep, "context_for", lambda *a, **k: _ctx(bar=state["bar"]))

    sweep.scan(["BTCUSDT"], ["15m"], budget_seconds=5.0)
    state["bar"] = BAR + 900_000  # next 15m candle closed
    sweep.scan(["BTCUSDT"], ["15m"], budget_seconds=5.0)
    assert calls == [BAR, BAR + 900_000]


def test_budget_rotates_so_no_pair_starves(monkeypatch: pytest.MonkeyPatch) -> None:
    """A budget of zero still advances the cursor: the next call starts elsewhere."""
    monkeypatch.setattr(sweep, "context_for", lambda *a, **k: _ctx())
    monkeypatch.setattr(sweep, "run_cycle", lambda *a, **k: _Outcome("NO_SETUP", []))

    pairs = ["A", "B", "C"]
    cursors: list[int] = []
    for _ in range(6):
        # a negative budget is "no time at all": deterministic, unlike 0.0
        result = sweep.scan(pairs, ["15m"], budget_seconds=-1.0)
        assert result["total"] == 3
        assert result["pending"] == 3, "a zero budget analyses nothing"
        cursors.append(sweep._cursor)

    # Every call is pending, yet the start must move: a stuck cursor is starvation.
    assert len(set(cursors)) == 3, cursors


def test_strength_floor_is_enforced_by_the_sweep(monkeypatch: pytest.MonkeyPatch) -> None:
    """`min_score` ranks inside the cycle; the sweep has to gate on it.

    Measured against the live desk: asking the cycle for 0.78 still returned 0.58
    proposals, so a chart that trusted it would label weak setups as signals.
    """

    def fake_cycle(ctx, **kwargs):
        return _Outcome(
            "SELL",
            [
                {
                    "family_id": "trend_following",
                    "side": "SELL",
                    "entry": 100.0,
                    "stop_loss": 101.0,
                    "tp1": 98.0,
                    "tp2": 96.0,
                    "reward_risk": 2.0,
                    "score": 0.58,
                    "validated": True,
                }
            ],
        )

    monkeypatch.setattr(sweep, "context_for", lambda *a, **k: _ctx())
    monkeypatch.setattr(sweep, "run_cycle", fake_cycle)

    weak = sweep.scan(["BTCUSDT"], ["15m"], budget_seconds=5.0, min_score=0.65)
    assert weak["rows"][0]["drawable"] is False
    assert weak["rows"][0]["refused"] == "below_strength_floor"
    # The decision is still reported: the pair is analysed, just not labelled.
    assert weak["rows"][0]["decision"] == "SELL"

    sweep.reset()
    monkeypatch.setattr(sweep, "context_for", lambda *a, **k: _ctx())
    no_floor = sweep.scan(["BTCUSDT"], ["15m"], budget_seconds=5.0)
    assert no_floor["rows"][0]["drawable"] is True


def test_a_rejected_proposal_is_never_drawable() -> None:
    """`drawable` follows the engine's verdict, not the shape of the numbers."""
    row = sweep._row(
        "BTCUSDT",
        "15m",
        _ctx(),
        _Outcome(
            "SELL",
            [
                {
                    "family_id": "trend_following",
                    "side": "SELL",
                    "entry": 100.0,
                    "stop_loss": 101.0,
                    "tp1": 98.0,
                    "tp2": 96.0,
                    "reward_risk": 2.0,
                    "score": 0.9,
                    "validated": False,
                    "rejections": ["price is not near the level"],
                }
            ],
        ),
    )
    assert row["drawable"] is False
