"""Engine error types and status vocabulary.

Every failure is explicit: an engine never returns a fabricated zero when a
calculation is unavailable. Statuses are part of the public output contract.
"""

from __future__ import annotations

from typing import Literal

EngineStatus = Literal[
    "success",
    "insufficient_data",
    "invalid_input",
    "unavailable_data",
    "calculation_error",
    "timeout",
]

STATUSES: tuple[str, ...] = (
    "success",
    "insufficient_data",
    "invalid_input",
    "unavailable_data",
    "calculation_error",
    "timeout",
)


class EngineError(Exception):
    """Base class for engine failures that map to an output status."""

    code: str = "engine_error"
    status: EngineStatus = "calculation_error"

    def __init__(self, message: str, *, details: dict | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class InvalidInputError(EngineError):
    code = "invalid_input"
    status = "invalid_input"


class InsufficientDataError(EngineError):
    code = "insufficient_data"
    status = "insufficient_data"

    def __init__(self, message: str, *, required: int | None = None, available: int | None = None) -> None:
        super().__init__(message, details={"required": required, "available": available})


class UnavailableDataError(EngineError):
    code = "unavailable_data"
    status = "unavailable_data"


class CalculationError(EngineError):
    code = "calculation_error"
    status = "calculation_error"


class UnknownEngineError(EngineError):
    code = "unknown_engine"
    status = "invalid_input"


class EngineTimeoutError(EngineError):
    code = "timeout"
    status = "timeout"
