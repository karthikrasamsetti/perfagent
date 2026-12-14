"""Reporting projection + coverage logic. No LLM, no k6; runs offline."""

from datetime import datetime, timezone

import pytest

from perfagent.db.models import RunRecord, RunStatus
from perfagent.reporting.service import Role, project


@pytest.fixture
def run() -> RunRecord:
    return RunRecord(
        run_id="r-1",
        scenario="checkout",
        environment="prod",
        target_url="https://x",
        load_tool="k6",
        status=RunStatus.PASSED,
        started_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        p50_ms=90,
        p90_ms=200,
        p95_ms=250,
        p99_ms=400,
        error_rate=0.01,
        rps=120,
        max_vus=50,
        total_requests=10_000,
        verdict="PASS",
    )


def test_executive_hides_internals(run):
    v = project(run, Role.EXECUTIVE)
    assert "verdict" in v and "p95_ms" in v
    assert "target_url" not in v and "total_requests" not in v


def test_qa_lead_sees_coverage_and_thresholds(run):
    v = project(run, Role.QA_LEAD)
    assert {"p99_ms", "coverage", "thresholds"} <= set(v)
    assert "ai_narrative" not in v  # narrative is engineer-only


def test_engineer_sees_all(run):
    v = project(run, Role.ENGINEER)
    assert "target_url" in v and "ai_narrative" in v


def test_viewer_minimal(run):
    v = project(run, Role.VIEWER)
    assert set(v) == {"run_id", "scenario", "status", "verdict", "p95_ms"}


def test_status_serialized_to_str(run):
    assert project(run, Role.QA_LEAD)["status"] == "passed"


def test_download_renders_saved_journey_checks_and_timing_without_inventing_values():
    from perfagent.analyzer.narrator import Narrative
    from perfagent.analyzer.report import render_report_html

    report = render_report_html(
        target="https://fixture.test",
        tool="k6",
        execution={"test_name": "Checkout", "environment": "staging"},
        snapshot={
            "requests": 2,
            "bytes_received": 1024,
            "per_endpoint": [
                {
                    "name": "Order",
                    "requests": 2,
                    "failed": 1,
                    "p95_ms": 250,
                    "status_codes": {"200": 1, "503": 1},
                    "timing_phases": {"waiting": {"avg_ms": 90, "p95_ms": 110}},
                }
            ],
            "per_journey": [{"name": "Checkout journey", "requests": 2, "failed": 1}],
            "checks": [{"name": "order.id exists", "passed": 1, "failed": 1}],
        },
        verdict={"overall_passed": False},
        narrative=Narrative(headline="Failed", summary="One request failed."),
        server_metrics={"metrics": [{"name": "CPU <peak> (%)", "baseline_mean": 0, "run_mean": None}]},
    )
    assert "Checkout journey" in report
    assert "order.id exists" in report
    assert "503: 1" in report
    assert "waiting" in report and "110" in report
    assert "Bytes received 1024" in report
    assert "Environment staging" in report
    assert "CPU &lt;peak&gt; (%)</th><td>0</td><td>Unavailable</td>" in report
    assert "Unavailable" in report and "0.00%" not in report


def test_report_leads_with_saved_explanation_and_orders_breaches_first():
    from perfagent.analyzer.narrator import Narrative
    from perfagent.analyzer.report import render_report_html
    from perfagent.analyzer.report_evidence import report_evidence

    verdict = {
        "overall_passed": False,
        "checks": [
            {"metric": "error_rate", "op": "<", "target": 0.01, "actual": 0, "passed": True},
            {"metric": "p95_ms", "op": "<=", "target": 300, "actual": 420, "passed": False},
        ],
    }
    payload = {
        "verdict": verdict,
        "execution": {"target_request_rate": 15},
        "snapshot": {"rps": 12.8},
        "status": "finished",
    }
    evidence = report_evidence(payload)
    assert [rule["metric"] for rule in evidence["thresholds"]] == ["p95_ms", "error_rate"]
    assert evidence["passed_count"] == 1
    assert evidence["metrics"]["target_rps"] == 15

    html = render_report_html(
        target="https://fixture.test",
        tool="k6",
        snapshot=payload["snapshot"],
        execution={
            **payload["execution"],
            "planned_phases": [
                {"label": "Ramp up", "start_s": 0, "end_s": 5},
                {"label": "Steady state", "start_s": 5, "end_s": 15},
            ],
        },
        status="finished",
        verdict=verdict,
        samples=[
            {"t": 15, "rps": 12.8, "p95": 420, "dropped_iterations": 2},
            {"t": 5, "rps": 10.0, "p95": 300, "dropped_iterations": 0},
        ],
        narrative=Narrative(headline="Latency limit breached", summary="p95 reached 420 ms."),
    )
    assert html.index("What happened") < html.index("p95 reached 420 ms.") < html.index("Threshold results")
    assert html.index("<td>p95_ms</td>") < html.index("<td>error_rate</td>")
    assert "goal 15 req/s across the run · measured 12.80 req/s" in html
    assert '<h2 id="traffic-delivery">Traffic delivery</h2>' in html
    assert "<td>15 req/s</td><td>12.8 req/s</td><td>2.2 req/s</td>" in html
    assert "<td>15</td><td>12.8</td><td>420</td><td>Unavailable</td>" in html
    assert "Planned phases · Ramp up 0–5 s" in html and 'class="phase-line"' in html
    assert "<figcaption>p95 latency (ms)</figcaption>" in html
    assert 'href="#run-timeline">First recorded dropped iterations at 15 s (2 cumulative).' in html
    assert 'class="phase-line drop-line"' in html


def test_traffic_delivery_distinguishes_vu_and_sample_evidence_from_rates():
    from perfagent.analyzer.report_evidence import traffic_delivery

    execution = {
        "target_request_rate": 15,
        "planned_iteration_rate": 7.5,
        "peak_users": 8,
        "planned_phases": [{"start_s": 2, "end_s": 10, "label": "Steady state"}],
    }
    snapshot = {
        "rps": 11,
        "iterations_per_second": 5.5,
        "observed_peak_vus": 8,
        "dropped_iterations": 6,
        "latency": {"p95_ms": 420},
    }
    samples = [
        {"t": 9, "dropped_iterations": 6},
        {"t": 4, "p95": 302, "rps": 10, "active_vus": 7, "dropped_iterations": 1},
    ]
    delivery = traffic_delivery(execution, snapshot, samples, "stopped")
    assert [rate["shortfall"] for rate in delivery["rates"]] == [4, 2]
    assert delivery["status"] == "stopped"
    assert delivery["first_drop"] == {
        "elapsed_s": 4,
        "count": 1,
        "phase": "Steady state",
        "active_vus": 7,
        "p95_ms": 302,
        "rps": 10,
    }
    assert traffic_delivery({**execution, "script_edited": True}, snapshot, samples, "finished")["rates"] == []
    assert traffic_delivery({**execution, "mode": "smoke"}, {}, [], "finished") is None
    assert traffic_delivery(execution, {}, [], "running")["rates"][0]["shortfall"] is None


def test_peak_season_hold_uses_requests_in_the_measured_window():
    from perfagent.analyzer.report_evidence import report_evidence
    from perfagent.api.run_inputs import planned_phases
    from perfagent.generator.k6_renderer import render_k6
    from perfagent.planner.planner import draft_plan_without_ai
    from perfagent.planner.spec import PlanRequest

    request = PlanRequest(
        target_base_url="http://localhost:8000",
        endpoints=[{"path": "/checkout"}],
        duration_seconds=60,
        target_request_rate=125,
        ramp_request_rate=True,
    )
    model = draft_plan_without_ai(request).load_model
    script = render_k6(model)
    assert "count>=4500" in script and "recordSteadyResponse(125);" in script
    phases = planned_phases(model)
    assert [(p["label"], p["end_s"]) for p in phases] == [("Ramp up", 12), ("Steady state", 48), ("Ramp down", 60)]
    payload = {
        "status": "finished",
        "execution": {"target_request_rate": 125, "planned_phases": phases},
        "snapshot": {
            "steady_requests": 4500,
            "rps": 100,
            "requests": 6000,
            "per_endpoint": [{"status_codes": {"500": 60, "404": 30, "200": 5910}}],
        },
    }
    evidence = report_evidence(payload)
    assert evidence["traffic_delivery"]["objective"].startswith("Target met")
    assert evidence["http_statuses"][0] == {"status": "500", "count": 60, "percent": 1.0}
    payload["snapshot"]["steady_requests"] = 4400
    assert report_evidence(payload)["traffic_delivery"]["objective"].startswith("Below target")
    del payload["snapshot"]["steady_requests"]
    assert report_evidence(payload)["traffic_delivery"]["objective"].startswith("Insufficient evidence")


def test_approval_evidence_requires_same_scope_and_completed_run():
    from perfagent.analyzer.requirements import requirement_results

    rule = {
        "id": "checkout-budget",
        "metric": "error_rate",
        "op": "<",
        "target": 0.01,
        "step": "Checkout",
        "journey": "",
    }
    execution = {"approved_requirements": [rule]}
    measured = {**rule, "actual": 0.02, "passed": False}
    (row,) = requirement_results(execution, [measured], "finished")
    assert (row["limit"], row["measured"], row["result"]) == ("< 1%", "2%", "Breached")
    for status, check in [("stopped", measured), ("finished", {**measured, "step": "Login"})]:
        (row,) = requirement_results(execution, [check], status)
        assert row["result"] == "Insufficient evidence"
    assert requirement_results({**execution, "script_edited": True}, [measured], "finished") == []


def test_sustained_windows_expose_stall_hidden_by_passing_average():
    from perfagent.analyzer.report_evidence import steady_consistency

    hold = {"start_s": 2, "end_s": 6, "target_rps": 5}
    snapshot = {"steady_buckets": {"0": 10, "3": 10}, "steady_requests": 20}
    result = steady_consistency(snapshot, hold, "finished")
    assert (result["covered"], result["met"], result["longest"]) == (4, 2, 2)
    assert result["windows"][1]["rate"] == 0
    assert steady_consistency({}, hold, "finished")["covered"] == 0
    assert steady_consistency(snapshot, hold, "stopped") is None


def test_failure_investigation_keeps_transport_http_and_check_counts_distinct():
    from perfagent.analyzer.report_evidence import report_evidence
    from perfagent.stats.aggregator import Aggregator

    agg = Aggregator()
    for status in ("200", "429", "0"):
        tags = {"name": "checkout", "status": status}
        for metric in ("http_reqs", "http_req_duration"):
            agg.add_point({"metric": metric, "data": {"value": 1, "tags": tags}})
    agg.add_point(
        {
            "metric": "checks",
            "data": {
                "value": 0,
                "tags": {"perfagent_endpoint": "checkout", "check": "order exists", "perfagent_phase": "Steady state"},
            },
        }
    )
    evidence = report_evidence({"snapshot": agg.snapshot()})
    rows = {r["signal"]: r for r in evidence["failure_groups"]}
    assert rows["HTTP 429"]["share"] == "33.33% of endpoint requests"
    assert rows["No HTTP response"]["count"] == 1
    assert rows["order exists"]["phase"] == "Steady state"
    assert all(row["status"] != "0" for row in evidence["http_statuses"])


def test_stakeholder_verdict_prioritizes_failed_test_and_blocked_budget():
    from perfagent.analyzer.report_evidence import stakeholder_summary

    run = {
        "status": "finished",
        "verdict": {
            "overall_passed": False,
            "checks": [{"metric": "error_rate", "passed": False, "actual": 1, "op": "<", "target": 0.05}],
        },
        "snapshot": {"requests": 6, "failed": 6, "per_endpoint": [{"status_codes": {"404": 6}}]},
        "release_readiness": {"status": "needs_evidence"},
    }
    result = stakeholder_summary(run)
    assert result["headline"] == "Test failed · 6 of 6 requests returned HTTP 404"
    assert result["reasons"] == ["6 of 6 requests failed.", "HTTP 404 × 6", "Error rate measured 100% (required < 5%)."]
    run["verdict"] = {"overall_passed": True}
    run["release_readiness"] = {
        "status": "blocked",
        "rules": [
            {"name": "p95 change from baseline", "actual": 117.39, "limit": 50, "unit": "%", "op": "≤", "passed": False}
        ],
    }
    assert stakeholder_summary(run)["headline"] == "Release blocked"
    assert "117.4 % (allowed ≤ 50 %)" in stakeholder_summary(run)["reasons"][-1]
    assert stakeholder_summary({**run, "status": "stopped"})["headline"] == "Run stopped · partial results"


@pytest.mark.parametrize(
    "status,expected",
    [
        ("finished", "Steady-state HTTP throughput is measured during the hold."),
        ("stopped", "Partial run averages. The full workload was not completed."),
    ],
)
def test_html_traffic_caption_matches_measurement_window(status, expected):
    from perfagent.analyzer.narrator import Narrative
    from perfagent.analyzer.report import render_report_html

    html = render_report_html(
        target="http://fixture.test",
        tool="k6",
        status=status,
        execution={"planned_phases": [{"label": "Steady state", "target_rps": 125, "start_s": 12, "end_s": 48}]},
        snapshot={"steady_requests": 4500},
        verdict={"checks": []},
        narrative=Narrative(headline="Checkout", summary="Checkout workload."),
    )
    assert expected in html


@pytest.mark.parametrize(
    "failed,status,headline",
    [
        (0, "finished", "Test passed"),
        (2, "finished", "Test failed"),
        (2, "stopped", "Run stopped · partial results"),
    ],
)
def test_ci_and_local_reports_agree_on_business_failures(failed, status, headline):
    import json

    from perfagent.analyzer.ci_summary import parse_ci_summary
    from perfagent.analyzer.narrator import Narrative
    from perfagent.analyzer.report import render_report_html
    from perfagent.analyzer.report_evidence import report_evidence
    from perfagent.stats.aggregator import Aggregator

    local = Aggregator()
    for request in range(10):
        for metric, value in [
            ("http_reqs", 1),
            ("http_req_failed", 0),
            ("errors", int(request < failed)),
            ("checks", int(request >= failed)),
        ]:
            local.add_point({"metric": metric, "data": {"value": value, "tags": {"name": "checkout"}}})
    metrics = {
        "http_reqs": {"count": 10, "rate": 1},
        "http_req_duration": {"p(95)": 7},
        "http_req_failed": {"value": 0, "passes": 0, "fails": 10},
        "errors": {
            "value": failed / 10,
            "passes": failed,
            "fails": 10 - failed,
            "thresholds": {"rate<0.05": bool(failed)},
        },
        "checks": {"value": 1 - failed / 10, "passes": 10 - failed, "fails": failed},
    }
    ci, verdict, _ = parse_ci_summary(json.dumps({"metrics": metrics, "state": {"testRunDurationMs": 25200}}).encode())
    assert ci["elapsed_s"] == 25.2
    for snapshot in (ci, local.snapshot()):
        assert snapshot["failed"] == failed
        assert snapshot["error_rate"] == pytest.approx(failed / 10)
        payload = dict(snapshot=snapshot, verdict=verdict, status=status)
        evidence = report_evidence(payload)["stakeholder_summary"]
        assert evidence["headline"] == headline
        html = render_report_html(
            target="http://fixture.test",
            tool="k6",
            narrative=Narrative(headline="Checkout", summary="Checkout run."),
            **payload,
        )
        assert headline in html
        if failed:
            impact = next(reason for reason in evidence["reasons"] if reason.startswith("2 of 10 requests failed"))
            assert impact in html
    for metric in ("http_req_failed", "errors"):
        del metrics[metric]["passes"]
    sparse, _, _ = parse_ci_summary(json.dumps({"metrics": metrics}).encode())
    assert "failed" not in sparse


def test_failure_log_correlation_requires_matching_endpoint_and_status():
    from perfagent.analyzer.report_evidence import report_evidence

    snapshot = {"per_endpoint": [{"name": "checkout", "requests": 1, "status_codes": {"500": 1}}]}
    lines = [
        f"[FAIL][VU 1] {endpoint} — GET status {status} · 2.5 ms · error code 1500 secret-tail"
        for endpoint, status in [("browse", 500), ("checkout", 404), ("checkout", 500)]
    ]
    (row,) = report_evidence({"snapshot": snapshot, "logs": lines})["failure_groups"]
    assert row["log_example"] == {"line": 3, "detail": "VU 1 · GET · status 500 · 2.5 ms · error code 1500"}


def test_journey_shortfall_visible_when_overall_hold_meets_target():
    from perfagent.analyzer.report_evidence import traffic_delivery

    execution = {
        "planned_phases": [{"label": "Steady state", "start_s": 1, "end_s": 3, "target_rps": 10}],
        "journey_rate_targets": {"checkout": 4, "browse": 6},
    }
    snapshot = {
        "steady_requests": 20,
        "steady_buckets": {"0": 10, "1": 10},
        "journey_buckets": {"checkout": {"0": 4}, "browse": {"0": 6, "1": 10}},
    }
    result = traffic_delivery(execution, snapshot, [], "finished")
    assert result["consistency"]["met"] == 2
    checkout, browse = result["journeys"]
    assert checkout["met"] == 1 and checkout["longest"] == 1 and browse["met"] == 2
    del snapshot["journey_buckets"]["browse"]
    incomplete = traffic_delivery(execution, snapshot, [], "finished")["journeys"]
    assert incomplete[0]["windows"][1]["rate"] is None and incomplete[1]["covered"] == 0
    assert traffic_delivery(execution, snapshot, [], "stopped")["journeys"] == []


@pytest.mark.parametrize(
    "code,action",
    [("404", "known-existing resource"), ("429", "lower arrival rate"), ("503", "server logs"), ("0", "connectivity")],
)
def test_follow_up_links_to_recorded_http_signal_in_report_and_export(code, action):
    from perfagent.analyzer.narrator import Narrative
    from perfagent.analyzer.report import render_report_html
    from perfagent.analyzer.report_evidence import report_evidence

    payload = {
        "snapshot": {
            "requests": 6,
            "per_endpoint": [{"name": "Cart", "requests": 6, "failed": 6, "status_codes": {code: 6}}],
        },
        "verdict": {"overall_passed": False, "checks": []},
        "status": "finished",
    }
    follow = report_evidence(payload)["failure_follow_up"]
    assert follow["endpoint"] == "Cart" and follow["count"] == 6 and action in follow["action"]
    html = render_report_html(
        target="http://fixture.test",
        tool="k6",
        narrative=Narrative(headline="Checkout", summary="Run completed."),
        **payload,
    )
    assert "Investigate first" in html and action in html
