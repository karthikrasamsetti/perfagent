# ruff: noqa: E501
"""Per-interval run series (R5 charts), checked against real k6 output.

The fixture is k6 v1.3 ``--out json`` from a 10-second run against the practice shop
(three named endpoints: one 200, one expected-404, one 401 without sign-in; four checks;
up to three virtual users). Only the metrics the charts use are kept.
"""

from __future__ import annotations

import gzip
import json
from collections import Counter
from pathlib import Path

import numpy as np

from perfagent.stats import Aggregator
from perfagent.stats.timeline import MAX_ENDPOINTS, OTHER_ENDPOINTS, Timeline, latency_histogram

FIXTURE = Path(__file__).parent / "fixtures" / "k6_practice_points.jsonl.gz"


def _points() -> list[dict]:
    with gzip.open(FIXTURE, "rt", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _snapshot() -> dict:
    aggregator = Aggregator()
    for point in _points():
        aggregator.add_point(point)
    return aggregator.snapshot()


def _point(metric: str, second: int, value: float, **tags) -> dict:
    stamp = f"2026-12-03T10:{second // 60:02d}:{second % 60:02d}.250000+00:00"
    return {"type": "Point", "metric": metric, "data": {"time": stamp, "value": value, "tags": tags}}


def test_real_k6_series_adds_up_to_the_run_totals():
    snapshot = _snapshot()
    timeline = snapshot["timeline"]
    points = timeline["points"]
    assert timeline["version"] == 1 and timeline["bucket_seconds"] == 1
    assert 10 <= len(points) <= 12
    assert [p["t"] for p in points] == list(range(len(points)))

    assert sum(p["requests"] for p in points) == snapshot["requests"] == 192
    assert sum(p["failed"] for p in points) == 128  # the 404s and the 401s
    assert sum(p["checks_passed"] + p["checks_failed"] for p in points) == snapshot["checks_total"]
    assert sum(p["checks_passed"] for p in points) == snapshot["checks_passed"]
    assert sum(p["sent"] for p in points) == snapshot["bytes_sent"]
    assert sum(p["received"] for p in points) == snapshot["bytes_received"]
    assert sum(p["iterations"] for p in points) == snapshot["iterations"]

    errors = Counter()
    for p in points:
        errors.update(p["errors"])
    assert errors == {"401": 64, "404": 64}
    assert max(p["vus"] or 0 for p in points) == snapshot["observed_peak_vus"] == 3
    for p in points:
        assert p["rps"] == round(p["requests"] / p["seconds"], 2)
        if p["requests"]:
            assert p["p50"] <= p["p95"] <= p["p99"]

    endpoints = {e["name"]: e for e in timeline["endpoints"]}
    assert set(endpoints) == {"List products", "Missing product", "Search"}
    per_endpoint = {e["name"]: e["requests"] for e in snapshot["per_endpoint"]}
    for name, series in endpoints.items():
        assert len(series["requests"]) == len(series["p95"]) == len(points)
        assert sum(series["requests"]) == per_endpoint[name]


def test_bucket_percentiles_match_the_raw_requests_in_that_second():
    points = _points()
    timeline = Timeline()
    for point in points:
        timeline.add_point(point)
    series = timeline.series()
    start = timeline.start
    by_second: dict[int, list[float]] = {}
    for point in points:
        if point["metric"] == "http_req_duration":
            second = timeline._second(point["data"]["time"])
            by_second.setdefault(second - start, []).append(point["data"]["value"])
    for p in series["points"]:
        values = by_second.get(p["t"])
        if values:
            assert p["p95"] == round(float(np.percentile(values, 95)), 2)
            assert p["p50"] == round(float(np.percentile(values, 50)), 2)


def test_long_runs_merge_buckets_and_keep_totals():
    timeline = Timeline(max_buckets=120)
    for second in range(300):
        timeline.add_point(_point("http_reqs", second, 1, name="Home", status="200" if second % 10 else "503"))
        timeline.add_point(_point("http_req_duration", second, float(second), name="Home"))
        timeline.add_point(_point("vus", second, second // 30 + 1))
    series = timeline.series()
    assert series["bucket_seconds"] == 4
    assert len(series["points"]) == 75 <= 120
    assert sum(p["requests"] for p in series["points"]) == 300
    assert sum(sum(p["errors"].values()) for p in series["points"]) == 30
    first = series["points"][0]
    assert first["seconds"] == 4 and first["rps"] == 1.0
    assert first["p50"] == round(float(np.percentile([0, 1, 2, 3], 50)), 2)
    assert series["points"][-1]["vus"] == 10
    assert series["points"][-1]["t"] == 296


def test_partial_last_bucket_reports_its_real_rate():
    timeline = Timeline(max_buckets=4)
    for second in range(9):
        timeline.add_point(_point("http_reqs", second, 2, name="Home", status="200"))
    series = timeline.series()
    assert series["bucket_seconds"] == 4
    last = series["points"][-1]
    assert last["t"] == 8 and last["seconds"] == 1 and last["rps"] == 2.0


def test_timestamps_out_of_order_bad_or_in_other_formats():
    timeline = Timeline()
    timeline.add_point(
        {"metric": "http_reqs", "data": {"time": "2026-12-03T10:00:05.123456789Z", "value": 1, "tags": {}}}
    )
    timeline.add_point({"metric": "http_reqs", "data": {"time": "2026-12-03T10:00:04.9Z", "value": 1, "tags": {}}})
    timeline.add_point({"metric": "http_reqs", "data": {"time": "2026-12-03T15:30:07+05:30", "value": 1, "tags": {}}})
    timeline.add_point({"metric": "http_reqs", "data": {"time": "yesterday", "value": 1, "tags": {}}})
    timeline.add_point({"metric": "http_reqs", "data": {"value": 1, "tags": {}}})
    timeline.add_point({"metric": "group_duration", "data": {"time": "2026-12-03T10:00:05Z", "value": 1}})
    series = timeline.series()
    assert [p["requests"] for p in series["points"]] == [2, 0, 1]


def test_endpoint_series_are_capped():
    timeline = Timeline()
    for index in range(MAX_ENDPOINTS + 5):
        timeline.add_point(_point("http_reqs", 0, 1, name=f"Step {index}", status="200"))
    names = [e["name"] for e in timeline.series()["endpoints"]]
    assert len(names) == MAX_ENDPOINTS + 1 and names[-1] == OTHER_ENDPOINTS
    assert timeline.series()["endpoints"][-1]["requests"] == [5]


def test_empty_timeline_and_snapshot():
    assert Timeline().series() is None
    snapshot = Aggregator().snapshot()
    assert snapshot["timeline"] is None and snapshot["latency_histogram"] is None
    assert snapshot["latency"]["p95_ms"] == 0.0


def test_latency_histogram_on_real_data():
    durations = [p["data"]["value"] for p in _points() if p["metric"] == "http_req_duration"]
    histogram = latency_histogram(durations)
    assert sum(histogram["counts"]) + histogram["over"] == histogram["total"] == len(durations)
    mantissa = histogram["bin_ms"] / 10 ** np.floor(np.log10(histogram["bin_ms"]))
    assert round(float(mantissa), 6) in (1, 2, 2.5, 5)
    assert histogram["start_ms"] <= min(durations)
    assert len(histogram["counts"]) <= 24
    assert histogram["max_ms"] == round(max(durations), 2)
    assert _snapshot()["latency_histogram"] == histogram


def test_latency_histogram_keeps_outliers_out_of_the_bins():
    histogram = latency_histogram([10.0] * 99 + [10.5] * 99 + [5000.0] * 2)
    assert histogram["over"] == 2 and histogram["max_ms"] == 5000.0
    assert sum(histogram["counts"]) == 198
    single = latency_histogram([42.0])
    assert sum(single["counts"]) + single["over"] == 1


def test_latency_histogram_preserves_single_fractional_sample():
    histogram = latency_histogram([0.013])
    assert histogram["start_ms"] <= 0.013
    assert histogram["counts"] == [1]
    assert histogram["over"] == 0
