"""Tracker #34: business requirements traced from Describe to checks, rules and results."""

import json

from perfagent.analyzer.ci_evidence import CiEvidence
from perfagent.analyzer.requirements import (
    approved_requirements,
    criteria_results,
    requirement_catalog,
    requirement_results,
)
from perfagent.contracts.load_model import LoadModel
from perfagent.planner.criteria import link_success_criteria
from perfagent.planner.planner import _apply_deterministic_controls
from perfagent.planner.review import review_plan
from perfagent.planner.spec import EndpointSpec, PlanRequest
from tests.test_api import client  # noqa: F401  (isolated SQLite API client fixture)


def _model(**extra):
    return LoadModel.model_validate(
        {
            "target_base_url": "https://shop.test",
            "scenarios": [
                {
                    "name": "Shop",
                    "steps": [
                        {"name": "Browse products", "method": "GET", "path": "/products"},
                        {"name": "Checkout", "method": "POST", "path": "/checkout"},
                    ],
                }
            ],
            "load_profile": {"stages": [{"duration_seconds": 60, "target_users": 5}]},
            **extra,
        }
    )


def _drafted(criteria, thresholds=None):
    request = PlanRequest(
        target_base_url="https://shop.test",
        target_request_rate=125,
        duration_seconds=60,
        max_users=50,
        endpoints=[
            EndpointSpec(method="GET", path="/products"),
            EndpointSpec(method="POST", path="/checkout", response_fields=["orderId", "total"]),
        ],
        success_criteria=criteria,
        thresholds=thresholds,
    )
    return _apply_deterministic_controls(_model(), request)


def test_describe_statements_link_to_checks_rules_and_rate():
    model = _drafted(
        [
            "Checkout must return an order ID at 125 req/s",
            "Checkout p95 under 800 ms",
            "Error rate below 1%",
            "Customers love the new theme",
            "Browsing products returns HTTP 200",
        ]
    )
    links = {item.text: item.links for item in model.success_criteria}
    assert links["Checkout must return an order ID at 125 req/s"] == ["traffic", "check:Checkout:orderId exists"]
    assert links["Checkout p95 under 800 ms"] == ["threshold:p95_ms:step:Checkout"]
    assert links["Error rate below 1%"] == ["threshold:error_rate:test:"]
    assert links["Customers love the new theme"] == []
    assert links["Browsing products returns HTTP 200"] == ["check:Browse products:status eq 200"]
    rules = {(rule.metric, rule.step): (rule.op, rule.value) for rule in model.thresholds}
    assert rules[("p95_ms", "Checkout")] == ("<", 800)
    assert rules[("error_rate", "")] == ("<", 0.01)  # The planner default was tightened to the stated 1%.
    checkout = model.scenarios[0].steps[1]
    assert [a.label for a in checkout.assertions] == ["orderId exists"]
    findings = [f for f in review_plan(model) if f.code.startswith("criterion")]
    assert [(f.code, f.severity) for f in findings] == [("criterion_uncovered", "warning")]
    assert "Customers love the new theme" in findings[0].message


def test_tester_supplied_rules_are_not_loosened_or_rewritten():
    from perfagent.contracts.load_model import Threshold

    model = _drafted(["Error rate below 1%"], thresholds=[Threshold(metric="error_rate", op="<", value=0.05)])
    assert model.success_criteria[0].links == []
    assert [(t.metric, t.value) for t in model.thresholds] == [("error_rate", 0.05)]


def test_ambiguous_or_unknown_fields_stay_unlinked():
    model = _model(load_profile={"stages": [{"duration_seconds": 60, "target_users": 5}]})
    link_success_criteria(model, ["Checkout returns a receipt", "It handles 300 req/s"])
    assert [item.links for item in model.success_criteria] == [[], []]
    assert all(not step.assertions for step in model.scenarios[0].steps)


def test_broken_link_after_rename_is_flagged_and_serialization_is_stable():
    plain = _model()
    assert "success_criteria" not in plain.model_dump()
    model = _model(success_criteria=[{"text": "Checkout works", "links": ["check:Old name:status eq 201"]}])
    codes = [f.code for f in review_plan(model)]
    assert "criterion_link_missing" in codes


def _execution(model):
    return {
        "approved_requirements": approved_requirements(model),
        "success_criteria": [item.model_dump() for item in model.success_criteria],
    }


def test_report_judges_each_statement_by_its_linked_evidence():
    model = _drafted(
        ["Checkout must return an order ID at 125 req/s", "Checkout p95 under 800 ms", "Customers love the new theme"]
    )
    execution = _execution(model)
    checks = [{"metric": "p95_ms", "op": "<", "target": 800.0, "actual": 640, "passed": True, "step": "Checkout"}]
    snapshot = {"checks_by_scope": [{"endpoint": "Checkout", "check": "orderId exists", "passed": 990, "failed": 10}]}
    delivery = {"rates": [{"unit": "req/s", "target": 125, "achieved": 126.2}]}
    rows = requirement_results(execution, checks, "finished", snapshot, delivery)
    by_ref = {row["ref"]: row for row in rows}
    assert by_ref["check:Checkout:orderId exists"]["result"] == "Breached"
    assert by_ref["check:Checkout:orderId exists"]["measured"] == "99% passed (10 of 1,000 failed)"
    assert by_ref["traffic"]["result"] == "Met"
    assert by_ref["threshold:p95_ms:step:Checkout"]["result"] == "Met"
    outcomes = {row["text"]: row["result"] for row in criteria_results(execution, rows)}
    assert outcomes == {
        "Checkout must return an order ID at 125 req/s": "Not met",
        "Checkout p95 under 800 ms": "Met",
        "Customers love the new theme": "Not measured",
    }


def test_missing_or_partial_evidence_is_never_reported_as_met():
    model = _drafted(["Checkout must return an order ID at 125 req/s"])
    execution = _execution(model)
    snapshot = {"checks_by_scope": [{"endpoint": "Checkout", "check": "orderId exists", "passed": 50, "failed": 0}]}
    rows = requirement_results(execution, [], "stopped", snapshot, {"rates": []})
    assert {row["result"] for row in rows if row["kind"] != "threshold"} == {"Insufficient evidence"}
    assert criteria_results(execution, rows)[0]["result"] == "Insufficient evidence"
    # Older evidence without scoped counts falls back to a label that is unique in the plan.
    rows = requirement_results(
        execution, [], "finished", {"checks": [{"name": "orderId exists", "passed": 4, "failed": 0}]}, None
    )
    assert next(row for row in rows if row["kind"] == "check")["result"] == "Met"
    assert requirement_results({**execution, "mode": "smoke"}, [], "finished") == []


def test_saved_threshold_rows_from_before_kinds_still_resolve():
    legacy = [{"metric": "p95_ms", "op": "<", "target": 500, "step": "", "journey": "", "id": "abc"}]
    rows = requirement_results(
        {"approved_requirements": legacy},
        [{"metric": "p95_ms", "op": "<", "target": 500, "actual": 420, "passed": True}],
        "finished",
    )
    assert rows[0]["result"] == "Met" and rows[0]["ref"] == "threshold:p95_ms:test:"


def test_aggregator_and_ci_collector_count_checks_per_request():
    from perfagent.gitexport.collect_k6 import Evidence
    from perfagent.stats.aggregator import Aggregator

    points = [
        {
            "type": "Point",
            "metric": "checks",
            "data": {"value": value, "tags": {"check": "orderId exists", "perfagent_endpoint": "Checkout"}},
        }
        for value in (1, 1, 0)
    ]
    aggregator, evidence = Aggregator(), Evidence()
    for point in points:
        aggregator.add_point(point)
        evidence.add(point)
    expected = [{"endpoint": "Checkout", "check": "orderId exists", "passed": 2, "failed": 1}]
    assert aggregator.snapshot()["checks_by_scope"] == expected
    finished = evidence.finish()
    assert finished["checks_by_scope"] == expected
    assert CiEvidence.model_validate(json.loads(json.dumps(finished))).checks_by_scope[0].failed == 1
    finished.pop("checks_by_scope")
    assert CiEvidence.model_validate(finished).checks_by_scope == []


def test_review_api_returns_catalog_and_suggestions_never_edit_the_plan(client):
    model = _drafted(["Checkout must return an order ID"]).model_dump(mode="json")
    review = client.post("/api/plan-review", json={"load_model": model}).json()
    assert {"ref": "check:Checkout:orderId exists", "kind": "check", "label": "Checkout · orderId exists"} in review[
        "catalog"
    ]
    found = client.post(
        "/api/plan-criteria/suggest", json={"load_model": model, "text": "checkout returns the order id"}
    )
    assert found.json() == {"links": ["check:Checkout:orderId exists"]}
    # A statement that would need a new rule is not linked; Review adds nothing silently.
    assert client.post(
        "/api/plan-criteria/suggest", json={"load_model": model, "text": "Checkout p99 under 2 s"}
    ).json() == {"links": []}


def test_html_export_lists_release_requirements():
    from perfagent.analyzer.narrator import Narrative
    from perfagent.analyzer.report import render_report_html

    model = _drafted(["Checkout must return an order ID", "Customers love the new theme"])
    html = render_report_html(
        target="https://shop.test",
        tool="k6",
        status="finished",
        execution=_execution(model),
        snapshot={"checks_by_scope": [{"endpoint": "Checkout", "check": "orderId exists", "passed": 5, "failed": 0}]},
        verdict={"overall_passed": True, "checks": []},
        narrative=Narrative(headline="Passed", summary="ok"),
    )
    assert '<h2 id="release-requirements">Release requirements</h2>' in html
    assert html.index("Release requirements") < html.index("What happened")
    assert "1 of 2 met · 1 not measured" in html
    assert "Not measured: “Customers love the new theme”" in html
    assert "Checkout · orderId exists · 100% passed (0 of 5 failed) · Met" in html
    assert "No linked check, pass rule or rate." in html


def test_catalog_deduplicates_and_describes_kinds():
    model = _drafted(["Checkout must return an order ID at 125 req/s"])
    kinds = {item["kind"] for item in requirement_catalog(model)}
    assert kinds == {"threshold", "check", "traffic"}


def test_headline_leads_with_requirements_and_states_the_question():
    from perfagent.analyzer.report_evidence import report_evidence

    model = _drafted(["Checkout must return an order ID", "Checkout p95 under 800 ms"])
    execution = {**_execution(model), "test_intent": "peak"}
    snapshot = {"checks_by_scope": [{"endpoint": "Checkout", "check": "orderId exists", "passed": 90, "failed": 10}]}
    verdict = {
        "overall_passed": True,
        "checks": [{"metric": "p95_ms", "op": "<", "target": 800.0, "actual": 640, "passed": True, "step": "Checkout"}],
    }
    evidence = report_evidence({"execution": execution, "snapshot": snapshot, "verdict": verdict, "status": "finished"})
    summary = evidence["stakeholder_summary"]
    assert (summary["headline"], summary["tone"]) == ("1 of 2 requirements not met", "fail")
    assert summary["reasons"][0] == (
        "Not met: “Checkout must return an order ID” (Checkout · orderId exists · 90% passed (10 of 100 failed))"
    )
    assert evidence["question"] == {
        "intent": "peak",
        "label": "Peak event",
        "question": "Will we handle the planned peak?",
    }
    snapshot["checks_by_scope"][0].update(passed=100, failed=0)
    evidence = report_evidence({"execution": execution, "snapshot": snapshot, "verdict": verdict, "status": "finished"})
    assert evidence["stakeholder_summary"]["headline"] == "All 2 requirements met"
    # A stopped run keeps the partial-results headline; requirements never read as met.
    evidence = report_evidence({"execution": execution, "snapshot": snapshot, "verdict": verdict, "status": "stopped"})
    assert evidence["stakeholder_summary"]["headline"].startswith("Run stopped")


def test_traffic_requirement_uses_the_same_allowance_as_k6_and_the_traffic_panel():
    model = _drafted(["Checkout must return an order ID at 125 req/s"])
    execution = _execution(model)
    short = {"rates": [{"unit": "req/s", "target": 125, "achieved": 120.0}]}
    (row,) = [
        r
        for r in requirement_results(execution, [], "finished", {}, {**short, "target_met": True})
        if r["ref"] == "traffic"
    ]
    assert row["result"] == "Met" and "in flight" in row["limit"]
    (row,) = [
        r
        for r in requirement_results(execution, [], "finished", {}, {**short, "target_met": False})
        if r["ref"] == "traffic"
    ]
    assert row["result"] == "Breached" and row["limit"] == ">= 125 req/s"
