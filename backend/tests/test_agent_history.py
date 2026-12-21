"""Decision history: a refusal is a decision and must survive a restart."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.db import Base
from app.services import agent_history


@pytest.fixture()
def db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'history.db'}")
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine, expire_on_commit=False)()
    try:
        yield session
    finally:
        session.close()


def test_a_refusal_is_stored_without_prices(db: Session) -> None:
    row = agent_history.record(
        db,
        symbol="xauusd",
        timeframe="15m",
        decision="NO_SETUP",
        entry=3800.0,  # a caller passing levels must not smuggle them into a refusal
        stop=3810.0,
        tp1=3790.0,
        tp2=3780.0,
        reasons=["evidence is thin"],
    )
    data = agent_history.serialize(row)
    assert data["decision"] == "NO_SETUP"
    assert data["priced"] is False
    assert data["entry"] is None and data["stop"] is None
    assert data["tp1"] is None and data["tp2"] is None
    assert data["reasons"] == ["evidence is thin"]
    assert data["symbol"] == "XAUUSD"


def test_a_priced_decision_keeps_its_levels(db: Session) -> None:
    row = agent_history.record(
        db,
        symbol="XAUUSD",
        timeframe="1h",
        decision="BUY",
        entry=3800.0,
        stop=3785.0,
        tp1=3822.5,
        tp2=3830.0,
        confidence=0.62,
    )
    data = agent_history.serialize(row)
    assert data["priced"] is True
    assert (data["entry"], data["stop"], data["tp1"], data["tp2"]) == (3800.0, 3785.0, 3822.5, 3830.0)
    assert data["confidence"] == pytest.approx(0.62)


def test_history_is_newest_first_and_scoped_to_its_account(db: Session) -> None:
    for decision in ("NO_SETUP", "BUY", "NO_SETUP"):
        agent_history.record(db, symbol="XAUUSD", timeframe="15m", decision=decision, user_id="u1")
    agent_history.record(db, symbol="XAUUSD", timeframe="15m", decision="SELL", user_id="u2")

    mine = agent_history.recent(db, user_id="u1", limit=10)
    assert [row.decision for row in mine] == ["NO_SETUP", "BUY", "NO_SETUP"]
    assert agent_history.recent(db, user_id="u2", limit=10)[0].decision == "SELL"
    # Anonymous callers see only desk-wide rows (user_id IS NULL), never an
    # account's history (F-05).
    assert agent_history.recent(db, limit=10) == []
    agent_history.record(db, symbol="XAUUSD", timeframe="15m", decision="BUY")
    anonymous = agent_history.recent(db, limit=10)
    assert len(anonymous) == 1 and anonymous[0].decision == "BUY"


def test_summary_counts_each_decision_without_grading_anything(db: Session) -> None:
    for decision in ("NO_SETUP", "NO_SETUP", "BUY"):
        agent_history.record(db, symbol="BTCUSDT", timeframe="1h", decision=decision)
    rows = agent_history.recent(db, limit=10)
    report = agent_history.summary(rows)
    assert report["total"] == 3
    assert report["by_decision"] == {"NO_SETUP": 2, "BUY": 1}
    assert report["priced"] == 1
    assert report["share_no_setup"] == pytest.approx(0.667, abs=0.001)
    assert agent_history.summary([])["share_no_setup"] is None


def test_an_outcome_is_recorded_with_its_missing_agents(db: Session) -> None:
    outcome = SimpleNamespace(
        final=SimpleNamespace(
            decision="SELL",
            entry=3800.0,
            stop=3815.0,
            tp1=3778.0,
            tp2=3770.0,
            confidence=0.55,
            no_setup_reason=None,
            technical_summary="trend down",
        ),
        missing_agents=["sentiment"],
        data_status="DELAYED",
    )
    row = agent_history.from_outcome(db, outcome, symbol="XAUUSD", timeframe="15m", source="chart_analyzer_image")
    data = agent_history.serialize(row)
    assert data["decision"] == "SELL"
    assert data["missing_agents"] == ["sentiment"]
    assert data["data_status"] == "DELAYED"
    assert data["source"] == "chart_analyzer_image"
    assert data["reasons"] == ["trend down"]
