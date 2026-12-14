"""Learning store: lifecycle, investigation, metrics and guardrails."""

from __future__ import annotations

import json

import pytest

from app.core.db import SessionLocal, init_db
from app.engines.learning import (
    add_lesson,
    evaluate_strategy_change,
    investigate,
    outcome_counts,
    performance,
    record_outcome,
    record_signal,
    retrieve_lessons,
)
from app.engines.llm.validation import SignalProposal


@pytest.fixture()
def db():
    init_db()
    session = SessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


def proposal(side: str = "BUY", **overrides) -> SignalProposal:
    payload = {
        "symbol": "XAUUSD",
        "asset_class": "metals",
        "timeframe": "15m",
        "side": side,
        "entry": 2400.0,
        "stop_loss": 2390.0,
        "tp1": 2420.0,
        "tp2": 2440.0,
        "confidence": 0.6,
        "rationale": ["structure aligned"],
        "invalidation": ["close below 2390"],
        "evidence_refs": ["structure.market_structure", "technical.momentum"],
    }
    payload.update(overrides)
    return SignalProposal(**payload)


SNAPSHOT = {
    "atr": 8.0,
    "structure": {"external_trend": "bullish"},
    "ict": {"dealing_range": {"state": "discount"}},
    "regime": {"trend": "trending", "volatility": "normal_volatility"},
}


def test_signal_lifecycle_and_r_multiple(db) -> None:
    signal = record_signal(db, proposal(), SNAPSHOT)
    db.commit()
    assert signal.id

    result = record_outcome(db, signal.id, "TP2")
    db.commit()
    assert result["r_multiple"] == 4.0

    counts = outcome_counts(db)
    assert counts.get("TP2", 0) >= 1


def test_invalid_outcome_is_rejected(db) -> None:
    signal = record_signal(db, proposal(), SNAPSHOT)
    db.commit()
    with pytest.raises(ValueError):
        record_outcome(db, signal.id, "PROFIT")


def test_investigation_uses_the_stored_snapshot_only(db) -> None:
    signal = record_signal(db, proposal(), SNAPSHOT)
    db.commit()
    record_outcome(db, signal.id, "SL")
    db.commit()

    report = investigate(db, signal.id)
    db.commit()
    areas = {finding["area"] for finding in report["findings"]}
    assert {"risk", "market_structure", "ict", "regime"} <= areas
    assert report["verdict"] == "failed"
    assert "no hindsight" in report["note"]

    # The snapshot is immutable evidence of what was known at publication.
    stored = db.get(type(signal), signal.id)
    db.refresh(stored)
    assert json.loads(stored.snapshot_json) == SNAPSHOT


def test_performance_metrics_use_expectancy_not_win_rate_alone(db) -> None:
    first = record_signal(db, proposal(), SNAPSHOT)
    second = record_signal(db, proposal(), SNAPSHOT)
    db.commit()
    record_outcome(db, first.id, "TP2")  # +4R
    record_outcome(db, second.id, "SL")  # -1R
    db.commit()

    stats = performance(db)
    assert stats["closed_signals"] >= 2
    assert stats["expectancy_r"] is not None
    assert stats["profit_factor"] is not None
    assert "by_regime" in stats
    assert "max_drawdown_r" in stats


def test_lessons_are_categorised_and_retrievable(db) -> None:
    add_lesson(
        db,
        "mistake_memory",
        "Counter-trend entries in high volatility were the weakest subgroup.",
        validated=True,
        sample_size=40,
        tags=["structure", "volatility"],
    )
    add_lesson(db, "knowledge_memory", "Unvalidated note.", validated=False, tags=["draft"])
    db.commit()

    default = retrieve_lessons(db, limit=20)
    assert default
    assert all(lesson["validated"] for lesson in default)

    filtered = retrieve_lessons(db, tags=["volatility"], limit=20)
    assert filtered
    assert all("volatility" in lesson["tags"] for lesson in filtered)

    unknown = retrieve_lessons(db, category="not_a_category", limit=5)
    assert unknown == []


def test_lesson_category_is_validated(db) -> None:
    with pytest.raises(ValueError):
        add_lesson(db, "random_thoughts", "x" * 20)


def test_strategy_change_requires_sample_and_out_of_sample() -> None:
    blocked = evaluate_strategy_change(sample_size=10, out_of_sample=False, improvement_r=0.3)
    assert blocked["accepted"] is False
    assert blocked["applied"] is False
    assert len(blocked["blockers"]) >= 2

    accepted = evaluate_strategy_change(sample_size=60, out_of_sample=True, improvement_r=0.5)
    assert accepted["accepted"] is True
    assert accepted["applied"] is False
