# ruff: noqa: E501
"""Per-interval measurements for the run charts (R5): code owns every number.

k6 streams one JSON point per measurement, each with its own timestamp. The Timeline
groups those points into fixed time buckets by the point's own time (not by when the
line was read), so a chart shows what happened in each interval rather than a running
total. Buckets start one second wide; when a run grows past ``MAX_BUCKETS`` the width
doubles and neighbouring buckets merge, so a long run keeps a bounded, evenly spaced
series.

Each bucket keeps: requests and failed requests, latency percentiles (p50, p95, p99),
the peak virtual users, responses by error status (HTTP 4xx/5xx, and 0 for no response),
check passes and failures, iterations, bytes sent and received, and a per-endpoint
request count and p95 (at most ``MAX_ENDPOINTS`` names; the rest are grouped).

Percentiles of a bucket are computed once and cached until a new point lands in it, so
refreshing the live snapshot several times a second only recomputes the newest bucket.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime

import numpy as np

from perfagent.stats.samples import Samples

MAX_BUCKETS = 120
MAX_ENDPOINTS = 20
# Exact values per bucket before they fold into a histogram: keeps a long run's 120
# buckets x 21 endpoint series to a few tens of MB at most.
BUCKET_EXACT_LIMIT = 1_000
OTHER_ENDPOINTS = "(other endpoints)"

_TIMELINE_METRICS = {
    "http_req_duration",
    "http_reqs",
    "http_req_failed",
    "vus",
    "data_sent",
    "data_received",
    "checks",
    "iterations",
}


def _error_status(status: str) -> bool:
    return status == "0" or (len(status) == 3 and status.isascii() and status.isdecimal() and 400 <= int(status) <= 599)


class _Bucket:
    __slots__ = (
        "durations",
        "requests",
        "failed",
        "errors",
        "vus",
        "sent",
        "received",
        "checks_passed",
        "checks_failed",
        "iterations",
        "endpoints",
        "cache",
    )

    def __init__(self) -> None:
        self.durations = Samples(BUCKET_EXACT_LIMIT)
        self.requests = 0
        self.failed = 0
        self.errors: Counter = Counter()
        self.vus: int | None = None
        self.sent = 0
        self.received = 0
        self.checks_passed = 0
        self.checks_failed = 0
        self.iterations = 0
        # name -> [durations, requests]
        self.endpoints: dict[str, list] = {}
        self.cache: dict | None = None

    def merge(self, other: _Bucket) -> None:
        self.durations.merge(other.durations)
        self.requests += other.requests
        self.failed += other.failed
        self.errors.update(other.errors)
        if other.vus is not None:
            self.vus = max(self.vus or 0, other.vus)
        self.sent += other.sent
        self.received += other.received
        self.checks_passed += other.checks_passed
        self.checks_failed += other.checks_failed
        self.iterations += other.iterations
        for name, (durations, requests) in other.endpoints.items():
            mine = self.endpoint(name)
            mine[0].merge(durations)
            mine[1] += requests
        self.cache = None

    def endpoint(self, name: str) -> list:
        entry = self.endpoints.get(name)
        if entry is None:
            entry = self.endpoints[name] = [Samples(BUCKET_EXACT_LIMIT), 0]
        return entry

    def stats(self) -> dict:
        if self.cache is None:
            p50, p95, p99 = (
                (round(v, 2) for v in self.durations.percentiles([50, 95, 99]))
                if self.durations
                else (None, None, None)
            )
            self.cache = {
                "p50": p50,
                "p95": p95,
                "p99": p99,
                "endpoints": {
                    name: (requests, round(durations.percentile(95), 2) if durations else None)
                    for name, (durations, requests) in self.endpoints.items()
                },
            }
        return self.cache


class Timeline:
    """Buckets k6 points by their timestamp into an evenly spaced, bounded series."""

    def __init__(self, max_buckets: int = MAX_BUCKETS, max_endpoints: int = MAX_ENDPOINTS) -> None:
        self.max_buckets = max(2, max_buckets)
        self.max_endpoints = max_endpoints
        self.width = 1
        self.start: int | None = None
        self.last_offset = 0
        self._buckets: dict[int, _Bucket] = {}
        self._endpoint_names: list[str] = []
        self._time_cache: tuple[str, int] | None = None

    def _second(self, stamp) -> int | None:
        """Whole epoch second of an RFC 3339 k6 timestamp (fractions are ignored)."""
        if not isinstance(stamp, str) or len(stamp) < 20:
            return None
        # Everything after the seconds is a fraction and then the zone; only the zone matters.
        head, rest = stamp[:19], stamp[19:]
        if rest[:1] == ".":
            index = 1
            while index < len(rest) and rest[index].isdigit():
                index += 1
            rest = rest[index:]
        key = head + rest
        if self._time_cache and self._time_cache[0] == key:
            return self._time_cache[1]
        try:
            second = int(datetime.fromisoformat(key.replace("Z", "+00:00")).timestamp())
        except ValueError:
            return None
        self._time_cache = (key, second)
        return second

    def _compact(self) -> None:
        merged: dict[int, _Bucket] = {}
        for index in sorted(self._buckets):
            target = merged.get(index // 2)
            if target is None:
                merged[index // 2] = self._buckets[index]
                self._buckets[index].cache = None
            else:
                target.merge(self._buckets[index])
        self._buckets = merged
        self.width *= 2

    def _endpoint_name(self, name: str) -> str:
        if name in self._endpoint_names:
            return name
        if len(self._endpoint_names) < self.max_endpoints:
            self._endpoint_names.append(name)
            return name
        return OTHER_ENDPOINTS

    def add_point(self, obj: dict) -> None:
        metric = obj.get("metric")
        if metric not in _TIMELINE_METRICS:
            return
        data = obj.get("data") or {}
        value = data.get("value")
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            return
        second = self._second(data.get("time"))
        if second is None:
            return
        if self.start is None:
            self.start = second
        # Points can arrive slightly out of order; anything before the first second joins bucket 0.
        offset = max(0, second - self.start)
        while offset // self.width >= self.max_buckets:
            self._compact()
        self.last_offset = max(self.last_offset, offset)
        bucket = self._buckets.get(offset // self.width)
        if bucket is None:
            bucket = self._buckets[offset // self.width] = _Bucket()
        bucket.cache = None
        tags = data.get("tags") or {}
        if metric == "http_req_duration":
            bucket.durations.append(float(value))
            bucket.endpoint(self._endpoint_name(str(tags.get("name", "(unnamed)"))))[0].append(float(value))
        elif metric == "http_reqs":
            bucket.requests += int(value)
            bucket.endpoint(self._endpoint_name(str(tags.get("name", "(unnamed)"))))[1] += int(value)
            status = str(tags.get("status", ""))
            if _error_status(status):
                bucket.errors[status] += int(value)
        elif metric == "http_req_failed":
            if value:
                bucket.failed += int(value)
        elif metric == "vus":
            bucket.vus = max(bucket.vus or 0, int(value))
        elif metric == "data_sent":
            bucket.sent += int(value)
        elif metric == "data_received":
            bucket.received += int(value)
        elif metric == "checks":
            if value:
                bucket.checks_passed += 1
            else:
                bucket.checks_failed += 1
        elif metric == "iterations":
            bucket.iterations += int(value)

    def series(self) -> dict | None:
        """The evenly spaced series, oldest first, or None before any point arrived."""
        if self.start is None:
            return None
        count = self.last_offset // self.width + 1
        points = []
        endpoints = {
            name: {"name": name, "requests": [], "p95": []} for name in self._endpoint_names + [OTHER_ENDPOINTS]
        }
        for index in range(count):
            bucket = self._buckets.get(index) or _Bucket()
            # The newest bucket may cover only part of its width.
            seconds = self.width if index < count - 1 else self.last_offset - index * self.width + 1
            stats = bucket.stats()
            points.append(
                {
                    "t": index * self.width,
                    "seconds": seconds,
                    "requests": bucket.requests,
                    "rps": round(bucket.requests / seconds, 2),
                    "p50": stats["p50"],
                    "p95": stats["p95"],
                    "p99": stats["p99"],
                    "vus": bucket.vus,
                    "failed": bucket.failed,
                    "errors": dict(sorted(bucket.errors.items())),
                    "checks_passed": bucket.checks_passed,
                    "checks_failed": bucket.checks_failed,
                    "iterations": bucket.iterations,
                    "sent": bucket.sent,
                    "received": bucket.received,
                }
            )
            for name, series in endpoints.items():
                requests, p95 = stats["endpoints"].get(name, (0, None))
                series["requests"].append(requests)
                series["p95"].append(p95)
        return {
            "version": 1,
            "bucket_seconds": self.width,
            "points": points,
            "endpoints": [series for series in endpoints.values() if any(series["requests"])],
        }


def latency_histogram(durations, max_bins: int = 24) -> dict | None:
    """Request durations in evenly sized bins from the fastest request up to p99.

    Bin widths are 1, 2, 2.5 or 5 times a power of ten so labels read cleanly. Slower
    requests than the last bin are counted in ``over`` (with ``max_ms``), so one extreme
    outlier does not flatten the rest of the chart.
    """
    if not isinstance(durations, Samples):
        samples = Samples(exact_limit=len(durations) if hasattr(durations, "__len__") else 10_000)
        for value in durations:
            samples.append(value)
        durations = samples
    if not durations:
        return None
    low, high = durations.min, durations.percentile(99)
    span = max(high - low, 1e-3)
    raw = span / max(1, max_bins - 1)
    power = 10 ** np.floor(np.log10(raw))
    step = next(m * power for m in (1, 2, 2.5, 5, 10) if m * power >= raw)
    step = float(round(step, 6)) or 0.001
    # Floating-point multiplication can put a bucket boundary above the minimum.
    start = min(low, float(np.floor(low / step) * step))
    bins = max(1, min(max_bins, int(np.floor((high - start) / step)) + 1))
    counts, over = durations.histogram(start, step, bins)
    return {
        "start_ms": round(start, 6),
        "bin_ms": step,
        "counts": counts,
        "over": over,
        "max_ms": round(durations.max, 2),
        "total": len(durations),
    }
