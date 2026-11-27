"""Durable external run listing, reconciliation policy, telemetry and provider discovery."""
import asyncio
import json
import time
from datetime import datetime, timedelta

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from perfagent.api import external_runs
from perfagent.db import PlanRow
from perfagent.db.models import ExternalRunRow, ProjectRow
from tests.test_run_reliability import setup  # noqa: F401  (fixture)

GITHUB = {"repository": "example/perf", "workflow": "perf-demo.yml", "ref": "main", "test": "checkout",
          "environment": "qa", "target": "http://fixture.test", "runner": "fixture", "workload": "fixture",
          "artifact": "perf-results-demo"}


def _projects(engine):
    with Session(engine) as session:
        session.add(ProjectRow(id="alpha", name="Alpha", settings_json="{}"))
        session.add(ProjectRow(id="beta", name="Beta", settings_json="{}"))
        session.add(PlanRow(id="other", target_base_url="http://fixture.test", goal="other", load_model_json="{}",
                            project_id="beta"))
        session.get(PlanRow, "plan").project_id = "alpha"
        session.commit()


def _job(engine, job_id, *, project="alpha", plan="plan", phase="queued", run="42", age=0, **extra):
    with Session(engine) as session:
        session.add(ExternalRunRow(id=job_id, project_id=project, plan_id=plan, configuration=dict(GITHUB),
                                   release="v1", phase=phase, provider_run=run, detail="", failures=0,
                                   created_at=datetime(2026, 11, 1) + timedelta(minutes=age), **extra))
        session.commit()


def _row(engine, job_id):
    with Session(engine) as session:
        return session.get(ExternalRunRow, job_id)


@pytest.mark.parametrize("phase, stage", [
    ("dispatching", "dispatching"), ("accepted", "attention"), ("dispatch_error", "attention"),
    ("requested", "queued"), ("queued", "queued"), ("pending", "queued"), ("waiting", "queued"),
    ("in_progress", "running"), ("completed", "collecting"), ("importing", "collecting"),
    ("report_ready", "ready"), ("tracking_failed", "attention"), ("import_failed", "attention"),
    ("something_new", "running"),
])
def test_stage_mapping_is_provider_neutral(phase, stage):
    assert external_runs.stage_of(phase) == stage


def test_runs_list_by_project_newest_first_with_stage(setup):
    client, engine, *_ = setup
    _projects(engine)
    _job(engine, "a1", phase="in_progress", age=1)
    _job(engine, "a2", phase="report_ready", age=2)
    _job(engine, "b1", project="beta", plan="other", phase="tracking_failed", age=3)
    everything = client.get("/api/external-runs").json()["runs"]
    assert [run["id"] for run in everything] == ["b1", "a2", "a1"]
    filtered = client.get("/api/external-runs", params={"project_id": "alpha"}).json()["runs"]
    assert [run["id"] for run in filtered] == ["a2", "a1"]
    listed = client.get("/api/projects/alpha/external-runs").json()["runs"]
    assert [(run["id"], run["status"], run["stage"]) for run in listed] == [
        ("a2", "report_ready", "ready"), ("a1", "in_progress", "running")]
    assert listed[0]["updated_at"] == listed[0]["created_at"] and listed[0]["started_at"] is None
    assert [run["id"] for run in client.get("/api/projects/alpha/external-runs", params={"limit": 1}).json()["runs"]] == ["a2"]
    assert client.get("/api/projects/alpha/external-runs", params={"limit": 201}).status_code == 422
    assert client.get("/api/projects/missing/external-runs").status_code == 404


def test_external_run_routes_reject_another_projects_job(setup):
    client, engine, *_ = setup
    _projects(engine)
    _job(engine, "b1", project="beta", plan="other", phase="tracking_failed")
    assert client.get("/api/projects/beta/external-runs/b1").status_code == 200
    assert client.get("/api/projects/alpha/external-runs/b1").status_code == 404
    assert client.post("/api/projects/alpha/external-runs/b1/retry").status_code == 404
    assert _row(engine, "b1").phase == "tracking_failed"
    retried = client.post("/api/projects/beta/external-runs/b1/retry")
    assert retried.status_code == 200 and retried.json()["stage"] == "queued"
    assert client.post("/api/projects/beta/external-runs/b1/retry").status_code == 409


def _publisher(client, project, plan, provider="github"):
    created = client.post(f"/api/projects/{project}/ci-publishers", json={
        "name": "runner", "provider": provider, "plan_id": plan, "target": "http://fixture.test", "environment": "qa"})
    assert created.status_code == 200, created.text
    return created.json()


def _sample(t):
    return {"t": t, "rps": 2, "p95": 10, "err": 0, "active_vus": 3, "dropped_iterations": 0}


def test_telemetry_authenticates_before_locking_and_throttles(setup, monkeypatch):
    from perfagent.api import projects
    client, engine, *_ = setup
    _projects(engine)
    _job(engine, "a1", phase="in_progress")
    alpha = _publisher(client, "alpha", "plan")
    beta = _publisher(client, "beta", "other")
    azure = _publisher(client, "alpha", "plan", provider="azure")
    locks = []
    original = projects.begin_name_write
    monkeypatch.setattr(projects, "begin_name_write", lambda session: (locks.append(1), original(session)))
    route = "/api/ci-publishers/{}/telemetry"
    body = {"pipeline_url": "https://github.com/example/perf/actions/runs/42", "test": "checkout",
            "environment": "qa", "sample": _sample(5)}

    def send(publisher, token, **changes):
        return client.post(route.format(publisher), json={**body, **changes},
                           headers={"Authorization": "Bearer " + token})

    assert send(alpha["id"], "wrong-token").status_code == 401
    assert send("0" * 32, alpha["token"]).status_code == 401
    assert client.post(route.format(alpha["id"]), json=body).status_code == 401
    assert locks == []  # unauthenticated requests never take the write lock
    # A valid publisher scoped to another project, plan or provider cannot reach this run.
    assert send(beta["id"], beta["token"]).status_code == 404
    assert send(azure["id"], azure["token"]).status_code == 404
    assert send(alpha["id"], alpha["token"], environment="prod").status_code == 404
    assert _row(engine, "a1").latest_telemetry is None

    clock = [1000.0]
    monkeypatch.setattr(projects.time, "time", lambda: clock[0])
    assert send(alpha["id"], alpha["token"]).json() == {"accepted": True}
    clock[0] += 0.5
    assert send(alpha["id"], alpha["token"], sample=_sample(6)).json() == {"accepted": False}  # within 1 s
    clock[0] += 1
    assert send(alpha["id"], alpha["token"], sample=_sample(5)).json() == {"accepted": False}  # stale t
    assert send(alpha["id"], alpha["token"], sample=_sample(4)).json() == {"accepted": False}
    assert send(alpha["id"], alpha["token"], sample=_sample(7)).json() == {"accepted": True}
    saved = _row(engine, "a1").latest_telemetry
    assert saved["t"] == 7 and saved["received_at"] == 1001.5
    assert client.get("/api/projects/alpha/external-runs/a1").json()["latest_telemetry"]["t"] == 7

    with Session(engine) as session:
        session.get(ExternalRunRow, "a1").phase = "report_ready"
        session.commit()
    assert send(alpha["id"], alpha["token"], sample=_sample(9)).status_code == 409
