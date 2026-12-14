"""Correlated evidence is discounted, and every read gets a counter argument.

The tests that matter here are the ones that stop a read from sounding more certain
than its evidence: four momentum indicators must not count as four opinions, an
unknown indicator must not silently join a family, and the counter view must be
built from recorded evidence rather than produced from nothing.
"""

from __future__ import annotations

from app.services import counter

MOMENTUM = [
    {"label": "Momentum (RSI 14)", "state": "bullish", "vote": 1.0},
    {"label": "MACD histogram", "state": "expanding up", "vote": 0.8},
    {"label": "Stochastic", "state": "overbought", "vote": 0.6},
    {"label": "CCI", "state": "positive", "vote": 0.4},
]


# ------------------------------------------------------------------ families


def test_each_indicator_is_placed_in_a_family():
    assert counter.family_of("RSI 14") == "momentum"
    assert counter.family_of("EMA 20/50") == "trend"
    assert counter.family_of("fair value gap") == "liquidity"
    assert counter.family_of("market structure") == "structure"
    assert counter.family_of("ATR 14") == "volatility"
    assert counter.family_of("unknown widget") == "other"


def test_four_momentum_indicators_are_one_opinion():
    check = counter.discount_evidence(MOMENTUM)
    assert check.raw == 4
    assert check.by_family["momentum"] == 4
    assert check.effective == 1.0
    assert len(check.duplicates) == 3
    assert "same story" in check.duplicates[0]["reason"]


def test_independent_families_still_count_separately():
    rows = [
        {"label": "EMA 20/50", "vote": 1.0},
        {"label": "MACD", "vote": 0.8},
        {"label": "fair value gap", "vote": 0.7},
        {"label": "market structure", "vote": 1.0},
    ]
    check = counter.discount_evidence(rows)
    assert check.by_family == {"trend": 1, "momentum": 1, "liquidity": 1, "structure": 1}
    assert check.effective == 4.0
    assert check.duplicates == []


def test_neutral_evidence_does_not_vote_at_all():
    check = counter.discount_evidence([{"label": "ATR 14", "vote": 0.0}, {"label": "EMA", "vote": 1.0}])
    assert check.raw == 1
    assert "volatility" not in check.by_family


def test_the_payload_explains_the_discount_only_when_there_is_one():
    assert counter.discount_evidence([{"label": "RSI", "vote": 1.0}]).as_payload()["note"] is None
    assert "one opinion" in counter.discount_evidence(MOMENTUM).as_payload()["note"]


# ------------------------------------------------------------------- counter


def test_evidence_against_the_read_is_named():
    view = counter.counter_view(
        direction="BUY",
        evidence=[{"label": "Momentum (RSI 14)", "state": "bearish"}],
    )
    assert any("argues the other way" in line for line in view.against)


def test_conflicts_and_a_hostile_higher_timeframe_are_carried_through():
    view = counter.counter_view(
        direction="SELL",
        evidence=[],
        conflicts=["4h reads bullish (RSI 61)"],
        htf_agreement="conflicts",
    )
    assert "4h reads bullish (RSI 61)" in view.against
    assert any("higher timeframe" in line for line in view.against)


def test_failed_checks_become_the_veto_list():
    view = counter.counter_view(
        direction="BUY",
        evidence=[],
        confluence_failed=["Location", "Room"],
    )
    assert "checklist conditions not met: Location, Room" in view.would_veto


def test_missing_information_is_stated_as_invisible_not_as_absent():
    view = counter.counter_view(direction="BUY", evidence=[], news_fresh=0, market_closed=True)
    assert any("market is closed" in line for line in view.invisible)
    assert any("fresh headline" in line for line in view.invisible)


def test_no_opposing_evidence_is_described_as_absence_not_proof():
    view = counter.counter_view(direction="BUY", evidence=[{"label": "EMA", "state": "bullish"}])
    assert any("not proof" in line for line in view.against)


def test_the_stop_is_always_a_veto():
    view = counter.counter_view(direction="SELL", evidence=[])
    assert any("beyond the stop" in line for line in view.would_veto)


def test_the_payload_is_plain_and_typed():
    payload = counter.counter_view(direction="BUY", evidence=[], conflicts=["x"]).as_payload()
    assert set(payload) == {"direction", "against", "invisible", "would_veto"}
    assert payload["direction"] == "BUY"
