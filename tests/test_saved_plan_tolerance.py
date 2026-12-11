"""A saved plan that no longer passes the current checks must not break the app.

An older version saved one plan whose request-rate stages (4 then 6 req/s) did not
match its 3 req/s target; the plan list then failed with a 500 for every test.
"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

GOOD = {
    "test_name": "Checkout",
    "target_base_url": "https://fixture.test",
    "scenarios": [{"name": "buy", "steps": [{"name": "checkout", "path": "/checkout"}]}],
    "load_profile": {"stages": [{"duration_seconds": 30, "target_users": 3}]},
}
STALE = {
    **GOOD,
    "test_name": "Old stepped rate",
    "load_profile": {
        "type": "ramp",
        "target_request_rate": 3,
        "stages": [{"duration_seconds": 60, "target_users": 20}],
        "executor_options": {
            "executor": "ramping-arrival-rate",
            "start_rate": 0,
            "rate_stages": [
                {"duration_seconds": 10, "target_rate": 4},
                {"duration_seconds": 30, "target_rate": 4},
                {"duration_seconds": 10, "target_rate": 6},
                {"duration_seconds": 30, "target_rate": 6},
            ],
        },
    },
}


@pytest.fixture
def client():
    from perfagent.api.app import app

    with TestClient(app) as test_client:
        yield test_client


def _save(plan_id: str, model: dict) -> None:
    from perfagent.db import PlanRow, get_session

    with get_session() as session:
        session.add(
            PlanRow(
                id=plan_id,
                target_base_url=model["target_base_url"],
                goal=model["test_name"],
                load_model_json=json.dumps(model),
            )
        )
        session.commit()


def test_plan_list_still_lists_a_plan_the_current_checks_refuse(client):
    _save("good-plan", GOOD)
    _save("stale-plan", STALE)
    response = client.get("/api/plans")
    assert response.status_code == 200
    names = {p["plan_id"]: p["test_name"] for p in response.json()["plans"]}
    assert names == {"good-plan": "Checkout", "stale-plan": "Old stepped rate"}


def test_opening_such_a_plan_explains_what_is_wrong(client):
    _save("stale-plan", STALE)
    response = client.get("/api/plans/stale-plan")
    assert response.status_code == 422
    assert response.json()["detail"] == (
        "This saved test no longer passes PerfAgent's checks: "
        "Staged HTTP traffic must ramp to the target, hold it, then return to zero."
    )
