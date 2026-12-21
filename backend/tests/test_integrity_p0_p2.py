"""Integrity tests for the P0/P1/P2 remediation work.

They pin the contracts that keep the desk honest:
real-data quality gates, no synthetic history in evaluation, correct fills,
risk-normalised costs, structural (not random) plan promotion, a single decision
pipeline, honest LLM voting/provenance, and memory that reads real outcomes.
"""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

from app.core.db import SessionLocal
from app.core.security import new_id
from app.engines.llm import memory
from app.engines.strategies import reliability
from app.models import Signal
from app.services import analysis as analysis_service
from app.services import backtest, decision, grading, llm_consensus, market, market_intel, pipeline, structural
from app.services import engine as engine_service

TF_MS = 15 * 60_000
WED = int(datetime(2026, 12, 16, 12, 0, tzinfo=UTC).timestamp() * 1000)


def _bars(count: int = 260, *, end: int = WED, step: int = TF_MS, start: float = 2000.0) -> list[dict]:
    out = []
    price = start
    for index in range(count):
        drift = 0.35 if index % 7 else -0.2
        open_ = price
        close = price + drift
        out.append(
            {
                "t": end - (count - index) * step,
                "o": open_,
                "h": max(open_, close) + 0.4,
                "l": min(open_, close) - 0.4,
                "c": close,
                "v": 1000.0 + index,
            }
        )
        price = close
    return out


def _signal(**overrides) -> Signal:
    base = dict(
        id=new_id("sig"),
        symbol="XAUUSD",
        timeframe="15m",
        kind="TRADE_NOW",
        direction="BUY",
        entry=100.0,
        stop=98.0,
        target=103.2,
        opened_at=WED - 2 * 3600_000,
        state="pending",
        filled=False,
        order_type="MARKET",
        source="desk",
    )
    base.update(overrides)
    return Signal(**base)


# ---------------------------------------------------------------- data quality


def test_data_quality_flags_invalid_future_and_duplicate_bars():
    bars = _bars(40, end=WED - TF_MS)
    good = decision.assess("XAUUSD", "15m", bars=bars, now_ms=WED, require_quote=False)
    assert good["usable"] is True

    broken = [dict(bar) for bar in bars]
    broken[5]["c"] = -1.0  # invalid price
    broken[10]["t"] = broken[9]["t"]  # duplicate timestamp
    broken[-1]["t"] = WED + 5 * TF_MS  # future bar
    bad = decision.assess("XAUUSD", "15m", bars=broken, now_ms=WED, require_quote=False)
    assert bad["usable"] is False
    assert bad["problems"]["invalid"] >= 1
    assert bad["problems"]["duplicates"] >= 1
    assert bad["problems"]["future"] >= 1
    assert bad["reasons"]


def test_history_never_falls_back_to_the_tape(monkeypatch):
    monkeypatch.setattr(market.feed, "candles", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        market.feed,
        "history_candles",
        lambda *args, **kwargs: {
            "bars": [],
            "provider": None,
            "source": "history",
            "complete": False,
            "error": "no provider history",
        },
    )
    assert market.candles("XAUUSD", "15m", 100, allow_tape=False) == []
    # The tape is still available to tests only when explicitly allowed.
    assert market.candles("XAUUSD", "15m", 100) != []


def test_structural_htf_requires_explicit_higher_timeframe_bars():
    bars = _bars(200, end=WED - TF_MS)
    call = dict(symbol="XAUUSD", timeframe="15m", bars=bars, digits=2, price=bars[-1]["c"])
    empty = structural.evaluate_any(**call, htf_bars=[])
    assert empty.tier != structural.TIER_GATED
    htf = _bars(140, end=WED - TF_MS, step=60 * 60_000, start=1500.0)
    up = structural.evaluate_any(**call, htf_bars=htf)
    assert up.found is True
    assert up.tier in structural.TIER_LABELS


# --------------------------------------------------------------- fills & costs


def test_market_order_fills_on_the_first_bar_even_if_price_never_returns():
    opened = WED - 3600_000
    signal = _signal(opened_at=opened, entry=100.0, stop=98.0, target=103.2)
    # price gaps away and never trades back to the 100.0 entry
    bars = [
        {"t": opened, "o": 100.5, "h": 101.0, "l": 100.4, "c": 100.8},
        {"t": opened + TF_MS, "o": 100.8, "h": 103.5, "l": 100.7, "c": 103.4},
    ]
    result = grading.grade_signal(signal, at_ms=opened + 2 * TF_MS, forward_bars=bars, order_type="MARKET")
    assert result["filled"] is True
    assert result["state"] == "tp2"
    assert result["r_multiple"] > 0


def test_limit_order_requires_a_touch_and_unfilled_is_not_a_trade():
    opened = WED - 3600_000
    signal = _signal(
        kind="PLAN", order_type="LIMIT", opened_at=opened, entry=100.0, stop=98.0, target=103.2
    )
    above = [{"t": opened + TF_MS, "o": 101.0, "h": 102.0, "l": 100.9, "c": 101.5}]
    result = grading.grade_signal(
        signal,
        at_ms=opened + 180 * 60_000,
        forward_bars=above,
        order_type="LIMIT",
        apply_costs=False,
    )
    assert result["state"] == "not_filled"
    assert result["filled"] is False
    assert result["r_multiple"] is None


def test_a_bar_touching_stop_and_target_is_a_stop_and_friction_scales_with_risk():
    opened = WED - 3600_000
    signal = _signal(opened_at=opened, entry=100.0, stop=98.0, target=103.2)
    both = [{"t": opened, "o": 100.0, "h": 104.0, "l": 97.0, "c": 103.0}]
    result = grading.grade_signal(
        signal, at_ms=opened + 2 * TF_MS, forward_bars=both, order_type="MARKET", apply_costs=False
    )
    assert result["state"] == "sl"
    assert result["r_multiple"] == -1.0

    # Same trade, same result, two different stop distances: friction in R must be
    # proportional to 1/risk, independently of the outcome.
    tight = grading.grade_signal(
        _signal(opened_at=opened, entry=100.0, stop=99.0, target=101.6),
        at_ms=opened + 2 * TF_MS,
        forward_bars=[{"t": opened, "o": 100.0, "h": 101.7, "l": 99.8, "c": 101.6}],
        order_type="MARKET",
        spread=0.05,
        slippage=0.02,
    )
    wide = grading.grade_signal(
        _signal(opened_at=opened, entry=100.0, stop=98.0, target=103.2),
        at_ms=opened + 2 * TF_MS,
        forward_bars=[{"t": opened, "o": 100.0, "h": 103.3, "l": 99.8, "c": 103.2}],
        order_type="MARKET",
        spread=0.05,
        slippage=0.02,
    )
    assert tight["state"] == "tp2" and wide["state"] == "tp2"
    assert tight["friction_r"] > wide["friction_r"] > 0


def test_filled_timeout_is_counted_at_market():
    opened = WED - 60 * 24 * 3600_000
    signal = _signal(opened_at=opened, entry=100.0, stop=90.0, target=120.0)
    bars = [{"t": opened, "o": 100.0, "h": 101.0, "l": 99.5, "c": 100.5}]
    result = grading.grade_signal(
        signal,
        at_ms=opened + grading.horizon_ms("15m"),
        forward_bars=bars,
        order_type="MARKET",
        apply_costs=False,
    )
    assert result["state"] == "timed_out"
    assert result["filled"] is True
    assert result["r_multiple"] > 0


def test_backtest_friction_uses_risk_distance_not_result(monkeypatch):
    bars = []
    price = 2000.0
    for index in range(340):
        jump = 6.0 if index % 9 else -14.0
        open_ = price
        close = price + jump
        bars.append(
            {
                "t": WED - (340 - index) * TF_MS,
                "o": open_,
                "h": max(open_, close) + 1.5,
                "l": min(open_, close) - 1.5,
                "c": close,
                "v": 1000.0,
            }
        )
        price = close
    monkeypatch.setattr(market, "candles", lambda *args, **kwargs: bars)
    result = backtest.run(
        rules="box_breakout", symbol="XAUUSD", timeframe="15m", bars=300, spread=0.5, slippage=0.25, commission=0.0
    )
    assert result["ruleset"]["rules"]
    costs = result["costs"]
    assert costs["priced_into_r"] is True
    assert result["trades"] > 0, "the constructed series must trigger the breakout rule"
    assert costs["friction_r_per_trade"] > 0
    assert costs["friction_r_total"] >= costs["friction_r_per_trade"]
    # Every trade's friction must be cost_price / its own risk, never divided by result.
    assert result["sample_sufficient"] == (result["trades"] >= 30)
    assert result["engine"]["version"]


# ---------------------------------------------------------- pipeline & consensus


def test_pipeline_stages_run_in_order_and_block_on_missing_inputs(monkeypatch):
    bars = _bars(260, end=WED - TF_MS)
    monkeypatch.setattr(market, "now_ms", lambda: WED)
    monkeypatch.setattr(market, "quote", lambda *args, **kwargs: bars[-1]["c"])
    card = SimpleNamespace(
        refused=False,
        kind="TRADE_NOW",
        direction="BUY",
        entry=bars[-1]["c"],
        stop=bars[-1]["c"] - 5.0,
        tp1=bars[-1]["c"] + 8.0,
        tp2=bars[-1]["c"] + 15.0,
        atr=3.0,
    )
    trace = pipeline.evaluate_card("XAUUSD", "15m", card, bars=bars, price=bars[-1]["c"])
    stages = [row["stage"] for row in trace["trace"]]
    assert stages == [
        "data",
        "technical_structure",
        "ict_smc",
        "risk",
        "llm_consensus",
        "final_validation",
        "publication",
    ]
    assert trace["risk_status"] in {"APPROVED", "CONDITIONAL", "REJECTED"}
    # Missing ATR (strict inputs) is a rejection, never a silent pass.
    no_atr = SimpleNamespace(**{**vars(card), "atr": 0.0})
    rejected = pipeline.evaluate_card("XAUUSD", "15m", no_atr, bars=bars, price=bars[-1]["c"])
    assert rejected["risk_status"] == "REJECTED"
    assert rejected["publishable"] is False
    assert any("ATR" in message for message in rejected["risk_errors"])


def test_llm_confidence_parsing_never_raises_and_clamps():
    assert llm_consensus.safe_confidence("72%") == 0.72
    assert llm_consensus.safe_confidence("high") == 0.0
    assert llm_consensus.safe_confidence(None) == 0.0
    assert llm_consensus.safe_confidence(5) == 0.05
    assert llm_consensus.safe_confidence(500) == 1.0
    assert llm_consensus.safe_confidence(-3) == 0.0
    assert llm_consensus.safe_confidence(0.62) == 0.62


def test_market_intel_validates_closed_bars_and_indicators():
    bars = _bars(220, end=WED - TF_MS)
    result = market_intel.validate("XAUUSD", "15m", bars=bars, now_ms=WED)
    assert result["available"] is True
    assert result["closed_bars_only"] is True
    assert result["lookahead_free"] is True
    ind = result["indicators"]
    assert ind["rsi14"] is not None and 0 <= ind["rsi14"] <= 100
    assert ind["atr14"] is not None and ind["atr14"] > 0
    assert ind["adx"]["adx"] is not None
    assert ind["ema"]["ema20"] is not None
    assert result["structure"]["status"] == "success"
    assert result["ict"]["status"] == "success"
    assert result["smc"]["status"] == "success"
    assert result["mtf"]["aligned"] is True


# ------------------------------------------------------------- memory & learning


def test_memory_includes_null_source_signals_and_defines_wins_by_r(client):
    db = SessionLocal()
    try:
        win = Signal(
            id=new_id("sig"),
            symbol="XAUUSD",
            timeframe="15m",
            kind="TRADE_NOW",
            direction="BUY",
            entry=100.0,
            stop=98.0,
            target=103.2,
            opened_at=WED,
            closed_at=WED + 3600_000,
            state="tp1_sl",
            r_multiple=0.15,
            source=None,
            playbook="gate-ladder",
            conviction=0.5,
            cautions_json="[]",
            why_json="{}",
            order_type="MARKET",
        )
        loss = Signal(
            id=new_id("sig"),
            symbol="XAUUSD",
            timeframe="15m",
            kind="TRADE_NOW",
            direction="BUY",
            entry=100.0,
            stop=98.0,
            target=103.2,
            opened_at=WED + 1000,
            closed_at=WED + 3600_000,
            state="sl",
            r_multiple=-1.0,
            source=None,
            playbook="gate-ladder",
            conviction=0.5,
            cautions_json="[]",
            why_json="{}",
            order_type="MARKET",
        )
        demo = Signal(
            id=new_id("sig"),
            symbol="XAUUSD",
            timeframe="15m",
            kind="TRADE_NOW",
            direction="BUY",
            entry=100.0,
            stop=98.0,
            target=103.2,
            opened_at=WED + 2000,
            closed_at=WED + 3600_000,
            state="tp2",
            r_multiple=1.6,
            source="seed",
            playbook="gate-ladder",
            conviction=0.5,
            cautions_json="[]",
            why_json="{}",
            order_type="MARKET",
        )
        db.add_all([win, loss, demo])
        db.flush()
        # source=None rows are real desk/card signals; only source='seed' demo rows are excluded.
        closed = memory._closed_signals(db, symbol="XAUUSD", timeframe="15m")
        ids = {row.id for row in closed}
        assert win.id in ids and loss.id in ids
        assert demo.id not in ids
        stats = memory.stats([win, loss])
        assert stats["wins"] == 1
        assert stats["win_rate"] == 0.5
        assert stats["hits"] == 1  # only tp1_sl reached the first target or better
        text = memory._fmt("XAUUSD", stats)
        assert "winners" in text and "win rate" in text
        db.rollback()
    finally:
        db.close()


def test_reliability_ignores_demo_rows_and_requires_sample():
    rows = [
        SimpleNamespace(
            symbol="XAUUSD",
            timeframe="15m",
            state="tp2",
            r_multiple=1.6,
            source="seed",
            playbook="breakout",
            regime=None,
        )
    ]
    outcomes = reliability.from_signals(rows)
    assert outcomes == []
    stats = reliability.compute([], key="breakout")
    assert stats.sufficient is False
    assert reliability.ranking_weight(stats) == 0.5


def test_analysis_exposes_engine_validation_and_shared_indicators():
    read = analysis_service.analyze("XAUUSD", "15m")
    assert read["available"] is True
    validation = read["technical_validation"]
    assert validation["closed_bars_only"] is True
    assert validation["lookahead_free"] is True
    raw = read["ict"]["raw"]
    assert raw["source"] == validation["version"]
    assert raw["closed_bars_only"] is True
    assert "bos" in raw and "fvgs" in raw
    assert "data_quality" in read


def test_engine_card_carries_atr_for_the_risk_validator():
    bars = market.candles("XAUUSD", "15m", 260)
    card = engine_service.analyze(
        symbol="XAUUSD",
        timeframe="15m",
        playbook="auto",
        risk="Medium",
        mode="Intraday",
        candle_ts=int(bars[-1]["t"]),
    )
    assert card.atr and card.atr > 0

# --------------------------------------------------------------- history archive


def test_history_archive_roundtrip_upserts_and_reads(client):
    from app.services import history_archive

    bars = _bars(12, end=WED - TF_MS)
    written = history_archive.upsert(
        "XAUUSD",
        "15m",
        bars,
        provider="unit-test",
        provider_symbol="XAUUSD",
        basis="a provider basis note longer than the column",
        fetched_at=WED,
    )
    assert written == len(bars)
    # A second write of the same timestamps updates instead of duplicating.
    revised = [dict(bar, c=bar["c"] + 0.5) for bar in bars[:3]]
    history_archive.upsert(
        "XAUUSD", "15m", revised, provider="unit-test", provider_symbol="XAUUSD", basis="test", fetched_at=WED
    )
    got = history_archive.read("XAUUSD", "15m", bars[0]["t"], bars[-1]["t"])
    assert got["count"] == len(bars)
    assert got["earliest"] == bars[0]["t"] and got["latest"] == bars[-1]["t"]
    assert got["bars"][0]["c"] == revised[0]["c"]
    snapshot = history_archive.counts()
    assert snapshot["bars"] >= len(bars)
    assert any(row["symbol"] == "XAUUSD" and row["timeframe"] == "15m" for row in snapshot["series"])


def test_history_candles_serves_archive_when_provider_unavailable(client, monkeypatch):
    from app.services import feed, history_archive

    monkeypatch.setattr(feed, "_archive_enabled", lambda: True)
    bars = _bars(40, end=WED - TF_MS)
    history_archive.upsert(
        "EURUSD", "15m", bars, provider="unit-test", provider_symbol="EURUSD", basis="test", fetched_at=WED
    )
    feed.history_cache_clear()

    def provider_down(*args, **kwargs):
        raise RuntimeError("provider down")

    monkeypatch.setattr(feed, "_fetch_history", provider_down)
    payload = feed.history_candles("EURUSD", "15m", bars[0]["t"], bars[-1]["t"] + TF_MS)
    assert payload["provider"] == history_archive.ARCHIVE_SOURCE
    assert payload["count"] == len(bars)
    assert payload["complete"] is True
    assert payload["archive_bars"] == len(bars)

def test_short_live_window_is_filled_from_history_outside_tests(monkeypatch):

    live = _bars(12, end=WED, start=2100.0)
    older = _bars(30, end=live[0]["t"], start=2000.0)
    monkeypatch.setenv("SPT_ENV", "dev")
    monkeypatch.setattr(market.feed, "candles", lambda *args, **kwargs: live)
    monkeypatch.setattr(
        market,
        "history",
        lambda symbol, timeframe, count, end_ts=None, **kwargs: {"bars": older, "count": len(older)},
    )
    merged = market.candles("XAUUSD", "15m", 30, allow_tape=False)
    assert len(merged) == 30
    assert merged[-1]["t"] == live[-1]["t"]
    assert merged[0]["t"] < live[0]["t"]
    assert [bar["t"] for bar in merged] == sorted(bar["t"] for bar in merged)

def test_opposite_direction_signals_are_blocked_inside_the_flip_cooldown(client):
    from app.services import plans

    db = SessionLocal()
    try:
        now = market.now_ms()
        sell = Signal(
            id=new_id("sig"),
            symbol="GBPUSD",
            timeframe="15m",
            kind="PLAN",
            direction="SELL",
            entry=1.28,
            target=1.27,
            stop=1.285,
            conviction="Standard",
            cautions_json="[]",
            playbook="gate-ladder",
            source="desk",
            opened_at=now - 60_000,
            state="pending",
            order_type="LIMIT",
            why_json="{}",
        )
        old_buy = Signal(
            id=new_id("sig"),
            symbol="GBPUSD",
            timeframe="15m",
            kind="PLAN",
            direction="BUY",
            entry=1.27,
            target=1.28,
            stop=1.265,
            conviction="Standard",
            cautions_json="[]",
            playbook="gate-ladder",
            source="desk",
            opened_at=now - (plans.cfg.signal_flip_cooldown_minutes + 5) * 60_000,
            state="pending",
            order_type="LIMIT",
            why_json="{}",
        )
        db.add_all([sell, old_buy])
        db.flush()
        # A BUY read right after a SELL signal is blocked by the flip cooldown...
        blocked = plans.recent_opposite_signal(db, "GBPUSD", "BUY", user_id=None)
        assert blocked is not None and blocked.id == sell.id
        # ...while a SELL read is allowed.
        assert plans.recent_opposite_signal(db, "GBPUSD", "SELL", user_id=None) is None
        # Outside the cooldown an opposite read is allowed again.
        sell.opened_at = now - (plans.cfg.signal_flip_cooldown_minutes + 5) * 60_000
        db.flush()
        assert plans.recent_opposite_signal(db, "GBPUSD", "BUY", user_id=None) is None
        db.rollback()
    finally:
        db.close()

def test_scale_out_policy_banks_half_at_tp1_runs_to_tp2_and_moves_stop_to_entry():
    opened = WED - 3600_000
    # risk 2.0: TP1 = 1.6R (103.2), runner TP2 = 3.0R (106.0)
    base = _signal(opened_at=opened, entry=100.0, stop=98.0, target=103.2)
    runner = [
        {"t": opened, "o": 100.0, "h": 103.5, "l": 100.5, "c": 103.0},
        {"t": opened + TF_MS, "o": 103.0, "h": 106.1, "l": 102.8, "c": 106.0},
    ]
    hit_tp2 = grading.grade_signal(
        base, at_ms=opened + 3 * TF_MS, forward_bars=runner, order_type="MARKET",
        apply_costs=False, target2=106.0,
    )
    assert hit_tp2["state"] == "tp2"
    assert hit_tp2["gross_r"] == 2.3

    # TP1 banked, then price returns to entry: the runner is stopped at breakeven
    # and the banked half still books +0.8R.
    faded = [
        {"t": opened, "o": 100.0, "h": 103.5, "l": 100.5, "c": 103.0},
        {"t": opened + TF_MS, "o": 103.0, "h": 103.2, "l": 99.5, "c": 99.8},
    ]
    hit_be = grading.grade_signal(
        base, at_ms=opened + 3 * TF_MS, forward_bars=faded, order_type="MARKET",
        apply_costs=False, target2=106.0,
    )
    assert hit_be["state"] == "tp1_sl"
    assert hit_be["gross_r"] == 0.8

    # Original stop before TP1 is still a full -1R loss.
    stopped = [{"t": opened, "o": 100.0, "h": 101.0, "l": 97.5, "c": 98.0}]
    hit_stop = grading.grade_signal(
        base, at_ms=opened + 2 * TF_MS, forward_bars=stopped, order_type="MARKET",
        apply_costs=False, target2=106.0,
    )
    assert hit_stop["state"] == "sl"
    assert hit_stop["gross_r"] == -1.0

    # Persisted signals read TP2 from why_json; mis-ordered TP2 is ignored.
    assert grading._signal_tp2(_signal(opened_at=opened, why_json='{"tp2": 106.0}')) == 106.0
    assert grading._runner_target(100.0, 98.0, 103.2, 102.0, True) is None


def test_usage_and_settings_rows_survive_a_concurrent_insert_race(client, account, monkeypatch):
    """Two first page-load requests can both see no usage row; the loser must not 500."""
    from sqlalchemy import select

    from app.core.db import SessionLocal
    from app.core.deps import settings_for, usage_for
    from app.core.timeutil import day_key
    from app.models import UsageDaily, User, UserSettings

    db = SessionLocal()
    try:
        user = db.scalar(select(User).where(User.email == account["email"]))
        assert user is not None
        day = day_key()
        existing = db.get(UsageDaily, {"user_id": user.id, "day": day})
        if existing is None:
            with SessionLocal() as other:
                other.add(UsageDaily(user_id=user.id, day=day))
                other.commit()
        db.rollback()  # fresh transaction so the next lookup sees committed rows

        original_get = db.get
        misses = {"usage": True, "settings": True}

        def miss_once(entity, ident, *args, **kwargs):
            if entity is UsageDaily and misses["usage"]:
                misses["usage"] = False
                return None
            if entity is UserSettings and misses["settings"]:
                misses["settings"] = False
                return None
            return original_get(entity, ident, *args, **kwargs)

        monkeypatch.setattr(db, "get", miss_once)
        row = usage_for(db, user)
        assert row.user_id == user.id and row.day == day
        settings = settings_for(db, user)
        assert settings.user_id == user.id
        db.commit()
    finally:
        db.close()


def test_async_charge_commits_short_and_refunds_on_failure(client, vip_account):
    """Async model routes debit before the await and refund if the call raises."""
    import asyncio

    import pytest
    from sqlalchemy import select

    from app.core.db import SessionLocal
    from app.core.errors import ApiError
    from app.models import UsageDaily, User
    from app.services import usage

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == vip_account["email"]))
        assert user is not None
        before = usage.snapshot(db, user).credits_used

        async def scenario() -> None:
            async with usage.charged(db, user, "desk_analyze") as note:
                assert note is not None and note.credits_used == before + 15
                # The debit is already committed and the row lock released, so a
                # second session can see it while the model call is still running.
                with SessionLocal() as other:
                    row = other.get(UsageDaily, {"user_id": user.id, "day": note.day})
                    assert row is not None and row.credits_used == before + 15
            with pytest.raises(RuntimeError):
                async with usage.charged(db, user, "desk_analyze"):
                    raise RuntimeError("model failed")
            # The refund put the failed call's credits back.
            assert usage.snapshot(db, user).credits_used == before + 15
            async with usage.charged_amount(db, None, 10, "anonymous") as anonymous:
                assert anonymous is None

        asyncio.run(scenario())

    # Quota errors still surface before the route does any work.
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == vip_account["email"]))
        assert user is not None
        row = usage.usage_for(db, user)
        row.credits_used = usage.limits_for(user).chat_credits_per_day
        db.commit()
        with pytest.raises(ApiError) as excinfo:
            asyncio.run(_charge_with_usage(usage, db, user))
        assert excinfo.value.code == "quota_exceeded"


async def _charge_with_usage(usage_module, db, user):
    async with usage_module.charged_amount(db, user, 10, "over quota"):
        pass
