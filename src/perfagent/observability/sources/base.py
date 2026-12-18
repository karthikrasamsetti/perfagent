"""Types shared by every server-metrics source."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

# The names every APM source maps its own metrics to. Each one is optional.
STANDARD_METRICS: dict[str, tuple[str, str]] = {
    "latency_p95_ms": ("Server p95 response time", "ms"),
    "error_rate_pct": ("Server error rate", "%"),
    "throughput_rpm": ("Server throughput", "req/min"),
    "cpu_pct": ("CPU", "%"),
    "memory_pct": ("Memory", "%"),
    "db_time_ms": ("Database time", "ms"),
}


@dataclass(frozen=True)
class Window:
    """Epoch seconds (UTC). The baseline runs from ``baseline_start`` to ``start``."""

    baseline_start: float
    start: float
    end: float
    step: float = 60.0


@dataclass
class Series:
    key: str  # a STANDARD_METRICS key, or the tester's own query name
    label: str
    unit: str = ""
    points: list[tuple[float, float]] = field(default_factory=list)  # (epoch seconds, value)
    error: str = ""  # a safe reason this metric has no points; never holds a key


MS_METRICS = frozenset({"latency_p95_ms", "db_time_ms"})


def wants_ms(key: str, query: str) -> bool:
    """A time measure whose query does not scale itself: the source converts it to ms.

    Vendors report durations in seconds (Datadog, New Relic) or microseconds (Dynatrace).
    A query with its own ``*`` (such as ``* 1000``) is trusted as it is.
    """
    return key in MS_METRICS and "*" not in query


class SourceError(Exception):
    """A failure whose message is safe to show and store: no keys, no raw replies."""

    def __init__(self, safe_message: str) -> None:
        super().__init__(safe_message)
        self.safe_message = safe_message


class ServerMetricsSource(Protocol):
    vendor: str
    baseline_seconds: int

    def fetch(self, window: Window) -> list[Series]: ...
