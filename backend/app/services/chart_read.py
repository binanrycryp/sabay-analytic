"""Read one chart screenshot: image -> candles -> six agents -> one level.

This is the whole analyzer flow in one place so it can be driven two ways: a single
request (the compatibility endpoint) and a job (what the page uses, because a
vision read plus six agents plus a higher-timeframe check takes far longer than a
web request should hold open).

Progress is reported through a callback, so the page shows the step that is
actually running instead of an animated guess.
"""

from __future__ import annotations

import hashlib
import time
from collections.abc import Callable
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import settings as cfg
from app.core.timeutil import floor_candle, now_ms
from app.engines.llm.providers import router_from_env
from app.engines.llm.vision import read_candles
from app.models import User
from app.services import (
    analysis,
    agent_history,
    candidates as candidate_engine,
    counter as counter_engine,
    engine,
    intel,
    market,
    plans,
    six_agents,
    snapshot as snap_mod,
    usage,
)
from app.services import desk_llm as desk_llm_service

#: The vision router. A screenshot read is slow (40-95 s measured), so it gets its
#: own timeout instead of the shared 60 s one.
chart_router = router_from_env(timeout=180.0)

#: image digest -> (timestamp, reading). In memory only; the image is never stored.
_VISION_CACHE: dict[str, tuple[float, Any]] = {}

Progress = Callable[[str, str, dict[str, Any] | None], None]

#: The step list the page renders. Order matters: it is the progress bar.
STEPS: tuple[tuple[str, str], ...] = (
    ("upload", "Screenshot received"),
    ("vision", "Vision model reads the chart"),
    ("candles", "Candles transcribed"),
    ("agents", "Six agents analyse"),
    ("htf", "Higher timeframe confirms"),
    ("signal", "Signal built and gated"),
    ("verdict", "Verdict"),
)

#: Closed bars a series needs before the strategy battery can compute anything.
#: A picture supplies about 24; the rest comes from the feed behind it.
MIN_SERIES_BARS = 90

#: The next higher timeframe the desk actually carries.
HIGHER: dict[str, str] = {
    "1m": "5m",
    "5m": "15m",
    "15m": "1h",
    "30m": "1h",
    "1h": "4h",
    "4h": "1d",
    "1d": "1d",
}


def _noop(_key: str, _label: str, _detail: dict[str, Any] | None = None) -> None:
    return None


ASSET_CLASS_BY_PREFIX: dict[str, str] = {
    "XAU": "metals",
    "XAG": "metals",
    "BTC": "crypto",
    "ETH": "crypto",
    "USO": "commodities",
    "NAS": "indices",
    "SPX": "indices",
}


def asset_class_for(symbol: str) -> str:
    """Which fundamental lens this instrument is actually read through."""
    if symbol.endswith("USDT"):
        return "crypto"
    return ASSET_CLASS_BY_PREFIX.get(symbol[:3], "forex")


def atr_of(bars: tuple | list) -> float | None:
    """ATR from the same closed bars the read is measured against."""
    rows = [dict(bar) for bar in bars]
    if len(rows) < 20:
        return None
    return analysis._atr(rows[-40:]) or None


def sections_from(*, outcome: Any, htf: dict[str, Any], vision_cross: Any) -> dict[str, Any]:
    """The engine output, grouped the way the analyzer page reads it.

    Nothing is re-derived: the six-agent technical report already ran the engines,
    so its sections are surfaced instead of being collapsed into one summary line.
    """
    technical = getattr(outcome, "technical", None) if outcome is not None else None

    def rows(name: str) -> list[str]:
        value = getattr(technical, name, None) if technical is not None else None
        return [str(item) for item in (value or [])][:8]

    return {
        "technical": {
            "trend": getattr(technical, "trend", "") if technical is not None else "",
            "momentum": getattr(technical, "momentum", "") if technical is not None else "",
            "volatility": getattr(technical, "volatility", "") if technical is not None else "",
            "indicators": rows("indicators"),
        },
        "structure": rows("structure"),
        "ict": rows("ict"),
        "smc": rows("smc"),
        "snr": rows("levels"),
        "liquidity": rows("liquidity"),
        "price_action": rows("price_action"),
        "mtf": {
            "timeframe": htf.get("timeframe"),
            "bias": htf.get("bias"),
            "agreement": htf.get("agreement"),
            "summary": htf.get("summary"),
        },
        "vision": vision_cross.as_payload() if vision_cross is not None else None,
        "strategies_detected": [
            str(getattr(item, "name", item))
            for item in (getattr(technical, "strategies", None) or [])
            if str(getattr(item, "status", "")) in {"DETECTED", "CONFIRMED"}
        ][:10],
    }


def engine_checks_zone(symbol: str, timeframe: str, bars: tuple) -> dict[str, Any] | None:
    """The structure a limit may rest on: the nearest unfilled FVG below/above price.

    The zone is read from the same closed bars the read is measured against. If the
    engine refuses or the series is too short, the answer is ``None`` — a limit with
    no structure behind it would be an invented price.
    """
    try:
        from app.engines.analyzers.ict import ICTEngine
        from app.engines.config import IndicatorConfig
        from app.engines.schemas import Candle, MarketData

        if len(bars) < 40:
            return None
        candles = [
            Candle(
                open_time=datetime.fromtimestamp(bar["t"] / 1000, tz=UTC),
                open=float(bar["o"]),
                high=float(bar["h"]),
                low=float(bar["l"]),
                close=float(bar["c"]),
                volume=float(bar.get("v") or 0.0),
            )
            for bar in bars
        ]
        info = market.symbol_info(symbol)
        data = MarketData(
            symbol=info.id,
            asset_class="metals",
            timeframe=timeframe,
            candles=candles,
            digits=info.digits,
        )
        result = ICTEngine().run(data, config=IndicatorConfig())
        zones = (result.results.get("fvg") or {}).get("active") or []
        if not zones:
            return None
        price = float(bars[-1]["c"])
        nearest = None
        for zone in zones:
            low, high = zone.get("zone_low"), zone.get("zone_high")
            if not isinstance(low, (int, float)) or not isinstance(high, (int, float)):
                continue
            # A long rests on the near edge of a zone below price; a short above it.
            level = high if high < price else low if low > price else None
            if level is None:
                continue
            distance = abs(level - price)
            if nearest is None or distance < nearest[0]:
                nearest = (distance, level, zone.get("kind"))
        if nearest is None:
            return None
        return {"zone": {"kind": nearest[2] or "fvg", "level": float(nearest[1])}, "source": "ict.liquidity"}
    except Exception:
        return None


def higher_timeframe(timeframe: str) -> str:
    return HIGHER.get(timeframe, timeframe)


def _htf_block(symbol: str, timeframe: str, chart_timeframe: str) -> dict[str, Any]:
    """Does the higher timeframe agree with this one? Measured, never assumed.

    ``timeframe`` is already the higher one; ``chart_timeframe`` is the timeframe
    the picture was read on, used only to explain why there is nothing above it.
    """
    htf = timeframe
    if htf == chart_timeframe:
        return {
            "available": False,
            "timeframe": htf,
            "reason": f"{chart_timeframe} is the highest timeframe this desk carries.",
        }
    try:
        report, card = six_agents.technical_agent(symbol, htf)
    except Exception as exc:  # a refused HTF read is reported, not filled in
        return {
            "available": False,
            "timeframe": htf,
            "reason": f"the {htf} read failed ({type(exc).__name__}).",
        }
    direction = "NEUTRAL"
    if report.agent.direction == "BULLISH":
        direction = "BUY"
    elif report.agent.direction == "BEARISH":
        direction = "SELL"
    return {
        "available": report.agent.status == "ok",
        "timeframe": htf,
        "bias": report.agent.direction,
        "decision": direction,
        "trend": report.trend,
        "momentum": report.momentum,
        "confidence": report.agent.confidence,
        "summary": report.agent.summary,
        "engine_direction": card.direction if card else None,
        "key_level": (
            {"support": round(card.stop, 6), "resistance": round(card.tp1, 6)} if card and not card.refused else None
        ),
        "status": report.agent.status,
        "reason": None if report.agent.status == "ok" else "the higher timeframe series was not readable.",
    }


def _agreement(signal_direction: str | None, htf: dict[str, Any]) -> str:
    """How the higher timeframe sits against the read: agreed or not."""
    if not htf.get("available") or signal_direction not in {"BUY", "SELL"}:
        return "unknown"
    if htf.get("decision") == signal_direction:
        return "confirms"
    if htf.get("decision") in {"BUY", "SELL"}:
        return "conflicts"
    return "neutral"


async def run(
    db: Session,
    user: User,
    *,
    image_base64: str | None,
    image_mime: str | None,
    platform: str,
    symbol: str,
    timeframe: str,
    risk: str = "Medium",
    progress: Progress | None = None,
    router: Any = None,
) -> dict[str, Any]:
    """Analyse one screenshot. Returns the same payload the analyzer page reads."""
    report = progress or _noop
    router = chart_router if router is None else router
    # The image may correct these; the audit still needs to know what was asked for.
    requested_symbol = symbol
    requested_timeframe = timeframe

    report("upload", "Screenshot received", {"symbol": symbol, "timeframe": timeframe})

    image_block: dict[str, Any] = {"read": False, "reason": "no image was sent"}
    stages: list[dict[str, object]] = []

    # ── one snapshot, cited by everything below ──────────────────────────
    # The live series a read is allowed to look at: closed bars only, with a
    # fingerprint and a data-quality verdict. Both the image cross-check and the
    # engine read below are measured against this object, not against each other.
    live_snapshot = snap_mod.snapshot(symbol, timeframe)
    quality = snap_mod.data_quality(live_snapshot)
    evidence = snap_mod.registry_for(live_snapshot)
    # The quality verdict travels in the payload rather than the stage list: the
    # stage order is a contract the analyzer page and its tests already depend on,
    # and a progress rail that starts with a data check would renumber every step.

    image_bars: list[dict[str, Any]] = []
    vision_cache_hit = False

    if image_base64 and image_mime:
        digest = hashlib.sha1(f"{id(router)}:{image_base64}".encode()).hexdigest()
        cached_entry = _VISION_CACHE.get(digest)
        vision_cache_hit = cached_entry is not None and time.time() - cached_entry[0] < 900
        report("vision", "Vision model reads the chart", {"cached": vision_cache_hit})
        if vision_cache_hit and cached_entry is not None:
            vision = cached_entry[1]
        else:
            vision = (
                None
                if router is None
                else await read_candles(
                    router,
                    f"data:{image_mime};base64,{image_base64}",
                    platform=platform,
                    hint_symbol=symbol,
                    hint_timeframe=timeframe,
                )
            )
            if vision is not None:
                _VISION_CACHE[digest] = (time.time(), vision)

        if vision is None:
            stages.append({"name": "Image read", "status": "unavailable"})
            image_block = {
                "read": False,
                "reason": (
                    "No vision-capable model answered. Pick the symbol and timeframe yourself; "
                    "the card below is the engine reading live bars, not the picture."
                ),
            }
        else:
            reading = vision.reading
            label = vision.provider or "vision model"
            stages.append({"name": f"Image read ({label}{', cached' if vision_cache_hit else ''})", "status": "done"})
            from_image = False
            if reading.symbol and reading.symbol in market.SYMBOLS:
                symbol = reading.symbol
                from_image = True
            if reading.timeframe and reading.timeframe in market.TIMEFRAMES:
                timeframe = reading.timeframe
                from_image = True
            step = market.TIMEFRAME_MINUTES.get(timeframe, 15) * 60_000
            end = floor_candle(now_ms(), timeframe)
            image_bars = [
                {
                    "t": end - (len(vision.candles) - 1 - index) * step,
                    "o": candle["o"],
                    "h": candle["h"],
                    "l": candle["l"],
                    "c": candle["c"],
                    "v": 0.0,
                }
                for index, candle in enumerate(vision.candles)
            ]
            evidence.add(
                "observed",
                "vision",
                f"screenshot transcribed to {len(image_bars)} candles",
                value={"candles": len(image_bars), "provider": vision.provider},
                refs=("image",),
            )
            evidence.add(
                "inferred",
                "vision",
                f"model bias on the picture is {reading.bias}",
                value=reading.bias,
                refs=("image",),
            )
            image_block = {
                "read": True,
                "provider": vision.provider,
                "model": vision.model,
                "latency_ms": vision.latency_ms,
                "reading": reading.model_dump(),
                "summary": reading.summary(),
                "resolved_from_image": from_image,
                "candles_read": len(image_bars),
                "price_range": {"min": vision.price_min, "max": vision.price_max},
                "source": "transcribed from the screenshot (approximate), not provider data",
            }
            report("candles", "Candles transcribed", {"count": len(image_bars), "provider": vision.provider})

            # A transcription can sit a few percent off the live market. The shape
            # is what the engines read; the level is what the trader trades.
            live_reference = market.quote(symbol, now_ms())

            # ── vision quality audit ─────────────────────────────────────
            # Arithmetic checks on what the model reported: inverted levels, a price
            # outside its own axis, candles that disagree with the quoted price. A
            # model cannot satisfy these by writing more confidently.
            from app.engines.llm.vision_audit import audit_reading, consensus

            tolerance_pct = 0.25 if (live_reference or 0) < 10 else 0.75
            audit = audit_reading(
                reading,
                candles=image_bars,
                live_price=live_reference,
                price_min=vision.price_min,
                price_max=vision.price_max,
                symbol_hint=requested_symbol,
                timeframe_hint=requested_timeframe,
                stale_tolerance_pct=tolerance_pct,
            )

            # A weak read earns one second opinion from a different provider. Two
            # independent reads agreeing is worth more than either model's own
            # confidence number; a disagreement means the image itself was ambiguous.
            if router is not None and (not audit.usable_levels or audit.score < 0.75):
                try:
                    report("vision", "Second vision read (quality check)", None)
                    second = await read_candles(
                        router,
                        f"data:{image_mime};base64,{image_base64}",
                        platform=platform,
                        hint_symbol=requested_symbol,
                        hint_timeframe=requested_timeframe,
                        exclude_providers=(vision.provider or "",),
                    )
                except Exception:
                    second = None
                if second is not None:
                    verdict = consensus(vision, second)
                    image_block["consensus"] = verdict
                    if verdict["agrees"]:
                        audit.checks.append(
                            type(audit.checks[0])(
                                "consensus",
                                "pass",
                                f"a second provider ({second.provider}) reached the same reading",
                            )
                        )
                    else:
                        audit.checks.append(
                            type(audit.checks[0])(
                                "consensus",
                                "warn",
                                "a second provider disagreed on "
                                + (", ".join(verdict["disputed_fields"]) or "the price"),
                            )
                        )

            image_block["quality"] = audit.to_dict()
            if not audit.usable_levels:
                image_block["reading"]["support"] = None
                image_block["reading"]["resistance"] = None
                image_block["levels_ignored"] = (
                    "support/resistance failed the quality audit: "
                    + ", ".join(check.id for check in audit.failures)
                )
            if not audit.usable_series:
                image_bars = []
                image_block["candles_read"] = 0
                image_block["series_ignored"] = (
                    "the transcribed candles failed the quality audit: "
                    + ", ".join(check.id for check in audit.failures)
                )

            image_close = image_bars[-1]["c"] if image_bars else None
            if live_reference and image_close:
                offset = round((image_close - live_reference) / live_reference * 100, 2)
                image_block["raw_offset_pct"] = offset
                image_block["live_price"] = round(live_reference, 6)
                if abs(offset) <= 5.0:
                    shift = live_reference - image_close
                    for bar in image_bars:
                        bar["o"] = round(bar["o"] + shift, 6)
                        bar["h"] = round(bar["h"] + shift, 6)
                        bar["l"] = round(bar["l"] + shift, 6)
                        bar["c"] = round(bar["c"] + shift, 6)
                    image_block["anchored_to_live"] = True
                    image_block["anchor_shift"] = round(shift, 6)
                    image_block["series_offset_pct"] = 0.0
                    if abs(offset) >= 0.3:
                        image_block["accuracy_warning"] = (
                            f"The transcribed candles were {offset:+.2f}% away from the live price "
                            f"({image_close} vs {live_reference}). They were shifted by {shift:+.2f} so the "
                            "levels match the market; the shape, not the absolute prices, is the picture's."
                        )
                else:
                    image_block["series_offset_pct"] = offset
                    image_block["accuracy_warning"] = (
                        f"The transcribed candles are {offset:+.2f}% away from the live price "
                        f"({image_close} vs {live_reference}); that is too far to correct, so the read is "
                        "shown but no levels are quoted from it."
                    )
    else:
        stages.append({"name": "Image read", "status": "skipped"})

    # ── history behind the picture ──────────────────────────────────────
    # A screenshot shows ~24 candles, and a strategy that needs 60 closed bars says
    # "not enough data" on every one of them. The picture supplies the shape of the
    # recent window; the feed supplies the history behind it. Both are at the same
    # price scale (the transcribed part was anchored above) and the block says so.
    image_candles = len(image_bars)
    history_bars = 0
    if image_bars and len(image_bars) < MIN_SERIES_BARS:
        step = market.TIMEFRAME_MINUTES.get(timeframe, 15) * 60_000
        first_t = int(image_bars[0]["t"])
        wanted = MIN_SERIES_BARS - len(image_bars)
        try:
            older = market.candles(symbol, timeframe, wanted + 12, end_ts=first_t - step)
        except Exception:  # a missing history is reported, not filled in
            older = []
        older = [dict(bar) for bar in older if int(bar["t"]) < first_t][-wanted:]
        if older:
            history_bars = len(older)
            image_bars = older + image_bars
            image_block["history_bars"] = history_bars
            image_block["series_note"] = (
                f"{image_candles} candles came from the picture, {history_bars} from the live feed before it."
            )

    # ── six agents ───────────────────────────────────────────────────────
    agent_outcome = None
    if len(image_bars) >= 20:
        report(
            "agents",
            "Six agents analyse the picture",
            {"candles": len(image_bars), "source": "image", "from_picture": image_candles},
        )
        agent_outcome = await six_agents.analyze_six(symbol, timeframe, bars=image_bars, market_entry_only=True)
        tail = f" + {history_bars} feed" if history_bars else ""
        stages.append({"name": f"Six agents ({image_candles} image candles{tail})", "status": "done"})
        image_block["analysis_source"] = "image candles" + (" + feed history" if history_bars else "")
    else:
        if image_bars:
            image_block["candles_ignored"] = (
                f"Only {len(image_bars)} candles were readable; at least 20 are needed to analyse the picture."
            )
            image_bars = []
        report("agents", "Six agents analyse live bars", {"source": "live"})
        agent_outcome = await six_agents.analyze_six(symbol, timeframe, market_entry_only=True)
        stages.append({"name": "Six agents (live bars)", "status": "done"})
        image_block["analysis_source"] = "live bars (the picture could not be transcribed)"

    agents_payload: dict | None = None
    signal_block: dict[str, Any] | None = None
    card_payload: dict
    if agent_outcome is not None:
        final = agent_outcome.final
        card_payload = {
            "symbol": symbol,
            "timeframe": timeframe,
            "kind": "TRADE_NOW" if final.decision in {"BUY", "SELL"} else "REFUSED",
            "direction": "BUY" if final.decision == "BUY" else "SELL" if final.decision == "SELL" else "NO TRADE",
            "entry": final.entry,
            "stop": final.stop,
            "tp1": final.tp1,
            "tp2": final.tp2,
            "rr": final.rr_tp1,
            "confidence": final.confidence,
            "refused": final.decision == "NO_SETUP",
            "refusal_reason": final.no_setup_reason,
            "reasoning": final.technical_summary,
            "source": "six agents on the uploaded chart",
            "strategy": None,
        }
        agents_payload = agent_outcome.model_dump()
        image_block["agrees"] = (
            None
            if not image_block.get("read")
            else (
                final.direction == ("BULLISH" if image_block["reading"]["bias"] == "bullish" else "BEARISH")
                if image_block["reading"]["bias"] != "neutral"
                else None
            )
        )
    else:  # pragma: no cover - analyze_six always returns an outcome
        card, _cached, snap = plans.create_card(db, user, symbol=symbol, timeframe=timeframe, source="chart_analyzer")
        stages.append({"name": "Engine", "status": "done"})
        card_payload = plans.serialize_card(card, snapshot=snap)

    # ── higher timeframe confirmation ────────────────────────────────────
    report("htf", f"Confirming {higher_timeframe(timeframe)}", None)
    htf_timeframe = higher_timeframe(timeframe)
    htf = _htf_block(symbol, htf_timeframe, timeframe)
    stages.append(
        {
            "name": f"Higher timeframe ({htf_timeframe})",
            "status": "done" if htf.get("available") else "unavailable",
        }
    )

    # A screenshot can be old: report its own prices and say when it is stale.
    if image_block.get("read"):
        seen = image_block.get("reading") or {}
        reading_price = seen.get("last_price") if isinstance(seen, dict) else None
        live_price = market.quote(symbol, now_ms())
        difference = None
        if reading_price and live_price:
            difference = round(abs(reading_price - live_price) / live_price * 100, 2)
        tolerance = 0.25 if live_price < 10 else 0.75
        stale = difference is not None and difference > tolerance
        image_block["live_price"] = round(live_price, 6) if live_price else None
        image_block["price_difference_pct"] = difference
        image_block["stale"] = {
            "detected": stale,
            "tolerance_pct": tolerance,
            "message": (
                f"The screenshot is {difference}% away from the live price ({reading_price} vs {live_price})."
                if stale
                else None
            ),
        }

    # ── the desk's own signal, independent of the model ──────────────────
    report("signal", "Building the signal", None)
    offset = image_block.get("series_offset_pct")
    too_far = isinstance(offset, (int, float)) and abs(float(offset)) >= 1.0
    if too_far:
        stages.append({"name": "Desk signal", "status": "withheld"})
    live_now = market.quote(symbol, now_ms())
    if too_far:
        evidence.add(
            "uncertain",
            "vision",
            f"the transcribed series sits {float(offset):+.2f}% from the live price",
            value=offset,
            detail="no level is quoted from a picture that far from the market",
        )
    try:
        plan_card = (
            None
            if too_far
            else engine.analyze(
                symbol=symbol,
                timeframe=timeframe,
                playbook="Auto (AI picks best)",
                risk=risk,
                mode="Intraday",
                candle_ts=int(image_bars[-1]["t"]) if image_bars else floor_candle(now_ms(), timeframe),
                bars=image_bars if image_bars else None,
                bars_source="image" if image_bars else "feed",
            )
        )
        if plan_card is not None and not plan_card.refused and plan_card.direction in {"BUY", "SELL"}:
            risk_distance = abs(plan_card.entry - plan_card.stop)
            signal_block = {
                "direction": plan_card.direction,
                "entry": plan_card.entry,
                "stop": plan_card.stop,
                "tp1": plan_card.tp1,
                "tp2": plan_card.tp2,
                "rr_tp1": round(abs(plan_card.tp1 - plan_card.entry) / risk_distance, 2) if risk_distance else None,
                "rr_tp2": round(abs(plan_card.tp2 - plan_card.entry) / risk_distance, 2) if risk_distance else None,
                "kind": plan_card.kind,
                # Market or limit is a property of the plan, not a preference: when
                # the entry sits on the price the order goes now, when it sits on a
                # pullback it is a limit order and the distance is quoted.
                "order_type": "MARKET" if plan_card.kind == "TRADE_NOW" else "LIMIT",
                "entry_vs_price_pct": (
                    round((plan_card.entry - live_now) / live_now * 100, 4) if live_now else None
                ),
                "source": image_block.get("analysis_source") or ("image candles" if image_bars else "live bars"),
                "factors": {"met": plan_card.factors_met, "total": plan_card.factors_total},
                "reasoning": plan_card.reasoning,
            }
    except Exception as exc:  # the engine refusing is information, not a crash
        stages.append({"name": "Desk signal", "status": f"unavailable ({type(exc).__name__})"})
    if signal_block is not None:
        evidence.add(
            "confirmed",
            "engine.analyze",
            f"{signal_block['direction']} card at {signal_block['entry']}",
            value={
                "entry": signal_block["entry"],
                "stop": signal_block["stop"],
                "tp1": signal_block["tp1"],
                "tp2": signal_block["tp2"],
                "rr_tp1": signal_block["rr_tp1"],
            },
            detail=signal_block["reasoning"][:240] if signal_block.get("reasoning") else None,
        )
    if signal_block is None and not too_far:
        evidence.add("observed", "engine.analyze", "no tradeable setup on this bar")
        stages.append({"name": "Desk signal", "status": "no setup"})
    elif signal_block is not None:
        stages.append({"name": f"Desk signal ({signal_block['source']})", "status": "done"})

    # ── the four candidates, from this setup ────────────────────────────
    # BUY NOW / SELL NOW / BUY LIMIT / SELL LIMIT are all evaluated, and the
    # strongest survivor is published. A limit is only offered when a structure
    # supplies the level — the desk never invents a price to rest an order at.
    candidate_report: dict[str, Any] | None = None
    ict_now = (signal_block or {}).get("factors") or {}
    zone = None
    quality_source = "none"
    if signal_block and signal_block.get("direction") in {"BUY", "SELL"}:
        digits = market.symbol_info(symbol).digits
        atr_now = abs(signal_block["stop"] - signal_block["entry"]) / 1.5
        plan_ict = None
        try:
            plan_ict = engine_checks_zone(symbol, timeframe, live_snapshot.bars)
        except Exception:  # a zone lookup failing must not lose the whole read
            plan_ict = None
        if plan_ict:
            zone = plan_ict.get("zone")
            quality_source = plan_ict.get("source") or "engine"
        if zone is None and image_block.get("reading"):
            reading = image_block["reading"]
            for key in ("support", "resistance"):
                level = reading.get(key)
                if isinstance(level, (int, float)) and level > 0:
                    zone = {"kind": f"chart {key}", "level": float(level)}
                    quality_source = "vision"
                    break
        candidate_report = candidate_engine.evaluate(
            direction=signal_block["direction"],
            price=live_now or signal_block["entry"],
            atr=atr_now,
            digits=digits,
            stop=signal_block["stop"],
            tp1=signal_block["tp1"],
            tp2=signal_block["tp2"],
            zone=zone,
            zone_quality=0.6 if quality_source == "vision" else 1.0,
            range_position=(ict_now or {}).get("range_position"),
        )
        signal_block["signal_type"] = candidate_report.get("signal_type")
        signal_block["candidate_note"] = candidate_report.get("note")
        if candidate_report.get("status") == "SIGNAL" and candidate_report.get("order_type") == "LIMIT":
            # An adopted limit keeps the card's stop and targets and moves only the
            # entry, exactly what the ranking compared.
            signal_block["order_type"] = "LIMIT"
            signal_block["entry"] = candidate_report["entry"]
            risk_distance = abs(signal_block["entry"] - signal_block["stop"])
            signal_block["rr_tp1"] = (
                round(abs(signal_block["tp1"] - signal_block["entry"]) / risk_distance, 2) if risk_distance else None
            )
            signal_block["rr_tp2"] = (
                round(abs(signal_block["tp2"] - signal_block["entry"]) / risk_distance, 2) if risk_distance else None
            )
        evidence.add(
            "inferred",
            "candidates",
            (
                f"{candidate_report.get('signal_type')} chosen from four candidates"
                if candidate_report.get("status") == "SIGNAL"
                else "WAITING FOR VALID ENTRY: no candidate survived"
            ),
            value={
                "status": candidate_report.get("status"),
                "best": (candidate_report.get("best") or {}).get("kind"),
                "evaluated": candidate_report.get("evaluated"),
            },
            detail=candidate_report.get("note"),
        )

    # ── what the model drew vs what the engines measured ─────────────────
    # The offset check catches a bad transcription; this catches a confident drawing
    # of levels that no engine can find anywhere near the quoted price.
    cross_report = None
    if image_block.get("read") and image_block.get("reading"):
        from app.engines.llm.vision_cross import cross_check as _cross_check

        zone_block = None
        try:
            zone_block = engine_checks_zone(symbol, timeframe, tuple(live_snapshot.bars))
        except Exception:
            zone_block = None
        zones = [float(zone_block["zone"]["level"])] if zone_block and zone_block.get("zone") else []
        references = (
            [float(signal_block["stop"]), float(signal_block["tp1"]), float(signal_block["tp2"])]
            if signal_block
            else []
        )
        cross_report = _cross_check(
            reading=image_block["reading"],
            price=live_now,
            atr=atr_of(live_snapshot.bars),
            zones=zones,
            reference_levels=references,
            engine_bias=(signal_block or {}).get("direction"),
        )
        evidence.add(
            "confirmed" if cross_report.agreement == "agrees" else "uncertain",
            "vision.cross",
            f"vision levels cross-checked: {cross_report.corroborated} corroborated (score {cross_report.score})",
            value=cross_report.score,
            detail="; ".join(cross_report.notes[:2]) or None,
        )
        image_block["cross_check"] = cross_report.as_payload()

    # ── the case against the read, and the intel behind it ───────────────
    # Built from evidence the read already recorded, never from a prompt: a counter
    # view that cannot be traced to a row is worse than none.
    htf_state = _agreement((signal_block or {}).get("direction"), htf)

    # ── real providers, and an honest report when one is silent ──────────
    headline_rows: list[dict[str, Any]] = []
    try:
        feed = desk_llm_service.symbol_news(symbol) or {}
        for row in feed.get("items") or []:
            headline_rows.append(
                {
                    "title": row.get("title"),
                    "source": row.get("source"),
                    "url": row.get("url"),
                    "published_at": row.get("published_at") or row.get("ts"),
                    "category": row.get("category") or "economic",
                    "impact": row.get("impact"),
                }
            )
    except Exception:  # a dead headline feed must not cost the read
        feed = None
    try:
        macro_rows = desk_llm_service.macro_context(symbol) or {}
    except Exception:
        macro_rows = {}

    intel_news = intel.news_intel(headline_rows, now=now_ms(), asset=symbol)
    intel_fundamentals = intel.fundamentals(asset_class_for(symbol), macro_rows)
    feeling = macro_rows.get("fear_greed") or {}
    intel_sentiment = intel.sentiment_view(
        fear_greed=feeling.get("value") if feeling.get("available") else None,
    )
    intel.record_on(
        evidence,
        news=intel_news,
        fundamentals_block=intel_fundamentals,
        sentiment=intel_sentiment,
    )
    counter_block = counter_engine.counter_view(
        direction=(signal_block or {}).get("direction") or "NO TRADE",
        evidence=[
            {"label": row.claim.split(" at ")[0], "state": ""} for row in evidence.items if row.kind == "observed"
        ],
        conflicts=list((signal_block or {}).get("conflicts") or []),
        htf_agreement=htf_state,
        market_closed=bool(quality.get("market_closed")),
        news_fresh=intel_news["fresh"],
    )

    htf["agreement"] = _agreement(signal_block["direction"] if signal_block else None, htf)

    history_id: str | None = None
    if agent_outcome is not None:
        history_id = agent_history.from_outcome(
            db,
            agent_outcome,
            symbol=symbol,
            timeframe=timeframe,
            source="chart_analyzer_image" if image_bars else "chart_analyzer_live",
            user_id=user.id,
            card_id=None,
        ).id

    report("verdict", "Verdict", {"decision": agent_outcome.final.decision if agent_outcome else None})
    stages.append({"name": "Verdict", "status": "done"})

    return {
        "stages": stages,
        "snapshot": live_snapshot.as_payload(),
        "data_quality": quality,
        "evidence": evidence.as_payload(),
        "evidence_summary": evidence.summary(),
        "checked": f"{platform} screenshot · {symbol} · {timeframe}",
        "symbol": symbol,
        "timeframe": timeframe,
        "image": image_block,
        "screenshot_stored": False,
        "card": card_payload,
        "signal": signal_block,
        "candidates": candidate_report,
        "counter": counter_block.as_payload(),
        "sections": sections_from(outcome=agent_outcome, htf=htf, vision_cross=cross_report),
        "vision_cross": cross_report.as_payload() if cross_report else None,
        "intel": {
            "news": intel_news,
            "fundamentals": intel_fundamentals,
            "sentiment": intel_sentiment.as_payload(),
        },
        "signal_withheld": (
            f"The transcribed series is {offset:+.2f}% away from the live price, so no entry is quoted "
            "from it. Upload a chart with a readable price axis, or read the live bars."
            if too_far
            else None
        ),
        "htf": htf,
        "agents": agents_payload,
        "history_id": history_id,
        "usage": usage.snapshot(db, user).as_dict() if user is not None else None,
    }


def consume_quota(db: Session, user: User) -> None:
    """Charge the read before the slow work starts, never after it fails."""
    usage.consume_screenshot(db, user)
    usage.consume_analyzer_read(db, user)
    usage.charge_credits(db, user, cfg.credit_analyzer_read, "a chart read")
