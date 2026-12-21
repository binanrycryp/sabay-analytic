"""Real derivatives positioning, for the instruments that publish it.

The Sentiment agent used to say "funding rates, open interest ... are not
configured" on every read. For crypto that is no longer true: Deribit publishes a
perpetual's funding, mark/index basis and open interest through a public endpoint
that needs no key, so the number is measured rather than estimated.

What this module deliberately does not do:

* it does not invent a COT or ETF-flow number — those feeds need a paid licence,
  and the agent keeps reporting them as missing;
* it does not turn open interest into a direction. Rising OI is not bullish or
  bearish on its own, so the agent receives a measurement, not a verdict.
"""

from __future__ import annotations

import json
import time
import urllib.request
from typing import Any
from urllib.parse import urlparse

#: Deribit public API. Measured reachable from this desk; Binance's fapi and
#: Bybit time out on this network, so they are not used.
DERIBIT = "https://www.deribit.com/api/v2/public"
TTL_MS = 5 * 60_000
TIMEOUT = 6.0

#: Desk symbol -> the perpetual contract that represents it.
CONTRACTS: dict[str, str] = {
    "BTCUSDT": "BTC-PERPETUAL",
    "ETHUSDT": "ETH-PERPETUAL",
}

_cache: dict[str, tuple[int, dict[str, Any]]] = {}


def _get(url: str) -> Any:
    # N-05: every provider URL is a constant; refuse anything that is not https
    # (file://, ftp://, …) as defence in depth before opening a socket.
    if urlparse(url).scheme != "https":
        raise ValueError("provider URLs must be https")
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (compatible; SabayDesk/1.0)", "Accept": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:  # nosec B310
        return json.loads(response.read().decode("utf-8"))


def funding(symbol: str) -> dict[str, Any]:
    """Live funding rate and the mark/index spread for one contract.

    ``available=False`` is a real answer: the instrument is not a perpetual, or the
    exchange refused. Nothing is estimated in that case.
    """
    contract = CONTRACTS.get(symbol.upper())
    if not contract:
        return {
            "available": False,
            "reason": (
                f"{symbol.upper()} has no perpetual contract on this feed "
                "(spot FX, metals and indices do not publish funding)."
            ),
        }

    now = int(time.time() * 1000)
    cached = _cache.get(contract)
    if cached and now - cached[0] < TTL_MS:
        return {**cached[1], "stale": False}

    try:
        ticker = _get(f"{DERIBIT}/ticker?instrument_name={contract}")["result"]
    except Exception as exc:  # a dead public endpoint is reported, not guessed
        return {
            "available": False,
            "reason": f"Deribit derivatives feed unreachable ({type(exc).__name__}).",
        }

    try:
        rate = float(ticker.get("current_funding", ticker.get("funding_8h")))
        mark = float(ticker.get("mark_price"))
        index = float(ticker.get("index_price"))
        open_interest = float(ticker.get("open_interest"))
    except (TypeError, ValueError):
        return {"available": False, "reason": "the derivatives feed returned an unexpected payload."}

    payload = {
        "available": True,
        "contract": contract,
        "funding_rate_pct": round(rate * 100, 4),
        "funding_annualised_pct": round(rate * 3 * 365 * 100, 2),  # three 8h periods a day
        "next_funding_at": None,
        "mark_price": mark,
        "index_price": index,
        "basis_pct": round((mark - index) / index * 100, 4) if index else None,
        # Deribit reports open interest in USD already, not in contracts.
        "open_interest_usd": round(open_interest, 2),
        "open_interest_contracts": round(open_interest / mark, 4) if mark else None,
        "source": f"Deribit {contract} (public endpoint)",
        "as_of": now,
    }
    _cache[contract] = (now, payload)
    return payload


def describe(item: dict[str, Any]) -> str:
    """One line a trader can read, or the reason there is nothing to read."""
    if not item.get("available"):
        return str(item.get("reason") or "positioning unavailable")
    return (
        f"Funding {item['funding_rate_pct']:+.4f}% per 8h "
        f"({item['funding_annualised_pct']:+.1f}% annualised), basis {item['basis_pct']:+.4f}%, "
        f"open interest ${item['open_interest_usd']:,.0f} - {item['source']}."
    )
