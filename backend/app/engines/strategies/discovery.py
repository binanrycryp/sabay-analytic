"""Discovery — run the detectors once per snapshot and speak Evidence.

This is the bridge between the analytical engines and the strategy layer:

    snapshot ──► detection.scan()  ──► StrategyResult[]  ──► Evidence[]

Each catalogued strategy becomes an :class:`~app.engines.strategies.evidence.Evidence`
record with the shared contract fields. Detector failures are isolated: one engine
raising cannot remove another engine's evidence, and the failure is reported as an
``ERROR`` evidence record rather than disappearing.

No new calculation happens here. The numbers come from the engines; this module
only classifies and labels them.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeout
from dataclasses import dataclass, field
from typing import Any

from app.engines.strategies.catalog import get_strategy
from app.engines.strategies.confluence import family_view
from app.engines.strategies.detection import ScanResult, StrategyResult, default_runner, scan
from app.engines.strategies.evidence import Evidence, EvidenceStatus, MarketSnapshot
from app.engines.strategies.families import family_for_strategy
from app.engines.strategies.retrieval import Retrieval, retrieve

VERSION = "1.0.0"

#: A hung detector is abandoned, not waited on. Threads are reused across cycles,
#: so this does not spawn a thread per engine per request.
_DETECTORS = ThreadPoolExecutor(max_workers=8, thread_name_prefix="strategy-detector")

#: Ceiling for one engine call. Engines are pure numpy on <=1000 bars and finish in
#: single-digit milliseconds; anything near this ceiling is pathological.
PER_DETECTOR_SECONDS = 5.0

#: Ceiling for the whole detector sweep.
DISCOVERY_BUDGET_SECONDS = 20.0


def _guarded_runner(base: Callable[[str, dict[str, Any]], Any], seconds: float, context: dict[str, Any]):
    """Wrap a runner so a single engine cannot exceed ``seconds``.

    Python cannot kill a thread, so a timed-out engine keeps running in the
    background and its result is discarded. That trade is deliberate: a leaked
    thread is better than a request that never returns. The engine's failure is
    recorded as ``ERROR`` evidence, never as silence.
    """

    def run(engine_id: str, ctx: dict[str, Any]) -> Any:
        future = _DETECTORS.submit(base, engine_id, ctx)
        try:
            return future.result(timeout=seconds)
        except FuturesTimeout as exc:
            raise TimeoutError(
                f"detector {engine_id} exceeded {seconds:.1f}s and was abandoned"
            ) from exc

    return run


#: detection status -> evidence status. Explicit map, so a new detector status
#: cannot be silently treated as confirmation.
_STATUS_MAP: dict[str, EvidenceStatus] = {
    "CONFIRMED": "OK",
    "DETECTED": "OK",
    "DEVELOPING": "PARTIAL",
    "INVALIDATED": "OK",  # a real observation: the setup failed
    "NO_SETUP": "OK",  # a real observation: nothing found
    "NOT_APPLICABLE": "UNAVAILABLE",
    "INSUFFICIENT_DATA": "INSUFFICIENT_DATA",
}


@dataclass(slots=True)
class DiscoveryResult:
    snapshot: MarketSnapshot
    evidence: list[Evidence] = field(default_factory=list)
    results: list[StrategyResult] = field(default_factory=list)
    retrieval: Retrieval | None = None
    failures: list[dict[str, Any]] = field(default_factory=list)
    scan_meta: dict[str, Any] = field(default_factory=dict)

    def findings(self) -> list[Any]:
        return [r.finding for r in self.results if r.finding is not None]

    def by_family(self, regime: Any = None) -> list[dict[str, Any]]:
        return family_view(self.findings(), regime)

    def to_dict(self) -> dict[str, Any]:
        return {
            "snapshot": self.snapshot.to_dict(),
            "evidence_count": len(self.evidence),
            "failures": self.failures,
            "scan": self.scan_meta,
            "retrieval": self.retrieval.to_dict() if self.retrieval else None,
        }


def _to_evidence(result: StrategyResult, timeframe: str) -> Evidence:
    definition = get_strategy(result.strategy_id)
    family = family_for_strategy(result.strategy_id)
    status = _STATUS_MAP.get(result.status, "ERROR")

    # A finding is only confirmation when the detector actually published a side.
    bias = result.direction if result.direction in {"BULLISH", "BEARISH"} else (
        "NEUTRAL" if result.direction == "NEUTRAL" else "NONE"
    )
    if result.status in {"NOT_APPLICABLE", "INSUFFICIENT_DATA"}:
        bias = "NONE"

    invalidations: list[str] = []
    if definition is not None and definition.invalidation:
        invalidations.append(definition.invalidation)

    return Evidence(
        component_id=result.strategy_id,
        component_type="strategy",
        version=(definition.version if definition else VERSION),
        status=status,
        bias=bias,  # type: ignore[arg-type]
        timeframe=timeframe,
        statement=result.evidence[0] if result.evidence else (result.note or result.name),
        confidence=result.confidence if result.confidence > 0 else None,
        invalidations=invalidations,
        data_dependencies=list(definition.data_required) if definition else ["ohlcv"],
        values={"levels": result.levels, "concepts": result.concepts},
        diagnostics={
            "detector": result.detector,
            "family_id": family.id if family else None,
            "detection_status": result.status,
            "data_quality": result.data_quality,
            "note": result.note,
        },
    )


def discover(
    snapshot: MarketSnapshot,
    *,
    family_ids: list[str] | None = None,
    strategy_ids: list[str] | None = None,
    run: Callable[[str, dict[str, Any]], Any] | None = None,
    per_detector_seconds: float = PER_DETECTOR_SECONDS,
    budget_seconds: float = DISCOVERY_BUDGET_SECONDS,
) -> DiscoveryResult:
    """Run every applicable detector for this snapshot exactly once."""
    retrieval = retrieve(snapshot, family_ids=family_ids, strategy_ids=strategy_ids)
    executable_ids = [item.strategy.id for item in retrieval.executable]

    outcome = DiscoveryResult(snapshot=snapshot, retrieval=retrieval)

    if not executable_ids:
        outcome.scan_meta = {"reason": "no executable strategy applies to this snapshot"}
        return outcome

    started = time.monotonic()
    base_runner = run or default_runner
    guarded = _guarded_runner(base_runner, per_detector_seconds, snapshot.context())
    try:
        scan_result: ScanResult = scan(
            snapshot.context(),
            run=guarded,
            asset_class=snapshot.asset_class,
            strategy_ids=executable_ids,
            deadline=started + budget_seconds,
        )
    except Exception as exc:  # pragma: no cover - defensive: scan has its own guards
        outcome.failures.append({"scope": "scan", "error": f"{type(exc).__name__}: {exc}"})
        outcome.scan_meta = {"reason": "scan failed"}
        return outcome

    outcome.results = scan_result.results
    outcome.evidence = [_to_evidence(r, snapshot.timeframe) for r in scan_result.results]
    outcome.failures = [
        {"strategy_id": item.strategy_id, "status": item.status, "note": item.note}
        for item in scan_result.results
        if item.status == "INSUFFICIENT_DATA"
    ]
    outcome.scan_meta = {
        "detectors_run": scan_result.detectors_run,
        "detectors_failed": scan_result.detectors_failed,
        "strategies_evaluated": len(scan_result.results),
        "timed_out": scan_result.timed_out,
        "skipped_after_deadline": scan_result.skipped_after_deadline,
        "elapsed_ms": round((time.monotonic() - started) * 1000, 1),
        "counts": {k: len(v) for k, v in scan_result.by_status().items()},
    }
    return outcome
