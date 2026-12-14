"""Engine registry: registration, discovery, metadata, controlled execution."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from app.engines.base import BaseEngine
from app.engines.errors import UnknownEngineError
from app.engines.schemas import EngineMetadata, EngineOutput, MarketData


class EngineRegistry:
    """A small, explicit registry. Nothing is discovered by import magic."""

    def __init__(self) -> None:
        self._engines: dict[str, BaseEngine] = {}
        self._classes: dict[str, type[BaseEngine]] = {}

    # ---------------------------------------------------------- registration
    def register(self, engine_cls: type[BaseEngine]) -> type[BaseEngine]:
        if not engine_cls.id:
            raise ValueError(f"{engine_cls.__name__} has no id")
        if engine_cls.id in self._engines:
            raise ValueError(f"engine id already registered: {engine_cls.id}")
        engine_cls.metadata()  # validate metadata is buildable
        self._engines[engine_cls.id] = engine_cls()
        self._classes[engine_cls.id] = engine_cls
        return engine_cls

    def register_instance(self, engine: BaseEngine) -> BaseEngine:
        if not engine.id:
            raise ValueError("engine has no id")
        if engine.id in self._engines:
            raise ValueError(f"engine id already registered: {engine.id}")
        self._engines[engine.id] = engine
        return engine

    # --------------------------------------------------------------- lookup
    def __contains__(self, engine_id: object) -> bool:
        return isinstance(engine_id, str) and engine_id in self._engines

    def ids(self) -> list[str]:
        return sorted(self._engines)

    def get(self, engine_id: str) -> BaseEngine:
        engine = self._engines.get(engine_id)
        if engine is None:
            raise UnknownEngineError(f"unknown engine: {engine_id}")
        return engine

    def catalog(self) -> list[EngineMetadata]:
        return [self._engines[key].metadata() for key in sorted(self._engines)]

    def metadata(self, engine_id: str) -> EngineMetadata:
        return self.get(engine_id).metadata()

    def by_category(self) -> dict[str, list[str]]:
        grouped: dict[str, list[str]] = {}
        for key, engine in sorted(self._engines.items()):
            grouped.setdefault(engine.category, []).append(key)
        return grouped

    def subset(self, engine_ids: Iterable[str]) -> list[str]:
        """Allowlist filtering that fails closed on unknown ids."""
        allowed: list[str] = []
        for engine_id in engine_ids:
            if engine_id in self._engines:
                allowed.append(engine_id)
        return sorted(set(allowed))

    # ------------------------------------------------------------ execution
    def run(
        self,
        engine_id: str,
        data: MarketData,
        *,
        overrides: Mapping[str, Any] | None = None,
        options: Mapping[str, Any] | None = None,
        completed_only: bool = True,
    ) -> EngineOutput:
        return self.get(engine_id).run(data, overrides=overrides, options=options, completed_only=completed_only)


registry = EngineRegistry()
