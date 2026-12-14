"""Print one card's geometry next to the real ATR it was built from."""

from __future__ import annotations

from app.core.timeutil import floor_candle, now_ms
from app.services import engine, market


def show(symbol: str, timeframe: str) -> None:
    candle = floor_candle(now_ms(), timeframe)
    card = engine.analyze(
        symbol=symbol,
        timeframe=timeframe,
        playbook="Auto (AI picks best)",
        risk="Medium",
        mode="Intraday",
        candle_ts=candle,
    )
    bars = market.candles(symbol, timeframe, 200)
    last = bars[-1]["c"]
    stop_dist = abs(card.entry - card.stop)
    print(
        f"{symbol:8} {timeframe:4} {card.kind:10} {card.direction:4} "
        f"last={last:>10.2f} entry={card.entry:>10.2f} stop={card.stop:>10.2f} "
        f"tp1={card.tp1:>10.2f} tp2={card.tp2:>10.2f} rr={card.rr:>5} "
        f"stop={stop_dist:>7.2f} ({stop_dist / max(abs(card.entry - last), 1e-9):.2f}x of the entry gap) "
        f"factors={card.factors_met}/{card.factors_total}"
    )
    print("   structure:", card.structure)
    print("   reasoning:", card.reasoning)
    if card.refused:
        print("   REFUSED:", card.refusal_reason)


for sym, tf in (("XAUUSD", "15m"), ("BTCUSDT", "1h"), ("EURUSD", "4h"), ("NAS100", "15m")):
    show(sym, tf)
