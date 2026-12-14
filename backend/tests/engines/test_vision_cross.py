"""Vision claims vs measured structure: corroborated, far, wrong side, or unknown.

The point of the cross-check is that "the model said support is 2412" becomes a
statement about a *measured* level within tolerance, and anything that cannot be
corroborated is labelled rather than promoted to evidence.
"""

from __future__ import annotations

from types import SimpleNamespace

from app.engines.llm.vision_cross import cross_check


def mk(support: float | None, resistance: float | None = None, bias: str = "bullish"):
    return SimpleNamespace(support=support, resistance=resistance, bias=bias, symbol="XAUUSD", timeframe="15m")


def test_a_level_within_tolerance_is_corroborated():
    report = cross_check(
        reading=mk(2405.0), price=2410.0, atr=5.0, swings=[2404.0], zones=[], engine_bias="bearish"
    )
    row = report.checks[0]
    assert row.status == "corroborated"
    assert row.distance_atr == 0.2
    assert report.corroborated == 1


def test_a_level_nobody_can_find_is_reported_as_far_not_discarded():
    report = cross_check(
        reading=mk(2300.0), price=2410.0, atr=5.0, swings=[2404.0], engine_bias="bullish"
    )
    row = report.checks[0]
    assert row.status == "far"
    assert row.measured == 2404.0
    assert report.corroborated == 0


def test_support_above_the_price_is_wrong_side():
    report = cross_check(reading=mk(2420.0), price=2410.0, atr=5.0, swings=[2421.0], engine_bias="bullish")
    row = report.checks[0]
    assert row.status == "wrong_side"
    assert "wrong side" in row.note


def test_missing_levels_are_unmeasurable_and_said_so():
    report = cross_check(reading=mk(None), price=2410.0, atr=5.0, swings=[2400.0], engine_bias="bullish")
    assert all(row.status == "unmeasurable" for row in report.checks)
    assert any("no level quoted" in note for note in report.notes)


def test_no_engine_levels_means_uncorroborated_not_passing():
    report = cross_check(reading=mk(2405.0), price=2410.0, atr=5.0, engine_bias="bullish")
    assert report.checks[0].status == "uncorroborated"


def test_bias_agreement_is_stated_three_ways():
    agrees = cross_check(reading=mk(2405.0), price=2410.0, atr=5.0, swings=[2405.0], engine_bias="bullish")
    opposes = cross_check(reading=mk(2405.0), price=2410.0, atr=5.0, swings=[2405.0], engine_bias="bearish")
    unknown = cross_check(reading=mk(2405.0), price=2410.0, atr=5.0, swings=[2405.0], engine_bias=None)
    assert agrees.agreement == "agrees"
    assert opposes.agreement == "opposes"
    assert unknown.agreement == "unknown"
    assert any("against the engines" in note for note in opposes.notes)


def test_the_score_reflects_what_survived():
    good = cross_check(reading=mk(2405.0), price=2410.0, atr=5.0, swings=[2405.0], engine_bias="bullish")
    bad = cross_check(reading=mk(2420.0), price=2410.0, atr=5.0, swings=[2405.0], engine_bias="bullish")
    assert good.score > bad.score
    assert 0.0 <= bad.score <= 1.0


def test_a_mapping_reading_works_too():
    report = cross_check(
        reading={"support": 2405.0, "resistance": 2420.0, "bias": "bearish"},
        price=2415.0,
        atr=5.0,
        swings=[2405.0, 2420.0],
        engine_bias="bearish",
    )
    assert report.corroborated == 2
    assert report.agreement == "agrees"
