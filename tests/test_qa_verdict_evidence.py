"""A report never says Met or passed without evidence (QA 22 Dec 2026, C-3, C-4, C-9)."""

from perfagent.analyzer.report_evidence import report_evidence
from perfagent.analyzer.requirements import requirement_results
from perfagent.analyzer.verdict import no_http_responses, withhold_unmeasured_latency
from perfagent.contracts.load_model import LoadModel

P95 = {"metric": "p95_ms", "op": "<", "target": 2000.0, "step": "", "journey": "", "id": "a", "kind": "threshold"}
ERRORS = {"metric": "error_rate", "op": "<=", "target": 0.0, "step": "", "journey": "", "id": "b", "kind": "threshold"}

REFUSED = {
    "requests": 15,
    "error_rate": 1.0,
    "latency": {"p95_ms": 0.0, "p99_ms": 0.0, "avg_ms": 0.0},
    "per_endpoint": [{"name": "GET /products", "requests": 15, "failed": 15, "status_codes": {"0": 15}}],
}
VERDICT = {
    "overall_passed": False,
    "checks": [
        {"metric": "p95_ms", "op": "<", "target": 2000.0, "actual": 0.0, "passed": True, "reason": ""},
        {"metric": "error_rate", "op": "<=", "target": 0.0, "actual": 1.0, "passed": False, "reason": ""},
    ],
}


def payload(status="finished", snapshot=REFUSED, verdict=VERDICT):
    return {
        "status": status,
        "snapshot": snapshot,
        "verdict": verdict,
        "execution": {"approved_requirements": [P95, ERRORS]},
    }


def test_no_responses_is_detected_only_when_every_request_got_none():
    assert no_http_responses(REFUSED)
    some = {**REFUSED, "per_endpoint": [{"name": "x", "status_codes": {"0": 14, "200": 1}}]}
    assert not no_http_responses(some)
    assert not no_http_responses({"requests": 3, "per_endpoint": [{"name": "x"}]})  # no status counts: unknown


def test_latency_rule_with_no_responses_is_insufficient_evidence_not_met():
    evidence = report_evidence(payload())
    latency = next(row for row in evidence["requirements"] if row["metric"] == "p95_ms")
    assert latency["result"] == "Insufficient evidence"
    assert latency["measured"] == "Unavailable"
    assert evidence["passed_count"] == 0
    assert evidence["no_http_response"] is True
    assert evidence["metrics"]["p95_ms"] is None


def test_a_latency_only_pass_becomes_inconclusive_without_responses():
    verdict = {"overall_passed": True, "checks": [VERDICT["checks"][0]]}
    judged = withhold_unmeasured_latency(verdict, REFUSED)
    assert judged["overall_passed"] is None
    assert judged["checks"][0]["passed"] is None


def test_latency_with_real_responses_is_left_alone():
    answered = {**REFUSED, "per_endpoint": [{"name": "x", "status_codes": {"200": 15}}]}
    assert withhold_unmeasured_latency(VERDICT, answered) is VERDICT


def test_a_stopped_run_counts_no_pass_rule_as_met():
    answered = {**REFUSED, "error_rate": 0.0, "per_endpoint": [{"name": "x", "status_codes": {"200": 15}}]}
    verdict = {"overall_passed": None, "checks": [{**VERDICT["checks"][0], "actual": 20.0}]}
    evidence = report_evidence(payload("stopped", answered, verdict))
    assert evidence["passed_count"] == 0
    assert evidence["pass_rules_judged"] is False
    assert report_evidence(payload("finished", answered, verdict))["passed_count"] == 1


def test_browser_journey_rules_name_their_journey_and_show_percent():
    model = LoadModel.model_validate(
        {
            "target_base_url": "http://127.0.0.1:8010",
            "scenarios": [{"name": "main", "steps": [{"name": "home", "path": "/"}]}],
            "browser": {"journeys": [{"name": "Browse shop", "steps": [{"kind": "goto", "path": "/shop"}]}]},
            "load_profile": {"stages": [{"duration_seconds": 10, "target_users": 1}]},
            "thresholds": [
                {"metric": "journey_error_rate", "op": "<", "value": 0.05, "browser_journey": "Browse shop"},
            ],
        }
    )
    from perfagent.analyzer.requirements import approved_requirements

    rules = approved_requirements(model)
    checks = [
        {
            "metric": "journey_error_rate",
            "op": "<",
            "target": 0.05,
            "actual": 0.0,
            "passed": True,
            "browser_journey": "Browse shop",
        }
    ]
    row = requirement_results({"approved_requirements": rules}, checks, "finished")[0]
    assert row["scope"] == "Browser journey Browse shop"
    assert row["limit"] == "< 5%"
    assert row["measured"] == "0%"
    assert row["result"] == "Met"


def test_older_saved_browser_rule_takes_its_scope_from_the_check():
    rule = {"metric": "journey_p95_ms", "op": "<", "target": 8000.0, "step": "", "journey": "", "id": "c"}
    checks = [
        {
            "metric": "journey_p95_ms",
            "op": "<",
            "target": 8000.0,
            "actual": 674.6,
            "passed": True,
            "browser_journey": "Browse shop",
        }
    ]
    row = requirement_results({"approved_requirements": [rule]}, checks, "finished")[0]
    assert row["scope"] == "Browser journey Browse shop"


def test_live_planned_peak_counts_browser_users():
    """QA C-8: live "Virtual users / peak" read 3 / 2 with one browser user beside two API users."""
    from perfagent.api.run_inputs import planned_peak_users

    assert planned_peak_users({"peak_users": 2, "browser_users": 1}) == 3
    assert planned_peak_users({"peak_users": 2}) == 2
    assert planned_peak_users({}) is None
