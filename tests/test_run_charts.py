# ruff: noqa: E501
"""Run charts in the HTML export (R5): inline SVG, no script, accessible, escaped."""

from __future__ import annotations

import gzip
import json
import re
from pathlib import Path

from perfagent.analyzer.narrator import Narrative
from perfagent.analyzer.report import render_report_html
from perfagent.analyzer.run_charts import (
    fmt_time,
    integer_ticks,
    run_charts_html,
    sparkline,
    time_ticks,
)
from perfagent.stats import Aggregator

FIXTURE = Path(__file__).parent / "fixtures" / "k6_practice_points.jsonl.gz"


def _snapshot() -> dict:
    aggregator = Aggregator()
    with gzip.open(FIXTURE, "rt", encoding="utf-8") as handle:
        for line in handle:
            aggregator.add_point(json.loads(line))
    return aggregator.snapshot()


def test_charts_from_real_k6_series():
    html = run_charts_html(_snapshot(), [{"label": "Ramp up", "start_s": 0, "end_s": 4}])
    for title in (
        "Response time over time, with virtual users",
        "Throughput against virtual users",
        "Errors over time by status code",
        "Latency distribution",
        "Check pass rate per check",
        "Data sent and received",
        "Endpoints, slowest first, with p95 over time",
    ):
        assert title in html
    assert "<script" not in html.lower() and "javascript:" not in html.lower()
    # Every chart is an image with a title and a text alternative it points at.
    for svg in re.findall(r"<svg viewBox[^>]*>", html):
        assert 'role="img"' in svg and "aria-labelledby" in svg
    for key in re.findall(r'aria-labelledby="rc-(\w+)-t rc-\w+-s"', html):
        assert f'id="rc-{key}-s"' in html
    assert "Client errors (4xx): 401 × 64, 404 × 64" in html
    assert "✕ 0%" in html and "✓ 100%" in html
    assert "Virtual users peaked at 3." in html
    assert html.count('class="rc-spark"') == 3


def test_html_report_includes_charts_and_keeps_the_csp():
    snapshot = _snapshot()
    snapshot["per_endpoint"][0]["name"] = '<img src=x onerror="alert(1)">'
    snapshot["timeline"]["endpoints"][0]["name"] = snapshot["per_endpoint"][0]["name"]
    snapshot["checks"][0]["name"] = "</svg><script>alert(1)</script>"
    page = render_report_html(
        target="http://shop.test",
        tool="k6",
        snapshot=snapshot,
        verdict={},
        narrative=Narrative(headline="h", summary="s", observations=[], recommendations=[]),
    )
    assert "default-src 'none'" in page
    assert "<script" not in page and "<img" not in page
    assert 'href="#run-charts-title"' in page and 'id="run-charts-title"' in page


def test_no_series_means_no_time_charts():
    snapshot = _snapshot()
    snapshot.pop("timeline")
    html = run_charts_html(snapshot)
    assert "Latency distribution" in html and "Check pass rate per check" in html
    assert "Response time over time" not in html
    assert run_charts_html({}) == ""
    assert run_charts_html(None) == ""


def test_error_chart_is_left_out_when_nothing_failed():
    snapshot = _snapshot()
    for point in snapshot["timeline"]["points"]:
        point["errors"] = {}
    assert "Errors over time" not in run_charts_html(snapshot)


def test_axis_helpers():
    assert fmt_time(5) == "5s" and fmt_time(90) == "1m 30s" and fmt_time(3900) == "1h 5m"
    assert time_ticks(10) == [0, 2, 4, 6, 8, 10]
    assert len(time_ticks(3600)) <= 7
    assert integer_ticks(3.2) == [0, 1, 2, 3]
    assert all(float(t).is_integer() for t in integer_ticks(47))
    assert sparkline([None, 3]) == '<span class="rc-t">-</span>'
    assert 'aria-label="p95"' in sparkline([1, None, 3], label="p95")


def test_line_labels_never_overlap():
    import re

    from perfagent.analyzer.run_charts import LABEL_GAP, _direct_labels

    out = _direct_labels([("p50", 100.0, "#1"), ("p95", 101.0, "#2"), ("p99", 103.0, "#3")], 500)
    ys = [float(y) for y in re.findall(r'y="([\d.]+)"', out)]
    assert all(b - a >= LABEL_GAP - 0.01 for a, b in zip(ys, ys[1:], strict=False))
    assert abs(sum(ys) / 3 - (104 + 105 + 107) / 3) < 0.1  # rounded to 0.1 px
