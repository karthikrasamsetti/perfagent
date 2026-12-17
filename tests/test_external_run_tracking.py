"""Durable external run listing, reconciliation policy, telemetry and provider discovery."""

import asyncio
from datetime import datetime, timedelta

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from perfagent.api import external_runs
from perfagent.db import PlanRow
from perfagent.db.models import ExternalRunRow, ProjectRow, RunResultRow
from tests.test_run_reliability import setup  # noqa: F401  (fixture)

GITHUB = {
    "repository": "example/perf",
    "workflow": "perf-demo.yml",
    "ref": "main",
    "test": "checkout",
    "environment": "qa",
    "target": "http://fixture.test",
    "runner": "fixture",
    "workload": "fixture",
    "artifact": "perf-results-demo",
}


def _projects(engine):
    with Session(engine) as session:
        session.add(ProjectRow(id="alpha", name="Alpha", settings_json="{}"))
        session.add(ProjectRow(id="beta", name="Beta", settings_json="{}"))
        session.add(
            PlanRow(
                id="other", target_base_url="http://fixture.test", goal="other", load_model_json="{}", project_id="beta"
            )
        )
        session.get(PlanRow, "plan").project_id = "alpha"
        session.commit()


def _job(engine, job_id, *, project="alpha", plan="plan", phase="queued", run="42", age=0, **extra):
    with Session(engine) as session:
        session.add(
            ExternalRunRow(
                id=job_id,
                project_id=project,
                plan_id=plan,
                configuration=dict(GITHUB),
                release="v1",
                phase=phase,
                provider_run=run,
                detail="",
                failures=0,
                created_at=datetime(2026, 11, 1) + timedelta(minutes=age),
                **extra,
            )
        )
        session.commit()


def _row(engine, job_id):
    with Session(engine) as session:
        return session.get(ExternalRunRow, job_id)


@pytest.mark.parametrize(
    "phase, stage",
    [
        ("dispatching", "dispatching"),
        ("accepted", "attention"),
        ("dispatch_error", "attention"),
        ("requested", "queued"),
        ("queued", "queued"),
        ("pending", "queued"),
        ("waiting", "queued"),
        ("in_progress", "running"),
        ("completed", "collecting"),
        ("importing", "collecting"),
        ("report_ready", "ready"),
        ("tracking_failed", "attention"),
        ("import_failed", "attention"),
        ("something_new", "running"),
    ],
)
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
        ("a2", "report_ready", "ready"),
        ("a1", "in_progress", "running"),
    ]
    assert listed[0]["updated_at"] == listed[0]["created_at"] and listed[0]["started_at"] is None
    assert [
        run["id"] for run in client.get("/api/projects/alpha/external-runs", params={"limit": 1}).json()["runs"]
    ] == ["a2"]
    assert client.get("/api/projects/alpha/external-runs", params={"limit": 201}).status_code == 422
    assert client.get("/api/projects/missing/external-runs").status_code == 404


def test_report_verdict_is_separate_from_pipeline_conclusion_and_scoped_to_plan(setup):
    client, engine, *_ = setup
    _projects(engine)
    with Session(engine) as session:
        session.add(
            RunResultRow(
                id="report",
                plan_id="plan",
                verdict="fail",
                p95_ms=725,
                error_rate=0.03,
                report_json='{"snapshot":{"elapsed_s":31.2}}',
            )
        )
        session.commit()
    _job(engine, "a", phase="report_ready", report_id="report", conclusion="success")
    _job(engine, "b", project="beta", plan="other", phase="report_ready", report_id="report")

    listed = {run["id"]: run for run in client.get("/api/external-runs").json()["runs"]}
    assert listed["a"]["report_verdict"] == "fail"
    assert listed["a"]["conclusion"] == "success"
    assert listed["a"]["report_metrics"] == {"p95_ms": 725, "error_rate": 0.03, "duration_s": 31.2}
    assert client.get("/api/projects/alpha/external-runs/a").json()["report_metrics"]["duration_s"] == 31.2
    assert listed["b"]["report_verdict"] is None
    assert client.get("/api/projects/alpha/external-runs/a").json()["report_verdict"] == "fail"
    assert client.get("/api/projects/beta/external-runs/b").json()["report_verdict"] is None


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
    delays, row = _drive(
        engine, monkeypatch, UpstreamError(404 if upstream == 404 else 502, "Denied.", upstream=upstream)
    )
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
    monkeypatch.setattr(
        github_actions,
        "_run_status",
        lambda *_: {"status": "completed", "conclusion": "failure", "commit": "a" * 40, "url": "u"},
    )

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

    return {
        "type": "file",
        "sha": "c" * 40,
        "encoding": "base64",
        "content": "\n".join(base64.b64encode(text.encode()).decode()[i : i + 60] for i in range(0, 4000, 60)),
    }


def test_exported_workflow_declares_a_commit_input(tmp_path):
    from perfagent.api.github_prelaunch import declares_commit_input
    from tests.test_git_export import _model, build_framework

    build_framework(
        tmp_path, framework_name="demo", test_name="checkout", model=_model(), plan_id="a" * 32, script_id="b" * 32
    )
    exported = (tmp_path / ".github/workflows/perf-demo.yml").read_text()
    assert "ref: ${{ inputs.commit || github.ref }}" in exported
    assert 'or subprocess.check_output(["git", "rev-parse", "HEAD"]' in exported  # GitHub sets no CI_COMMIT_SHA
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
    build_framework(
        tmp_path / "export",
        framework_name="demo",
        test_name="checkout",
        model=_model(),
        plan_id="a" * 32,
        script_id="b" * 32,
    )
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
    monkeypatch.setattr(
        github_actions,
        "_run_status",
        lambda *_: {"status": "completed", "conclusion": "success", "commit": "f" * 40, "url": "u"},
    )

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
    created = client.post(
        f"/api/projects/{project}/ci-publishers",
        json={
            "name": "runner",
            "provider": provider,
            "plan_id": plan,
            "target": "http://fixture.test",
            "environment": "qa",
        },
    )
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
    body = {
        "pipeline_url": "https://github.com/example/perf/actions/runs/42",
        "test": "checkout",
        "environment": "qa",
        "sample": _sample(5),
    }

    def send(publisher, token, **changes):
        return client.post(
            route.format(publisher), json={**body, **changes}, headers={"Authorization": "Bearer " + token}
        )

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


def _azure(client, engine, monkeypatch, routes):
    """Connect Azure for project alpha with httpx answered from ``routes`` (path -> response)."""
    import httpx
    from cryptography.fernet import Fernet

    from perfagent.api import azure_pipelines as azure

    _projects(engine)
    key = Fernet.generate_key()
    monkeypatch.setattr(azure, "_credential_key", lambda: key)
    calls = []

    def request(method, url, *, params, auth, **_):
        assert auth == ("", "fixture-only-azure-token") and params["api-version"] == "7.1"
        calls.append((url, params))
        path = url.removeprefix("https://dev.azure.com/fixture/Perf")
        answer = routes.get(
            path, {"value": [{"id": 7, "name": "Perf pipeline"}]} if path == "/_apis/pipelines" else None
        )
        if answer is None:
            return httpx.Response(404, request=httpx.Request(method, url))
        if isinstance(answer, httpx.Response):
            return httpx.Response(answer.status_code, content=answer.content, request=httpx.Request(method, url))
        return httpx.Response(200, json=answer, request=httpx.Request(method, url))

    monkeypatch.setattr(azure.httpx, "request", request)
    saved = client.put(
        "/api/projects/alpha/azure-pipelines",
        json={"url": "https://dev.azure.com/fixture/Perf", "token": "fixture-only-azure-token"},
    )
    assert saved.status_code == 200, saved.text
    return calls


def test_azure_branch_discovery_lists_repository_heads(setup, monkeypatch):
    client, engine, *_ = setup
    repo = "/_apis/git/repositories/0f3c-repo"
    calls = _azure(
        client,
        engine,
        monkeypatch,
        {
            "/_apis/pipelines/7": {
                "id": 7,
                "configuration": {"type": "yaml", "repository": {"id": "0f3c-repo", "type": "azureReposGit"}},
            },
            "/_apis/pipelines/8": {
                "id": 8,
                "configuration": {"type": "yaml", "repository": {"id": "x", "type": "gitHub"}},
            },
            repo + "/refs": {
                "value": [
                    {"name": "refs/heads/release/1.2", "objectId": "1" * 40},
                    {"name": "refs/heads/main", "objectId": "2" * 40},
                    {"name": "refs/tags/v1", "objectId": "3" * 40},
                ]
            },
            repo: {"id": "0f3c-repo", "defaultBranch": "refs/heads/main"},
        },
    )
    route = "/api/projects/alpha/azure-pipelines/branches"
    listed = client.get(route, params={"pipeline": 7})
    assert listed.status_code == 200, listed.text
    assert listed.json() == {
        "items": [
            {"name": "main", "commit": "2" * 40, "default": True},
            {"name": "release/1.2", "commit": "1" * 40, "default": False},
        ]
    }
    refs = next(params for url, params in calls if url.endswith("/refs"))
    assert refs["filter"] == "heads/" and refs["$top"] == "200"
    github = client.get(route, params={"pipeline": 8}).json()
    assert github["items"] == [] and "branch name" in github["hint"]
    assert client.get(route, params={"pipeline": 9}).status_code == 502
    assert client.get(route, params={"pipeline": 0}).status_code == 422
    assert client.get("/api/projects/beta/azure-pipelines/branches", params={"pipeline": 7}).status_code == 409
    assert client.get("/api/projects/missing/azure-pipelines/branches", params={"pipeline": 7}).status_code == 404


def test_azure_pool_discovery_and_missing_scope_hint(setup, monkeypatch):
    import httpx

    client, engine, *_ = setup
    routes = {
        "/_apis/distributedtask/queues": {
            "value": [
                {"id": 3, "name": "Linux Pool", "pool": {"id": 9, "isHosted": False}},
                {"id": 1, "name": "Azure Pipelines", "pool": {"id": 2, "isHosted": True}},
                {"name": "broken"},
            ]
        }
    }
    _azure(client, engine, monkeypatch, routes)
    route = "/api/projects/alpha/azure-pipelines/pools"
    assert client.get(route).json() == {
        "items": [
            {"name": "Azure Pipelines", "id": 1, "hosted": True},
            {"name": "Linux Pool", "id": 3, "hosted": False},
        ]
    }
    for denied in (httpx.Response(401), httpx.Response(403), httpx.Response(203, text="<html>Sign in</html>")):
        routes["/_apis/distributedtask/queues"] = denied
        answer = client.get(route)
        assert answer.status_code == 200 and answer.json()["items"] == [] and "Agent Pools" in answer.json()["hint"]
    routes["/_apis/distributedtask/queues"] = httpx.Response(500)
    assert client.get(route).status_code == 502


@pytest.mark.parametrize(
    "file_state, expected_message",
    [
        ("matched", "Files match. Ready to run"),
        ("different", "perf/tests/checkout/loadtest.js differs from the saved script"),
        ("missing", "perf/environments/qa.env is missing"),
    ],
)
def test_azure_recheck_uses_one_commit_and_compares_saved_script(setup, monkeypatch, file_state, expected_message):
    from perfagent.api import azure_pipelines

    client, engine, *_ = setup
    repo = "/_apis/git/repositories/fixture-repo"
    commit, expected = "1" * 40, "2" * 40
    calls = _azure(
        client,
        engine,
        monkeypatch,
        {
            "/_apis/build/definitions/7": {
                "id": 7,
                "process": {"yamlFilename": "/perf/ci/azure-pipelines.yml"},
                "repository": {"id": "fixture-repo", "type": "TfsGit"},
            },
            repo + "/refs": {"value": [{"name": "refs/heads/main", "objectId": commit}]},
        },
    )
    call = azure_pipelines._call

    def azure_call(*args, **kwargs):
        if args[3] != "/items":
            return call(*args, **kwargs)
        params = kwargs["params"]
        calls.append((repo + "/items", params))
        assert params["versionDescriptor.version"] == commit
        assert params["versionDescriptor.versionType"] == "commit"
        if file_state == "missing" and params["path"].endswith("/qa.env"):
            return call(*args, **kwargs)
        return {"gitObjectType": "blob", "objectId": "3" * 40 if file_state == "different" else expected}

    monkeypatch.setattr(azure_pipelines, "_call", azure_call)

    def scripts(plan_id, script_id):
        assert (plan_id, script_id) == ("plan", "selected")
        return script_id, {expected}

    monkeypatch.setattr(azure_pipelines, "_expected_scripts", scripts)
    publisher = _publisher(client, "alpha", "plan", provider="azure")
    root = "/api/projects/alpha/azure-pipelines/"
    body = {"pipeline": 7, "ref": "main", "test": "checkout", "publisher": publisher["id"], "script_id": "selected"}
    result = client.post(root + "plan/recheck", json=body)
    assert result.status_code == 200, result.text
    assert result.json()["matches"] is (file_state == "matched")
    assert expected_message in result.json()["detail"]
    assert client.post(root + "other/recheck", json=body).status_code == 404
