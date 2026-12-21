"""Portfolio exposure validation across correlated clusters.

One trade is never judged in isolation: buying EURUSD and GBPUSD is one short-USD
bet, and BTC + ETH long are one crypto-beta position. This module groups instruments
into coarse, transparent clusters and checks that a new trade does not push a
correlated cluster or the whole book past the configured risk budget.

It is deterministic and uses only caller-supplied position/account data. It does
not invent correlations, balances or contract sizes.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal

VERSION = "1.0.0"
Side = Literal["BUY", "SELL"]

#: Asset cluster per instrument. Unknown symbols fall back to their own symbol.
SYMBOL_CLUSTERS: dict[str, str] = {
    "XAUUSD": "metals",
    "XAGUSD": "metals",
    "BTCUSDT": "crypto",
    "ETHUSDT": "crypto",
    "SOLUSDT": "crypto",
    "NAS100": "equities",
    "US500": "equities",
    "US30": "equities",
    "USO": "energy",
    "USOIL": "energy",
    "WTI": "energy",
    "EURUSD": "fx",
    "GBPUSD": "fx",
    "AUDUSD": "fx",
    "NZDUSD": "fx",
    "USDJPY": "fx",
    "USDCHF": "fx",
    "USDCAD": "fx",
}

#: Pairs where BUY means long the first currency and short the second. For the
#: USD-quoted majors (EURUSD/GBPUSD/AUDUSD/NZDUSD), BUY is short USD. For the
#: USD-base pairs (USDJPY/USDCHF/USDCAD), BUY is long USD.
_USD_QUOTED = {"EURUSD", "GBPUSD", "AUDUSD", "NZDUSD"}
_USD_BASE = {"USDJPY", "USDCHF", "USDCAD"}


@dataclass(frozen=True, slots=True)
class PortfolioConfig:
    """Risk budget for correlated clusters and the whole portfolio."""

    max_cluster_risk_percent: float = 2.0
    max_total_risk_percent: float = 5.0
    max_cluster_positions: int = 2
    max_risk_per_trade_percent: float = 1.0

    def validate(self) -> None:
        if self.max_cluster_risk_percent <= 0 or self.max_total_risk_percent <= 0:
            raise ValueError("risk limits must be positive")
        if self.max_cluster_positions < 1:
            raise ValueError("max_cluster_positions must be at least 1")
        if self.max_risk_per_trade_percent <= 0:
            raise ValueError("max_risk_per_trade_percent must be positive")


def cluster_for(symbol: str) -> str:
    """Coarse asset cluster for a symbol."""
    return SYMBOL_CLUSTERS.get(symbol.upper(), symbol.upper() or "unknown")


def cluster_side(symbol: str, side: str) -> str:
    """The effective direction inside the symbol's cluster.

    EURUSD BUY and USDJPY SELL are both short USD, so they must stack in the same
    cluster bucket. This mapping is intentionally simple and disclosed, not a
    statistical correlation matrix fitted to a short sample.
    """
    info = symbol.upper()
    direction = side.upper()
    cluster = cluster_for(info)
    if cluster == "fx":
        if info in _USD_QUOTED:
            usd = "short" if direction == "BUY" else "long"
        elif info in _USD_BASE:
            usd = "long" if direction == "BUY" else "short"
        else:
            return f"fx:{direction.lower()}"
        return f"fx:usd_{usd}"
    return f"{cluster}:{direction.lower()}"


def _risk(position: Mapping[str, Any]) -> tuple[str, str, float]:
    symbol = str(position.get("symbol") or "").upper()
    side = str(position.get("side") or position.get("direction") or "").upper()
    try:
        risk = float(position.get("risk_percent") or 0.0)
    except (TypeError, ValueError):
        risk = 0.0
    return symbol, side, risk


def validate_portfolio_exposure(
    *,
    new_position: Mapping[str, Any],
    open_positions: list[Mapping[str, Any]] | None = None,
    config: PortfolioConfig | None = None,
) -> dict[str, Any]:
    """Check one candidate trade against open positions and the risk budget."""
    config = config or PortfolioConfig()
    config.validate()
    issues: list[dict[str, Any]] = []
    symbol, side, risk = _risk(new_position)
    if not symbol:
        issues.append({"code": "missing_symbol", "severity": "error", "message": "symbol is required"})
    if side not in {"BUY", "SELL"}:
        issues.append({"code": "invalid_side", "severity": "error", "message": "side must be BUY or SELL"})
    if not math.isfinite(risk) or risk <= 0:
        issues.append(
            {"code": "invalid_risk", "severity": "error", "message": "risk_percent must be a positive number"}
        )
    if risk > config.max_risk_per_trade_percent:
        issues.append(
            {
                "code": "risk_per_trade_too_high",
                "severity": "error",
                "message": (
                    f"trade risks {risk:.2f}% of equity, above the "
                    f"{config.max_risk_per_trade_percent:.2f}% per-trade limit"
                ),
            }
        )

    cluster = cluster_side(symbol, side) if side in {"BUY", "SELL"} else cluster_for(symbol)
    same_symbol = 0
    cluster_positions = 0
    cluster_risk = 0.0
    total_risk = 0.0
    for row in open_positions or []:
        open_symbol, open_side, open_risk = _risk(row)
        if open_symbol == symbol and side in {"BUY", "SELL"}:
            # One active trade per symbol is a desk rule; opposite or same side both count.
            same_symbol += 1
        if open_symbol and open_side in {"BUY", "SELL"}:
            total_risk += max(0.0, open_risk)
            if cluster_side(open_symbol, open_side) == cluster:
                cluster_positions += 1
                cluster_risk += max(0.0, open_risk)

    if same_symbol:
        issues.append(
            {
                "code": "symbol_already_open",
                "severity": "error",
                "message": f"{symbol} already has {same_symbol} open position(s); one active trade per symbol",
            }
        )
    if cluster_positions + 1 > config.max_cluster_positions:
        issues.append(
            {
                "code": "cluster_position_cap",
                "severity": "error",
                "message": (
                    f"cluster {cluster} would hold {cluster_positions + 1} positions "
                    f"(limit {config.max_cluster_positions})"
                ),
            }
        )
    projected_cluster = cluster_risk + max(0.0, risk)
    if projected_cluster > config.max_cluster_risk_percent:
        issues.append(
            {
                "code": "cluster_risk_cap",
                "severity": "error",
                "message": (
                    f"cluster {cluster} risk would be {projected_cluster:.2f}%, above the "
                    f"{config.max_cluster_risk_percent:.2f}% cap"
                ),
            }
        )
    projected_total = total_risk + max(0.0, risk)
    if projected_total > config.max_total_risk_percent:
        issues.append(
            {
                "code": "total_risk_cap",
                "severity": "error",
                "message": (
                    f"portfolio risk would be {projected_total:.2f}%, above the "
                    f"{config.max_total_risk_percent:.2f}% cap"
                ),
            }
        )

    return {
        "version": VERSION,
        "ok": not any(issue["severity"] == "error" for issue in issues),
        "symbol": symbol,
        "side": side,
        "cluster": cluster,
        "risk_percent": round(max(0.0, risk), 4),
        "cluster_open_positions": cluster_positions,
        "cluster_risk_percent": round(cluster_risk, 4),
        "projected_cluster_risk_percent": round(projected_cluster, 4),
        "projected_total_risk_percent": round(projected_total, 4),
        "limits": {
            "max_cluster_risk_percent": config.max_cluster_risk_percent,
            "max_total_risk_percent": config.max_total_risk_percent,
            "max_cluster_positions": config.max_cluster_positions,
            "max_risk_per_trade_percent": config.max_risk_per_trade_percent,
        },
        "issues": issues,
        "note": (
            "Clusters are coarse and disclosed (metals, crypto, equities, energy, "
            "same-side FX USD exposure); this is a deterministic budget check, not a "
            "statistical correlation forecast."
        ),
    }
