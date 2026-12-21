"""Market session and exchange-holiday guard.

A closed market is not a dead feed: the freshness checks need to tell the two
apart, and publication must not open a trade while the venue is shut. Crypto is
24/7. Everything else follows the desk's UTC week approximation (Friday 22:00 UTC
to Sunday 22:00 UTC) plus a short, explicit list of exchange holidays.

The holiday list is intentionally small and transparent: major FX/metals/equity
holidays observed by the venues this desk uses. Unknown future holidays are treated
as normal sessions rather than guessed — a missing holiday warning is safer than a
false "closed" veto on a trading day.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

#: Exchange holidays (UTC date) for non-crypto instruments.
HOLIDAYS: dict[str, str] = {
    "2026-01-01": "New Year's Day",
    "2026-04-03": "Good Friday",
    "2026-04-06": "Easter Monday",
    "2026-05-01": "Labour Day",
    "2026-12-25": "Christmas Day",
    "2026-12-26": "Boxing Day",
    "2027-01-01": "New Year's Day",
    "2027-03-26": "Good Friday",
    "2027-03-29": "Easter Monday",
    "2027-05-01": "Labour Day",
    "2027-12-24": "Christmas Eve (observed)",
    "2027-12-27": "Christmas Day (observed)",
    "2027-12-28": "Boxing Day (observed)",
}

#: Symbols that trade continuously.
CRYPTO = {"BTCUSDT", "ETHUSDT", "SOLUSDT"}


def _is_247(symbol: str) -> bool:
    info = None
    try:
        from app.services import market

        info = market.symbol_info(symbol)
    except Exception:
        info = None
    session = str(getattr(info, "session", "") or "")
    return session == "24/7" or symbol.upper() in CRYPTO


def holiday_on(moment: datetime) -> str | None:
    """Holiday name for this UTC date, if any."""
    return HOLIDAYS.get(moment.astimezone(UTC).date().isoformat())


def is_closed(symbol: str, at_ms: int) -> tuple[bool, str | None]:
    """Whether the instrument's venue is shut at ``at_ms``, with a short reason."""
    if _is_247(symbol):
        return False, None
    moment = datetime.fromtimestamp(at_ms / 1000, tz=UTC)
    weekday, hour = moment.weekday(), moment.hour
    if weekday == 5 or (weekday == 4 and hour >= 22) or (weekday == 6 and hour < 22):
        return True, "weekend/weekly close window (UTC)"
    holiday = holiday_on(moment)
    if holiday:
        return True, f"exchange holiday: {holiday}"
    return False, None


def state(symbol: str, at_ms: int, session_label: str = "") -> dict[str, Any]:
    """Session state payload shared by data-quality and the API."""
    moment = datetime.fromtimestamp(at_ms / 1000, tz=UTC)
    closed, reason = is_closed(symbol, at_ms)
    if _is_247(symbol):
        session_label = "24/7"
    return {
        "session": session_label,
        "open": not closed,
        "weekday": moment.weekday(),
        "hour_utc": moment.hour,
        "date_utc": moment.date().isoformat(),
        "holiday": holiday_on(moment),
        "market": "crypto" if _is_247(symbol) else "traditional",
        "note": reason,
    }
