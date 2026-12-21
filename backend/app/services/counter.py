"""Evidence hygiene: correlated indicators count once, and every read gets a counter.

Two failures make a model sound confident and be wrong:

* **double counting.** EMA, MACD, RSI and Stochastic are the same momentum story
  told four ways. Summing them multiplies one opinion by four.
* **no adversary.** A read that only lists reasons *for* itself has no way to fail
  gracefully. The counter view states what would have to be true for the read to be
  wrong, and which of those are already visible.

Both are computed here, deterministically, from evidence the desk already has — so
they can be asserted in tests rather than trusted in a prompt.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

# The families an indicator actually belongs to. A read may only take one vote per
# family, however many members of it agree.
FAMILIES: dict[str, tuple[str, ...]] = {
    "trend": (
        "ema",
        "sma",
        "wma",
        "vwma",
        "moving average",
        "ichimoku",
        "psar",
        "parabolic",
        "supertrend",
    ),
    "momentum": ("rsi", "macd", "stochastic", "cci", "williams", "roc", "momentum"),
    "volatility": ("atr", "bollinger", "volatility", "keltner"),
    "structure": ("structure", "bos", "choch", "mss", "swing"),
    "liquidity": (
        "liquidity",
        "sweep",
        "fvg",
        "fair value",
        "order block",
        "imbalance",
        "inducement",
    ),
    "volume": ("volume", "obv", "vwap", "profile"),
    "levels": ("support", "resistance", "pivot", "fibonacci", "ote", "level"),
    "regime": ("regime", "adx", "trend strength", "volatility regime"),
}

#: Families that are allowed to contribute a second unit only when they are genuinely
#: independent — structure and liquidity are different evidence, momentum and trend
#: are not the same story twice.
MAX_PER_FAMILY = 1


def family_of(name: str) -> str:
    """Which family a piece of evidence belongs to (``other`` if unknown)."""
    lowered = (name or "").lower()
    for family, members in FAMILIES.items():
        if any(member in lowered for member in members):
            return family
    return "other"


@dataclass
class Discount:
    raw: int
    effective: float
    by_family: dict[str, int]
    duplicates: list[dict[str, Any]] = field(default_factory=list)

    def as_payload(self) -> dict[str, Any]:
        return {
            "raw": self.raw,
            "effective": round(self.effective, 2),
            "by_family": self.by_family,
            "duplicates": self.duplicates,
            "note": (
                "each family votes once: four momentum indicators are one opinion"
                if self.duplicates
                else None
            ),
        }


def discount_evidence(rows: Iterable[dict[str, Any] | Any]) -> Discount:
    """Count evidence per family instead of per indicator."""
    counts: dict[str, int] = {}
    duplicates: list[dict[str, Any]] = []
    raw = 0
    for row in rows:
        label = row.get("label") if isinstance(row, dict) else getattr(row, "label", "")
        vote = (
            float(row.get("vote") or 0.0)
            if isinstance(row, dict)
            else float(getattr(row, "vote", 0.0) or 0.0)
        )
        if vote == 0.0:
            continue
        raw += 1
        family = family_of(str(label))
        counts[family] = counts.get(family, 0) + 1
        if counts[family] > MAX_PER_FAMILY:
            duplicates.append(
                {
                    "family": family,
                    "label": label,
                    "reason": f"{family} already voted; this one is the same story",
                }
            )
    effective = float(sum(min(count, MAX_PER_FAMILY) for count in counts.values()))
    return Discount(raw=raw, effective=effective, by_family=counts, duplicates=duplicates)


@dataclass
class CounterView:
    direction: str
    against: list[str] = field(default_factory=list)
    invisible: list[str] = field(default_factory=list)
    would_veto: list[str] = field(default_factory=list)

    def as_payload(self) -> dict[str, Any]:
        return {
            "direction": self.direction,
            "against": self.against,
            "invisible": self.invisible,
            "would_veto": self.would_veto,
        }


def counter_view(
    *,
    direction: str,
    evidence: Iterable[dict[str, Any]],
    conflicts: Iterable[str] = (),
    htf_agreement: str | None = None,
    confluence_failed: Iterable[str] = (),
    news_fresh: int = 0,
    market_closed: bool = False,
) -> CounterView:
    """The case *against* the read, built from what the read already knows.

    Nothing here is generated: every line is traceable to an evidence row, a
    conflict the caller recorded, or a check the checklist failed.
    """
    view = CounterView(direction=direction)
    buy = direction in {"BUY", "BUY_LIMIT", "LONG"}
    sell = direction in {"SELL", "SELL_LIMIT", "SHORT"}

    for row in evidence:
        label = str(row.get("label") or row.get("name") or "")
        state = str(row.get("state") or "")
        text = f"{label} reads {state}" if label and state else (label or "")
        if not text:
            continue
        beaten = (
            buy and ("bearish" in state.lower() or "below" in state.lower())
        ) or (sell and ("bullish" in state.lower() or "above" in state.lower()))
        if beaten:
            view.against.append(f"{text}: it argues the other way")

    view.against.extend(str(line) for line in conflicts if line)

    if htf_agreement == "conflicts":
        view.against.append("the higher timeframe is against this direction")
    failed = [str(name) for name in confluence_failed]
    if failed:
        view.would_veto.append("checklist conditions not met: " + ", ".join(failed))

    if market_closed:
        view.invisible.append("the market is closed: nothing can confirm or invalidate until it opens")
    if news_fresh == 0:
        view.invisible.append("no fresh headline was readable, so a scheduled release could still be ahead")

    view.would_veto.append("a close beyond the stop voids the read regardless of any other evidence")
    if not view.against:
        view.against.append("no evidence in this read actively argues against it — that is not proof, only absence")
    return view
