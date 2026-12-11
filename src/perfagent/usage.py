"""Token usage tracking for LLM calls.

Each provider records the tokens used by its most recent call in `last_usage`. The
GuardedProvider passes it through, and the API surfaces it per action (plan, chat,
dynamize, narrate) and in the audit trail, so users see what each AI step cost.

Costs come from the price table in ``perfagent.ai_prices``. A model with no price there
costs 0 here and is marked ``price_known: false``, so screens can say "price unknown".
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Usage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    model: str = ""
    provider: str = ""
    # Anthropic prompt cache: tokens written to and read from the cache, not in prompt_tokens.
    cache_write_tokens: int = 0
    cache_read_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens + self.cache_write_tokens + self.cache_read_tokens

    @property
    def price_known(self) -> bool:
        from perfagent.ai_prices import price_for

        return price_for(self.model, self.provider) is not None

    def cost_usd(self) -> float:
        """Cost from the price table; 0 when the model's price is unknown."""
        return self.priced() or 0.0

    def priced(self) -> float | None:
        """Cost from the price table, or None when the model's price is unknown."""
        from perfagent.ai_prices import cost_usd

        return cost_usd(
            self.prompt_tokens,
            self.completion_tokens,
            self.model,
            self.provider,
            cache_write_tokens=self.cache_write_tokens,
            cache_read_tokens=self.cache_read_tokens,
        )

    def summary(self) -> dict:
        return {
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "model": self.model,
            "cost_usd": round(self.cost_usd(), 5),
            "price_known": self.price_known,
        }


def extract_usage(response, model: str = "") -> Usage:
    """Pull token usage out of an OpenAI/Anthropic/Instructor response, best-effort.

    Instructor exposes the raw completion on `._raw_response`; OpenAI puts usage on
    `.usage` (prompt_tokens/completion_tokens); Anthropic uses input_tokens/
    output_tokens. We handle all shapes and fall back to zeros.
    """
    raw = getattr(response, "_raw_response", response)
    usage = raw.get("usage") if isinstance(raw, dict) else getattr(raw, "usage", None)
    if usage is None:
        return Usage(model=model)
    if isinstance(usage, dict):
        # Bedrock Converse replies are plain dicts: inputTokens / outputTokens.
        p = usage.get("inputTokens", usage.get("prompt_tokens", usage.get("input_tokens", 0)))
        c = usage.get("outputTokens", usage.get("completion_tokens", usage.get("output_tokens", 0)))
        return Usage(prompt_tokens=int(p or 0), completion_tokens=int(c or 0), model=model)

    write = int(getattr(usage, "cache_creation_input_tokens", 0) or 0)
    read = int(getattr(usage, "cache_read_input_tokens", 0) or 0)
    # OpenAI style
    p = getattr(usage, "prompt_tokens", None)
    c = getattr(usage, "completion_tokens", None)
    # Anthropic style
    if p is None:
        p = getattr(usage, "input_tokens", 0)
    if c is None:
        c = getattr(usage, "output_tokens", 0)
    return Usage(
        prompt_tokens=int(p or 0),
        completion_tokens=int(c or 0),
        model=model,
        cache_write_tokens=write,
        cache_read_tokens=read,
    )
