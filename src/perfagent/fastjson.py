"""Fast reading of stored JSON (saved reports are tens of kilobytes and lists read many).

``loads`` uses orjson, several times faster than the standard library, and falls back to
``json.loads`` for what orjson refuses (NaN or Infinity written by older versions, numbers
beyond 64 bits), so every stored value still reads exactly as before.
"""

from __future__ import annotations

import json
from typing import Any

import orjson


def loads(text: str | bytes) -> Any:
    try:
        return orjson.loads(text)
    except orjson.JSONDecodeError:
        return json.loads(text)


__all__ = ["loads"]
