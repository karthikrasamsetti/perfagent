"""Was the server the bottleneck? Findings from server metrics, the report chart, and refresh."""

from __future__ import annotations

import json

import pytest
from sqlalchemy.orm import Session

from perfagent.analyzer.diagnostics import server_findings
from perfagent.analyzer.report import _server_chart
from perfagent.db.models import RunResultRow


def _timeline(p95_by_minute: list[float]) -> dict:
    return {"points": [{"t": m * 60, "p95": v, "requests": 100} for m, v in enumerate(p95_by_minute)]}


def _metric(key: str, values: list[float], **extra) -> dict:
    return {
        "key": key,
        "name": key,
        "per_minute": [{"minute": m, "value": v} for m, v in enumerate(values)],
        "run_mean": sum(values) / len(values),
        "run_peak": max(values),
        **extra,
    }


def _server(*metrics, **extra) -> dict:
    return {"source": "datadog", "metrics": list(metrics), "errors": [], "pending": False, **extra}


CLIENT_SLOWS = _timeline([200, 210, 220, 600])  # minute 4 is 3x the start


def titles(findings) -> list[str]:
    return [f.title for f in findings]


def test_server_slowing_with_the_client_is_the_bottleneck():
    server = _server(_metric("latency_p95_ms", [150, 150, 160, 400]), _metric("cpu_pct", [40, 45, 50, 70]))
    [finding] = server_findings(server, CLIENT_SLOWS)
    assert finding.severity == "high" and finding.title == "The server was the bottleneck"
    assert "minute 4" in finding.detail and "600 ms" in finding.detail and "150 ms to 400 ms" in finding.detail
    assert "CPU was 70%" in finding.detail


def test_full_cpu_alone_is_enough():
    server = _server(_metric("cpu_pct", [60, 70, 80, 97]))
    [finding] = server_findings(server, CLIENT_SLOWS)
    assert finding.title == "The server was the bottleneck" and "CPU was nearly full" in finding.detail


def test_rising_database_time_is_enough():
    server = _server(_metric("db_time_ms", [20, 20, 25, 90]))
    assert titles(server_findings(server, CLIENT_SLOWS)) == ["The server was the bottleneck"]


def test_flat_server_points_outside_the_service():
    server = _server(_metric("latency_p95_ms", [150, 150, 152, 155]), _metric("cpu_pct", [30, 30, 35, 40]))
    [finding] = server_findings(server, CLIENT_SLOWS)
    assert finding.title == "The delay is outside the measured service" and finding.severity == "medium"


def test_no_client_slowdown_gives_no_verdict():
    server = _server(_metric("latency_p95_ms", [150, 150, 150, 150]))
    assert server_findings(server, _timeline([200, 205, 210, 215])) == []


def test_busy_load_machine_makes_server_numbers_inconclusive():
    server = _server(_metric("latency_p95_ms", [150, 150, 160, 400]))
    assert titles(server_findings(server, CLIENT_SLOWS, {"busy": True})) == ["Server metrics are not conclusive"]


def test_server_errors_and_late_data_are_reported():
    server = _server(_metric("error_rate_pct", [0.1, 0.2, 3, 5], baseline_mean=0.1), pending=True)
    assert titles(server_findings(server, _timeline([200, 200, 200]))) == [
        "The server's own error rate rose",
        "Server metrics may be incomplete",
    ]


def test_no_data_says_why():
    server = {"source": "datadog", "metrics": [], "errors": ["Datadog refused the key (HTTP 403)."], "pending": False}
    [finding] = server_findings(server, CLIENT_SLOWS)
    assert finding.title == "No server metrics for this run" and "HTTP 403" in finding.detail
    assert server_findings(None, CLIENT_SLOWS) == []


def test_report_chart_draws_client_server_and_cpu_without_script():
    server = _server(_metric("latency_p95_ms", [150, 150, 160, 400]), _metric("cpu_pct", [40, 45, 50, 70]))
    chart = _server_chart(server, CLIENT_SLOWS)
    assert chart.count("<polyline") == 3 and "CPU (right scale)" in chart and "<script" not in chart
    assert _server_chart(_server(), CLIENT_SLOWS) == ""


@pytest.fixture
def saved_run(setup):  # noqa: F811
    client, engine, *_ = setup
    payload = {
        "run_id": "run-1",
        "execution": {"run_start_ts": 1000.0, "run_end_ts": 1240.0},
        "snapshot": {"timeline": CLIENT_SLOWS},
        "diagnostics": {"findings": [{"severity": "low", "title": "Keep me", "detail": "", "recommendation": ""}]},
    }
    with Session(engine) as session:
        session.add(
            RunResultRow(
                id="run-1", plan_id="plan", target_base_url="http://fixture.test", report_json=json.dumps(payload)
            )
        )
        session.commit()
    return client, engine


def test_refresh_updates_the_saved_report(saved_run, monkeypatch):
    from perfagent.api import app as api

    client, engine = saved_run
    calls = []

    def fake_correlate(target, start, end, *, project_id=None):
        calls.append((target, start, end))
        return _server(_metric("latency_p95_ms", [150, 150, 160, 400]))

    monkeypatch.setattr(api, "correlate", fake_correlate)
    response = client.post("/api/runs/run-1/server-metrics/refresh")
    assert response.status_code == 200, response.text
    assert calls == [("http://fixture.test", 1000.0, 1240.0)]
    assert titles_of(response.json()["findings"]) == ["The server was the bottleneck", "Keep me"]
    # Refreshing again replaces, never duplicates, the server findings.
    client.post("/api/runs/run-1/server-metrics/refresh")
    with Session(engine) as session:
        stored = json.loads(session.get(RunResultRow, "run-1").report_json)
    assert titles_of(stored["diagnostics"]["findings"]) == ["The server was the bottleneck", "Keep me"]
    assert stored["diagnostics"]["server_metrics"]["source"] == "datadog"


def test_refresh_without_monitoring_says_how_to_connect(saved_run, monkeypatch):
    from perfagent.api import app as api

    client, _ = saved_run
    monkeypatch.setattr(api, "correlate", lambda *args, **kwargs: None)
    response = client.post("/api/runs/run-1/server-metrics/refresh")
    assert response.status_code == 409 and "Integrations" in response.text
    assert client.post("/api/runs/missing/server-metrics/refresh").status_code == 404


def titles_of(findings: list[dict]) -> list[str]:
    return [f["title"] for f in findings]


from tests.test_run_reliability import setup  # noqa: E402, F401
