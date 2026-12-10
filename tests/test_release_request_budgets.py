"""Release budgets per request, and releases that are missing a test with a baseline."""

from __future__ import annotations

import json
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from perfagent.analyzer.release import ReleaseBudgets, evaluate_release

TARGET = "http://fixture.test"


def report(run_id, plan_id, requests, *, release="2.0", workload="v1", environment="staging"):
    """A finished full run; requests maps a request name to its p95 in ms."""
    overall = max(requests.values())
    return {
        "run_id": run_id,
        "plan_id": plan_id,
        "target": TARGET,
        "tool": "k6",
        "status": "finished",
        "execution": {
            "environment": environment,
            "mode": "full",
            "workload_version": workload,
            "release_label": release,
        },
        "snapshot": {
            "requests": 30 * len(requests),
            "rps": 15,
            "error_rate": 0,
            "latency": {"samples": 30, "p95_ms": overall},
            "per_endpoint": [{"name": name, "requests": 30, "p95_ms": p95} for name, p95 in requests.items()],
        },
        "verdict": {"overall_passed": True, "checks": []},
    }


BASELINE = report("base", "plan", {"Checkout": 200, "Search": 100, "Browse": 50}, release="1.0")


def judge(candidate_requests, **budgets):
    candidate = report("cand", "plan", candidate_requests)
    return evaluate_release(candidate, BASELINE, ReleaseBudgets(**budgets), comparable=True)


def test_one_limit_for_every_request_reports_the_worst_change():
    decision = judge({"Checkout": 210, "Search": 130, "Browse": 50}, max_request_p95_regression_percent=20)
    [rule] = decision["rules"]
    assert rule["name"] == "Largest request p95 change · Search"
    assert rule["actual"] == pytest.approx(30) and rule["passed"] is False
    assert decision["status"] == "blocked"
    assert (
        judge({"Checkout": 210, "Search": 110, "Browse": 50}, max_request_p95_regression_percent=20)["status"]
        == "ready"
    )


def test_named_requests_have_their_own_limit_and_leave_the_general_one():
    decision = judge(
        {"Checkout": 212, "Search": 118, "Browse": 50},
        max_request_p95_regression_percent=10,
        request_p95_regression_percent={"Checkout": 5, "Search": 20},
    )
    rules = {rule["name"]: rule for rule in decision["rules"]}
    assert rules["p95 change · Checkout"]["passed"] is False  # +6% against 5%
    assert rules["p95 change · Search"]["passed"] is True  # +18% against its own 20%, not the general 10%
    assert rules["Largest request p95 change · Browse"]["passed"] is True
    assert decision["status"] == "blocked" and decision["reason"].startswith("p95 change · Checkout")


def test_a_named_request_that_did_not_run_needs_evidence():
    decision = judge({"Search": 100, "Browse": 50}, request_p95_regression_percent={"Checkout": 5})
    assert decision["rules"][0]["actual"] is None and decision["status"] == "needs_evidence"


def test_request_budgets_are_validated():
    with pytest.raises(ValidationError):
        ReleaseBudgets(request_p95_regression_percent={})  # no budget at all
    with pytest.raises(ValidationError):
        ReleaseBudgets(request_p95_regression_percent={" ": 5})
    with pytest.raises(ValidationError):
        ReleaseBudgets(request_p95_regression_percent={"Checkout": 2000})
    assert ReleaseBudgets(max_error_percent=0).compares_requests is False
    assert ReleaseBudgets(request_p95_regression_percent={"Checkout": 0}).compares_requests is True


@pytest.fixture
def client():
    from perfagent.api.app import app

    with TestClient(app) as test_client:
        yield test_client


def add_plan(session, project_id, plan_id, name):
    from perfagent.db import PlanRow

    model = {"test_name": name, "target_base_url": TARGET}
    session.add(
        PlanRow(id=plan_id, project_id=project_id, target_base_url=TARGET, goal=name, load_model_json=json.dumps(model))
    )


def add_run(session, payload, day):
    from perfagent.db import RunResultRow

    session.add(
        RunResultRow(
            id=payload["run_id"],
            plan_id=payload["plan_id"],
            created_at=datetime(2026, 11, day),
            target_base_url=TARGET,
            verdict="pass",
            p95_ms=payload["snapshot"]["latency"]["p95_ms"],
            error_rate=0,
            rps=15,
            report_json=json.dumps(payload),
        )
    )


def test_approving_request_budgets_needs_measured_requests(client):
    from perfagent.db import get_session

    project = client.post("/api/projects", json={"name": "Budgets"}).json()["project_id"]
    with get_session() as session:
        add_plan(session, project, "budget-plan", "Checkout")
        add_run(session, report("budget-base", "budget-plan", {"Checkout": 200}, release="1.0"), 1)
        session.commit()
    path = "/api/runs/budget-base/release-policy"
    missing = client.put(path, json={"budgets": {"request_p95_regression_percent": {"Search": 10}}})
    assert missing.status_code == 422 and "'Search'" in missing.json()["detail"]
    saved = client.put(
        path,
        json={"budgets": {"max_request_p95_regression_percent": 15, "request_p95_regression_percent": {"Checkout": 5}}},
    )
    assert saved.status_code == 200, saved.text
    [policy] = client.get("/api/plans/budget-plan/release-policies").json()["policies"]
    assert policy["budgets"]["request_p95_regression_percent"] == {"Checkout": 5}


def test_a_release_missing_a_test_with_a_baseline_needs_evidence(client):
    from perfagent.db import get_session
    from perfagent.db.models import ReleasePolicyRow

    project = client.post("/api/projects", json={"name": "Shop"}).json()["project_id"]
    budgets = ReleaseBudgets(max_p95_ms=500).model_dump_json()
    with get_session() as session:
        add_plan(session, project, "checkout", "Checkout")
        add_plan(session, project, "search", "Search")
        add_run(session, report("checkout-1", "checkout", {"Pay": 200}, release="1.0"), 1)
        add_run(session, report("search-1", "search", {"Find": 100}, release="1.0"), 1)
        add_run(session, report("checkout-2", "checkout", {"Pay": 210}, release="2.0"), 5)
        for plan_id, run_id in (("checkout", "checkout-1"), ("search", "search-1")):
            session.add(
                ReleasePolicyRow(
                    plan_id=plan_id,
                    environment="staging",
                    baseline_id=run_id,
                    budgets_json=budgets,
                    approved_at=datetime(2026, 11, 2),
                )
            )
        session.commit()
    releases = {r["release"]: r for r in client.get(f"/api/projects/{project}/release-timeline").json()["releases"]}
    newest = releases["2.0"]
    assert [test["release_status"] for test in newest["tests"]] == ["ready"]
    assert newest["missing"] == [{"plan_id": "search", "test_name": "Search"}]
    assert newest["decision"] == "needs_evidence"
    # Both tests ran for 1.0, and the baselines were approved after it: nothing is missing there.
    assert releases["1.0"]["missing"] == []
