"""Verify that only the mapped workflow is dispatched for a saved test."""

import io
import json
import zipfile
from contextlib import contextmanager
from types import SimpleNamespace

import httpx
from pydantic import SecretStr

from perfagent.api import github_actions
from tests.test_run_reliability import setup


def _committed_fixture(url, model):
    from perfagent.api.github_prelaunch import _blob_sha
    from perfagent.gitexport.framework import render_export_script

    if "/commits/" in url:
        return httpx.Response(200, json={"sha": "a" * 40})
    if "/contents/" in url:
        script, _, _ = render_export_script(model)
        return httpx.Response(200, json={"type": "file", "sha": _blob_sha(script) if url.endswith(".js") else "b" * 40})
    return None


def test_github_dispatch_and_status_use_the_configured_execution_only(setup, monkeypatch):
    client, _, _, _, model = setup
    config = {
        "repository": "example/performance",
        "workflow": "perf-demo.yml",
        "ref": "main",
        "test": "checkout",
        "environment": "qa",
        "target": "http://127.0.0.1:8000",
        "runner": "GitHub-hosted Ubuntu",
        "workload": "One iteration against the fixture",
        "artifact": "products_endpoint",
    }
    settings = SimpleNamespace(
        perfagent_github_workflows={"plan": config}, perfagent_github_token=SecretStr("fixture-only")
    )
    monkeypatch.setattr(github_actions, "get_settings", lambda: settings)
    captured = []
    conclusion = "success"

    def request(method, url, **kwargs):
        captured.append((method, url, kwargs))
        contents = _committed_fixture(url, model)
        if contents is not None:
            return contents
        if method == "POST":
            return httpx.Response(200, json={"workflow_run_id": 42})
        if url.endswith("/actions/workflows/perf-demo.yml"):
            return httpx.Response(200, json={"state": "active"})
        if url.endswith("/runs/42/artifacts"):
            artifacts = [{"name": "perf-results-demo", "id": 7, "expired": False}]
            return httpx.Response(
                200,
                json={
                    "artifacts": artifacts if kwargs["params"]["name"] == "perf-results-demo" else [],
                },
            )
        if url.endswith("/artifacts/7/zip"):
            return httpx.Response(302, headers={"Location": "https://fixture.blob.core.windows.net/archive"})
        return httpx.Response(
            200,
            json={
                "status": "completed",
                "conclusion": conclusion,
                "event": "workflow_dispatch",
                "head_branch": "main",
                "head_sha": "a" * 40,
                "path": ".github/workflows/perf-demo.yml@main",
            },
        )

    monkeypatch.setattr(github_actions.httpx, "request", request)
    path = "/api/plans/plan/github-actions"
    assert client.get(path).json() == {"configuration": config}
    assert len(captured) == 1 and captured[0][0] == "GET"
    assert client.post("/api/plans/other/github-actions", json={}).status_code == 409
    result = client.post(path, json={"release": "v2", "repository": "other/target"})
    assert result.status_code == 200, result.text
    assert result.json()["url"] == "https://github.com/example/performance/actions/runs/42"
    method, url, kwargs = next(call for call in captured if call[0] == "POST")
    assert (
        method == "POST"
        and url == "https://api.github.com/repos/example/performance/actions/workflows/perf-demo.yml/dispatches"
    )
    assert kwargs["json"] == {"ref": "main", "inputs": {"test": "checkout", "environment": "qa", "release": "v2"}}
    assert client.get(path + "/42").json()["conclusion"] == "success"
    project = client.post("/api/projects", json={"name": "GitHub demo"}).json()["project_id"]
    assert client.put("/api/plans/plan/project", json={"project_id": project}).status_code == 200
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as zipped:
        zipped.writestr(
            "checkout-workload.json",
            json.dumps(
                {
                    "version": "b" * 64,
                    "commit": "a" * 40,
                    "test": "checkout",
                    "environment": "qa",
                }
            ),
        )
        zipped.writestr(
            "checkout-summary.json",
            json.dumps(
                {
                    "metrics": {
                        "http_reqs": {"count": 1, "rate": 1},
                        "http_req_duration": {"p(95)": 20, "thresholds": {"p(95)<100": False}},
                        "http_req_failed": {"value": 0},
                    }
                }
            ),
        )

    @contextmanager
    def stream(method, url, **kwargs):
        assert method == "GET" and url == "https://fixture.blob.core.windows.net/archive"
        assert "headers" not in kwargs and not kwargs["follow_redirects"]
        yield httpx.Response(200, content=archive.getvalue(), request=httpx.Request(method, url))

    monkeypatch.setattr(github_actions.httpx, "stream", stream)
    receipt = result.json()["receipt"]
    assert client.post(path + "/43/import", json={"release": "v2", "receipt": receipt}).status_code == 404
    imported = client.post(path + "/42/import", json={"release": "v2", "receipt": receipt})
    assert imported.status_code == 200, imported.text
    report = client.get("/api/runs/" + imported.json()["run_id"] + "/saved-report").json()
    assert report["snapshot"]["requests"] == 1
    assert report["execution"]["pipeline_url"] == result.json()["url"]
    assert report["execution"]["release_label"] == "v2"
    assert report["execution"]["workload_version"] == "github:" + "b" * 64
    assert report["execution"]["commit"] == "a" * 40
    policy = client.put(
        "/api/runs/" + imported.json()["run_id"] + "/release-policy",
        json={"budgets": {"max_p95_ms": 100, "max_p95_regression_percent": 20}},
    )
    assert policy.status_code == 200, policy.text

    from perfagent.analyzer.narrator import Narrative
    from perfagent.api import projects

    class Reporter:
        def structured(self, *, response_model, system, user):
            assert "Total requests: 1" in user
            assert "127.0.0.1" not in user
            return Narrative(headline="Thresholds passed", summary="k6 recorded 1 request.")

    monkeypatch.setattr(projects, "build_provider", Reporter)
    analysis = client.post("/api/runs/" + imported.json()["run_id"] + "/ci-analysis")
    assert analysis.status_code == 200, analysis.text
    assert analysis.json()["narrative"]["summary"] == "k6 recorded 1 request."
    saved = client.get("/api/runs/" + imported.json()["run_id"] + "/saved-report").json()
    assert saved["ci_analysis"] is True and saved["snapshot"] == report["snapshot"]
    # A retry can discover that an already published artifact was partial.
    conclusion = "cancelled"
    retried = client.post(path + "/42/import", json={"release": "v2", "receipt": receipt})
    assert retried.json()["reused"]
    partial = client.get("/api/runs/" + imported.json()["run_id"] + "/saved-report").json()
    assert partial["status"] == "stopped" and partial["verdict"]["overall_passed"] is None
    assert partial["evidence"]["partial"] and partial["verdict"]["checks"][0]["passed"]
    assert "ci_analysis" not in partial
    assert (
        "Run stopped · partial results"
        in client.get("/api/runs/" + imported.json()["run_id"] + "/report/download").text
    )

    assert client.post(path + "/42/import", json={"release": "v2", "receipt": receipt}).json()["reused"]
    total = len(captured)
    config["test"] = "all"
    assert client.post(path, json={}).status_code == 503
    assert len(captured) == total
    config["test"] = "checkout"
    route = f"/api/projects/{project}/github-workflows/plan"
    assert client.put(route, json=config).status_code == 200
    settings.perfagent_github_workflows.clear()
    assert client.get(path).json()["configuration"] == config
    assert (
        client.put(
            f"/api/projects/{project}", json={"name": "GitHub demo renamed", "default_runner": "github"}
        ).status_code
        == 200
    )
    assert client.get(path).json()["configuration"] == config
    saved_project = next(row for row in client.get("/api/projects").json()["projects"] if row["project_id"] == project)
    assert saved_project["default_runner"] == "github"
    assert "github_workflows" not in saved_project


def test_github_app_connection_authorizes_only_the_selected_repository(setup, monkeypatch):
    from urllib.parse import parse_qs, urlsplit

    from perfagent.api import github_connection
    from perfagent.config import Settings

    client, _, _, _, model = setup
    settings = Settings(
        _env_file=None,
        perfagent_github_app_id=1,
        perfagent_github_app_slug="perfagent-test",
        perfagent_github_app_client_id="app-client",
        perfagent_github_app_client_secret="fixture-secret",
        perfagent_github_app_private_key="mocked",
        perfagent_github_app_callback=("http://localhost:5173/api/github-app/callback"),
    )
    monkeypatch.setattr(github_connection, "get_settings", lambda: settings)
    monkeypatch.setattr(github_connection, "_app_jwt", lambda _: "app-jwt")
    captured = []

    def app_api(method, url, token=None, **kwargs):
        captured.append((method, url, token, kwargs))
        if url.endswith("/oauth/access_token"):
            assert kwargs["data"]["code_verifier"]
            return {"access_token": "user-credential"}
        if url.endswith("/installation"):
            assert token == "app-jwt"
            return {"id": 99}
        if url.endswith("/access_tokens"):
            assert kwargs["json"]["repository_ids"] == [18]
            return {"token": "installation-credential"}
        assert token == "user-credential" and url.endswith("/repos/example/performance")
        return {"id": 18, "permissions": {"admin": True}}

    monkeypatch.setattr(github_connection, "_api", app_api)
    project = client.post("/api/projects", json={"name": "GitHub App project"}).json()["project_id"]
    path = f"/api/projects/{project}/github-connection"
    assert client.get(path).json()["available"]
    start = client.post(path, json={"repository": "example/performance"})
    state = parse_qs(urlsplit(start.json()["authorization_url"]).query)["state"][0]
    assert "HttpOnly" in start.headers["set-cookie"]
    callback = "/api/github-app/callback"
    assert client.get(callback, params={"state": "wrong", "code": "code"}).status_code == 400
    assert not captured
    complete = client.get(callback, params={"state": state, "code": "code"}, follow_redirects=False)
    assert complete.status_code == 303 and complete.headers["location"].endswith("connection=connected")
    assert client.get(path).json()["repository"] == "example/performance"
    assert client.put(f"/api/projects/{project}", json={"name": "Renamed project"}).status_code == 200
    assert client.get(path).json()["repository"] == "example/performance"
    assert "github_connection" not in client.get("/api/projects").text

    assert client.put("/api/plans/plan/project", json={"project_id": project}).status_code == 200
    mapping = f"/api/projects/{project}/github-workflows/plan"
    config = {
        "repository": "other/repo",
        "workflow": "perf-demo.yml",
        "ref": "main",
        "test": "checkout",
        "environment": "qa",
        "target": "https://example.test",
        "runner": "Ubuntu",
        "workload": "One iteration",
    }
    assert client.put(mapping, json=config).status_code == 409
    config["repository"] = "example/performance"
    monkeypatch.setattr(github_actions, "get_settings", lambda: settings)
    monkeypatch.setattr(
        github_actions.httpx, "request", lambda *args, **kwargs: httpx.Response(200, json={"state": "active"})
    )
    assert client.put(mapping, json=config).status_code == 200
    assert client.get("/api/plans/plan/github-actions").json()["configuration"]["repository"] == "example/performance"
    assert client.delete(path).json()["disconnected"]
    assert client.get(path).json()["repository"] is None
    assert client.get("/api/plans/plan/github-actions").json()["configuration"] is None


def test_ui_token_connection_verifies_encrypts_and_dispatches_without_env_token(
    setup,
    monkeypatch,
    tmp_path,
):
    from perfagent.api import github_connection
    from perfagent.config import Settings
    from perfagent.db import get_session
    from perfagent.db.models import ProjectRow

    client, _, _, _, model = setup
    settings = Settings(_env_file=None)
    monkeypatch.setattr(github_connection, "get_settings", lambda: settings)
    monkeypatch.setattr(github_actions, "get_settings", lambda: settings)
    key_path = tmp_path / ".perfagent" / "key"
    monkeypatch.setattr(github_connection, "_key_path", lambda: key_path)
    token = "fixture_github_credential"
    calls = []

    def github_api(method, url, **kwargs):
        calls.append((method, url))
        request = httpx.Request(method, url)
        contents = _committed_fixture(url, model)
        if contents is not None:
            return contents
        assert kwargs["headers"]["Authorization"] == "Bearer " + token
        if url.endswith("/user"):
            return httpx.Response(200, request=request, json={"login": "example"})
        if url.endswith("/repos/example/performance"):
            return httpx.Response(200, request=request, json={"full_name": "example/performance"})
        if url.endswith("/actions/workflows"):
            return httpx.Response(
                200,
                request=request,
                json={
                    "workflows": [
                        {"state": "active", "name": "Performance", "path": ".github/workflows/perf-demo.yml"},
                    ]
                },
            )
        if url.endswith("/dispatches"):
            return httpx.Response(200, request=request, json={"workflow_run_id": 42})
        return httpx.Response(200, request=request, json={"state": "active"})

    monkeypatch.setattr(github_connection.httpx, "request", github_api)
    project = client.post("/api/projects", json={"name": "Token connection"}).json()["project_id"]
    path = f"/api/projects/{project}/github-connection"
    body = {"repository_url": "https://github.com/example/performance.git", "token": token}
    invalid = client.post(path + "/token", json={**body, "repository_url": "http://localhost", "save": True})
    assert invalid.status_code == 422 and token not in invalid.text
    invalid = client.post(path + "/token", json={**body, "save": "wrong"})
    assert invalid.status_code == 422 and token not in invalid.text and not calls
    response = client.post(path + "/token", json={**body, "save": False})
    assert response.json() == {"repository": "example/performance", "saved": False, "actions_read": True}
    assert client.get(path).json()["repository"] is None and not key_path.exists()
    response = client.post(path + "/token", json={**body, "save": True})
    assert response.status_code == 200 and token not in response.text
    assert client.get(path).json()["method"] == "token"
    assert key_path.stat().st_mode & 0o777 == 0o600
    with get_session() as session:
        saved = session.get(ProjectRow, project).settings_json
        assert token not in saved
        assert json.loads(saved)["github_connection"]["sealed_token"]

    assert client.get(path + "/workflows").json()["workflows"][0]["file"] == "perf-demo.yml"
    assert all(method == "GET" for method, _ in calls)
    assert client.put("/api/plans/plan/project", json={"project_id": project}).status_code == 200
    config = {
        "repository": "example/performance",
        "workflow": "perf-demo.yml",
        "ref": "main",
        "test": "checkout",
        "environment": "qa",
        "target": "https://example.test",
        "runner": "Ubuntu",
        "workload": "One iteration",
    }
    assert client.put(f"/api/projects/{project}/github-workflows/plan", json=config).status_code == 200
    launch = "/api/plans/plan/github-actions"
    assert client.get(launch).json()["configuration"]["repository"] == "example/performance"
    assert client.post(launch, json={}).json()["run_id"] == 42
    assert client.delete(path).json()["disconnected"]
    assert client.get(launch).json()["configuration"] is None


def test_prelaunch_blocks_missing_files_stale_script_and_changed_ref(setup, monkeypatch):
    client, _, _, script_id, model = setup
    config = dict(
        repository="example/performance",
        workflow="perf-demo.yml",
        ref="main",
        test="checkout",
        environment="staging",
        target="http://fixture.test",
        runner="fixture",
        workload="fixture",
    )
    monkeypatch.setattr(github_actions, "_configuration", lambda _: (config, None))
    commit = "a" * 40
    missing_env = stale_script = False
    requests = []

    def request(method, path, **kwargs):
        requests.append((method, path, kwargs))
        if "/commits/" in path:
            return httpx.Response(200, json={"sha": commit})
        assert kwargs["params"]["ref"] == commit
        if path.endswith(".env") and missing_env:
            return httpx.Response(404, json={"message": "Not found"})
        if path.endswith(".js") and stale_script:
            return httpx.Response(200, json={"type": "file", "sha": "9" * 40})
        return _committed_fixture(path, model)

    monkeypatch.setattr(github_actions, "_github_request", request)
    route = "/api/plans/plan/github-actions"
    checked = client.get(route + "/prelaunch", params={"script_id": script_id})
    assert checked.status_code == 200, checked.text
    evidence = checked.json()
    assert evidence["ready"] and evidence["script_identity"] == "matched" and evidence["script_id"] == script_id
    assert [entry["path"] for entry in evidence["files"]] == [
        ".github/workflows/perf-demo.yml",
        "demo/tests/checkout/loadtest.js",
        "demo/environments/staging.env",
    ]
    assert client.get(route + "/prelaunch", params={"script_id": "other"}).status_code == 404
    commit = "b" * 40
    payload = {"script_id": script_id, "expected_commit": "a" * 40}
    assert "ref moved" in client.post(route, json=payload).json()["detail"]
    payload["expected_commit"] = commit
    missing_env = True
    assert "demo/environments/staging.env" in client.post(route, json=payload).json()["detail"]
    missing_env, stale_script = False, True
    assert "not this test's current script" in client.post(route, json=payload).json()["detail"]
    assert all(method == "GET" for method, _, _ in requests)


def test_a_run_can_be_split_over_machines_only_by_a_workflow_that_supports_it(setup, monkeypatch):
    client, _, _, _, _ = setup
    config = {
        "repository": "example/performance",
        "workflow": "perf-demo.yml",
        "ref": "main",
        "test": "checkout",
        "environment": "qa",
        "target": "http://127.0.0.1:8000",
        "runner": "GitHub-hosted Ubuntu",
        "workload": "One iteration against the fixture",
        "artifact": "products_endpoint",
    }
    settings = SimpleNamespace(
        perfagent_github_workflows={"plan": config}, perfagent_github_token=SecretStr("fixture-only")
    )
    monkeypatch.setattr(github_actions, "get_settings", lambda: settings)
    splits = {"value": False}
    monkeypatch.setattr(
        github_actions,
        "inspect_workload",
        lambda *args, **kwargs: {"commit": "a" * 40, "ready": True, "problems": [], "splits": splits["value"]},
    )
    sent = []

    def request(method, url, **kwargs):
        if method == "POST":
            sent.append(kwargs["json"])
            return httpx.Response(200, json={"workflow_run_id": 43})
        return httpx.Response(200, json={"state": "active"})

    monkeypatch.setattr(github_actions.httpx, "request", request)
    path = "/api/plans/plan/github-actions"
    refused = client.post(path, json={"parts": 3})
    assert refused.status_code == 409 and "Export the framework again" in refused.json()["detail"]
    assert client.post(path, json={"parts": 21}).status_code == 422
    splits["value"] = True
    assert client.post(path, json={"parts": 3}).status_code == 200
    assert sent[-1]["inputs"]["parts"] == "3"
    assert client.post(path, json={}).status_code == 200
    assert "parts" not in sent[-1]["inputs"]  # one machine sends nothing new, so older workflows still start
    # F3: a project that loads from regions sets machines per region, never at dispatch.
    project = client.post(
        "/api/projects",
        json={"name": "Regions", "ci": ["github"], "load_regions": [{"name": "eu", "github_runs_on": ["eu"]}]},
    ).json()
    assert client.put("/api/plans/plan/project", json={"project_id": project["project_id"]}).status_code == 200
    regions = client.post(path, json={"parts": 3})
    assert regions.status_code == 409 and "loads from regions" in regions.json()["detail"]
    assert client.post(path, json={}).status_code == 200


def test_prelaunch_reports_whether_the_workflow_can_split():
    import base64

    from perfagent.api.github_prelaunch import declares_input

    def entry(text):
        return {"encoding": "base64", "content": base64.b64encode(text.encode()).decode()}

    new = "on:\n  workflow_dispatch:\n    inputs:\n      parts:\n        default: '1'\n"
    old = "on:\n  workflow_dispatch:\n    inputs:\n      test:\n        default: all\n"
    assert declares_input(entry(new), "parts") and not declares_input(entry(old), "parts")
