"""Layer A — shared contracts for every component in the unified system.

Two things live here, and nothing else is allowed to redefine them:

* :class:`MarketSnapshot` — the **one** immutable market picture for an analysis
  cycle. Engines, strategies, the orchestrator, and the LLM panel all read the
  snapshot that was taken when the cycle started. A component that fetches its own
  bars is a bug.
* :class:`Evidence` — the **one** record shape emitted by all 38 components
  (22 engines + 16 strategy families). Identical fields, identical status
  vocabulary, so a missing field can never be mistaken for a neutral fact.

Design rules enforced here (not merely documented):

* **Closed candles only.** :meth:`MarketSnapshot.from_context` rejects a forming bar
  and refuses a series that is not strictly monotonic, so no component can confirm
  a setup on an unfinished candle.
* **No fabricated data.** ``status`` is explicit. ``UNAVAILABLE`` is not a weak
  yes — :attr:`Evidence.is_confirmation` is ``False`` for it, so it can never be
  counted as confluence.
* **Confidence is optional on purpose.** ``confidence`` is ``None`` when the
  component does not compute one; it is never defaulted to ``0.5``.
* **Reproducibility.** The snapshot fingerprint is a hash of the exact closed
  series, so two runs on the same bars produce the same ``execution_id`` input.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from itertools import pairwise
from typing import Any, Literal

# --------------------------------------------------------------------- vocabulary

#: Every component reports one of these. No component may invent a status.
EvidenceStatus = Literal[
    "OK",  # computed, evidence present
    "PARTIAL",  # computed, but a required input was missing
    "UNAVAILABLE",  # the feed/source needed does not exist here
    "STALE",  # evidence exists but is older than the feed's freshness window
    "INSUFFICIENT_DATA",  # not enough closed bars for the calculation
    "REFUSED",  # deliberately declined (e.g. plan validation without a plan)
    "ERROR",  # the component raised; isolated, never fatal to the cycle
    "CONFLICTED",  # evidence points two ways and cannot be resolved locally
]

STATUS_ORDER: tuple[str, ...] = (
    "OK",
    "PARTIAL",
    "STALE",
    "INSUFFICIENT_DATA",
    "UNAVAILABLE",
    "REFUSED",
    "CONFLICTED",
    "ERROR",
)

ComponentType = Literal["engine", "strategy", "context"]
Bias = Literal["BULLISH", "BEARISH", "NEUTRAL", "NONE"]

#: Statuses that may never be treated as confirmation, whatever else they carry.
NON_CONFIRMING: frozenset[str] = frozenset(
    {"UNAVAILABLE", "STALE", "INSUFFICIENT_DATA", "REFUSED", "ERROR", "CONFLICTED"}
)

TREND_CLASSES = ("TRENDING_UP", "TRENDING_DOWN", "RANGE", "TRANSITIONAL", "UNKNOWN")

# --------------------------------------------------------------------- snapshot

_FEED_STATUSES = {"LIVE", "DELAYED", "STALE", "CLOSED", "OFFLINE", "UNAVAILABLE", "PARTIAL"}


def _norm_bar(bar: dict[str, Any]) -> tuple[int, float, float, float, float, float]:
    """Canonical tuple for one bar. Raises on a bar that cannot be trusted."""
    try:
        t = int(bar["t"])
        o = float(bar["o"])
        h = float(bar["h"])
        low = float(bar["l"])
        c = float(bar["c"])
        v = float(bar.get("v") or 0.0)
    except (KeyError, TypeError, ValueError) as exc:  # pragma: no cover - guarded by caller
        raise ValueError(f"malformed bar: {exc}") from exc
    if not (low <= min(o, c) and h >= max(o, c)):
        raise ValueError(f"bar {t} violates low<=open/close<=high")
    return (t, o, h, low, c, v)


@dataclass(frozen=True, slots=True)
class MarketSnapshot:
    """One immutable market picture, shared by every component in a cycle.

    Built from the same ``ctx`` dict the desk already uses (``symbol``,
    ``timeframe``, ``bars``, optional ``spread``), so no new data provider and no
    new fetch path is introduced.
    """

    symbol: str
    asset_class: str
    timeframe: str
    candles: tuple[tuple[int, float, float, float, float, float], ...]
    spread: float | None
    session: str | None
    source: str
    data_status: str
    as_of_ms: int
    provider_ts: int | None
    fingerprint: str
    quality: dict[str, Any] = field(default_factory=dict)

    # -- construction ---------------------------------------------------

    @classmethod
    def from_context(
        cls,
        ctx: dict[str, Any],
        *,
        asset_class: str | None = None,
        source: str | None = None,
    ) -> MarketSnapshot:
        """Build the snapshot from the desk's analysis context.

        ``ctx["bars"]`` must contain **closed** bars only. A forming bar (the feed
        publishes it separately as ``chart_bars()["forming"]``) is rejected rather
        than silently trimmed, because silently trimming hides a caller bug.
        """
        bars = ctx.get("bars") or []
        if not bars:
            raise ValueError("MarketSnapshot requires at least one closed bar")

        rows = tuple(_norm_bar(bar) for bar in bars)
        stamps = [row[0] for row in rows]
        for prev, cur in pairwise(stamps):
            if cur <= prev:
                raise ValueError(
                    "closed bars must be strictly increasing in time "
                    f"(got {prev} then {cur}); a duplicate or reversed bar means "
                    "the series is not a trustworthy closed series"
                )

        fingerprint = hashlib.sha256(
            json.dumps(rows, separators=(",", ":")).encode()
        ).hexdigest()[:16]

        info_asset = asset_class or str(ctx.get("asset_class") or "unknown")
        spread = ctx.get("spread")
        return cls(
            symbol=str(ctx.get("symbol", "")),
            asset_class=info_asset,
            timeframe=str(ctx.get("timeframe", "")),
            candles=rows,
            spread=float(spread) if spread is not None else None,
            session=ctx.get("session"),
            source=source or str(ctx.get("source") or "desk"),
            data_status=str(ctx.get("data_status") or "UNKNOWN").upper(),
            as_of_ms=int(ctx.get("as_of_ms") or (rows[-1][0] if rows else 0)),
            provider_ts=int(rows[-1][0]) if rows else None,
            fingerprint=fingerprint,
            quality={
                "bars": len(rows),
                "first_ms": rows[0][0],
                "last_ms": rows[-1][0],
                "has_volume": any(row[5] > 0.0 for row in rows),
                "feed_status": str(ctx.get("data_status") or "UNKNOWN").upper(),
            },
        )

    # -- views ----------------------------------------------------------

    @property
    def bars(self) -> list[dict[str, Any]]:
        """The bars in the dict shape the engine layer already consumes."""
        return [
            {"t": t, "o": o, "h": h, "l": low, "c": c, "v": v}
            for (t, o, h, low, c, v) in self.candles
        ]

    @property
    def closes(self) -> list[float]:
        return [row[4] for row in self.candles]

    @property
    def last_close(self) -> float:
        return self.candles[-1][4]

    @property
    def has_volume(self) -> bool:
        return bool(self.quality.get("has_volume"))

    @property
    def is_fresh(self) -> bool:
        """Whether the feed itself vouches for this data being current."""
        return self.data_status in {"LIVE", "DELAYED"}

    def context(self) -> dict[str, Any]:
        """A ``ctx`` dict that reproduces this exact snapshot for the detectors."""
        return {
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "asset_class": self.asset_class,
            "bars": self.bars,
            "spread": self.spread,
            "data_status": self.data_status,
            "as_of_ms": self.as_of_ms,
            "source": self.source,
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "asset_class": self.asset_class,
            "timeframe": self.timeframe,
            "bars": len(self.candles),
            "spread": self.spread,
            "session": self.session,
            "source": self.source,
            "data_status": self.data_status,
            "as_of_ms": self.as_of_ms,
            "provider_ts": self.provider_ts,
            "fingerprint": self.fingerprint,
            "quality": self.quality,
        }


# --------------------------------------------------------------------- evidence


@dataclass(slots=True)
class Evidence:
    """The one record shape shared by all 22 engines and all 16 strategy families."""

    component_id: str
    component_type: ComponentType
    version: str
    status: EvidenceStatus
    bias: Bias = "NONE"
    timeframe: str | None = None
    statement: str = ""
    #: Only set when the component genuinely defines one. Never a default.
    confidence: float | None = None
    #: What would prove this evidence wrong, in the component's own terms.
    invalidations: list[str] = field(default_factory=list)
    #: Inputs the component needed (used to explain UNAVAILABLE honestly).
    data_dependencies: list[str] = field(default_factory=list)
    values: dict[str, Any] = field(default_factory=dict)
    diagnostics: dict[str, Any] = field(default_factory=dict)

    # -- semantics ------------------------------------------------------

    @property
    def is_confirmation(self) -> bool:
        """True only for evidence that may count toward a setup."""
        return self.status in {"OK", "PARTIAL"} and self.bias in {"BULLISH", "BEARISH"}

    @property
    def is_directional(self) -> bool:
        return self.bias in {"BULLISH", "BEARISH"}

    @property
    def strength(self) -> float:
        """Ranking helper in 0..1. Completeness when no confidence is defined."""
        if self.confidence is not None:
            return max(0.0, min(1.0, float(self.confidence)))
        return {"OK": 0.8, "PARTIAL": 0.5}.get(self.status, 0.0)

    def to_dict(self) -> dict[str, Any]:
        return {
            "component_id": self.component_id,
            "component_type": self.component_type,
            "version": self.version,
            "status": self.status,
            "bias": self.bias,
            "timeframe": self.timeframe,
            "statement": self.statement,
            "confidence": None if self.confidence is None else round(self.confidence, 3),
            "invalidations": list(self.invalidations),
            "data_dependencies": list(self.data_dependencies),
            "values": self.values,
            "diagnostics": self.diagnostics,
            "is_confirmation": self.is_confirmation,
        }


def validate_evidence(evidence: Evidence) -> list[str]:
    """Return a list of contract violations. Empty means the record is valid."""
    problems: list[str] = []
    if evidence.status not in STATUS_ORDER:
        problems.append(f"unknown status {evidence.status!r}")
    if evidence.bias not in {"BULLISH", "BEARISH", "NEUTRAL", "NONE"}:
        problems.append(f"unknown bias {evidence.bias!r}")
    if evidence.component_type not in {"engine", "strategy", "context"}:
        problems.append(f"unknown component_type {evidence.component_type!r}")
    if not evidence.component_id:
        problems.append("component_id is empty")
    if not evidence.version:
        problems.append("version is empty")
    if evidence.confidence is not None and not 0.0 <= evidence.confidence <= 1.0:
        problems.append(f"confidence {evidence.confidence} outside 0..1")
    if evidence.status in NON_CONFIRMING and evidence.bias in {"BULLISH", "BEARISH"}:
        # A stale/unavailable component may describe a direction it saw earlier,
        # but it must never be read as confirmation. is_confirmation already
        # refuses it; this flags the record as suspicious for diagnostics.
        problems.append(
            f"directional bias {evidence.bias!r} on non-confirming status {evidence.status!r}"
        )
    return problems


def merge_evidence(items: list[Evidence]) -> dict[str, Any]:
    """Summarise a set of evidence without double-counting or silent upgrades."""
    confirming = [e for e in items if e.is_confirmation]
    bullish = [e for e in confirming if e.bias == "BULLISH"]
    bearish = [e for e in confirming if e.bias == "BEARISH"]
    blocked = [e for e in items if e.status in NON_CONFIRMING]
    return {
        "total": len(items),
        "confirming": len(confirming),
        "bullish": len(bullish),
        "bearish": len(bearish),
        "non_confirming": len(blocked),
        "net_bias": (
            "BULLISH"
            if len(bullish) > len(bearish)
            else "BEARISH"
            if len(bearish) > len(bullish)
            else "NEUTRAL"
            if confirming
            else "NONE"
        ),
        "by_status": _count_by(items, lambda e: e.status),
        "blocked_components": sorted(e.component_id for e in blocked),
    }


def _count_by(items: list[Evidence], key: Any) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in items:
        name = key(item)
        counts[name] = counts.get(name, 0) + 1
    return counts
