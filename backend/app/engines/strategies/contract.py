"""The engine ↔ strategy contract, made enforceable.

The catalogue names a **detector** for every runnable strategy, and that detector is
an engine id from ``app.engines``. Until now the link was a convention: nothing
failed when a strategy pointed at an engine that no longer existed, or when a
registered engine had no directional adapter. A catalogue that silently drifts away
from the engine library is worse than a smaller catalogue, because every row still
*looks* runnable.

This module turns the link into a fact that can be asserted:

* :func:`detector_engines` — the registered engines that are detectors (everything
  except the declared context-only ones, such as plan validation).
* :func:`adapters` — the directional adapter each engine has in ``detection``.
* :func:`gaps` — every way the link can be broken, computed, never assumed.
* :func:`summary` — the report the coverage endpoint publishes.
* :func:`ensure_contract` — raises with the exact list of gaps; tests call it, so a
  broken link cannot be merged.

Nothing here guesses: an engine with no adapter is reported as a gap, not assigned a
default direction.
"""

from __future__ import annotations

from typing import Any

from app.engines.bootstrap import ENGINE_REGISTRY
from app.engines.strategies.catalog import StrategyDef, all_strategies
from app.engines.strategies.detection import EXTRACTORS

#: Engines that validate or describe but never propose a side. They are part of the
#: engine library and are consumed by the desk, but they are not detectors, so they
#: are excluded from "every detector has an adapter" instead of being given a fake one.
CONTEXT_ONLY_ENGINES: frozenset[str] = frozenset({"risk.plan_validation"})

#: Statuses that mean "this row can actually run through its detector".
RUNNABLE_STATUSES: frozenset[str] = frozenset({"IMPLEMENTED", "PARTIALLY_IMPLEMENTED"})

#: Data that comes from candles. A strategy needing anything else is a *context*
#: read (calendar, sentiment, macro series, derivatives) and cannot have a detector.
CANDLE_DATA: frozenset[str] = frozenset({"ohlcv", "candles", "price"})


def is_context(item: StrategyDef) -> bool:
    """A read of external data, not a candle detector: it cannot be adapted."""
    return not item.detector and bool(set(item.data_required) - CANDLE_DATA)


def registry_engines() -> tuple[str, ...]:
    """Every engine id the library registers, sorted."""
    return tuple(sorted(ENGINE_REGISTRY.ids()))


def detector_engines() -> tuple[str, ...]:
    """Registered engines that are expected to detect something."""
    return tuple(sorted(set(registry_engines()) - CONTEXT_ONLY_ENGINES))


def adapters() -> dict[str, Any]:
    """The directional adapter installed for each engine id."""
    return dict(EXTRACTORS)


def detector_strategies(engine_id: str) -> list[str]:
    """Every catalogue strategy whose detector is ``engine_id``."""
    return sorted(item.id for item in all_strategies() if item.detector == engine_id)


def by_engine() -> dict[str, dict[str, Any]]:
    """The contract, per engine: does it have an adapter, and who uses it."""
    found = adapters()
    out: dict[str, dict[str, Any]] = {}
    for engine_id in registry_engines():
        strategies = detector_strategies(engine_id)
        out[engine_id] = {
            "adapter": engine_id in found,
            "context_only": engine_id in CONTEXT_ONLY_ENGINES,
            "strategies": strategies,
            "strategy_count": len(strategies),
        }
    return out


def gaps() -> dict[str, list[str]]:
    """Every broken link, computed from the registry and the catalogue."""
    registered = set(registry_engines())
    used = {item.detector for item in all_strategies() if item.detector}
    found = set(adapters())
    return {
        # A strategy points at an engine that is not registered (renamed or removed).
        "unknown_detectors": sorted(used - registered),
        # A detector engine has no directional adapter, so it could never report.
        "missing_adapters": sorted(set(detector_engines()) - found),
        # An adapter exists for something that is not an engine at all.
        "orphan_adapters": sorted(found - registered),
        # A detector engine that no strategy uses — either the catalogue is missing a
        # row, or the engine should not be a detector.
        "unused_engines": sorted(set(detector_engines()) - used),
        # A runnable candle strategy without a detector: it claims to run and cannot.
        # Context reads (calendar, sentiment, macro feeds) are excluded on purpose:
        # they are consumed by the fundamental agent, not by a candle detector.
        "runnable_without_detector": sorted(
            item.id
            for item in all_strategies()
            if item.status in RUNNABLE_STATUSES and not item.detector and not is_context(item)
        ),
        # A detector on a strategy that is declared non-runnable: it will never run.
        "detector_on_non_runnable": sorted(
            item.id for item in all_strategies() if item.detector and item.status not in RUNNABLE_STATUSES
        ),
    }


def blocking_gaps() -> dict[str, list[str]]:
    """The gaps that make a row lie about being runnable.

    ``unused_engines`` is reported but does not block: an engine may exist before a
    strategy is written for it, and that is visible in the coverage report rather
    than hidden.
    """
    return {key: value for key, value in gaps().items() if key != "unused_engines" and value}


def summary() -> dict[str, Any]:
    """The contract as a payload: counts, per-engine table and every gap."""
    strategies = all_strategies()
    runnable = [item for item in strategies if item.status in RUNNABLE_STATUSES]
    broken = blocking_gaps()
    return {
        "ok": not broken,
        "engines": len(registry_engines()),
        "detector_engines": len(detector_engines()),
        "context_only_engines": sorted(CONTEXT_ONLY_ENGINES),
        "adapters": len(adapters()),
        "strategies": len(strategies),
        "runnable_strategies": len(runnable),
        "detector_backed": sum(1 for item in strategies if item.detector),
        "context_strategies": sorted(item.id for item in strategies if is_context(item)),
        "runnable_with_detector": sum(1 for item in runnable if item.detector),
        "gaps": gaps(),
        "blocking_gaps": broken,
        "by_engine": by_engine(),
    }


def ensure_contract() -> None:
    """Raise with the exact broken links. Tests call this; a broken link cannot merge."""
    broken = blocking_gaps()
    if broken:
        detail = "; ".join(f"{key}: {', '.join(values)}" for key, values in broken.items())
        raise AssertionError(f"engine↔strategy contract is broken — {detail}")
