"""AI prices per million tokens, used to show what AI calls cost.

PerfAgent ships list prices for common models (``DEFAULT_PRICES``). Prices change, so a
workspace can add or override entries in ``ai-prices.json`` in PerfAgent's home folder
(``PERFAGENT_HOME``, default ``~/.perfagent``), from *Usage and limits* or by hand.

A key is either ``provider:model`` (``provider:*`` for every model of a provider) or a
model name, which matches any model whose name contains it; the longest match wins, so
``gpt-4o-mini`` is never priced as ``gpt-4o``. A model with no match has no price: its
cost is shown as unknown, never guessed.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path

# USD per 1,000,000 tokens: (input, output). Public list prices, checked 2026-12.
PRICES_AS_OF = "2026-12"
DEFAULT_PRICES: dict[str, tuple[float, float]] = {
    "gpt-4o": (2.50, 10.00),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4.1": (2.00, 8.00),
    "gpt-4.1-mini": (0.40, 1.60),
    "gpt-4.1-nano": (0.10, 0.40),
    "claude-sonnet-4": (3.00, 15.00),
    "claude-3-5-sonnet": (3.00, 15.00),
    "claude-haiku-4-5": (1.00, 5.00),
    "claude-3-5-haiku": (0.80, 4.00),
    "claude-opus-4": (15.00, 75.00),
    "claude-3-opus": (15.00, 75.00),
    "gemini-2.5-pro": (1.25, 10.00),
    "gemini-2.5-flash": (0.30, 2.50),
    "amazon.nova-pro": (0.80, 3.20),
    "amazon.nova-lite": (0.06, 0.24),
    # Models on your own servers cost nothing per token.
    "ollama:*": (0.0, 0.0),
    "compatible:*": (0.0, 0.0),
}

MAX_ENTRIES = 500
_KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/@*+-]{0,119}")


class PriceError(ValueError):
    """A price table that cannot be saved."""


def prices_path() -> Path:
    from perfagent.config import get_settings

    home = (get_settings().perfagent_home or "").strip()
    return (Path(home).expanduser() if home else Path.home() / ".perfagent") / "ai-prices.json"


def saved_prices() -> dict[str, tuple[float, float]]:
    """Entries saved for this workspace; an unreadable file counts as none."""
    try:
        data = json.loads(prices_path().read_text(encoding="utf-8"))
        return validate(data.get("prices", {}))
    except (OSError, ValueError, AttributeError):
        return {}


def price_table() -> dict[str, tuple[float, float]]:
    return {**DEFAULT_PRICES, **saved_prices()}


def validate(prices: dict) -> dict[str, tuple[float, float]]:
    if not isinstance(prices, dict) or len(prices) > MAX_ENTRIES:
        raise PriceError(f"Prices must be a list of at most {MAX_ENTRIES} models.")
    clean: dict[str, tuple[float, float]] = {}
    for key, value in prices.items():
        name = str(key).strip().lower()
        if not _KEY.fullmatch(name):
            raise PriceError(f"{key!r} is not a model name.")
        try:
            pair = (float(value[0]), float(value[1]))
        except (TypeError, ValueError, IndexError, KeyError) as exc:
            raise PriceError(f"{key}: give an input and an output price per million tokens.") from exc
        if not all(0 <= number <= 10_000 for number in pair):
            raise PriceError(f"{key}: prices must be between 0 and 10,000 dollars per million tokens.")
        clean[name] = pair
    return clean


def save_prices(prices: dict) -> dict[str, tuple[float, float]]:
    """Replace this workspace's saved entries (defaults stay underneath)."""
    clean = validate(prices)
    path = prices_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    body = json.dumps({"prices": {key: list(value) for key, value in sorted(clean.items())}}, indent=2)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".ai-prices-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(body + "\n")
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise
    return clean


def price_for(model: str, provider: str = "", table: dict | None = None) -> tuple[float, float] | None:
    """(input, output) USD per million tokens, or None when the price is unknown."""
    table = price_table() if table is None else table
    name = (model or "").strip().lower()
    kind = (provider or "").strip().lower()
    if kind:
        if f"{kind}:{name}" in table:
            return table[f"{kind}:{name}"]
    matches = [key for key in table if ":" not in key and key in name]
    if matches:
        return table[max(matches, key=len)]
    if kind and f"{kind}:*" in table:
        return table[f"{kind}:*"]
    return None


# Anthropic bills prompt-cache writes at 1.25 times and reads at 0.1 times the input price.
CACHE_WRITE_FACTOR = 1.25
CACHE_READ_FACTOR = 0.10


def cost_usd(
    prompt_tokens: int,
    completion_tokens: int,
    model: str,
    provider: str = "",
    *,
    cache_write_tokens: int = 0,
    cache_read_tokens: int = 0,
) -> float | None:
    price = price_for(model, provider)
    if price is None:
        return None
    inputs = prompt_tokens + cache_write_tokens * CACHE_WRITE_FACTOR + cache_read_tokens * CACHE_READ_FACTOR
    return inputs / 1_000_000 * price[0] + completion_tokens / 1_000_000 * price[1]
