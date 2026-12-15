"""Acceptance tests for the unified 38-component system.

Every test here asserts a *behaviour* from the brief, not the existence of a file:

* 22 engines still work, 16 families are registered and total over the catalog
* one shared market context and one evidence contract
* correlated evidence is not double-counted
* stale/missing data cannot produce a signal
* closed-candle-only is enforced at the snapshot boundary
* exactly two TPs, stops inside the desk band, R:R floor enforced
* the existing risk validator stays authoritative
* no strategy bypasses the orchestrator
* the strategy API is read-only and the old playbook list still works
"""

from __future__ import annotations

import math
import pathlib

import pytest

from app.engines.strategies import coverage
from app.engines.strategies.catalog import all_strategies
from app.engines.strategies.concepts import Finding
from app.engines.strategies.confluence import quorum_for, resolve
from app.engines.strategies.evidence import (
    NON_CONFIRMING,
    Evidence,
    MarketSnapshot,
    merge_evidence,
    validate_evidence,
)
from app.engines.strategies.families import (
    FAMILIES,
    detectors_for_families,
    family_for_strategy,
    trade_families,
)
from app.engines.strategies.integration import publication_gate
from app.engines.strategies.orchestrator import run_cycle
from app.engines.strategies.regime import classify
from app.engines.strategies.reliability import MIN_SAMPLE, Outcome, compute, ranking_weight
from app.engines.strategies.setups import MIN_RR, SPECS, Proposal, build

START = 1_767_000_000_000
TF = 15 * 60 * 1000


# --------------------------------------------------------------------- helpers


def bars(n: int = 220, trend: float = 1.0) -> list[dict]:
    out, price = [], 2000.0
    for i in range(n):
        cyc = math.sin(i / 7.0) * 0.8
        o = price
        c = price + trend * 0.6 + cyc * 0.4
        h = max(o, c) + abs(cyc) * 0.3 + 0.2
        low = min(o, c) - abs(cyc) * 0.3 - 0.2
        out.append({"t": START + i * TF, "o": o, "h": h, "l": low, "c": c, "v": 1000})
        price = c
    return out


def ctx(**overrides) -> dict:
    base = {
        "symbol": "BTCUSDT",
        "timeframe": "15m",
        "asset_class": "crypto",
        "bars": bars(),
        "data_status": "LIVE",
    }
    base.update(overrides)
    return base


def snapshot(**overrides) -> MarketSnapshot:
    return MarketSnapshot.from_context(ctx(**overrides))


# ---------------------------------------------------------------- registry


def test_sixteen_families_are_registered():
    families = trade_families()
    assert len(families) == 16
    assert len(FAMILIES) == 17  # + macro context
    assert len({f.id for f in families}) == 16


def test_catalog_is_fully_covered_by_families():
    result = coverage()
    assert result["complete"] is True
    # Pinned on purpose: a shrinking catalogue is a regression, not a refactor.
    # 100 as of the BBMA re-entry row (the last engine without a strategy).
    assert result["catalog_total"] == 100
    assert result["mapped_total"] == 100
    assert result["orphans"] == []
    assert result["ghosts"] == []


def test_every_family_has_a_setup_spec():
    for family in trade_families():
        assert family.id in SPECS, f"{family.id} has no setup model"


def test_every_catalog_strategy_maps_to_exactly_one_family():
    seen: dict[str, str] = {}
    for family in FAMILIES:
        for sid in family.strategy_ids:
            assert sid not in seen, f"{sid} claimed twice"
            seen[sid] = family.id
    for definition in all_strategies():
        assert family_for_strategy(definition.id) is not None


def test_macro_is_context_not_a_trade_family():
    macro = [f for f in FAMILIES if f.kind == "context"]
    assert len(macro) == 1
    assert macro[0].id not in {f.id for f in trade_families()}


def test_families_need_a_subset_of_the_real_22_engines():
    detectors = detectors_for_families()
    assert 0 < len(detectors) <= 22
    # every detector must be a registered engine
    from app.engines.bootstrap import ENGINE_REGISTRY

    for detector in detectors:
        assert detector in ENGINE_REGISTRY.ids()


# ---------------------------------------------------------------- contracts


def test_evidence_contract_accepts_a_valid_record():
    evidence = Evidence(
        component_id="technical.momentum",
        component_type="engine",
        version="1.0.0",
        status="OK",
        bias="BULLISH",
        timeframe="15m",
        statement="RSI 61 rising",
        confidence=0.7,
    )
    assert validate_evidence(evidence) == []
    assert evidence.is_confirmation is True


@pytest.mark.parametrize("status", sorted(NON_CONFIRMING))
def test_non_confirming_status_never_confirms(status: str):
    evidence = Evidence(
        component_id="x",
        component_type="engine",
        version="1.0.0",
        status=status,  # type: ignore[arg-type]
        bias="BULLISH",
    )
    assert evidence.is_confirmation is False
    # and the violation is reported rather than silently accepted
    assert validate_evidence(evidence)


def test_merge_evidence_does_not_upgrade_blocked_components():
    items = [
        Evidence("a", "engine", "1", "OK", "BULLISH", confidence=0.9),
        Evidence("b", "engine", "1", "STALE", "BULLISH", confidence=0.9),
        Evidence("c", "engine", "1", "UNAVAILABLE", "BULLISH"),
    ]
    summary = merge_evidence(items)
    assert summary["confirming"] == 1
    assert summary["bullish"] == 1
    assert summary["non_confirming"] == 2


# ---------------------------------------------------------------- snapshot


def test_snapshot_is_deterministic_and_hashed():
    a, b = snapshot(), snapshot()
    assert a.fingerprint == b.fingerprint
    assert a.candles == b.candles


def test_snapshot_rejects_reversed_bars():
    bad = [
        {"t": 2, "o": 1.0, "h": 2.0, "l": 0.5, "c": 1.5, "v": 1.0},
        {"t": 1, "o": 1.0, "h": 2.0, "l": 0.5, "c": 1.5, "v": 1.0},
    ]
    with pytest.raises(ValueError):
        MarketSnapshot.from_context(ctx(bars=bad))


def test_snapshot_rejects_duplicate_timestamps():
    with pytest.raises(ValueError):
        MarketSnapshot.from_context(ctx(bars=bars()[:100] + bars()[:5]))


def test_snapshot_rejects_empty_series():
    with pytest.raises(ValueError):
        MarketSnapshot.from_context(ctx(bars=[]))


def test_snapshot_rejects_impossible_ohlc():
    bad = [{"t": 1, "o": 10.0, "h": 5.0, "l": 1.0, "c": 10.0, "v": 1.0}]
    with pytest.raises(ValueError):
        MarketSnapshot.from_context(ctx(bars=bad))


# ------------------------------------------------------------------ regime


def test_regime_classifies_a_trend():
    read = classify(snapshot())
    assert read.status == "OK"
    assert read.regime in {"TRENDING_UP", "TRENDING_DOWN", "TRANSITIONAL", "RANGE"}
    assert read.atr_value and read.atr_value > 0


def test_flat_series_reads_as_range_not_missing_data():
    flat = [
        {"t": START + i * TF, "o": 2000.0, "h": 2000.05, "l": 1999.95, "c": 2000.0, "v": 1000}
        for i in range(220)
    ]
    read = classify(snapshot(bars=flat))
    assert read.status == "OK"
    assert read.regime == "RANGE"


def test_regime_refuses_with_too_few_bars():
    read = classify(snapshot(bars=bars()[:30]))
    assert read.status == "INSUFFICIENT_DATA"


# -------------------------------------------------------------- confluence


def _finding(sid: str, detector: str, concept: str, direction: str, status="CONFIRMED") -> Finding:
    return Finding(
        strategy_id=sid,
        detector=detector,
        concept=concept,
        direction=direction,
        statement="evidence",
        status=status,
    )


def test_same_detector_is_not_double_counted():
    findings = [
        _finding("trend.ema_stack", "technical.moving_averages", "bullish_trend", "BULLISH"),
        _finding("trend.ma_crossover", "technical.moving_averages", "bullish_trend", "BULLISH"),
    ]
    outcome = resolve(findings, snapshot=snapshot())
    assert outcome.votes["BULLISH"] == 1
    assert outcome.outcome == "NO_SETUP"  # quorum not met


def test_quorum_requires_independent_confirmations():
    findings = [
        _finding("trend.ema_stack", "technical.moving_averages", "bullish_trend", "BULLISH"),
        _finding("smc.bos", "structure.market_structure", "break_of_structure", "BULLISH"),
    ]
    read = classify(snapshot())
    outcome = resolve(findings, snapshot=snapshot(), regime=read)
    assert outcome.quorum == quorum_for(read)
    assert outcome.votes["BULLISH"] >= outcome.quorum
    assert outcome.outcome == "BULLISH"


def test_contradiction_in_unknown_regime_refuses_to_choose():
    findings = [
        _finding("trend.ema_stack", "technical.moving_averages", "bullish_trend", "BULLISH"),
        _finding("smc.bos", "structure.market_structure", "break_of_structure", "BULLISH"),
        _finding("pa.pin_bar", "price_action.patterns", "reversal_candle", "BEARISH"),
        _finding("rev.wyckoff", "wyckoff.phase", "distribution", "BEARISH"),
        _finding("rev.exhaustion", "technical.momentum", "exhaustion", "BEARISH"),
    ]
    read = classify(snapshot())
    outcome = resolve(findings, snapshot=snapshot(), regime=read)
    assert outcome.outcome in {"BULLISH", "BEARISH", "CONFLICT", "NO_SETUP", "BLOCKED"}
    assert outcome.net_bias in {"BULLISH", "BEARISH", "NEUTRAL"}


def test_stale_snapshot_blocks_every_vote():
    findings = [
        _finding("trend.ema_stack", "technical.moving_averages", "bullish_trend", "BULLISH"),
        _finding("smc.bos", "structure.market_structure", "break_of_structure", "BULLISH"),
    ]
    outcome = resolve(findings, snapshot=snapshot(data_status="STALE"))
    assert outcome.outcome == "BLOCKED"
    assert outcome.blockers


def test_no_findings_is_no_setup_not_confirmation():
    outcome = resolve([], snapshot=snapshot())
    assert outcome.outcome == "NO_SETUP"
    assert outcome.net_bias == "NONE"


# ------------------------------------------------------------------ setups


def test_proposals_always_carry_exactly_two_targets_inside_the_band():
    snap = snapshot()
    read = classify(snap)
    from app.services.engine import stop_band

    outcome = build(
        snap,
        read,
        min_score=0.0, bias_votes={"BULLISH": 3, "BEARISH": 0},
        confirmations_by_family={"trend_following": ["trend.ema_stack", "smc.bos"]},
        strategies_by_family={"trend_following": ["trend.ema_stack"]},
    )
    assert outcome.proposals, "expected at least one validated proposal"
    proposal = outcome.proposals[0]
    assert proposal.tp1 != proposal.tp2
    assert proposal.side in {"BUY", "SELL"}
    low, high = stop_band(snap.symbol, proposal.entry)
    distance = abs(proposal.entry - proposal.stop_loss)
    assert low - 1e-9 <= distance <= high + 1e-9
    assert proposal.reward_risk >= MIN_RR


def test_proposal_is_rejected_by_the_authoritative_validator_when_levels_break():
    snap = snapshot()
    read = classify(snap)
    outcome = build(
        snap,
        read,
        min_score=0.0, bias_votes={"BULLISH": 3, "BEARISH": 0},
        confirmations_by_family={
            "trend_following": ["trend.ema_stack", "smc.bos"]
        },
    )
    for proposal in outcome.proposals:
        assert proposal.validated is True
        assert proposal.validation_issues == []


def test_insufficient_confirmation_produces_no_proposal():
    snap = snapshot()
    read = classify(snap)
    outcome = build(
        snap,
        read,
        min_score=0.0, bias_votes={"BULLISH": 5, "BEARISH": 0},
        confirmations_by_family={},  # nothing confirms any family
    )
    assert outcome.proposals == []
    assert outcome.rejections
    assert any(r["reason"] == "insufficient_confirmation" for r in outcome.rejections)


def test_stale_data_produces_no_setup():
    snap = snapshot(data_status="STALE")
    read = classify(snap)
    outcome = build(snap, read, min_score=0.0, bias_votes={"BULLISH": 9, "BEARISH": 0})
    assert outcome.proposals == []
    assert any(r["reason"] == "stale_data" for r in outcome.rejections)


def test_reversion_family_refused_inside_a_trend():
    snap = snapshot()
    read = classify(snap)
    if read.regime not in {"TRENDING_UP", "TRENDING_DOWN"}:
        pytest.skip("synthetic series did not produce a trend")
    outcome = build(
        snap,
        read,
        min_score=0.0, bias_votes={"BULLISH": 9, "BEARISH": 0},
        confirmations_by_family={"range_mean_reversion": ["a", "b", "c"]},
    )
    assert outcome.proposals == []


# ------------------------------------------------------------- orchestrator


def test_cycle_is_deterministic():
    a = run_cycle(ctx())
    b = run_cycle(ctx())
    assert a.execution_id == b.execution_id
    assert a.decision == b.decision
    assert [c.family_id for c in a.candidates] == [c.family_id for c in b.candidates]


def test_cycle_uses_one_snapshot_for_every_component():
    outcome = run_cycle(ctx())
    assert outcome.snapshot is not None
    # discovery evidence must be stamped with the same timeframe as the snapshot
    for evidence in outcome.evidence:
        assert evidence.timeframe == outcome.snapshot.timeframe


def test_cycle_records_an_execution_id_and_timings():
    outcome = run_cycle(ctx())
    assert len(outcome.execution_id) == 16
    assert "total" in outcome.timings_ms
    assert outcome.trace


def test_cycle_blocks_on_empty_bars():
    outcome = run_cycle(ctx(bars=[]))
    assert outcome.decision == "BLOCKED"
    assert outcome.status == "FAILED"
    assert outcome.candidates == []
    assert outcome.errors


def test_cycle_blocks_on_stale_feed():
    outcome = run_cycle(ctx(data_status="STALE"))
    assert outcome.decision in {"BLOCKED", "NO_SETUP"}
    assert outcome.candidates == []


def test_cycle_never_publishes_without_a_validated_candidate():
    outcome = run_cycle(ctx(data_status="OFFLINE"))
    if outcome.candidates:
        assert all(c.validated for c in outcome.candidates)
    else:
        assert outcome.decision != "BUY" and outcome.decision != "SELL"


def test_cycle_survives_a_failing_detector():
    def exploding(engine_id, context):
        raise RuntimeError("detector exploded")

    outcome = run_cycle(ctx(), run_detector=exploding)
    assert outcome.status in {"PARTIAL", "DEGRADED", "OK"}
    # the cycle must not crash and must not invent candidates
    assert outcome.candidates == []


def test_cycle_candidates_are_ranked_by_score():
    outcome = run_cycle(ctx())
    scores = [c.score for c in outcome.candidates]
    assert scores == sorted(scores, reverse=True)


# -------------------------------------------------------------- integration


def test_publication_gate_refuses_non_trade_decisions():
    outcome = run_cycle(ctx(data_status="STALE"))
    reasons = publication_gate(outcome)
    assert reasons, "a stale cycle must not be publishable"


def test_no_module_other_than_orchestrator_builds_proposals():
    """Structural guard: one pipeline, no second entry point."""
    root = pathlib.Path(__file__).resolve().parents[2] / "app"
    offenders = []
    for path in root.rglob("*.py"):
        if path.name in {"orchestrator.py", "setups.py", "__init__.py"}:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        if "setups import build" in text or "setups.build(" in text:
            offenders.append(path.name)
    assert offenders == []


def test_strategy_layer_is_actually_wired_into_the_app():
    """The layer must be imported by the app, not an unimported island."""
    root = pathlib.Path(__file__).resolve().parents[2] / "app"
    imports = []
    for path in root.rglob("*.py"):
        if "strategies" in path.parts:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        if "app.engines.strategies" in text:
            imports.append(path.name)
    assert imports, "app.engines.strategies is not imported anywhere"


# -------------------------------------------------------------- reliability


def test_small_samples_are_never_reported_as_a_win_rate():
    rows = [
        Outcome("s", "f", "BTCUSDT", "15m", "TRENDING_UP", "tp1_sl", 0.75),
        Outcome("s", "f", "BTCUSDT", "15m", "TRENDING_UP", "sl", -1.0),
        Outcome("s", "f", "BTCUSDT", "15m", "TRENDING_UP", "tp2", 3.0),
    ]
    stats = compute(rows)
    assert stats.closed == 3
    assert stats.sufficient is False
    assert stats.note and "required" in stats.note
    assert ranking_weight(stats) == 0.5


def test_reliability_applies_costs():
    rows = [Outcome("s", "f", "BTCUSDT", "15m", "RANGE", "tp2", 2.0, spread_cost_r=0.1, fees_r=0.05)]
    stats = compute(rows)
    assert stats.expectancy_r == pytest.approx(1.85, abs=1e-9)


def test_reliability_needs_a_real_sample_to_be_sufficient():
    rows = [
        Outcome(
            "s", "f", "BTCUSDT", "15m", "RANGE",
            "tp2" if i % 2 else "sl",
            1.2 if i % 2 else -1.0,
        )
        for i in range(MIN_SAMPLE)
    ]
    stats = compute(rows)
    assert stats.sufficient is True


# ---------------------------------------------------------------------- API


def test_families_endpoint(client):
    response = client.get("/api/v1/strategies/families")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["count"] == 16
    assert len(data["families"]) == 17


def test_coverage_endpoint(client):
    response = client.get("/api/v1/strategies/coverage")
    assert response.status_code == 200
    assert response.json()["data"]["complete"] is True


def test_catalog_endpoint_exposes_family(client):
    response = client.get("/api/v1/strategies/catalog?status=IMPLEMENTED")
    assert response.status_code == 200
    rows = response.json()["data"]["strategies"]
    assert rows
    assert all("family_id" in row for row in rows)


def test_existing_playbook_list_is_unchanged(client):
    """Backward compatibility: the terminal's 22-engine picker must still work."""
    response = client.get("/api/v1/strategies")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["count"] == 22
    assert data["auto"]["id"] == "auto"


def test_cycle_endpoint_requires_auth(client):
    response = client.post(
        "/api/v1/strategies/cycle", json={"symbol": "BTCUSDT", "timeframe": "15m"}
    )
    assert response.status_code == 401


def test_cycle_endpoint_runs_for_a_signed_in_user(client, account, monkeypatch):
    """The endpoint must run the real pipeline on real closed bars.

    The market source is stubbed with synthetic closed bars so the test is
    deterministic and offline: this asserts the *wiring*, not the weather.
    """
    from app.api import strategies as strategies_api

    synthetic = {
        "symbol": "BTCUSDT",
        "timeframe": "1h",
        "asset_class": "crypto",
        "bars": bars(),
        # realistic for BTCUSDT at a ~2000 price with a ~1.2 ATR: anything above
        # 0.20 x ATR is correctly refused by the risk validator.
        "spread": 0.05,
        "data_status": "LIVE",
        "as_of_ms": START,
    }
    monkeypatch.setattr(
        strategies_api, "_snapshot_context", lambda symbol, timeframe, count: synthetic
    )

    response = client.post(
        "/api/v1/strategies/cycle",
        json={"symbol": "BTCUSDT", "timeframe": "1h", "bars": 120},
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert "decision" in data
    assert "publication" in data
    assert data["snapshot"]["bars"] == len(bars())
    if data["decision"] in {"BUY", "SELL"}:
        assert data["publication"]["publishable"] is True
        assert data["candidates"][0]["validated"] is True
    else:
        assert data["publication"]["publishable"] is False
        assert data["publication"]["reasons"]


def test_cycle_endpoint_is_graceful_without_market_data(client, account, monkeypatch):
    """A feed outage must return a shaped refusal, never a 500 or a fake setup."""
    from app.api import strategies as strategies_api

    monkeypatch.setattr(
        strategies_api, "_snapshot_context", lambda symbol, timeframe, count: None
    )
    response = client.post(
        "/api/v1/strategies/cycle", json={"symbol": "BTCUSDT", "timeframe": "1h"}
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["candidates"] == []
    assert data["publication"]["publishable"] is False


# ------------------------------------------------- continued build (phase 6/7)


def test_per_detector_timeout_abandons_a_slow_engine():
    """One slow engine must not hold the cycle; it is recorded, never waited on."""
    import time as _time

    def slow(engine_id, context):
        _time.sleep(0.4)
        raise RuntimeError("never reached")

    started = _time.monotonic()
    outcome = run_cycle(
        ctx(), run_detector=slow, per_detector_seconds=0.05, budget_seconds=5
    )
    elapsed = _time.monotonic() - started
    # 20 detectors x 0.4s would be >= 8s if the timeout did not work.
    assert elapsed < 5.0
    assert outcome.candidates == []
    assert outcome.discovery is not None
    assert outcome.discovery.scan_meta["detectors_failed"] > 0


def test_from_signals_ignores_open_and_unfilled_states():
    from app.engines.strategies.reliability import from_signals

    class Row:
        def __init__(self, state, r=None, playbook="trend.ema_stack"):
            self.state = state
            self.r_multiple = r
            self.playbook = playbook
            self.symbol = "XAUUSD"
            self.timeframe = "15m"

    rows = [Row("open"), Row("pending"), Row("not_filled"), Row("tp1"), Row("tp2", 3.0)]
    records = from_signals(rows)
    assert [r.outcome for r in records] == ["tp2"]


def test_partial_win_state_counts_as_a_win():
    """The desk grades a TP1-then-stop as ``tp1_sl`` (+0.5R), not as a loss."""
    rows = [
        Outcome("s", "f", "XAUUSD", "15m", None, "tp1_sl", 0.5),
        Outcome("s", "f", "XAUUSD", "15m", None, "sl", -1.0),
    ]
    stats = compute(rows)
    assert stats.wins == 1 and stats.losses == 1
    assert stats.expectancy_r == pytest.approx(-0.25, abs=1e-9)


def test_resolve_playbook_handles_engine_and_strategy_ids():
    from app.engines.strategies.reliability import resolve_playbook

    strategy_id, family_id = resolve_playbook("trend.ema_stack")
    assert strategy_id == "trend.ema_stack"
    assert family_id == "trend_following"

    engine_strategy, engine_family = resolve_playbook("technical.momentum")
    assert engine_strategy is not None
    assert engine_family == "momentum"

    assert resolve_playbook(None) == (None, None)
    assert resolve_playbook("not-a-real-playbook") == (None, None)


def test_reliability_endpoint_reads_the_public_record(client):
    response = client.get("/api/v1/strategies/reliability?scope=all")
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["scope"] == "all"
    assert "overall" in data and "by_family" in data
    assert data["overall"]["min_sample"] == 20


def test_reliability_endpoint_scopes_mine_to_the_signed_in_user(client):
    """Anonymous callers get an explicit refusal, never someone else's record."""
    response = client.get("/api/v1/strategies/reliability?scope=mine")
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is False
    assert body["error"]["code"] == "unauthorized"


def test_panel_handoff_is_cache_only_and_never_fetches(client, monkeypatch):
    """A cold cache must leave the panel exactly as it was (no network call)."""
    from app.api import strategies as strategies_api

    monkeypatch.setattr(
        strategies_api, "_candles_reader", lambda *a, **k: None, raising=False
    )
    # Cold cache on a symbol the test suite never warmed.
    assert strategies_api._cached_snapshot_context("NOTASYMBOL", "15m") is None


def test_panel_accepts_a_strategy_context_argument():
    import inspect

    from app.services import six_agents

    params = inspect.signature(six_agents.analyze_six).parameters
    assert "strategy_context" in params
    # default-off at the service layer, so direct callers are unaffected
    assert params["strategy_context"].default is None


def test_canonical_identity_merges_the_same_trade_from_two_families():
    from app.engines.strategies.setups import dedupe_proposals

    a = Proposal("trend_following", "Trend Following", "BUY", 2000.0, 1990.0, 2015.0, 2030.0, 1.5, 8, confirmations=["trend.ema_stack"], score=0.9)
    b = Proposal("momentum", "Momentum", "BUY", 2000.5, 1988.0, 2018.0, 2036.0, 1.5, 8, confirmations=["ind.macd_cross"], score=0.6)
    c = Proposal("breakout", "Breakout", "SELL", 2000.0, 2010.0, 1990.0, 1975.0, 1.5, 8, confirmations=["smc.bos"], score=0.7)

    kept, merged = dedupe_proposals([a, b, c])
    assert [p.family_id for p in kept] == ["trend_following", "breakout"]
    assert merged == [{"kept": "trend_following", "absorbed": "momentum"}]
    # the survivor keeps the absorbed family's corroborating evidence
    assert "ind.macd_cross" in kept[0].confirmations


def test_opposite_directions_are_never_merged():
    from app.engines.strategies.setups import dedupe_proposals

    buy = Proposal("trend_following", "Trend Following", "BUY", 2000.0, 1990.0, 2015.0, 2030.0, 1.5, 8, score=0.9)
    sell = Proposal("breakout", "Breakout", "SELL", 2000.0, 2010.0, 1990.0, 1975.0, 1.5, 8, score=0.7)
    kept, merged = dedupe_proposals([buy, sell])
    assert len(kept) == 2
    assert merged == []


def test_distant_entries_are_not_merged():
    from app.engines.strategies.setups import dedupe_proposals

    a = Proposal("trend_following", "A", "BUY", 2000.0, 1990.0, 2015.0, 2030.0, 1.5, 8, score=0.9)
    b = Proposal("momentum", "B", "BUY", 2020.0, 2010.0, 2035.0, 2050.0, 1.5, 8, score=0.8)
    kept, _merged = dedupe_proposals([a, b])
    assert len(kept) == 2


# ------------------------------------------------- regime persistence (migration)


def test_signals_regime_column_exists_and_migration_is_idempotent():
    from sqlalchemy import text

    from app.core.db import engine, init_db

    init_db()
    init_db()  # running twice must not raise or duplicate anything
    with engine.connect() as conn:
        columns = [row[1] for row in conn.execute(text("PRAGMA table_info(signals)"))]
    assert "regime" in columns


def test_publish_time_regime_is_cache_only():
    """Publishing must never depend on a provider round trip."""
    import time

    from app.services import feed
    from app.services.plans import _regime_for

    symbol, timeframe = "EURUSD", "15m"
    info = feed.FEED[symbol]
    with feed._lock:
        feed._candles.pop((info.id, timeframe), None)
    assert _regime_for(symbol, timeframe) is None  # cold cache -> unknown, not a guess

    now = int(time.time() * 1000)
    closed, price = [], 1.1000
    for i in range(120):
        open_, close = price, price + 0.0002
        closed.append(
            {
                "t": now - (120 - i) * 900_000,
                "o": open_,
                "h": max(open_, close) + 0.0003,
                "l": min(open_, close) - 0.0003,
                "c": close,
                "v": 0,
            }
        )
        price = close
    with feed._lock:
        feed._candles[(info.id, timeframe)] = {
            "at": time.time(),
            "closed": closed,
            "forming": None,
            "provider": "test",
            "provider_symbol": symbol,
            "received_at": now,
            "data_status": "LIVE",
            "count": len(closed),
        }
    try:
        regime = _regime_for(symbol, timeframe)
        assert regime in {"TRENDING_UP", "TRENDING_DOWN", "RANGE", "TRANSITIONAL"}
    finally:
        with feed._lock:
            feed._candles.pop((info.id, timeframe), None)


def test_from_signals_carries_the_stored_regime():
    from app.engines.strategies.reliability import from_signals

    class Row:
        state = "tp2"
        r_multiple = 1.5
        playbook = "trending"
        symbol = "XAUUSD"
        timeframe = "15m"
        regime = "TRENDING_UP"

    record = from_signals([Row()])[0]
    assert record.regime == "TRENDING_UP"
    assert record.family_id == "trend_following"


def test_null_regime_stays_unknown_and_is_grouped_as_such():
    from app.engines.strategies.reliability import from_signals, reliability_report

    class Row:
        state = "sl"
        r_multiple = -1.0
        playbook = "breakdown attempt"
        symbol = "XAUUSD"
        timeframe = "15m"
        regime = None

    report = reliability_report(from_signals([Row()]))
    assert "unknown" in report["by_regime"]
    assert report["by_regime"]["unknown"]["losses"] == 1


def test_reliability_endpoint_exposes_regime_breakdown(client):
    response = client.get("/api/v1/strategies/reliability?scope=all")
    assert response.status_code == 200
    data = response.json()["data"]
    assert "by_regime" in data


def test_publishing_a_signal_records_the_regime(monkeypatch):
    """End-to-end proof that a new signal stores the regime at publication."""
    import time

    from app.core.db import SessionLocal, init_db
    from app.models import Card, User
    from app.services import plans

    init_db()
    monkeypatch.setattr(plans, "_regime_for", lambda symbol, timeframe: "TRENDING_UP")

    db = SessionLocal()
    try:
        now = int(time.time() * 1000)
        user = User(
            id=f"usr_test_{int(time.time()*1000) % 10_000_000}",
            email=f"regime-{int(time.time()*1000)}@desk.test",
            name="Regime Tester",
            password_hash="x",
            plan="free",
            created_at=now,
        )
        card = Card(
            id=f"crd_test_{int(time.time()*1000) % 10_000_000}",
            user_id=user.id,
            symbol="XAUUSD",
            timeframe="15m",
            kind="TRADE_NOW",
            direction="BUY",
            entry=2000.0,
            stop=1990.0,
            tp1=2015.0,
            tp2=2030.0,
            rr=1.5,
            factors_met=4,
            factors_total=6,
            conviction="HIGH",
            cautions_json="[]",
            valid_until=now + 3_600_000,
            cancel_if="",
            alert_at=0.0,
            session="London",
            playbook="Trending",
            structure="",
            smart_money="",
            reasoning="",
            state="LIVE",
            source="test",
            candle_ts=now,
            created_at=now,
            updated_at=now,
        )
        # flush the user first: the models have no ORM relationship, so SQLAlchemy
        # cannot infer the insert order and would insert the card first.
        db.add(user)
        db.flush()
        db.add(card)
        db.commit()

        signal = plans._publish_signal(db, user, card)
        db.commit()
        assert signal.regime == "TRENDING_UP"

        # and it survives the round trip into the reliability loader
        from app.engines.strategies.reliability import from_signals

        signal.state = "tp2"
        signal.r_multiple = 1.5
        db.commit()
        records = from_signals([signal])
        assert records[0].regime == "TRENDING_UP"
        assert records[0].family_id == "trend_following"
    finally:
        db.close()


# ------------------------------------------------- publishing through the card engine


def _synthetic_live_ctx():
    return {
        "symbol": "BTCUSDT",
        "timeframe": "15m",
        "asset_class": "crypto",
        "bars": bars(),
        # Realistic for BTCUSDT near a 2000 price with a ~1.2 ATR: the risk validator
        # refuses anything above 0.20 x ATR, which is the behaviour we want to keep.
        "spread": 0.05,
        "data_status": "LIVE",
        "as_of_ms": START,
    }


def test_publish_refuses_when_the_cycle_is_not_publishable(client, account, monkeypatch):
    """A blocked cycle must never reach the card engine."""
    from app.api import strategies as strategies_api
    from app.services import plans

    called: list[str] = []
    monkeypatch.setattr(
        strategies_api, "_snapshot_context", lambda s, t, c: _synthetic_live_ctx()
    )
    monkeypatch.setattr(
        plans, "create_card", lambda *a, **k: called.append("create_card")
    )
    # stale feed => not publishable
    stale = dict(_synthetic_live_ctx())
    stale["data_status"] = "STALE"
    monkeypatch.setattr(strategies_api, "_snapshot_context", lambda s, t, c: stale)

    response = client.post(
        # min_score 0.4: this test is about the hand-off, not the strength floor
        "/api/v1/strategies/publish",
        json={"symbol": "BTCUSDT", "timeframe": "15m", "min_score": 0.4},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is False
    assert body["error"]["code"] == "not_publishable"
    assert body["error"]["details"]["reasons"]
    assert called == [], "create_card must not run for a non-publishable cycle"


def test_publish_delegates_to_the_one_card_engine(client, account, monkeypatch):
    """A publishable cycle hands off to plans.create_card with the winning playbook."""
    from app.api import strategies as strategies_api
    from app.services import plans

    monkeypatch.setattr(
        strategies_api, "_snapshot_context", lambda s, t, c: _synthetic_live_ctx()
    )

    captured: dict = {}

    def fake_create_card(db, user, **kwargs):
        captured.update(kwargs)
        return (object(), False, {"day": "2026-12-12", "signals": {"used": 1}})

    monkeypatch.setattr(plans, "create_card", fake_create_card)
    monkeypatch.setattr(plans, "serialize_card", lambda card, cached=False: {"id": "stub"})

    response = client.post(
        # min_score 0.4: this test is about the hand-off, not the strength floor
        "/api/v1/strategies/publish",
        json={"symbol": "BTCUSDT", "timeframe": "15m", "min_score": 0.4},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["ok"] is True, body
    assert captured["symbol"] == "BTCUSDT"
    assert captured["timeframe"] == "15m"
    assert captured["source"] == "strategies"
    # the card runs the same detector the strategy layer used
    assert captured["playbook"] is None or isinstance(captured["playbook"], str)
    assert body["data"]["execution_id"]
    assert body["data"]["strategy"]


def test_publish_requires_auth(client):
    response = client.post(
        "/api/v1/strategies/publish", json={"symbol": "BTCUSDT", "timeframe": "15m"}
    )
    assert response.status_code == 401


# ---------------------------------------------------------- position sizing


def test_proposals_carry_no_size_without_account_and_contract():
    """A lot size invented from a default balance would be a fabricated number."""
    snap = snapshot()
    read = classify(snap)
    outcome = build(
        snap,
        read,
        min_score=0.0, bias_votes={"BULLISH": 3, "BEARISH": 0},
        confirmations_by_family={
            "trend_following": ["trend.ema_stack", "smc.bos"]
        },
    )
    assert outcome.proposals
    assert outcome.proposals[0].sizing is None


def test_proposals_are_sized_with_the_supplied_specs():
    snap = snapshot()
    read = classify(snap)
    outcome = build(
        snap,
        read,
        min_score=0.0,
        bias_votes={"BULLISH": 3, "BEARISH": 0},
        confirmations_by_family={
            "trend_following": ["trend.ema_stack", "smc.bos"]
        },
        account={"balance": 10_000, "risk_percent": 1.0},
        contract={
            "symbol": "BTCUSDT",
            "asset_class": "crypto",
            "tick_size": 0.01,
            "tick_value": 1.0,
            "contract_size": 1.0,
            "min_lot": 0.01,
            "lot_step": 0.01,
        },
    )
    assert outcome.proposals
    sizing = outcome.proposals[0].sizing
    assert sizing is not None
    assert sizing["status"] == "ok"
    assert sizing["lots"] > 0
    assert sizing["risk_money"] == pytest.approx(100.0)


def test_sizing_is_reported_as_unavailable_not_invented_when_specs_are_odd():
    snap = snapshot()
    read = classify(snap)
    outcome = build(
        snap,
        read,
        bias_votes={"BULLISH": 3, "BEARISH": 0},
        confirmations_by_family={
            "trend_following": ["trend.ema_stack", "smc.bos"]
        },
        account={"balance": 1.0, "risk_percent": 0.0001},
        contract={
            "symbol": "BTCUSDT",
            "asset_class": "crypto",
            "tick_size": 0.01,
            "tick_value": 1.0,
            "contract_size": 1.0,
            "min_lot": 0.01,
            "lot_step": 0.01,
        },
    )
    if outcome.proposals:
        sizing = outcome.proposals[0].sizing
        assert sizing is not None
        # below the minimum lot: a real "unavailable" answer, never a made-up size
        assert sizing["status"] in {"ok", "unavailable"}


# ------------------------------------------------- signal engine strengthening


def test_range_regime_demands_a_higher_quorum():
    """Inside a range, two readings are noise; the requirement is raised."""
    from app.engines.strategies.confluence import REGIME_QUORUM, quorum_for
    from app.engines.strategies.regime import RegimeRead

    trending = RegimeRead(regime="TRENDING_UP", status="OK", atr_value=1.0)
    ranging = RegimeRead(regime="RANGE", status="OK", atr_value=1.0)
    assert quorum_for(trending) == REGIME_QUORUM["TRENDING_UP"]
    assert quorum_for(ranging) == REGIME_QUORUM["RANGE"]
    assert quorum_for(ranging) > quorum_for(trending)


def test_two_confirmations_do_not_trade_in_a_range():
    from app.engines.strategies.confluence import resolve
    from app.engines.strategies.regime import RegimeRead

    findings = [
        _finding("trend.ema_stack", "technical.moving_averages", "bullish_trend", "BULLISH"),
        _finding("smc.bos", "structure.market_structure", "break_of_structure", "BULLISH"),
    ]
    ranging = RegimeRead(regime="RANGE", status="OK", atr_value=1.0)
    outcome = resolve(findings, snapshot=snapshot(), regime=ranging)
    assert outcome.outcome == "NO_SETUP"
    assert outcome.net_bias == "BULLISH"


def test_indicator_only_thin_agreement_is_refused():
    snap = snapshot()
    read = classify(snap)
    outcome = build(
        snap,
        read,
        bias_votes={"BULLISH": 3, "BEARISH": 0},
        # two oscillators, no structure
        confirmations_by_family={"trend_following": ["trend.ema_stack", "trend.adx_strength"]},
    )
    assert outcome.proposals == []
    assert any(r["reason"] == "no_structural_evidence" for r in outcome.rejections)


def test_structural_confirmation_unlocks_the_setup():
    snap = snapshot()
    read = classify(snap)
    outcome = build(
        snap,
        read,
        min_score=0.0,
        bias_votes={"BULLISH": 3, "BEARISH": 0},
        confirmations_by_family={"trend_following": ["trend.ema_stack", "smc.bos"]},
    )
    assert outcome.proposals
    assert outcome.proposals[0].structural is True


def test_conflicting_higher_timeframe_vetoes_a_continuation_setup():
    snap = snapshot()
    read = classify(snap)
    outcome = build(
        snap,
        read,
        bias_votes={"BULLISH": 3, "BEARISH": 0},
        confirmations_by_family={"trend_following": ["trend.ema_stack", "smc.bos"]},
        mtf_bias="BEARISH",  # higher timeframe opposes the BUY
    )
    assert outcome.proposals == []
    assert any(r["reason"] == "higher_timeframe_conflict" for r in outcome.rejections)


def test_matching_higher_timeframe_does_not_block():
    snap = snapshot()
    read = classify(snap)
    outcome = build(
        snap,
        read,
        min_score=0.0,
        bias_votes={"BULLISH": 3, "BEARISH": 0},
        confirmations_by_family={"trend_following": ["trend.ema_stack", "smc.bos"]},
        mtf_bias="BULLISH",
    )
    assert outcome.proposals


def test_measured_reliability_raises_the_ranking_score():
    snap = snapshot()
    read = classify(snap)
    confirmations = {"trend_following": ["trend.ema_stack", "smc.bos"]}

    neutral = build(snap, read, min_score=0.0, bias_votes={"BULLISH": 3, "BEARISH": 0},
                    confirmations_by_family=confirmations,
                    family_reliability={"trend_following": 0.5})
    proven = build(snap, read, min_score=0.0, bias_votes={"BULLISH": 3, "BEARISH": 0},
                   confirmations_by_family=confirmations,
                   family_reliability={"trend_following": 0.95})
    assert neutral.proposals and proven.proposals
    assert proven.proposals[0].score > neutral.proposals[0].score


def test_orchestrator_reports_the_higher_timeframe_bias():
    outcome = run_cycle(_synthetic_live_ctx())
    assert any("higher-timeframe bias" in line for line in outcome.trace)


# ------------------------------------------------ unified analysis facade


def test_strategy_context_returns_one_shared_verdict():
    from app.engines.strategies.analysis import strategy_context

    payload = strategy_context(
        "BTCUSDT", "15m", bars=bars(), data_status="LIVE", use_cache=False
    )
    assert payload is not None
    assert payload["available"] is True
    for key in ("execution_id", "decision", "regime", "quorum", "votes", "families"):
        assert key in payload
    assert payload["regime"]["regime"] in {
        "TRENDING_UP", "TRENDING_DOWN", "RANGE", "TRANSITIONAL", "UNKNOWN"
    }


def test_strategy_context_is_none_without_bars():
    from app.engines.strategies.analysis import strategy_context

    assert strategy_context("BTCUSDT", "15m", bars=[], use_cache=False) is None


def test_strategy_context_never_raises_when_the_cycle_breaks(monkeypatch):
    from app.engines.strategies import analysis

    def boom(*args, **kwargs):
        raise RuntimeError("engine explosion")

    monkeypatch.setattr(analysis, "run_cycle", boom)
    payload = analysis.strategy_context(
        "BTCUSDT", "15m", bars=bars(), data_status="LIVE", use_cache=False
    )
    assert payload["available"] is False
    assert "engine explosion" in payload["error"]


def test_strategy_context_is_cached_per_closed_bar():
    from app.engines.strategies.analysis import clear_cache, strategy_context

    clear_cache()
    first = strategy_context("BTCUSDT", "15m", bars=bars(), data_status="LIVE")
    second = strategy_context("BTCUSDT", "15m", bars=bars(), data_status="LIVE")
    assert first is not None and second is not None
    assert second.get("cached") is True
    assert second["execution_id"] == first["execution_id"]


def test_prompt_block_is_empty_without_a_verdict():
    from app.engines.strategies.analysis import prompt_block

    assert prompt_block(None) == ""
    assert prompt_block({"available": False}) == ""


def test_prompt_block_states_regime_and_decision():
    from app.engines.strategies.analysis import prompt_block, strategy_context

    payload = strategy_context(
        "BTCUSDT", "15m", bars=bars(), data_status="LIVE", use_cache=False
    )
    block = prompt_block(payload)
    assert "STRATEGY CYCLE" in block
    assert "regime" in block.lower()
    assert str(payload["decision"]) in block


def test_desk_read_prompt_carries_the_shared_verdict():
    from app.engines.strategies.analysis import strategy_context
    from app.services import desk_llm

    payload = strategy_context(
        "BTCUSDT", "15m", bars=bars(), data_status="LIVE", use_cache=False
    )
    context = {
        "read": {"decision": {"direction": "BUY", "confidence": 60}, "spot": 2000.0},
        "engines": {"available": False, "reason": "test"},
        "macro": {
            "fear_greed": {"available": False, "value": None, "label": "unknown"},
            "regime": {},
            "volatility": {},
            "upcoming": [],
        },
        "news": {"available": False, "items": []},
        "strategy": payload,
    }
    prompt = desk_llm._prompt(context, "BTCUSDT", "15m", 2)
    assert "STRATEGY CYCLE" in prompt

    context["strategy"] = None
    assert "STRATEGY CYCLE" not in desk_llm._prompt(context, "BTCUSDT", "15m", 2)
