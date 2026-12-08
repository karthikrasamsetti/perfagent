"""Re-drafting a reopened test from Describe updates the same test as a new revision."""

from __future__ import annotations

import importlib
import json
import time

import pytest
from sqlalchemy.orm import Session

TARGET = "http://127.0.0.1:8010"


@pytest.fixture()
def setup(tmp_path, monkeypatch):
    from sqlalchemy import create_engine

    from perfagent.db import models as dbmodels

    dbmodels._engine = None
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    dbmodels.Base.metadata.create_all(engine)
    monkeypatch.setattr(dbmodels, "get_engine", lambda *_a, **_k: engine)
    from perfagent.api import app as appmod

    importlib.reload(appmod)
    monkeypatch.setattr(appmod, "build_provider", lambda *_a, **_k: None)
    from fastapi.testclient import TestClient

    return TestClient(appmod.app), engine


def _project(client, name="Shop"):
    return client.post("/api/projects", json={"name": name, "target_url": TARGET}).json()["project_id"]


def _body(project_id, **extra):
    return {
        "project_id": project_id,
        "test_name": "Checkout",
        "target_base_url": TARGET,
        "endpoints": [{"method": "GET", "path": "/products"}],
        "max_users": 5,
        "duration_seconds": 30,
        **extra,
    }


def _names(client, project_id):
    return [plan["test_name"] for plan in client.get("/api/plans", params={"project_id": project_id}).json()["plans"]]


def _approve(client, plan_id):
    model = client.get(f"/api/plans/{plan_id}").json()["load_model"]
    reply = client.post(f"/api/plan/{plan_id}/generate", json={"tool": "k6", "load_model": model})
    assert reply.status_code == 200, reply.text
    return reply.json()["script_id"]


def test_redraft_with_the_same_name_updates_the_same_test(setup):
    client, _ = setup
    project = _project(client)
    first = client.post("/api/plan", json=_body(project))
    assert first.status_code == 200, first.text
    plan_id = first.json()["plan_id"]
    assert first.json()["revision"] is None

    again = client.post("/api/plan", json=_body(project, max_users=9, draft_id=plan_id))
    assert again.status_code == 200, again.text
    body = again.json()
    assert body["plan_id"] == plan_id
    assert body["revision"] and body["revision"] == body["load_model"]["guided_post_revision"]
    saved = client.get(f"/api/plans/{plan_id}").json()["load_model"]
    assert saved["guided_post_revision"] == body["revision"]
    assert max(stage["target_users"] for stage in saved["load_profile"]["stages"]) == 9
    assert _names(client, project) == ["Checkout"]

    third = client.post("/api/plan", json=_body(project, draft_id=plan_id, base_revision=body["revision"]))
    assert third.status_code == 200, third.text
    assert third.json()["revision"] not in (None, body["revision"])
    events = client.get("/api/audit").json()
    events = events.get("events", events) if isinstance(events, dict) else events
    assert any(e["action"] == "plan.updated" and e.get("entity_id") == plan_id for e in events)


def test_a_stale_base_revision_is_refused(setup):
    client, _ = setup
    project = _project(client)
    plan_id = client.post("/api/plan", json=_body(project)).json()["plan_id"]
    revision = client.post("/api/plan", json=_body(project, draft_id=plan_id)).json()["revision"]
    assert client.post("/api/plan", json=_body(project, draft_id=plan_id)).json()["revision"] != revision

    stale = client.post("/api/plan", json=_body(project, max_users=7, draft_id=plan_id, base_revision=revision))
    assert stale.status_code == 409
    assert "changed" in stale.json()["detail"]
    assert (
        max(
            s["target_users"]
            for s in client.get(f"/api/plans/{plan_id}").json()["load_model"]["load_profile"]["stages"]
        )
        == 5
    )


def test_a_draft_from_another_project_or_unknown_is_not_found(setup):
    client, _ = setup
    project = _project(client)
    other = _project(client, "Other")
    foreign = client.post("/api/plan", json=_body(other)).json()["plan_id"]

    crossed = client.post("/api/plan", json=_body(project, draft_id=foreign))
    assert crossed.status_code == 404
    missing = client.post("/api/plan", json=_body(project, draft_id="does-not-exist"))
    assert missing.status_code == 404
    assert _names(client, project) == [] and _names(client, other) == ["Checkout"]


def test_redraft_waits_for_a_run_in_progress(setup):
    from perfagent.db.models import RunCheckpointRow

    client, engine = setup
    project = _project(client)
    plan_id = client.post("/api/plan", json=_body(project)).json()["plan_id"]
    script_id = _approve(client, plan_id)
    with Session(engine) as s:
        s.add(RunCheckpointRow(run_id="live", script_id=script_id, updated_at=time.time(), payload_json="{}"))
        s.commit()

    busy = client.post("/api/plan", json=_body(project, max_users=9, draft_id=plan_id))
    assert busy.status_code == 409
    assert "in progress" in busy.json()["detail"]
    assert "guided_post_revision" not in client.get(f"/api/plans/{plan_id}").json()["load_model"]


def test_scripts_and_runs_of_the_earlier_revision_stay_readable(setup):
    from perfagent.db.models import RunResultRow

    client, engine = setup
    project = _project(client)
    plan_id = client.post("/api/plan", json=_body(project)).json()["plan_id"]
    script_id = _approve(client, plan_id)
    old_script = client.get(f"/api/scripts/{script_id}/download").text
    report = {"status": "finished", "snapshot": {}, "verdict": {}, "script_id": script_id, "execution": {}}
    with Session(engine) as s:
        s.add(RunResultRow(id="old-run", plan_id=plan_id, requests=5, verdict="pass", report_json=json.dumps(report)))
        s.commit()

    reply = client.post("/api/plan", json=_body(project, max_users=9, draft_id=plan_id))
    assert reply.status_code == 200, reply.text

    plan = client.get(f"/api/plans/{plan_id}").json()
    assert [script["script_id"] for script in plan["scripts"]] == [script_id]
    assert plan["approval_pending"] is True
    assert client.get(f"/api/scripts/{script_id}/download").text == old_script
    saved = client.get("/api/runs/old-run/saved-report")
    assert saved.status_code == 200, saved.text
    assert saved.json()["plan_id"] == plan_id and saved.json()["execution"]["test_name"] == "Checkout"
    assert [run["run_id"] for run in client.get("/api/runs", params={"project_id": project}).json()["runs"]] == [
        "old-run"
    ]

    new_script = _approve(client, plan_id)
    assert new_script != script_id
    assert client.get(f"/api/plans/{plan_id}").json()["approval_pending"] is False


def test_without_draft_id_a_same_name_still_clashes(setup):
    client, _ = setup
    project = _project(client)
    assert client.post("/api/plan", json=_body(project)).status_code == 200
    clash = client.post("/api/plan", json=_body(project, max_users=9))
    assert clash.status_code == 409
    assert "already exists" in clash.json()["detail"]
    assert _names(client, project) == ["Checkout"]
