"""Base engine contract: identity, validation, execution envelope."""

from __future__ import annotations

import hashlib
import json
import logging
from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from time import perf_counter
from typing import Any, ClassVar

from app.engines.config import CONFIG_VERSION, DEFAULT_CONFIG, IndicatorConfig
from app.engines.data import quality_report
from app.engines.errors import EngineError, InsufficientDataError
from app.engines.schemas import (
    EngineEvidence,
    EngineMetadata,
    EngineOutput,
    EngineWarning,
    MarketData,
)

log = logging.getLogger("sabay.engine")


@dataclass(slots=True)
class ComputeResult:
    """What an engine's `_compute` hands back to the execution envelope."""

    results: dict[str, Any]
    evidence: list[EngineEvidence] = field(default_factory=list)
    warnings: list[EngineWarning] = field(default_factory=list)


class BaseEngine(ABC):
    """All engines share identity, parameters, validation and output shape."""

    id: ClassVar[str] = ""
    name: ClassVar[str] = ""
    version: ClassVar[str] = "1.0.0"
    category: ClassVar[str] = "general"
    description: ClassVar[str] = ""
    requires: ClassVar[tuple[str, ...]] = ("ohlcv",)
    min_bars: ClassVar[int] = 2
    tags: ClassVar[tuple[str, ...]] = ()

    def __init__(self, config: IndicatorConfig | None = None) -> None:
        self.config = config or DEFAULT_CONFIG

    # ------------------------------------------------------------- metadata
    @classmethod
    def metadata(cls, config: IndicatorConfig | None = None) -> EngineMetadata:
        resolved = config or DEFAULT_CONFIG
        return EngineMetadata(
            id=cls.id,
            name=cls.name,
            version=cls.version,
            description=cls.description,
            category=cls.category,
            requires=list(cls.requires),
            min_bars=cls.min_bars,
            parameters={"config_version": CONFIG_VERSION, "defaults": resolved.periods_snapshot()},
            tags=list(cls.tags),
        )

    @classmethod
    def minimum_bars(cls, config: IndicatorConfig) -> int:
        """Engine-specific warm-up requirement for the given configuration."""
        return cls.min_bars

    # ------------------------------------------------------------ execution
    @abstractmethod
    def _compute(self, data: MarketData, config: IndicatorConfig, options: Mapping[str, Any]) -> ComputeResult:
        """Pure calculation. Raise EngineError subclasses for explicit statuses."""

    def run(
        self,
        data: MarketData,
        *,
        overrides: Mapping[str, Any] | None = None,
        options: Mapping[str, Any] | None = None,
        completed_only: bool = True,
        now: datetime | None = None,
    ) -> EngineOutput:
        started = perf_counter()
        calculated_at = now or datetime.now(tz=UTC)
        quality = quality_report(data, now=calculated_at)
        view = data.completed_view() if completed_only else data

        try:
            config = self.config.with_overrides(overrides)
        except Exception as exc:  # ConfigError and friends
            return self._failure(
                data=data,
                status="invalid_input",
                code="invalid_parameters",
                message=str(exc),
                config=self.config,
                quality=quality,
                started=started,
                calculated_at=calculated_at,
            )

        try:
            required = type(self).minimum_bars(config)
            if len(view.candles) < required:
                raise InsufficientDataError(
                    f"{self.name} needs at least {required} completed bars, got {len(view.candles)}.",
                    required=required,
                    available=len(view.candles),
                )
            computed = self._compute(view, config, options or {})
        except EngineError as exc:
            status = exc.status
            return self._failure(
                data=data,
                status=status,
                code=exc.code,
                message=exc.message,
                details=exc.details,
                config=config,
                quality=quality,
                started=started,
                calculated_at=calculated_at,
            )
        except Exception as exc:
            log.exception("engine %s failed", self.id)
            return self._failure(
                data=data,
                status="calculation_error",
                code="calculation_error",
                message=f"{type(exc).__name__}: {exc}",
                config=config,
                quality=quality,
                started=started,
                calculated_at=calculated_at,
            )

        return EngineOutput(
            engine_id=self.id,
            engine_name=self.name,
            engine_version=self.version,
            category=self.category,
            status="success",
            symbol=data.symbol,
            asset_class=data.asset_class,
            timeframe=data.timeframe,
            config_version=CONFIG_VERSION,
            parameters=config.periods_snapshot(),
            calculated_at=calculated_at,
            input_timestamp=view.last.open_time if view.last else None,
            results=computed.results,
            evidence=computed.evidence,
            warnings=computed.warnings,
            data_quality=quality,
            duration_ms=round((perf_counter() - started) * 1000, 3),
            deterministic_key=self._deterministic_key(data, config, view),
        )

    # ------------------------------------------------------------- helpers
    def _deterministic_key(self, data: MarketData, config: IndicatorConfig, view: MarketData) -> str:
        payload = json.dumps(
            {
                "engine": self.id,
                "version": self.version,
                "symbol": data.symbol,
                "timeframe": data.timeframe,
                "bars": len(view.candles),
                "last": view.last.open_time.isoformat() if view.last else None,
                "config": config.fingerprint,
            },
            sort_keys=True,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:20]

    def _failure(
        self,
        *,
        data: MarketData,
        status: str,
        code: str,
        message: str,
        config: IndicatorConfig,
        quality: Any,
        started: float,
        calculated_at: datetime,
        details: dict | None = None,
    ) -> EngineOutput:
        return EngineOutput(
            engine_id=self.id,
            engine_name=self.name,
            engine_version=self.version,
            category=self.category,
            status=status,  # type: ignore[arg-type]
            symbol=data.symbol,
            asset_class=data.asset_class,
            timeframe=data.timeframe,
            config_version=CONFIG_VERSION,
            parameters=config.periods_snapshot(),
            calculated_at=calculated_at,
            input_timestamp=quality.last_time,
            results={},
            evidence=[],
            warnings=[],
            data_quality=quality,
            error={"code": code, "message": message, "details": details},  # type: ignore[arg-type]
            duration_ms=round((perf_counter() - started) * 1000, 3),
        )


def round_floats(value: Any, digits: int = 6) -> Any:
    """Stable rounding for JSON output; keeps nested structures intact."""
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):  # NaN/inf never serialised
            return None
        return round(value, digits)
    if isinstance(value, dict):
        return {k: round_floats(v, digits) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [round_floats(v, digits) for v in value]
    return value
