"""Repair a model reply that was cut off mid-object.

A reasoning model burns its budget thinking and returns half a JSON object. That is
an unfinished answer, not a wrong one, and throwing it away costs the whole read. The
repair closes the open string, array and object, and — if that is not enough — sheds
the unfinished tail one comma at a time until what remains parses.

It is deliberately conservative: it only ever *closes* or *drops* what the model
wrote. It never invents a key, a value or a field, and a fragment with nothing usable
in it returns None rather than an empty answer dressed up as one.
"""

from __future__ import annotations

import json
from typing import Any


def _close_once(text: str) -> dict[str, Any] | None:
    """Close the open string/array/object of an already-cut fragment."""
    depth_curly = 0
    depth_square = 0
    in_string = False
    escaped = False
    for char in text:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth_curly += 1
        elif char == "}":
            depth_curly -= 1
        elif char == "[":
            depth_square += 1
        elif char == "]":
            depth_square -= 1
    candidate = text + ('"' if in_string else "")
    if depth_square > 0:
        candidate += "]" * depth_square
    if depth_curly > 0:
        trimmed = candidate.rstrip()
        while trimmed and trimmed[-1] in ",:":
            trimmed = trimmed[:-1].rstrip()
        candidate = trimmed + "}" * depth_curly
    try:
        parsed = json.loads(candidate)
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def repair_object(fragment: str) -> dict[str, Any] | None:
    """The best usable object from a truncated fragment, or None.

    Returns None when the fragment holds no finished field, so "I could not repair
    this" is never confused with "the model answered with nothing".
    """
    text = fragment.strip()
    if not text.startswith("{"):
        return None

    direct = _close_once(text)
    if direct is not None and (direct or text in ("{", "{}", "{ }")):
        return direct

    # The last key was cut mid-name ("confi") or the last value is half written.
    # Shed the unfinished tail, one separator at a time, keeping only complete pairs.
    cuts = [index for index, char in enumerate(text) if char in ",{"]
    for cut in reversed(cuts):
        prefix = text[: cut + 1] if text[cut] == "," else text[:cut] + "{"
        attempt = _close_once(prefix)
        if attempt:
            return attempt
    return None


def close_truncated(fragment: str) -> str | None:
    """Alias kept for callers that want the serialised form."""
    repaired = repair_object(fragment)
    return None if repaired is None else json.dumps(repaired)
