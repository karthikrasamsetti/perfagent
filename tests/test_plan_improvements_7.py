"""AI review after generation (security plan, batch 7): fixed-rule improvements, each with
its change and nothing applied without approval, and the optional AI pass."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from perfagent.api.app import app
from perfagent.contracts.load_model import LoadModel, Step
from perfagent.planner.improve import AISuggestions, ai_suggestions, rule_suggestions


def plan(**overrides) -> LoadModel:
    data = {
        "target_base_url": "https://shop.example.test",
        "load_profile": {
            "stages": [{"duration_seconds": 10, "target_users": 5}, {"duration_seconds": 50, "target_users": 5}]
        },
        "thresholds": [
            {"metric": "p95_ms", "op": "<", "value": 800},
            {"metric": "error_rate", "op": "<", "value": 0.01},
        ],
        "scenarios": [
            {
                "name": "Buy",
                "think_time": {"min_seconds": 1, "max_seconds": 3},
                "steps": [
                    {
                        "name": "Log in",
                        "method": "POST",
                        "path": "/login",
                        "body": {"user": "${user}", "password": "${password}"},
                        "extract": [{"var": "token", "path": "token"}],
                        "assertions": [{"kind": "json_path", "op": "exists", "path": "token"}],
                    },
                    {
                        "name": "Products",
                        "method": "GET",
                        "path": "/products",
                        "assertions": [{"kind": "status", "op": "eq", "value": "200"}],
                    },
                ],
            }
        ],
    }
    data.update(overrides)
    return LoadModel.model_validate(data)


def kinds(model) -> list[str]:
    return [item["kind"] for item in rule_suggestions(model)]


def test_a_sign_in_on_every_iteration_is_offered_once_per_user():
    [item] = rule_suggestions(plan())
    assert item["kind"] == "share_sign_in"
    proposed = LoadModel.model_validate(item["proposed"])
    assert proposed.scenarios[0].steps[0].once_per_user
    assert item["changes"] and item["source"] == "rules"


def test_a_saved_field_without_a_check_gets_one():
    model = plan()
    model.scenarios[0].steps[0].assertions = []
    model.scenarios[0].steps[0].once_per_user = True
    [item] = rule_suggestions(model)
    assert item["kind"] == "add_checks"
    step = LoadModel.model_validate(item["proposed"]).scenarios[0].steps[0]
    assert [(a.kind, a.op, a.path) for a in step.assertions] == [("json_path", "exists", "token")]


def test_fixed_values_in_a_create_request_become_fresh_values():
    model = plan()
    model.scenarios[0].steps[0].once_per_user = True
    model.scenarios[0].steps.append(
        Step(
            name="Sign up",
            method="POST",
            path="/accounts",
            body={"email": "jane@example.com", "name": "Jane", "plan": "pro", "ref": "${uuid}"},
            assertions=[{"kind": "status", "op": "eq", "value": "201"}],
        )
    )
    [item] = rule_suggestions(model)
    assert item["kind"] == "fresh_values"
    body = LoadModel.model_validate(item["proposed"]).scenarios[0].steps[2].body
    assert body == {"email": "${randomEmail}", "name": "${randomFullName}", "plan": "pro", "ref": "${uuid}"}


def test_sign_in_bodies_are_never_given_fresh_values():
    model = plan()
    model.scenarios[0].steps[0].body = {"email": "tester@example.com", "password": "x"}
    assert "fresh_values" not in kinds(model)


def test_a_fixed_id_after_a_create_is_replaced_by_the_saved_one():
    model = plan()
    model.scenarios[0].steps[0].once_per_user = True
    steps = model.scenarios[0].steps
    steps.append(
        Step(
            name="Create order",
            method="POST",
            path="/orders",
            body={"sku": "A1"},
            assertions=[{"kind": "status", "op": "eq", "value": "201"}],
        )
    )
    steps.append(steps[1].model_copy(update={"name": "Order status", "path": "/orders/123/status"}))
    items = rule_suggestions(model)
    item = next(i for i in items if i["kind"] == "save_value")
    proposed = LoadModel.model_validate(item["proposed"]).scenarios[0].steps
    assert proposed[2].extract[0].var == "order_id" and proposed[2].extract[0].inferred
    assert proposed[3].path == "/orders/${order_id}/status"


def test_missing_or_odd_pauses_are_made_realistic_but_not_for_rate_based_load():
    model = plan()
    model.scenarios[0].steps[0].once_per_user = True
    model.scenarios[0].think_time.min_seconds = 0
    model.scenarios[0].think_time.max_seconds = 0
    [item] = rule_suggestions(model)
    assert item["kind"] == "think_time"
    assert LoadModel.model_validate(item["proposed"]).scenarios[0].think_time.max_seconds == 3
    rate = model.model_copy(deep=True)
    rate.load_profile.arrival_rate = 5
    assert "think_time" not in kinds(rate)


def test_a_change_that_would_block_approval_is_not_offered(monkeypatch):
    import perfagent.planner.improve as improve
    from perfagent.planner.review import Finding

    def review(model):
        once = model.scenarios[0].steps[0].once_per_user
        return [Finding("error", "made_up", "blocks")] if once else []

    monkeypatch.setattr(improve, "review_plan", review)
    assert rule_suggestions(plan()) == []


def test_nothing_is_changed_by_asking():
    model = plan()
    before = model.model_dump_json()
    rule_suggestions(model)
    assert model.model_dump_json() == before


class FakeAI:
    name = "fake"

    def __init__(self):
        self.seen = {}

    def structured(self, *, response_model, system, user):
        assert response_model is AISuggestions
        self.seen = {"system": system, "user": user}
        return AISuggestions(
            suggestions=[
                {
                    "title": "Check the order total",
                    "why": "A zero total would pass.",
                    "instruction": "Add a check that total > 0 after checkout",
                },
                {"title": "Empty", "why": "x", "instruction": "  "},
            ]
        )


def test_the_ai_pass_returns_instructions_and_knows_the_rule_suggestions():
    fake = FakeAI()
    result = ai_suggestions(plan(), fake, [{"title": "Sign in once per user in “Buy”"}])
    assert result == [
        {
            "id": "ai-1",
            "source": "ai",
            "kind": "ai",
            "title": "Check the order total",
            "why": "A zero total would pass.",
            "instruction": "Add a check that total > 0 after checkout",
        }
    ]
    assert "Sign in once per user" in fake.seen["user"]


@pytest.fixture
def saved_plan():
    from perfagent.db import PlanRow, get_session

    model = plan()
    with get_session() as s:
        row = PlanRow(
            id="plan-improve-7",
            target_base_url=model.target_base_url,
            goal="Buy things",
            load_model_json=model.model_dump_json(),
        )
        s.add(row)
        s.commit()
    return "plan-improve-7"


def test_routes_return_suggestions_and_save_nothing(saved_plan, monkeypatch):
    from perfagent.api import assist_routes
    from perfagent.db import PlanRow, get_session

    client = TestClient(app)
    body = client.post(f"/api/plans/{saved_plan}/improvements", json={}).json()
    assert [item["kind"] for item in body["suggestions"]] == ["share_sign_in"]
    with get_session() as s:
        assert (
            not LoadModel.model_validate_json(s.get(PlanRow, saved_plan).load_model_json)
            .scenarios[0]
            .steps[0]
            .once_per_user
        )

    monkeypatch.setattr(assist_routes, "_optional_provider", lambda: None)
    assert client.post(f"/api/plans/{saved_plan}/improvements/ai", json={}).status_code == 503
    monkeypatch.setattr(assist_routes, "_optional_provider", lambda: FakeAI())
    ai = client.post(f"/api/plans/{saved_plan}/improvements/ai", json={}).json()
    assert ai["suggestions"][0]["instruction"].startswith("Add a check")
    assert client.post("/api/plans/missing/improvements", json={}).status_code == 404
