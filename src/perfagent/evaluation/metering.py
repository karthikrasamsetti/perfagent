"""Cost, time and tokens of an evaluation run, measured around the provider.

``Meter`` wraps any provider (usually ``build_provider()``) and adds up every call's
tokens, priced cost and wall time, so each evaluation run reports what it cost to get
its score. Models with no known price are counted separately instead of guessed.
"""

from __future__ import annotations

import threading
import time


class Meter:
    def __init__(self, inner) -> None:
        self._inner = inner
        self._lock = threading.Lock()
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
            elapsed = time.perf_counter() - started
            # With parallel cases, last_usage may belong to another case's call; the totals
            # over a run are still right, as every call is counted once.
            usage = getattr(self._inner, "last_usage", None)
            tokens = int(getattr(usage, "total_tokens", 0) or 0) if usage is not None else 0
            try:
                cost = usage.priced() if usage is not None else None
            except Exception:  # noqa: BLE001
                cost = None
            with self._lock:
                self.seconds += elapsed
                self.calls += 1
                self.tokens += tokens
                if usage is not None and cost is None:
                    self.unpriced_calls += 1
                elif cost is not None:
                    self.cost_usd += cost

    def snapshot(self) -> dict:
        return {
            "calls": self.calls,
            "tokens": self.tokens,
            "cost_usd": round(self.cost_usd, 6),
            "unpriced_calls": self.unpriced_calls,
            "seconds": round(self.seconds, 2),  # model time summed over calls
        }
