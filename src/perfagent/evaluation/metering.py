"""Cost, time and tokens of an evaluation run, measured around the provider.

``Meter`` wraps any provider (usually ``build_provider()``) and adds up every call's
tokens, priced cost and wall time, so each evaluation run reports what it cost to get
its score. Models with no known price are counted separately instead of guessed.
"""

from __future__ import annotations

import time


class Meter:
    def __init__(self, inner) -> None:
        self._inner = inner
        self.reset()

    def reset(self) -> None:
        self.calls = 0
        self.tokens = 0
        self.cost_usd = 0.0
        self.unpriced_calls = 0
        self.seconds = 0.0

    def __getattr__(self, name):  # name, last_usage, last_redaction_counts, guard_report...
        return getattr(self._inner, name)

    def structured(self, *, response_model, system: str, user: str):
        started = time.perf_counter()
        try:
            return self._inner.structured(response_model=response_model, system=system, user=user)
        finally:
            self.seconds += time.perf_counter() - started
            self.calls += 1
            usage = getattr(self._inner, "last_usage", None)
            if usage is not None:
                self.tokens += int(getattr(usage, "total_tokens", 0) or 0)
                try:
                    cost = usage.priced()
                except Exception:  # noqa: BLE001
                    cost = None
                if cost is None:
                    self.unpriced_calls += 1
                else:
                    self.cost_usd += cost

    def snapshot(self) -> dict:
        return {
            "calls": self.calls,
            "tokens": self.tokens,
            "cost_usd": round(self.cost_usd, 6),
            "unpriced_calls": self.unpriced_calls,
            "seconds": round(self.seconds, 2),
        }
