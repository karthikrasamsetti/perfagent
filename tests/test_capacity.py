"""Stage-by-stage capacity findings and throttling evidence (tracker #41)."""

from perfagent.analyzer.capacity import capacity_html, stage_findings, throttling
from perfagent.analyzer.report_evidence import report_evidence, stakeholder_summary
from perfagent.api.run_inputs import planned_stages
from perfagent.contracts.load_model import LoadModel

P95_RULE = {"kind": "threshold", "metric": "p95_ms", "op": "<", "target": 500, "step": "", "journey": ""}
ERROR_RULE = {"kind": "threshold", "metric": "error_rate", "op": "<", "target": 0.01, "step": "", "journey": ""}


def stages(*rows, unit="VUs", start=0):
    """rows: (duration, target). Builds planned_stages like freeze_script does."""
    out, elapsed, load = [], 0, start
    for duration, target in rows:
        out.append(
            {
                "index": len(out) + 1,
                "start_s": elapsed,
                "end_s": elapsed + duration,
                "unit": unit,
                "start_load": load,
                "target_load": target,
            }
        )
        elapsed, load = elapsed + duration, target
    return out


def timeline(duration, rps, p95, err=lambda t: 0.0, limited=lambda t: 0.0, vus=lambda t: 10, window=5):
    """Samples with running totals every second and a latency window every `window` seconds."""
    samples, requests, failed, throttled = [], 0.0, 0.0, 0.0
    for t in range(1, duration + 1):
        made = rps(t)
        requests += made
        throttled += made * limited(t)
        failed += made * (err(t) + limited(t))
        sample = {
            "t": t,
            "rps": round(requests / t, 4),
            "p95": 200,
            "err": round(100 * failed / requests, 4) if requests else 0,
            "active_vus": vus(t),
            "dropped_iterations": 0,
            "requests": round(requests),
            "failed": round(failed),
            "throttled": round(throttled),
        }
        if t % window == 0:
            sample["window"] = {
                "seconds": window,
                "requests": round(sum(rps(x) for x in range(t - window + 1, t + 1))),
                "p95": p95(t),
            }
        samples.append(sample)
    return samples


def execution(planned, intent, rules=(P95_RULE, ERROR_RULE), **extra):
    return {
        "generated": True,
        "mode": "full",
        "test_intent": intent,
        "planned_stages": planned,
        "approved_requirements": list(rules),
        **extra,
    }


def endpoint_snapshot(requests, statuses):
    return {
        "requests": requests,
        "failed": sum(v for k, v in statuses.items() if k != "200"),
        "per_endpoint": [{"name": "GET /api", "requests": requests, "status_codes": statuses}],
    }


STEPPED = stages((10, 50), (30, 50), (10, 100), (30, 100), (10, 150), (30, 150), (10, 0))


def stepped_samples():
    return timeline(
        130,
        rps=lambda t: 20 if t <= 50 else 40 if t <= 90 else 55,
        p95=lambda t: 200 if t <= 90 else 900,
        vus=lambda t: 50 if t <= 50 else 100 if t <= 90 else 150,
    )


def test_stepped_stress_finds_highest_passing_stage_and_first_breach():
    result = stage_findings(execution(STEPPED, "breaking_point"), {}, stepped_samples(), {}, "finished")
    assert result["sampled"] and "sampled" in result["note"]
    assert result["highest_passing_stage"] == {"index": 4, "planned_load": "100 VUs", "target_load": 100, "unit": "VUs"}
    breach = result["first_breach"]
    assert breach["index"] == 6 and breach["metric"] == "p95_ms" and breach["value"] == 900
    assert result["answer"] == (
        "Highest tested load meeting your requirements: 100 VUs (stage 4); requirements were "
        "first breached at stage 6 (150 VUs), where p95 < 500 ms measured 900 ms."
    )
    hold = result["stages"][3]
    assert hold["covered"] and hold["rps"] == 40 and hold["p95_ms"] == 200 and hold["active_vus"] == 100
    assert hold["within_rules"] is True and result["conclusive"]
    assert result["stages"][0]["planned_load"] == "0 → 50 VUs"


def test_breaking_point_not_reached_says_highest_tested():
    samples = timeline(130, rps=lambda t: 20, p95=lambda t: 200)
    result = stage_findings(execution(STEPPED, "breaking_point"), {}, samples, {}, "finished")
    assert result["first_breach"] is None
    assert result["answer"].startswith(
        "Every tested stage met your requirements up to the highest tested load of 150 VUs"
    )


def test_without_approved_rules_stages_are_not_judged():
    result = stage_findings(execution(STEPPED, "breaking_point", rules=()), {}, stepped_samples(), {}, "finished")
    assert result["highest_passing_stage"] is None and result["rules_note"]
    assert all(stage["within_rules"] is None for stage in result["stages"])
    assert "No whole-test p95 or error-rate pass rule was approved" in result["answer"]


SPIKE = stages((30, 10), (5, 100), (20, 100), (5, 10), (30, 10), unit="req/s", start=10)


def spike_run(after_p95):
    return timeline(
        90, rps=lambda t: 100 if 30 < t <= 60 else 10, p95=lambda t: 200 if t <= 30 else 1500 if t <= 60 else after_p95
    )


def test_spike_recovers_to_pre_spike_baseline():
    result = stage_findings(execution(SPIKE, "spike"), {}, spike_run(210), {}, "finished")
    assert "the system recovered" in result["answer"]
    assert "stage 5 vs stage 1" in result["answer"]


def test_spike_without_recovery():
    result = stage_findings(execution(SPIKE, "spike"), {}, spike_run(600), {}, "finished")
    assert "did not recover" in result["answer"]


def test_endurance_drift_between_first_and_last_thirds():
    planned = stages((10, 20), (300, 20), (10, 0))
    drifting = timeline(320, rps=lambda t: 30, p95=lambda t: 200 + t)
    result = stage_findings(execution(planned, "endurance"), {}, drifting, {}, "finished")
    assert result["answer"].startswith("Drift detected: over the 300 s hold at 20 VUs (stage 2)")
    assert result["drift"]["p95_change"] > 0.2
    steady = timeline(320, rps=lambda t: 30, p95=lambda t: 200)
    assert stage_findings(execution(planned, "endurance"), {}, steady, {}, "finished")["answer"].startswith("Stable")


RATE = stages((20, 20), (20, 40), (20, 60), (10, 0), unit="req/s", start=20)


def test_rate_limit_with_429_only():
    samples = timeline(
        70,
        rps=lambda t: 20 if t <= 20 else 40 if t <= 40 else 60,
        p95=lambda t: 100,
        limited=lambda t: 0.5 if t > 40 else 0,
    )
    snapshot = endpoint_snapshot(3000, {"200": 2400, "429": 600})
    result = stage_findings(execution(RATE, "rate_limit"), snapshot, samples, {}, "finished")
    assert (
        result["answer"]
        == "Throttling began at stage 3 (~60.0 req/s measured, planned 40 → 60 req/s); no other failures."
    )
    # 429 is expected here, so it does not breach the error-rate rule.
    assert result["stages"][2]["within_rules"] is True and result["stages"][2]["error_rate"] == 0.5
    limited = throttling(snapshot, samples, result["stages"])
    assert limited == {"count": 600, "share": 0.2, "other_http_failures": 0, "first_seen_s": 41, "stage": 3}


def test_rate_limit_with_429_and_500():
    samples = timeline(
        70,
        rps=lambda t: 20 if t <= 20 else 40 if t <= 40 else 60,
        p95=lambda t: 100,
        limited=lambda t: 0.5 if t > 40 else 0,
        err=lambda t: 0.1 if t > 40 else 0,
    )
    snapshot = endpoint_snapshot(3000, {"200": 2300, "429": 600, "500": 100})
    result = stage_findings(execution(RATE, "rate_limit"), snapshot, samples, {}, "finished")
    assert result["answer"].endswith("; 100 unexpected failures besides 429.")
    assert result["stages"][2]["within_rules"] is False


def test_rate_limit_without_throttling():
    samples = timeline(70, rps=lambda t: 20, p95=lambda t: 100)
    result = stage_findings(
        execution(RATE, "rate_limit"), endpoint_snapshot(1400, {"200": 1400}), samples, {}, "finished"
    )
    assert result["answer"].startswith("No HTTP 429 responses up to the highest tested load of 60 req/s")


def test_unfinished_run_is_insufficient_evidence():
    result = stage_findings(execution(STEPPED, "breaking_point"), {}, stepped_samples()[:60], {}, "stopped")
    assert result["answer"].startswith("Insufficient evidence: the run did not finish")
    assert result["highest_passing_stage"] is None and result["first_breach"] is None and not result["conclusive"]
    assert not result["stages"][-1]["covered"]


def test_missing_samples_are_insufficient_evidence():
    result = stage_findings(execution(STEPPED, "breaking_point"), {}, [], {}, "finished")
    assert result["answer"] == "Insufficient evidence: no time-series samples were recorded for the planned stages."
    assert all(not stage["covered"] and stage["rps"] is None for stage in result["stages"])


def test_sparse_samples_leave_short_stages_uncovered():
    sparse = [sample for sample in stepped_samples() if sample["t"] % 40 == 0]
    result = stage_findings(execution(STEPPED, "breaking_point"), {}, sparse, {}, "finished")
    assert not result["stages"][0]["covered"] and result["stages"][0]["within_rules"] is None


def test_older_samples_without_totals_derive_rates_and_withhold_p95():
    legacy = [
        {key: sample[key] for key in ("t", "rps", "p95", "err", "active_vus", "dropped_iterations")}
        for sample in stepped_samples()
    ]
    result = stage_findings(execution(STEPPED, "release"), {}, legacy, {}, "finished")
    assert "predate running totals" in result["note"]
    assert result["stages"][3]["rps"] == 40 and result["stages"][3]["p95_ms"] is None
    assert result["answer"].startswith("Insufficient evidence")


def test_smoke_edited_and_uploaded_runs_are_excluded():
    samples = stepped_samples()
    for extra in ({"mode": "smoke"}, {"script_edited": True}, {"generated": False}, {"test_intent": "smoke"}):
        assert stage_findings({**execution(STEPPED, "breaking_point"), **extra}, {}, samples, {}, "finished") is None
    assert stage_findings({"generated": True}, {}, samples, {}, "finished") is None


def test_older_runs_fall_back_to_rate_phases():
    phases = [
        {"label": "Ramp up", "start_s": 0, "end_s": 10, "target_rps": 20},
        {"label": "Steady state", "start_s": 10, "end_s": 60, "target_rps": 20},
    ]
    result = stage_findings(
        {"generated": True, "planned_phases": phases, "approved_requirements": [P95_RULE]},
        {},
        timeline(60, rps=lambda t: 20, p95=lambda t: 120),
        {},
        "finished",
    )
    assert [s["planned_load"] for s in result["stages"]] == ["0 → 20 req/s", "20 req/s"]
    assert result["answer"].startswith("At the target load of 20 req/s (stage 2)")


def test_planned_stages_from_the_load_model():
    model = LoadModel.model_validate(
        {
            "target_base_url": "https://example.test",
            "scenarios": [{"name": "s", "steps": [{"name": "home", "path": "/"}]}],
            "load_profile": {
                "start_users": 5,
                "stages": [{"duration_seconds": 10, "target_users": 50}, {"duration_seconds": 20, "target_users": 50}],
            },
        }
    )
    assert planned_stages(model) == [
        {"index": 1, "start_s": 0, "end_s": 10, "unit": "VUs", "start_load": 5, "target_load": 50},
        {"index": 2, "start_s": 10, "end_s": 30, "unit": "VUs", "start_load": 50, "target_load": 50},
    ]


def test_report_evidence_and_html_render_capacity_and_throttling():
    samples = timeline(
        70,
        rps=lambda t: 20 if t <= 20 else 40 if t <= 40 else 60,
        p95=lambda t: 100,
        limited=lambda t: 0.5 if t > 40 else 0,
    )
    snapshot = {**endpoint_snapshot(3000, {"200": 2400, "429": 600}), "latency": {"p95_ms": 100}}
    payload = {
        "execution": execution(RATE, "rate_limit"),
        "snapshot": snapshot,
        "samples": samples,
        "verdict": {"checks": []},
        "status": "finished",
    }
    evidence = report_evidence(payload)
    assert evidence["capacity"]["answer"].startswith("Throttling began at stage 3")
    assert evidence["throttling"]["count"] == 600 and evidence["throttling"]["stage"] == 3
    summary = stakeholder_summary(payload)
    assert any(
        "600 rate limited (HTTP 429) (expected for a rate-limit test)" in reason for reason in summary["reasons"]
    )
    assert any("HTTP 429 rate limited × 600" in reason for reason in summary["reasons"])
    section = capacity_html(evidence["capacity"], evidence["throttling"])
    assert "Capacity by stage" in section and "Rate limited (HTTP 429): 600 requests" in section


def test_capacity_html_escapes_values():
    capacity = stage_findings(execution(STEPPED, "breaking_point"), {}, stepped_samples(), {}, "finished")
    capacity["answer"] = "<script>alert(1)</script>"
    capacity["stages"][0]["planned_load"] = "<b>50</b>"
    section = capacity_html(capacity)
    assert "<script>" not in section and "&lt;script&gt;" in section and "&lt;b&gt;50" in section
    assert capacity_html(None) == ""


def _point(metric, value, **tags):
    return {"type": "Point", "metric": metric, "data": {"value": value, "tags": {"name": "api", **tags}}}


def test_ci_collector_samples_carry_totals_throttling_and_a_latency_window():
    from perfagent.analyzer.ci_evidence import CiEvidence, Sample
    from perfagent.gitexport.collect_k6 import Evidence

    evidence = Evidence()
    for status, failed in (("200", 0), ("429", 1), ("429", 1)):
        evidence.add(_point("http_reqs", 1, status=status))
        evidence.add(_point("http_req_failed", failed))
        evidence.add(_point("http_req_duration", 120.0, status=status))
    first = evidence.sample()
    assert (first["requests"], first["failed"], first["throttled"]) == (3, 2, 2)
    assert first["window"]["requests"] == 3 and first["window"]["p95"] == 120.0
    second = evidence.sample()
    assert second["window"]["requests"] == 0 and second["window"]["p95"] is None
    Sample.model_validate(first)
    evidence.record(first)
    CiEvidence.model_validate(evidence.finish())
    # Older collectors omit the new fields.
    Sample.model_validate({"t": 1.0, "rps": 1.0, "p95": None, "err": None, "active_vus": None, "dropped_iterations": 0})


def test_local_aggregator_counts_429_and_closes_latency_windows():
    from perfagent.stats.aggregator import Aggregator

    aggregator = Aggregator()
    aggregator.add_point(_point("http_reqs", 1, status="429"))
    aggregator.add_point(_point("http_req_duration", 80.0, status="429"))
    assert aggregator.throttled == 1
    assert aggregator.latency_window(3600) is None
    window = aggregator.latency_window(0)
    assert window["requests"] == 1 and window["p95"] == 80.0
    assert aggregator.latency_window(0)["requests"] == 0


def test_html_export_includes_capacity_section():
    from perfagent.analyzer.narrator import Narrative
    from perfagent.analyzer.report import render_report_html

    page = render_report_html(
        target="https://example.test",
        tool="k6",
        snapshot={"requests": 100, "latency": {}},
        verdict={"checks": []},
        narrative=Narrative(headline="h", summary="s"),
        execution=execution(STEPPED, "breaking_point"),
        status="finished",
        samples=stepped_samples(),
    )
    assert 'id="capacity-by-stage"' in page and "Highest tested load meeting your requirements: 100 VUs" in page


def test_rule_scoped_to_the_only_request_is_judged_per_stage():
    """Regression from a real run: 'Search p95 under 200 ms' was scoped to the step and silently skipped."""
    from perfagent.analyzer.capacity import _rules

    rule = {"kind": "threshold", "metric": "p95_ms", "op": "<", "target": 200, "step": "Perform Search", "journey": ""}
    judged, unjudged = _rules({"approved_requirements": [rule]}, {}, "Perform Search")
    assert [item["metric"] for item in judged] == ["p95_ms"] and unjudged == []
    judged, unjudged = _rules({"approved_requirements": [rule]}, {}, None)
    assert judged == [] and unjudged == ["p95 < 200 ms (Perform Search)"]


def test_a_running_test_reports_the_stages_measured_so_far():
    """The live run draws its trace from these partial findings (status endpoint "capacity")."""
    planned = stages((10, 5), (20, 5), (10, 10), (20, 10), unit="req/s")
    partial = timeline(32, rps=lambda t: 5, p95=lambda t: 90)  # still in stage 3
    found = stage_findings(execution(planned, "breaking_point"), {}, partial, None, "running")
    assert found is not None
    covered = [s["covered"] for s in found["stages"]]
    assert covered[:2] == [True, True] and covered[3] is False
    assert found["conclusive"] is False
