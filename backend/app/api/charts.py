"""Chart annotation API: drawable ICT/SMC geometry for the terminal.

Geometry is deterministic (engines). ``explain=true`` adds optional LLM narration
and reports any citation the model invented instead of showing it as fact.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query

from app.core.deps import DB, CurrentUser
from app.services import annotations, usage

router = APIRouter(prefix="/charts", tags=["charts"])


@router.get("/annotations")
async def chart_annotations(
    user: CurrentUser,
    db: DB,
    symbol: str = Query(min_length=2, max_length=16),
    timeframe: str = Query(default="15m", max_length=4),
    limit: int = Query(default=60, ge=1, le=200),
    invalidated: bool = Query(default=False),
    explain: bool = Query(default=False),
) -> dict[str, Any]:
    """Order blocks, fair value gaps, breakers, sweeps and the dealing range."""
    payload = annotations.build(
        symbol,
        timeframe,
        limit=limit,
        include_invalidated=invalidated,
    )
    if explain and payload.get("available"):
        # Only the model narration is metered; the geometry itself is free to poll.
        note = usage.spend(db, user, "zone_explain")
        payload["explanation"] = await annotations.explain(
            payload, symbol=symbol.upper(), timeframe=timeframe
        )
        if note is not None:
            payload["quota"] = note.as_dict()
    return {"ok": True, "data": payload}
