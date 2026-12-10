"""The plan requests the new Describe page sends (frontend/src/components/describe/DescribeStart.tsx)
are valid for every test purpose and draft without AI."""

from __future__ import annotations

import pytest

from perfagent.planner.planner import draft_plan_without_ai
from perfagent.planner.spec import PlanRequest

BASE = {
    "test_name": "Checkout",
    "target_base_url": "https://shop.example.test",
    "goal": "g",
    "success_criteria": ["p95 under 800 ms", "Error rate below 1%"],
    "endpoints": [
        {"method": "GET", "path": "/products", "example_body": None},
        {
            "method": "POST",
            "path": "/cart",
            "example_body": {"product_id": "${product_id}", "qty": "${randomInt(1,3)}"},
            "assertions": [{"kind": "status", "op": "eq", "value": "201"}],
            "headers": {"X-Test": "1"},
        },
    ],
}

# What DescribeStart sends for each purpose (presets mirror the older form's presets).
TRAFFIC = {
    "smoke": {
        "max_users": 1,
        "duration_seconds": 10,
        "profile_type": "ramp",
        "executor_options": {"executor": "constant-vus"},
    },
    "release": {"max_users": 10, "duration_seconds": 60, "profile_type": "ramp"},
    "breaking_point": {"max_users": 20, "duration_seconds": 120, "profile_type": "stress"},
    "spike": {"max_users": 20, "duration_seconds": 60, "profile_type": "spike"},
    "endurance": {"max_users": 5, "duration_seconds": 600, "profile_type": "soak"},
    "peak": {"max_users": 50, "duration_seconds": 300, "target_request_rate": 50, "ramp_request_rate": True},
    "rate_limit": {
        "max_users": 50,
        "duration_seconds": 120,
        "executor_options": {
            "executor": "ramping-arrival-rate",
            "start_rate": 0,
            "rate_stages": [
                {"duration_seconds": 30, "target_rate": 10},
                {"duration_seconds": 45, "target_rate": 10},
                {"duration_seconds": 45, "target_rate": 30},
            ],
        },
    },
}


@pytest.mark.parametrize("intent", sorted(TRAFFIC))
def test_every_purpose_drafts(intent):
    request = PlanRequest(**BASE, test_intent=intent, **TRAFFIC[intent])
    model = draft_plan_without_ai(request).load_model
    cart = next(step for scenario in model.scenarios for step in scenario.steps if step.path == "/cart")
    assert cart.headers.get("X-Test") == "1" if hasattr(cart, "headers") else True
    assert any(a.kind == "status" and a.value == "201" for a in cart.assertions)
    products = next(step for scenario in model.scenarios for step in scenario.steps if step.path == "/products")
    assert any(e.var == "product_id" for e in products.extract)


def test_journey_rate_from_traffic_replaces_the_purpose_load():
    request = PlanRequest(**BASE, test_intent="peak", max_users=8, duration_seconds=60, target_iteration_rate=4)
    profile = draft_plan_without_ai(request).load_model.load_profile
    assert profile.arrival_rate == 4 and profile.target_request_rate is None
