"""Compare the server's own measurements before and during a load test.

The numbers come from the client's monitoring (``observability/sources``): before the
run (the baseline), during it (mean and peak) and minute by minute, so the report can
set server latency and CPU beside the response times PerfAgent measured.
"""

from __future__ import annotations

import time
from math import fsum

from perfagent.config import get_settings
from perfagent.observability.sources import Series, ServerMetricsSource, SourceError, Window
from perfagent.observability.sources.prometheus import PrometheusSource


def configured_source(target: str, project_id: str | None = None) -> ServerMetricsSource | None:
    """The monitoring set up for this run, or None.

    The run's project comes first (Integrations, Server metrics). The global Prometheus
    settings are the fallback, used only for the one target they name.
    """
    from perfagent.observability.project_settings import project_source

    source = project_source(project_id)
    if source is not None:
        return source
    settings = get_settings()
    if (
        not settings.perfagent_prometheus_url
        or not settings.perfagent_prometheus_queries
        or target.rstrip("/") != settings.perfagent_observability_target.rstrip("/")
    ):
        return None
    return PrometheusSource(
        settings.perfagent_prometheus_url,
        settings.perfagent_prometheus_queries,
        settings.perfagent_prometheus_token,
    )


def _mean(values: list[float]) -> float | None:
    return fsum(values) / len(values) if values else None


def summarise(vendor: str, window: Window, series: list[Series], errors: list[str]) -> dict:
    metrics = []
    for item in series:
        baseline = [v for t, v in item.points if window.baseline_start <= t < window.start]
        during = [(t, v) for t, v in item.points if window.start <= t <= window.end]
        minutes: dict[int, list[float]] = {}
        for t, v in during:
            minutes.setdefault(int((t - window.start) // 60), []).append(v)
        metric = {
            "key": item.key,
            "name": item.label,
            "unit": item.unit,
            "baseline_mean": _mean(baseline),
            "run_mean": _mean([v for _, v in during]),
            "run_peak": max((v for _, v in during), default=None),
            "per_minute": [{"minute": m, "value": _mean(values)} for m, values in sorted(minutes.items())],
        }
        if item.error:
            metric["error"] = item.error
        metrics.append(metric)
    # Monitoring data often arrives a minute or more late: say so when the last minute is missing.
    has_points = any(item.points for item in series)
    last_minute = max(window.start, window.end - 60)
    pending = has_points and not any(t >= last_minute for item in series for t, _ in item.points)
    return {
        "source": vendor,
        "baseline_seconds": round(window.start - window.baseline_start),
        "baseline_start_ts": window.baseline_start,
        "run_start_ts": window.start,
        "run_end_ts": window.end,
        "fetched_at": time.time(),
        "pending": pending,
        "errors": errors,
        "metrics": metrics,
    }


def correlate(
    target: str,
    start: float | None,
    end: float | None,
    *,
    source: ServerMetricsSource | None = None,
    project_id: str | None = None,
) -> dict | None:
    """Server metrics for a run, or None when no monitoring is set up for its target."""
    if not start or not end or end < start:
        return None
    source = source or configured_source(target, project_id)
    if source is None:
        return None
    window = Window(baseline_start=start - source.baseline_seconds, start=start, end=end)
    try:
        series, errors = source.fetch(window), []
    except SourceError as error:
        series, errors = [], [error.safe_message]
    return summarise(source.vendor, window, series, errors)
