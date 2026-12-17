"""Response times stay accurate with bounded memory, however long the run (S1)."""

from __future__ import annotations

import random

import numpy as np
import pytest

from perfagent.stats.aggregator import Aggregator
from perfagent.stats.samples import Samples
from perfagent.stats.timeline import latency_histogram


def _lognormal(n: int, seed: int = 7) -> list[float]:
    rng = random.Random(seed)
    return [rng.lognormvariate(4.0, 0.6) for _ in range(n)]  # about 55 ms median, long tail


def test_small_series_stay_exact_like_numpy():
    values = [12.5, 80.0, 33.3, 41.0, 500.0, 7.25]
    samples = Samples()
    for value in values:
        samples.append(value)
    assert samples.exact
    assert samples.percentiles([50, 95, 99]) == [float(v) for v in np.percentile(values, [50, 95, 99])]
    assert samples.mean() == pytest.approx(sum(values) / len(values))
    assert (samples.min, samples.max, len(samples)) == (7.25, 500.0, 6)


def test_large_series_fold_and_stay_within_half_a_percent():
    values = _lognormal(60_000)
    samples = Samples(exact_limit=1_000)
    for value in values:
        samples.append(value)
    assert not samples.exact
    for p, got in zip((50, 90, 95, 99, 99.9), samples.percentiles([50, 90, 95, 99, 99.9]), strict=True):
        assert got == pytest.approx(float(np.percentile(values, p)), rel=0.006)
    assert samples.max == max(values) and samples.min == min(values)
    assert samples.mean() == pytest.approx(sum(values) / len(values))


def test_zeros_count_as_zero_after_folding():
    samples = Samples(exact_limit=10)
    for _ in range(90):
        samples.append(0.0)
    for _ in range(10):
        samples.append(120.0)
    assert samples.percentile(50) == 0.0
    assert samples.percentile(99) == pytest.approx(120.0, rel=0.006)


def test_merging_exact_and_folded_series_keeps_every_count():
    first, second = Samples(exact_limit=500), Samples(exact_limit=500)
    for value in _lognormal(2_000, seed=1):
        first.append(value)
    for value in _lognormal(300, seed=2):
        second.append(value)
    first.merge(second)
    assert len(first) == 2_300
    assert int(first._counts.sum()) + first._zeros == 2_300


def test_histogram_from_a_folded_series_counts_every_request():
    values = _lognormal(30_000)
    samples = Samples(exact_limit=1_000)
    for value in values:
        samples.append(value)
    chart = latency_histogram(samples)
    assert sum(chart["counts"]) + chart["over"] == chart["total"] == 30_000
    exact = latency_histogram(values)
    assert chart["start_ms"] == pytest.approx(exact["start_ms"], rel=0.01)
    assert chart["over"] == pytest.approx(exact["over"], rel=0.1)


def test_a_long_run_keeps_memory_flat_and_numbers_right():
    aggregator = Aggregator()
    values = _lognormal(40_000)
    tags = {"name": "GET /products", "status": "200", "scenario": "browse"}
    for value in values:
        point = {"type": "Point", "data": {"time": "2026-12-17T10:00:00Z", "tags": tags}}
        aggregator.add_point({**point, "metric": "http_reqs", "data": {**point["data"], "value": 1}})
        aggregator.add_point({**point, "metric": "http_req_duration", "data": {**point["data"], "value": value}})
        aggregator.add_point({**point, "metric": "http_req_waiting", "data": {**point["data"], "value": value * 0.9}})
    snapshot = aggregator.snapshot()
    assert snapshot["requests"] == 40_000
    assert snapshot["latency"]["samples"] == 40_000
    assert snapshot["latency"]["p95_ms"] == pytest.approx(float(np.percentile(values, 95)), rel=0.006)
    endpoint = snapshot["per_endpoint"][0]
    assert endpoint["p95_ms"] == pytest.approx(float(np.percentile(values, 95)), rel=0.006)
    assert endpoint["timing_phases"]["waiting"]["avg_ms"] == pytest.approx(0.9 * sum(values) / len(values), abs=0.01)
    # Past the exact limit the stored values are gone: memory no longer grows per request.
    assert not aggregator._durations.exact
    histogram = snapshot["latency_histogram"]
    assert sum(histogram["counts"]) + histogram["over"] == 40_000
