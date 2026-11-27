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


class Clock:
    def __init__(self, now=10_000.0):
        self.now = now

    def __call__(self):
        return self.now


def test_claim_lease_expires_and_fences_a_slow_worker(setup, monkeypatch):
    _, engine, *_ = setup
    _projects(engine)
    _job(engine, "a1", next_check=9_000.0)
    clock = Clock()
    monkeypatch.setattr(external_runs.time, "time", clock)
    first = external_runs._claim()
    assert first["id"] == "a1" and first["lease"] == clock.now + 300
    assert external_runs._claim() is None  # leased, not due
    clock.now = first["lease"] + 1  # the first worker stalled past its lease
    second = external_runs._claim()
    assert second["id"] == "a1" and second["lease"] > first["lease"]
    external_runs._finish(first, phase="in_progress", next_check=1.0)  # stale lease: ignored
    assert _row(engine, "a1").phase == "queued" and _row(engine, "a1").next_check == second["lease"]
    external_runs._finish(second, phase="in_progress", next_check=clock.now + 5)
    row = _row(engine, "a1")
    assert row.phase == "in_progress" and row.started_at is not None and row.updated_at is not None


def _drive(engine, monkeypatch, error, *, limit=40):
    """Poll a due job until it stops retrying; return the scheduled delays."""
    from perfagent.api import github_actions

    def fail(*_):
        raise error

    monkeypatch.setattr(github_actions, "_run_status", fail)
    clock = Clock()
    monkeypatch.setattr(external_runs.time, "time", clock)
    delays = []
    for _ in range(limit):
        assert asyncio.run(external_runs.reconcile_one())
        row = _row(engine, "a1")
        if row.next_check is None:
            return delays, row
        delays.append(row.next_check - clock.now)
        clock.now = row.next_check
    raise AssertionError("the job never stopped retrying")


def test_transient_failures_retry_for_about_ten_minutes(setup, monkeypatch):
    from perfagent.api.provider_errors import UpstreamError
    _, engine, *_ = setup
    _projects(engine)
    _job(engine, "a1", next_check=0.0)
    delays, row = _drive(engine, monkeypatch, UpstreamError(502, "GitHub returned HTTP 503.", upstream=503))
    assert delays[:6] == [2, 4, 8, 16, 32, 60] and max(delays) == 60
    assert 600 <= sum(delays) <= 700
    assert row.phase == "tracking_failed" and row.failures == external_runs.TRANSIENT_ATTEMPTS
    assert row.detail.startswith("GitHub returned HTTP 503.") and "Stopped after" in row.detail
    assert external_runs.stage_of(row.phase) == "attention"


@pytest.mark.parametrize("upstream", [None, 429, 500])
def test_unreachable_and_rate_limited_providers_are_transient(upstream):
    from perfagent.api.provider_errors import UpstreamError
    error = UpstreamError(502, "x", upstream=upstream)
    assert external_runs.is_transient(error)
    assert external_runs.retry_delay(error, external_runs.TRANSIENT_ATTEMPTS - 1) == 60
    assert external_runs.retry_delay(error, external_runs.TRANSIENT_ATTEMPTS) is None
    slow = UpstreamError(502, "x", upstream=429, retry_after=45)
    assert external_runs.retry_delay(slow, 1) == 45


@pytest.mark.parametrize("upstream", [401, 403, 404])
def test_auth_and_missing_resources_fail_fast(setup, monkeypatch, upstream):
    from perfagent.api.provider_errors import UpstreamError
    _, engine, *_ = setup
    _projects(engine)
    _job(engine, "a1", next_check=0.0)
    delays, row = _drive(engine, monkeypatch, UpstreamError(404 if upstream == 404 else 502, "Denied.", upstream=upstream))
    assert delays == [2, 4] and row.phase == "tracking_failed" and row.failures == external_runs.PERMANENT_ATTEMPTS


def test_rate_limited_github_response_is_classified_transient(monkeypatch):
    import httpx
    from perfagent.api import github_actions
    from perfagent.api.provider_errors import UpstreamError
    responses = iter([httpx.Response(403, headers={"x-ratelimit-remaining": "0"}), httpx.Response(403)])
    monkeypatch.setattr(github_actions.httpx, "request", lambda *a, **k: next(responses))
    with pytest.raises(UpstreamError) as limited:
        github_actions._github_request("GET", "o/r/actions/runs/1", token="fixture")
    assert limited.value.upstream == 429 and external_runs.is_transient(limited.value)
    with pytest.raises(UpstreamError) as denied:
        github_actions._github_request("GET", "o/r/actions/runs/1", token="fixture")
    assert denied.value.upstream == 403 and not external_runs.is_transient(denied.value)


def test_failed_import_then_retry_endpoint_resumes_tracking(setup, monkeypatch):
    from perfagent.api import github_actions
    client, engine, *_ = setup
    _projects(engine)
    _job(engine, "a1", next_check=0.0)
    monkeypatch.setattr(github_actions, "_run_status", lambda *_: {
        "status": "completed", "conclusion": "failure", "commit": "a" * 40, "url": "u"})

    async def missing_artifact(*_):
        raise HTTPException(422, "No unique, unexpired artifact was found.")

    monkeypatch.setattr(github_actions, "_import_run", missing_artifact)
    clock = Clock()
    monkeypatch.setattr(external_runs.time, "time", clock)
    for _ in range(external_runs.PERMANENT_ATTEMPTS):
        assert asyncio.run(external_runs.reconcile_one())
        clock.now = _row(engine, "a1").next_check or clock.now
    row = _row(engine, "a1")
    assert row.phase == "import_failed" and row.conclusion == "failure" and "artifact" in row.detail
    assert not asyncio.run(external_runs.reconcile_one())  # nothing due once terminal

    retried = client.post("/api/projects/alpha/external-runs/a1/retry")
    assert retried.status_code == 200 and retried.json()["status"] == "importing"
    assert retried.json()["stage"] == "collecting" and retried.json()["detail"] == ""

    async def imported(*_):
        return {"run_id": "report-1"}

    monkeypatch.setattr(github_actions, "_import_run", imported)
    assert asyncio.run(external_runs.reconcile_one())
    ready = client.get("/api/projects/alpha/external-runs/a1").json()
    assert (ready["status"], ready["stage"], ready["report_id"]) == ("report_ready", "ready", "report-1")
    assert ready["started_at"] is not None


def _contents(text):
    import base64
    return {"type": "file", "sha": "c" * 40, "encoding": "base64",
            "content": "\n".join(base64.b64encode(text.encode()).decode()[i:i + 60] for i in range(0, 4000, 60))}


def test_exported_workflow_declares_a_commit_input(tmp_path):
    from perfagent.api.github_prelaunch import declares_commit_input
    from tests.test_git_export import _model, build_framework
    build_framework(tmp_path, framework_name="demo", test_name="checkout", model=_model(),
                    plan_id="a" * 32, script_id="b" * 32)
    exported = (tmp_path / ".github/workflows/perf-demo.yml").read_text()
    assert "ref: ${{ inputs.commit || github.ref }}" in exported
    assert '"commit": subprocess.check_output(["git", "rev-parse", "HEAD"]' in exported
    assert declares_commit_input(_contents(exported))
    legacy = exported.replace("      commit:\n", "      unrelated:\n")
    assert not declares_commit_input(_contents(legacy))
    assert not declares_commit_input(_contents("on: push\njobs: {}\n"))
    assert not declares_commit_input(_contents(": not yaml : ["))
    assert not declares_commit_input({"type": "file", "sha": "c" * 40})
    assert not declares_commit_input(None)


@pytest.mark.parametrize("pinned", [True, False])
def test_dispatch_pins_the_reviewed_commit_only_when_the_workflow_accepts_it(setup, monkeypatch, tmp_path, pinned):
    import httpx
    from perfagent.api import github_actions
    from tests.test_git_export import _model, build_framework
    from tests.test_github_execution import _committed_fixture
    client, engine, _, script_id, model = setup
    _projects(engine)
    build_framework(tmp_path / "export", framework_name="demo", test_name="checkout", model=_model(),
                    plan_id="a" * 32, script_id="b" * 32)
    workflow = (tmp_path / "export/.github/workflows/perf-demo.yml").read_text()
    if not pinned:
        workflow = workflow.replace("      commit:\n", "      unrelated:\n")
    config = {**GITHUB, "environment": "staging"}
    monkeypatch.setattr(github_actions, "_configuration", lambda _: (config, None))
    sent = []

    def request(method, path, **kwargs):
        if method == "POST":
            sent.append(kwargs["json"])
            return httpx.Response(200, json={"workflow_run_id": 42})
        if path.endswith(".yml"):
            return httpx.Response(200, json=_contents(workflow))
        return _committed_fixture(path, model)

    monkeypatch.setattr(github_actions, "_github_request", request)
    checked = client.get("/api/plans/plan/github-actions/prelaunch", params={"script_id": script_id}).json()
    assert checked["ready"] and checked["pins_commit"] is pinned
    started = client.post("/api/plans/plan/github-actions", json={"script_id": script_id, "expected_commit": "a" * 40})
    assert started.status_code == 200, started.text
    assert ("commit" in sent[0]["inputs"]) is pinned and sent[0]["ref"] == "main"
    if pinned:
        assert sent[0]["inputs"]["commit"] == "a" * 40

    # The branch advanced before the runner started: head_sha is a different commit.
    monkeypatch.setattr(github_actions, "_run_status", lambda *_: {
        "status": "completed", "conclusion": "success", "commit": "f" * 40, "url": "u"})

    async def imported(*_):
        return {"run_id": "report-1", "commit": None}

    monkeypatch.setattr(github_actions, "_import_run", imported)
    assert asyncio.run(external_runs.reconcile_one())
    job = client.get("/api/projects/alpha/external-runs/" + started.json()["tracking_id"]).json()
    assert (job["status"], job["stage"]) == ("report_ready", "ready")
    assert job["pins_commit"] is pinned and job["reviewed_commit"] == "a" * 40
    assert job["commit"] == ("a" * 40 if pinned else "f" * 40)
    assert job["commit_mismatch"] is (not pinned)
    assert ("differs" in job["detail"]) is (not pinned)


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
