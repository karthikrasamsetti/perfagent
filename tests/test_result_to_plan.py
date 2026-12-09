"""GAPS: an imported result becomes a draft test whose requests come from its request names."""

from __future__ import annotations

from perfagent.importers.result_plan import parse_label, plan_request_from_result
from tests.test_projects import project
from tests.test_result_files import FIELDS, GATLING, LOCUST, jtl
from tests.test_run_reliability import setup  # noqa: F401 - pytest fixture


def test_labels_that_name_a_path_become_requests():
    assert parse_label("GET /api/cart") == ("GET", "/api/cart", {})
    assert parse_label("post /orders") == ("POST", "/orders", {})
    assert parse_label("/login") == ("GET", "/login", {})
    assert parse_label("https://shop.test/api/items?page=2") == ("GET", "/api/items", {"page": "2"})
    for label in ("Open home page", "request_1", "FETCH /x", "GET /a b", ""):
        assert parse_label(label) is None


def test_request_weights_statuses_and_load_come_from_the_run():
    payload = {
        "target": "https://shop.test",
        "tool": "locust",
        "snapshot": {
            "requests": 6000,
            "rps": 20.4,
            "per_endpoint": [
                {"name": "GET /products", "requests": 5000, "status_codes": {"200": 4990, "500": 10}},
                {"name": "POST /orders", "requests": 1000, "status_codes": {"201": 1000}},
                {"name": "Checkout page", "requests": 10, "status_codes": {}},
            ],
        },
    }
    request, unmatched = plan_request_from_result(payload, "Shop plan")
    assert [(e.method, e.path, e.call_count, e.expected_statuses) for e in request.endpoints] == [
        ("GET", "/products", 5000, [200]),
        ("POST", "/orders", 1000, [201]),
    ]
    assert unmatched == ["Checkout page"]
    assert request.target_request_rate == 20 and request.duration_seconds == 294
    assert plan_request_from_result({"snapshot": {"per_endpoint": [{"name": "x"}]}}, "n") == (None, ["x"])


def test_a_report_only_test_becomes_a_new_draft_test(setup):
    client, _, _, _, _ = setup
    project_id = project(client, "Commerce")["project_id"]
    imported = client.post(
        f"/api/projects/{project_id}/imported-results",
        data=FIELDS,
        files={"file": ("results.jtl", jtl(200), "text/csv")},
    ).json()
    report_only = imported["plan_id"]
    response = client.post(f"/api/plans/{report_only}/plan-from-result")
    assert response.status_code == 200, response.text
    made = response.json()
    assert made["project_id"] == project_id and made["requests"] == 2 and made["unmatched"] == []
    assert made["test_name"] == "Imported JMeter result plan"
    plan = client.get(f"/api/plans/{made['plan_id']}").json()["load_model"]
    paths = {(s["method"], s["path"]) for sc in plan["scenarios"] for s in sc["steps"]}
    assert paths == {("GET", "/products"), ("POST", "/orders")}
    second = client.post(f"/api/plans/{report_only}/plan-from-result").json()
    assert second["test_name"] == "Imported JMeter result plan 2"
    # A test that already has a plan, and a result with no path-like names, are refused.
    assert client.post(f"/api/plans/{made['plan_id']}/plan-from-result").status_code == 409
    gatling = client.post(
        f"/api/projects/{project_id}/imported-results",
        data=FIELDS,
        files={"file": ("simulation.log", GATLING, "text/plain")},
    ).json()
    refused = client.post(f"/api/plans/{gatling['plan_id']}/plan-from-result")
    assert refused.status_code == 422 and "Describe" in refused.json()["detail"]
    locust = client.post(
        f"/api/projects/{project_id}/imported-results",
        data={**FIELDS, "test_name": "Locust run"},
        files={"file": ("run_stats.csv", LOCUST, "text/plain")},
    ).json()
    assert client.post(f"/api/plans/{locust['plan_id']}/plan-from-result").json()["requests"] == 2
