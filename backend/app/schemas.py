"""Request/response models. Validation happens here, not in the routers."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.services.market import SYMBOLS

# Deliberately not RFC-5322 strict: the desk runs on internal domains such as
# demo@desk.local, which `email-validator` rejects as special-use. Shape + length
# is enough here; deliverability is proven by the verification mail, not by regex.
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[A-Za-z0-9-]{2,24}$")


def _check_email(value: str) -> str:
    value = value.strip().lower()
    if not EMAIL_RE.match(value):
        raise ValueError("enter a valid email address")
    return value


Symbol = Literal["XAUUSD", "BTCUSDT", "ETHUSDT", "EURUSD", "GBPUSD", "NAS100", "USO"]
Timeframe = Literal["5m", "15m", "1h", "4h"]


class RegisterIn(BaseModel):
    email: str = Field(min_length=5, max_length=320)
    name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=8, max_length=200)

    _email = field_validator("email")(_check_email)


class LoginIn(BaseModel):
    email: str = Field(min_length=5, max_length=320)
    password: str = Field(min_length=1, max_length=200)

    _email = field_validator("email")(_check_email)


class UserOut(BaseModel):
    id: str
    email: str
    name: str
    plan: str
    email_verified: bool


class GoogleStatusOut(BaseModel):
    """Whether the Google button can actually complete a flow on this server."""

    configured: bool
    redirect_uri: str | None = None


class GoogleExchangeIn(BaseModel):
    """Single-use ticket handed back to the web app after consent."""

    handoff: str = Field(min_length=16, max_length=200)


class UsageOut(BaseModel):
    day: str
    signals: dict
    credits: dict
    analyzer: dict
    shots: dict


class AnalyzeIn(BaseModel):
    symbol: Symbol = "XAUUSD"
    timeframe: Timeframe = "15m"
    source: Literal["terminal", "best_setup", "chart_analyzer"] = "terminal"
    playbook: str | None = Field(default=None, max_length=40)
    risk: Literal["Low", "Medium", "High"] | None = None
    mode: Literal["Scalping", "Intraday", "Swing"] | None = None


class AnalyzerIn(BaseModel):
    symbol: Symbol = "XAUUSD"
    timeframe: Timeframe = "15m"
    filename: str = Field(min_length=1, max_length=200)
    size_bytes: int = Field(ge=1, le=6 * 1024 * 1024)
    platform: Literal["MT4", "MT5", "TradingView", "other"] = "MT5"
    # The screenshot itself, base64 (no data-URI prefix needed). Optional: without
    # it the read is engine-only and says so.
    image_base64: str | None = Field(default=None, max_length=9 * 1024 * 1024)
    image_mime: Literal["image/png", "image/jpeg", "image/webp"] | None = None

    @field_validator("filename")
    @classmethod
    def _extension(cls, value: str) -> str:
        allowed = (".png", ".jpg", ".jpeg", ".webp", ".heic")
        if not value.lower().endswith(allowed):
            raise ValueError(f"file must be one of {', '.join(allowed)}")
        return value


class TradeIn(BaseModel):
    symbol: Symbol = "XAUUSD"
    side: Literal["BUY", "SELL"]
    size: float = Field(gt=0, le=1000)
    entry: float = Field(gt=0)
    stop: float = Field(gt=0)
    tp1: float | None = Field(default=None, gt=0)
    tp2: float | None = Field(default=None, gt=0)
    card_id: str | None = None
    origin: Literal["terminal", "best_setup", "chart_analyzer", "desk", "manual"] = "manual"
    note: str | None = Field(default=None, max_length=2000)

    @field_validator("stop")
    @classmethod
    def _stop_required(cls, value: float) -> float:
        if value <= 0:
            raise ValueError("a stop loss is required on every trade")
        return value


class TradeCloseIn(BaseModel):
    exit: float = Field(gt=0)
    state: Literal["closed", "stopped", "tp1", "tp2"] = "closed"


class JournalIn(BaseModel):
    symbol: Symbol = "XAUUSD"
    side: Literal["BUY", "SELL"] = "BUY"
    setup: str = Field(min_length=1, max_length=60)
    body: str = Field(min_length=1, max_length=4000)
    trade_id: str | None = None


class AlertIn(BaseModel):
    symbol: Symbol = "XAUUSD"
    kind: Literal["Price", "Plan level", "Indicator marker", "Regime change"] = "Price"
    level: float = Field(gt=0)


class ChatIn(BaseModel):
    question: str = Field(min_length=2, max_length=2000)
    thread_id: str | None = None
    chart_snap: bool = False


class BacktestIn(BaseModel):
    rules: Literal["ema_pullback", "box_breakout", "macd_continue"] = "ema_pullback"
    symbol: Symbol = "XAUUSD"
    timeframe: Timeframe = "15m"
    bars: int = Field(default=500, ge=80, le=2000)
    rr: float = Field(default=1.6, ge=0.5, le=5.0)
    # Friction is a parameter, not a footnote: a strategy that only works gross has
    # not been tested. None means "use the instrument's own pip".
    spread: float | None = Field(default=None, ge=0.0, le=50.0)
    slippage: float | None = Field(default=None, ge=0.0, le=50.0)
    commission: float | None = Field(default=None, ge=0.0, le=1000.0)
    walk_forward: bool = False


class StrategyBacktestIn(BaseModel):
    """Replay one catalog strategy (99 of them), not a hand-written rule set."""

    strategy: str = Field(min_length=2, max_length=40)
    symbol: Symbol = "XAUUSD"
    timeframe: Timeframe = "15m"
    bars: int = Field(default=400, ge=120, le=1500)
    #: Cut points to replay. A cycle per bar would be minutes of CPU; the report
    #: states the sample size so nobody reads four trades as a win rate.
    samples: int = Field(default=40, ge=6, le=120)
    spread: float | None = Field(default=None, ge=0.0, le=50.0)
    slippage: float | None = Field(default=None, ge=0.0, le=50.0)
    commission: float | None = Field(default=None, ge=0.0, le=1000.0)
    walk_forward: bool = False


class CheckoutIn(BaseModel):
    plan: Literal["plus", "pro", "premium"]
    cycle: Literal["monthly", "yearly"] = "monthly"
    promo: str | None = Field(default=None, max_length=24)


class ConfirmPaidIn(BaseModel):
    reference: str = Field(min_length=4, max_length=40)


class AdminUserPatch(BaseModel):
    """Staff can move a trader between plans and grant admin access."""

    plan: Literal["free", "plus", "pro", "premium"] | None = None
    is_admin: bool | None = None


class SettingsPatch(BaseModel):
    symbol: Symbol | None = None
    timeframe: Timeframe | None = None
    playbook: str | None = Field(default=None, max_length=40)
    risk: Literal["Low", "Medium", "High"] | None = None
    mode: Literal["Scalping", "Intraday", "Swing"] | None = None
    target_range: Literal["Auto range", "Fixed pips"] | None = None
    notify_email: bool | None = None
    notify_telegram: bool | None = None
    notify_regime: bool | None = None
    notify_plan_level: bool | None = None


class ReferralIn(BaseModel):
    event: Literal["signup"] = "signup"


class TelegramLinkIn(BaseModel):
    chat_id: str | None = Field(default=None, max_length=64)


def available_symbols() -> list[dict]:
    return [
        {
            "id": s.id,
            "label": s.label,
            "digits": s.digits,
            "pip": s.pip,
            "session": s.session,
            "contract_size": s.contract_size,
        }
        for s in SYMBOLS.values()
    ]
