"""QA 2026-12-22 B-9 and B-12: a Review draft holds work in progress, names what is still to fix,
and never stores a typed secret; server messages read as plain sentences."""

from __future__ import annotations

from tests.test_run_reliability import setup  # noqa: F401 - the shared fixture


def _project_with_plan(client):
    project = client.post("/api/projects", json={"name": "Shop", "target_url": "http://fixture.test"}).json()
    assert client.put("/api/plans/plan/project", json={"project_id": project["project_id"]}).status_code == 200
    model = client.get("/api/plans/plan").json()["load_model"]
    return project["project_id"], model


def _browser(step):
    return {"pages": [], "journeys": [{"name": "Shop", "steps": [{"kind": "goto", "path": "/"}, step]}]}


def test_a_draft_with_an_unfinished_step_is_saved_and_says_what_is_left(setup):  # noqa: F811
    client = setup[0]
    project_id, model = _project_with_plan(client)
    model["browser"] = _browser({"kind": "click"})  # a new step: Click, no element yet
    url = f"/api/projects/{project_id}/drafts/review?plan_id=plan"
    reply = client.put(url, json={"payload": {"model": model}})
    assert reply.status_code == 200, reply.text
    assert reply.json()["saved"] is True
    assert reply.json()["still_to_fix"].startswith("Browser journey 1, step 2:")
    assert client.get(url).json()["draft"]["model"]["browser"]["journeys"][0]["steps"][1] == {"kind": "click"}


def test_a_draft_with_a_typed_password_is_refused_and_names_the_step(setup):  # noqa: F811
    client = setup[0]
    project_id, model = _project_with_plan(client)
    model["browser"] = _browser({"kind": "fill", "selector": "#password", "value": "Practice-123"})
    url = f"/api/projects/{project_id}/drafts/review?plan_id=plan"
    reply = client.put(url, json={"payload": {"model": model}})
    assert reply.status_code == 422
    detail = reply.json()["detail"]
    assert detail.startswith("Browser journey 1, step 2:") and "PERF_FILL" in detail
    assert "Practice-123" not in reply.text
    assert client.get(url).json()["draft"] is None


def test_a_bad_journey_name_is_called_a_journey_name():
    import pytest
    from pydantic import ValidationError

    from perfagent.contracts.load_model import BrowserJourney

    with pytest.raises(ValidationError, match="A journey name starts with a letter"):
        BrowserJourney(name="<b>", steps=[{"kind": "goto", "path": "/"}])
