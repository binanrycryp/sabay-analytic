"""API errors with stable machine codes and one JSON envelope.

Every response is either ``{"ok": true, "data": ...}`` or
``{"ok": false, "error": {"code", "message", "details"}}``.
"""

from __future__ import annotations

from typing import Any

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

STATUS = {
    "bad_request": 400,
    "unauthorized": 401,
    "quota_exceeded": 402,
    "forbidden": 403,
    "not_found": 404,
    "conflict": 409,
    "method_not_allowed": 405,
    "payload_too_large": 413,
    "unsupported_media_type": 415,
    "rate_limited": 429,
    "internal": 500,
}


class ApiError(Exception):
    def __init__(self, code: str, message: str, details: Any = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details

    @property
    def status(self) -> int:
        return STATUS.get(self.code, 500)


def envelope_error(code: str, message: str, details: Any = None) -> JSONResponse:
    return JSONResponse(
        status_code=STATUS.get(code, 500),
        content={"ok": False, "error": {"code": code, "message": message, "details": details}},
    )


async def api_error_handler(_: Request, exc: ApiError) -> JSONResponse:
    response = envelope_error(exc.code, exc.message, exc.details)
    # Standard backoff hint for throttled clients (seconds, rounded up).
    if exc.code == "rate_limited" and isinstance(exc.details, dict):
        retry_ms = exc.details.get("retry_in_ms")
        if isinstance(retry_ms, (int, float)) and retry_ms > 0:
            response.headers["Retry-After"] = str(max(1, int((retry_ms + 999) // 1000)))
    return response


async def validation_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    details = [
        {"path": ".".join(str(p) for p in err.get("loc", [])), "message": err.get("msg", "invalid")}
        for err in exc.errors()
    ]
    return envelope_error("bad_request", "Validation failed", details)


async def http_error_handler(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    """Framework HTTP errors keep their own status.

    Found by the red-team probes: a 405 (wrong method, e.g. POST on a
    PATCH-only route) used to fall into "internal" and be answered as a 500.
    """
    code = {
        400: "bad_request",
        401: "unauthorized",
        403: "forbidden",
        404: "not_found",
        405: "method_not_allowed",
        409: "conflict",
        413: "payload_too_large",
        415: "unsupported_media_type",
        429: "rate_limited",
    }.get(exc.status_code, "internal" if exc.status_code >= 500 else "bad_request")
    status = exc.status_code if code != "internal" else 500
    return JSONResponse(
        status_code=status,
        content={
            "ok": False,
            "error": {"code": code, "message": str(exc.detail) if exc.detail else "Request failed", "details": None},
        },
    )
