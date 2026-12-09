"""SCR-3: the requirements library shows which tests use each pass-rule set and whether they meet it."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from perfagent.analyzer.rule_library import judge, rule_label, uses

P95 = {"metric": "p95_ms", "op": "<=", "value": 800}
ERRORS = {"metric": "error_rate", "op": "<", "value": 0.01}
CHECKOUT = {"metric": "p95_ms", "op": "<", "value": 500, "step": "Checkout"}


def test_a_test_uses_a_set_when_it_has_all_or_some_of_its_rules():
    assert uses([P95, ERRORS, CHECKOUT], [P95, ERRORS]) == "all"
    assert uses([{**P95, "value": 800.0}], [P95]) == "all"  # 800 and 800.0 are the same limit
    assert uses([P95], [P95, ERRORS]) == "some"
    assert uses([{**P95, "value": 900}], [P95]) is None  # a different limit is a different rule
    assert uses([{**P95, "step": "Checkout"}], [P95]) is None  # and so is a different scope
    assert uses([P95], []) is None


def test_the_set_is_judged_from_measured_values_not_the_tests_own_limit():
    checks = [
        {"metric": "p95_ms", "op": "<=", "target": 2000, "actual": 950.0, "passed": True},
        {"metric": "error_rate", "op": "<", "target": 0.05, "actual": 0.002, "passed": True},
    ]
    result = judge([P95, ERRORS], checks)
    assert result == {"outcome": "missed", "missed": ["p95 ≤ 800 ms"], "unknown": []}
    assert judge([ERRORS], checks)["outcome"] == "met"
    unknown = judge([CHECKOUT], checks)  # the run measured no Checkout step
    assert unknown["outcome"] == "unknown" and unknown["unknown"] == ["p95 < 500 ms for Checkout"]


def test_rule_labels_read_plainly():
    assert rule_label(ERRORS) == "error rate < 1%"
    assert rule_label({"metric": "checks_rate", "op": ">=", "value": 0.99}) == "checks passed ≥ 99%"


@pytest.fixture
def client():
    from perfagent.api.app import app

    with TestClient(app) as test_client:
        yield test_client


def test_usage_lists_the_sample_test_with_its_latest_full_run(client):
    sample = client.post("/api/sample-project").json()
    plan = client.get(f"/api/plans/{sample['plan_id']}").json()
    rules = plan["load_model"]["thresholds"]
    assert rules
    created = client.post("/api/sla", json={"name": "Sample requirement", "thresholds": rules}).json()
    unused = client.post(
        "/api/sla", json={"name": "Nobody uses this", "thresholds": [{"metric": "p99_ms", "op": "<", "value": 1}]}
    ).json()

    response = client.get("/api/sla/usage")
    assert response.status_code == 200, response.text
    profiles = {p["id"]: p for p in response.json()["profiles"]}
    used = profiles[created["id"]]
    test = next(t for t in used["tests"] if t["plan_id"] == sample["plan_id"])
    assert test["uses"] == "all" and test["project_id"] == sample["project_id"] and test["project_name"]
    assert test["latest"]["run_id"] and test["latest"]["outcome"] in {"met", "missed", "unknown"}
    assert used["met"] + used["missed"] + used["not_run"] <= len(used["tests"])
    assert profiles[unused["id"]]["tests"] == []
    for profile in (created, unused):
        client.delete(f"/api/sla/{profile['id']}")
