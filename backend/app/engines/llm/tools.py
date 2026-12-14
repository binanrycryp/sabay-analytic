"""Secure LLM tool interface over the engine registry.

Guarantees: allowlist, schema validation, input size caps, execution timeout and
a uniform error envelope. An LLM can only reach engines on the allowlist, and can
never pass raw unvalidated market data.
"""

from __future__ import annotations

from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.engines.errors import EngineError, EngineTimeoutError
from app.engines.registry import EngineRegistry
from app.engines.schemas import MarketData

CANDLE_SCHEMA = {
    "type": "object",
    "required": ["open_time", "open", "high", "low", "close"],
    "properties": {
        "open_time": {"type": "string", "format": "date-time"},
        "open": {"type": "number"},
        "high": {"type": "number"},
        "low": {"type": "number"},
        "close": {"type": "number"},
        "volume": {"type": "number"},
        "spread": {"type": "number"},
        "complete": {"type": "boolean"},
    },
    "additionalProperties": False,
}


class ToolArguments(BaseModel):
    """The only shape an LLM may submit to an engine."""

    model_config = ConfigDict(extra="forbid")

    symbol: str = Field(min_length=1, max_length=32)
    asset_class: str
    timeframe: str
    candles: list[dict[str, Any]]
    overrides: dict[str, Any] = Field(default_factory=dict)
    options: dict[str, Any] = Field(default_factory=dict)
    completed_only: bool = True


@dataclass
class ToolPolicy:
    allowlist: set[str] | None = None
    timeout_seconds: float = 8.0
    max_bars: int = 5000
    max_payload_bytes: int = 3_000_000
    field: dict[str, Any] = field(default_factory=dict)


class ToolExecutionError(Exception):
    def __init__(self, code: str, message: str, details: Mapping[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = dict(details or {})

    def as_dict(self) -> dict[str, Any]:
        return {"ok": False, "error": {"code": self.code, "message": self.message, "details": self.details}}


class EngineToolCatalog:
    def __init__(self, registry: EngineRegistry, policy: ToolPolicy | None = None) -> None:
        self.registry = registry
        self.policy = policy or ToolPolicy()

    # ------------------------------------------------------------ discovery
    def allowed(self) -> list[str]:
        ids = self.registry.ids()
        if self.policy.allowlist is None:
            return ids
        return [engine_id for engine_id in ids if engine_id in self.policy.allowlist]

    def list_tools(self) -> list[dict[str, Any]]:
        return [self._tool(engine_id) for engine_id in self.allowed()]

    def describe(self, engine_id: str) -> dict[str, Any]:
        self._assert_allowed(engine_id)
        return self._tool(engine_id)

    def _assert_allowed(self, engine_id: str) -> None:
        if engine_id not in self.allowed():
            raise ToolExecutionError("tool_not_allowed", f"Engine {engine_id} is not on the tool allowlist.")

    def _tool(self, engine_id: str) -> dict[str, Any]:
        metadata = self.registry.metadata(engine_id)
        return {
            "name": engine_id.replace(".", "_"),
            "engine_id": engine_id,
            "description": metadata.description,
            "category": metadata.category,
            "min_bars": metadata.min_bars,
            "version": metadata.version,
            "parameters": {
                "type": "object",
                "properties": {
                    "symbol": {"type": "string"},
                    "asset_class": {
                        "type": "string",
                        "enum": ["forex", "metals", "indices", "stocks", "crypto", "commodities"],
                    },
                    "timeframe": {"type": "string"},
                    "candles": {"type": "array", "items": CANDLE_SCHEMA, "minItems": metadata.min_bars},
                    "overrides": {"type": "object"},
                    "options": {"type": "object"},
                },
                "required": ["symbol", "asset_class", "timeframe", "candles"],
            },
        }

    # ------------------------------------------------------------ execution
    def execute(
        self, engine_id: str, arguments: Mapping[str, Any], *, timeout_seconds: float | None = None
    ) -> dict[str, Any]:
        try:
            self._assert_allowed(engine_id)
            args = ToolArguments.model_validate(arguments)
            if len(args.candles) > self.policy.max_bars:
                raise ToolExecutionError(
                    "payload_too_large",
                    f"Tool calls are limited to {self.policy.max_bars} candles.",
                    {"bars": len(args.candles)},
                )
            data = MarketData.model_validate(
                {
                    "symbol": args.symbol,
                    "asset_class": args.asset_class,
                    "timeframe": args.timeframe,
                    "candles": args.candles,
                    "provider": "llm-tool",
                }
            )
            timeout = timeout_seconds or self.policy.timeout_seconds
            engine = self.registry.get(engine_id)
            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(
                    engine.run,
                    data,
                    overrides=args.overrides,
                    options=args.options,
                    completed_only=args.completed_only,
                )
                try:
                    output = future.result(timeout=timeout)
                except FutureTimeout as exc:
                    raise EngineTimeoutError(f"Engine {engine_id} exceeded {timeout}s.") from exc
            return {"ok": True, "tool": engine_id, "output": output.model_dump(mode="json")}
        except ToolExecutionError as exc:
            return exc.as_dict()
        except EngineError as exc:
            return {"ok": False, "error": {"code": exc.code, "message": exc.message, "details": exc.details}}
        except Exception as exc:
            return {"ok": False, "error": {"code": "tool_error", "message": f"{type(exc).__name__}: {exc}"}}
