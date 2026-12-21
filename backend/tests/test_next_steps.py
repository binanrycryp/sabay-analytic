"""Coverage for the remaining roadmap items: portfolio exposure, market hours,
durable analyzer jobs, GET-side grading removal and honest LLM vote provenance."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace

from app.core.db import SessionLocal
from app.engines import portfolio
from app.engines.llm import skills
from app.models import AnalyzerJob, Signal
from app.services import llm_consensus, market_hours, pipeline


def _uid(prefix: str = "sig") -> str:
    import uuid

    return f"{prefix}_{uuid.uuid4().hex[:12]}"


# ------------------------------------------------------------------ portfolio


def test_correlated_fx_exposure_stacks_in_the_same_usd_cluster():
    assert portfolio.cluster_side("EURUSD", "BUY") == portfolio.cluster_side("USDJPY", "SELL")
    result = portfolio.validate_portfolio_exposure(
        new_position={"symbol": "GBPUSD", "side": "BUY", "risk_percent": 1.0},
        open_positions=[
            {"symbol": "EURUSD", "side": "BUY", "risk_percent": 1.0},
            {"symbol": "USDJPY", "side": "SELL", "risk_percent": 1.0},
        ],
    )
    codes = {issue["code"] for issue in result["issues"]}
    assert result["ok"] is False
    assert {"cluster_position_cap", "cluster_risk_cap"} <= codes
    assert result["cluster"] == "fx:usd_short"


def test_portfolio_api_validates_a_candidate_book(client, account):
    response = client.post(
        "/api/v1/engines/validate/portfolio",
        json={
            "symbol": "XAUUSD",
            "side": "BUY",
            "risk_percent": 1.0,
            "open_positions": [
                {"symbol": "XAUUSD", "side": "BUY", "risk_percent": 1.0},
            ],
        },
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["ok"] is False
    assert any(issue["code"] == "symbol_already_open" for issue in data["issues"])


def test_pipeline_risk_stage_enforces_portfolio_cluster_caps():
    card = SimpleNamespace(
        refused=False,
        kind="TRADE_NOW",
        direction="BUY",
        entry=1.25,
        stop=1.24,
        tp1=1.27,
        tp2=1.30,
        atr=0.005,
    )
    verdict = pipeline._risk_verdict(
        "GBPUSD",
        "15m",
        card,
        open_positions=[
            {"symbol": "EURUSD", "side": "BUY", "risk_percent": 1.0},
            {"symbol": "USDJPY", "side": "SELL", "risk_percent": 1.0},
        ],
    )
    assert verdict["status"] == "REJECTED"
    assert any("portfolio:" in message for message in verdict["errors"])
    assert verdict["metrics"]["portfolio"]["cluster"] == "fx:usd_short"


# --------------------------------------------------------------- market hours


def test_exchange_holiday_closes_traditional_markets_but_not_crypto():
    christmas = int(datetime(2026, 12, 25, 12, tzinfo=UTC).timestamp() * 1000)
    wednesday = int(datetime(2026, 12, 23, 12, tzinfo=UTC).timestamp() * 1000)
    closed, reason = market_hours.is_closed("XAUUSD", christmas)
    assert closed is True
    assert "holiday" in (reason or "")
    assert market_hours.is_closed("XAUUSD", wednesday)[0] is False
    assert market_hours.is_closed("BTCUSDT", christmas)[0] is False


def test_market_session_endpoint_reports_the_holiday_guard(client):
    response = client.get("/api/v1/markets/session?symbol=XAUUSD")
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert {"open", "session", "holiday", "weekday", "hour_utc"} <= set(data)


# ------------------------------------------------------------- durable jobs


def test_analyzer_job_survives_memory_loss_and_reports_completion(client, account):
    from app.api import desk as desk_api

    job_id = _uid("an")
    owner = account["user"]["id"]
    job = {
        "id": job_id,
        "user_id": owner,
        "status": "done",
        "stage": "verdict",
        "stage_label": "Verdict",
        "stage_detail": {"symbol": "XAUUSD"},
        "steps": [{"key": "verdict", "label": "Verdict", "at": 1, "detail": {}}],
        "steps_planned": [{"key": "verdict", "label": "Verdict"}],
        "started": 1,
        "finished": 2,
        "data": {"signal": {"direction": "SELL"}},
        "error": None,
    }
    desk_api._persist_analyzer_job(job)
    desk_api._ANALYZER_JOBS.pop(job_id, None)
    try:
        response = client.get(f"/api/v1/chart-analyzer/jobs/{job_id}")
        assert response.status_code == 200, response.text
        payload = response.json()["data"]
        assert payload["status"] == "done"
        assert payload["result"]["signal"]["direction"] == "SELL"
        assert payload["stage_detail"]["symbol"] == "XAUUSD"
    finally:
        desk_api._ANALYZER_JOBS.pop(job_id, None)
        with SessionLocal() as db:
            row = db.get(AnalyzerJob, job_id)
            if row is not None:
                db.delete(row)
                db.commit()


def test_an_interrupted_analyzer_job_is_reported_not_left_running(client, account):
    from app.api import desk as desk_api

    job_id = _uid("an")
    owner = account["user"]["id"]
    desk_api._persist_analyzer_job(
        {
            "id": job_id,
            "user_id": owner,
            "status": "running",
            "stage": "reading",
            "stage_label": "Reading",
            "stage_detail": {},
            "steps": [],
            "steps_planned": [],
            "started": 1,
            "finished": None,
            "data": None,
            "error": None,
        }
    )
    desk_api._ANALYZER_JOBS.pop(job_id, None)
    try:
        response = client.get(f"/api/v1/chart-analyzer/jobs/{job_id}")
        assert response.status_code == 200, response.text
        payload = response.json()["data"]
        assert payload["status"] == "failed"
        assert "restarted" in (payload["error"] or "").lower()
    finally:
        desk_api._ANALYZER_JOBS.pop(job_id, None)
        with SessionLocal() as db:
            row = db.get(AnalyzerJob, job_id)
            if row is not None:
                db.delete(row)
                db.commit()


# ------------------------------------------------------- GET-side grading


def test_reading_signals_or_track_record_never_writes_a_grade(client, account):
    # Signals is a paid surface; upgrade through the real billing flow so the
    # GET route is actually reached instead of stopping at the plan gate.
    checkout = client.post("/api/v1/billing/checkout", json={"plan": "pro", "cycle": "monthly"})
    assert checkout.status_code == 201, checkout.text
    reference = checkout.json()["data"]["subscription"]["reference"]
    confirm = client.post("/api/v1/billing/confirm", json={"reference": reference})
    assert confirm.status_code == 200, confirm.text
    row_id = _uid()
    with SessionLocal() as db:
        db.add(
            Signal(
                id=row_id,
                user_id=account["user"]["id"],
                symbol="XAUUSD",
                timeframe="15m",
                kind="TRADE_NOW",
                direction="BUY",
                entry=2400.0,
                stop=2390.0,
                target=2420.0,
                opened_at=1_700_000_000_000,
                state="open",
                filled=True,
                source=None,
                playbook="gate-ladder",
                conviction=0.5,
                cautions_json="[]",
                why_json='{"engine":"gate-ladder","tp2":2440}',
                order_type="MARKET",
            )
        )
        db.commit()
    try:
        assert client.get("/api/v1/signals").status_code == 200
        assert client.get("/api/v1/track-record?window=all").status_code == 200
        with SessionLocal() as db:
            row = db.get(Signal, row_id)
            assert row is not None
            assert row.state == "open", "a GET must never grade or close a signal"
            assert row.closed_at is None
    finally:
        with SessionLocal() as db:
            row = db.get(Signal, row_id)
            if row is not None:
                db.delete(row)
                db.commit()


# --------------------------------------------------------- LLM vote provenance


def test_multi_provider_vote_accepts_agreement_and_reports_every_vote(monkeypatch):
    async def fake_ask(router, provider_id, request, timeout):
        return {
            "provider": provider_id,
            "model": f"{provider_id}/test",
            "decision": "BUY",
            "confidence": 61.0,
            "error": None,
            "raw": {"decision": "BUY", "confidence": 61},
        }

    monkeypatch.setattr(llm_consensus, "_ask_provider", fake_ask)
    router = SimpleNamespace(
        providers=[SimpleNamespace(id="google"), SimpleNamespace(id="nvidia")],
        response_filter=None,
        timeout=30.0,
        max_tokens=100,
    )
    result = asyncio.run(
        llm_consensus.vote(
            router,
            SimpleNamespace(),
            provider_ids=["google", "nvidia"],
            min_samples=2,
        )
    )
    assert result is not None
    assert result["winner"] == "BUY"
    assert result["agree"] is True
    assert {row["provider"] for row in result["votes"]} == {"google", "nvidia"}
    assert result["note"].startswith("Multi-provider vote")


def test_multi_provider_vote_refuses_to_pick_when_providers_disagree(monkeypatch):
    async def fake_ask(router, provider_id, request, timeout):
        decision = "BUY" if provider_id == "google" else "SELL"
        return {
            "provider": provider_id,
            "model": f"{provider_id}/test",
            "decision": decision,
            "confidence": 55.0,
            "error": None,
        }

    monkeypatch.setattr(llm_consensus, "_ask_provider", fake_ask)
    router = SimpleNamespace(
        providers=[SimpleNamespace(id="google"), SimpleNamespace(id="nvidia")],
        response_filter=None,
        timeout=30.0,
        max_tokens=100,
    )
    result = asyncio.run(
        llm_consensus.vote(
            router,
            SimpleNamespace(),
            provider_ids=["google", "nvidia"],
            min_samples=2,
        )
    )
    assert result is not None
    assert result["winner"] is None
    assert result["agree"] is False
    assert len(result["votes"]) == 2


# --------------------------------------------------------- prompt tiers/cache


def test_role_prompt_tiers_shrink_without_losing_any_skill_name():
    full = skills.skill_prompt("decision_maker", "full")
    compact = skills.skill_prompt("decision_maker", "compact")
    mini = skills.skill_prompt("decision_maker", "mini")
    assert len(compact) < len(full)
    assert len(mini) < len(compact)
    for skill in skills.skills_for("decision_maker"):
        assert skill.name in compact
        assert skill.name in mini
    assert "FINAL GATE" in compact
    assert skills.tier_for_role("decision_maker") == "compact"
    assert skills.tier_for_role("macro_context") == "mini"
    assert skills.skill_prompt("critic") is skills.skill_prompt("critic")


def test_augment_system_is_cached_idempotent_and_role_tiered():
    original = "SYSTEM PROMPT"
    first = skills.augment_system("decision_maker", original)
    second = skills.augment_system("decision_maker", original)
    assert first == second
    assert len(first) < len(original) + len(skills.skill_prompt("decision_maker", "full")) + 10
    assert "FINAL GATE" in first
    assert skills.augment_system("decision_maker", first) == first


def test_prompt_stats_reports_each_tier():
    stats = skills.prompt_stats("critic")
    assert set(stats) == {"full", "compact", "mini"}
    assert stats["full"] >= stats["compact"] >= stats["mini"] > 0
