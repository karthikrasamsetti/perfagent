"""Project scope, admin aggregation, migration and framework reuse."""

import json
from contextlib import contextmanager
from datetime import datetime
from io import BytesIO
from types import SimpleNamespace
from zipfile import ZipFile

from pydantic import SecretStr
from sqlalchemy.orm import Session

from perfagent.db.models import PlanRow, ProjectRow, RunResultRow
from tests.test_run_reliability import setup


def project(client, name):
    response = client.post(
        "/api/projects",
        json={
            "name": name,
            "framework_name": name.lower(),
            "repo_url": "https://github.com/org/tests.git",
            "branch": "performance",
            "target_url": "http://fixture.test",
            "environment": "staging",
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_project_library_and_dashboard_are_scoped(setup):
    client, engine, _, _, _ = setup
    a, b = project(client, "Commerce"), project(client, "Payments")
    assert client.put("/api/plans/plan/project", json={"project_id": a["project_id"]}).status_code == 200
    imported = client.post(
        "/api/scripts/upload",
        json={
            "project_id": b["project_id"],
            "test_name": "Pay invoice",
            "filename": "invoice.js",
            "content": "export default function(){}",
        },
    )
    assert imported.status_code == 200
    with Session(engine) as s:
        s.add(RunResultRow(id="a-run", plan_id="plan", requests=50, verdict="pass"))
        s.add(RunResultRow(id="b-run", plan_id=imported.json()["plan_id"], requests=100, verdict="fail"))
        s.commit()
    library = client.get("/api/plans?project_id=" + a["project_id"]).json()["plans"]
    assert [p["plan_id"] for p in library] == ["plan"]
    assert client.get("/api/projects/" + a["project_id"] + "/dashboard").json()["summary"] == {
        "tests": 1,
        "runs": 1,
        "requests": 50,
        "pass_rate": 100.0,
    }
    assert client.get("/api/reporting/runs?project_id=" + b["project_id"]).json()["total"] == 1
    assert client.get("/api/runs?project_id=" + a["project_id"]).json()["runs"][0]["run_id"] == "a-run"
    assert client.put("/api/plans/plan/project", json={"project_id": b["project_id"]}).status_code == 409


def test_names_are_case_insensitively_unique_within_their_scope(setup):
    client, _, _, _, _ = setup
    first, second = project(client, "Commerce"), project(client, "Payments")
    assert client.post("/api/projects", json={"name": " commerce "}).status_code == 409
    script = {"test_name": "Checkout", "filename": "checkout.js", "content": "export default function(){}"}
    assert client.post("/api/scripts/upload", json={**script, "project_id": first["project_id"]}).status_code == 200
    assert (
        client.post(
            "/api/scripts/upload", json={**script, "project_id": first["project_id"], "test_name": " checkout "}
        ).status_code
        == 409
    )
    assert client.post("/api/scripts/upload", json={**script, "project_id": second["project_id"]}).status_code == 200
    assert (
        client.put(
            "/api/plans/plan/project", json={"project_id": first["project_id"], "test_name": "Checkout"}
        ).status_code
        == 409
    )
    assert client.post("/api/scripts/upload", json={**script, "filename": "../checkout.js"}).status_code == 400


def test_workspace_drafts_are_scoped_and_leave_the_approved_plan_intact(setup):
    client, _, _, _, _ = setup
    commerce, payments = (project(client, name)["project_id"] for name in ("Commerce", "Payments"))
    assert client.put("/api/plans/plan/project", json={"project_id": commerce}).status_code == 200
    describe = f"/api/projects/{commerce}/drafts/describe"
    draft = {"name": "New checkout", "fields": {"duration": "12"}, "endpoints": [{"body": "{"}]}
    assert client.put(describe, json={"payload": draft}).status_code == 200
    response = client.get(describe)
    assert response.json()["draft"] == draft
    assert response.headers["cache-control"] == "no-store"
    assert client.get(f"/api/projects/{payments}/drafts/describe").json()["draft"] is None
    assert client.put(describe, json={"payload": {"body": "x" * 256_001}}).status_code == 413

    original = client.get("/api/plans/plan").json()
    review = {"model": {**original["load_model"], "test_name": "Edited checkout"}, "raw": "{", "rowMode": "unique"}
    url = f"/api/projects/{commerce}/drafts/review?plan_id=plan"
    assert client.put(url, json={"payload": review}).status_code == 200
    assert client.get(url).json()["draft"] == review
    assert client.get(f"/api/projects/{payments}/drafts/review?plan_id=plan").status_code == 404
    assert client.get("/api/plans/plan").json() == original

    # Quick start keeps its page state per test, so the test reopens as left in any browser.
    quick = f"/api/projects/{commerce}/drafts/quick?plan_id=plan"
    assert client.get(quick).json()["draft"] is None
    state = {"name": "Checkout", "steps": [{"method": "GET", "path": "/products"}], "leftOut": []}
    assert client.put(quick, json={"payload": state}).status_code == 200
    assert client.get(quick).json()["draft"] == state
    assert client.get(url).json()["draft"] == review
    assert client.get(f"/api/projects/{payments}/drafts/quick?plan_id=plan").status_code == 404
    assert client.get(f"/api/projects/{commerce}/drafts/quick").status_code == 404


def test_import_k6_ci_result_is_scoped_deduplicated_and_reportable(setup):
    client, _, _, _, _ = setup
    project_id, other = (project(client, name)["project_id"] for name in ("Commerce", "Payments"))
    assert client.put("/api/plans/plan/project", json={"project_id": project_id}).status_code == 200
    summary = {
        "metrics": {
            "http_reqs": {"values": {"count": 10, "rate": 5}},
            "http_req_duration": {"values": {"p(95)": 80}, "thresholds": {"p(95)<100": {"ok": True}}},
            "http_req_failed": {"values": {"rate": 0.1}},
        }
    }
    fields = {
        "plan_id": "plan",
        "target": "https://fixture.test",
        "environment": "qa",
        "release": "v2",
        "pipeline_url": "https://dev.azure.com/team/project/_build/results?buildId=10",
    }
    url = f"/api/projects/{project_id}/ci-results"

    def upload(path=url, data=fields, artifact=summary):
        return client.post(path, data=data, files={"file": ("summary.json", json.dumps(artifact), "application/json")})

    assert upload(f"/api/projects/{other}/ci-results").status_code == 404
    assert upload(data={**fields, "pipeline_url": "https://fixture.test/?token=secret"}).status_code == 422
    assert upload(artifact={"metrics": {"http_reqs": []}}).status_code == 422
    result = upload()
    assert result.status_code == 200, result.text
    run_id = result.json()["run_id"]
    assert upload().json() == {"run_id": run_id, "reused": True}
    report = client.get(f"/api/runs/{run_id}/saved-report").json()
    assert report["verdict"]["overall_passed"] is True
    assert report["execution"]["pipeline_url"] == fields["pipeline_url"]
    assert report["execution"]["mode"] == "external"
    assert report["snapshot"]["latency"]["p99_ms"] is None
    assert report["release_readiness"]["status"] == "needs_evidence"
    runs = client.get(f"/api/reporting/runs?project_id={project_id}&role=engineer").json()["runs"]
    assert len(runs) == 1 and runs[0]["run_id"] == run_id and runs[0]["p99_ms"] is None
    assert client.get(f"/api/runs/{run_id}/report/download").status_code == 200


def test_ci_publisher_credentials_are_scoped_and_revocable(setup):
    client, _, _, _, _ = setup
    project_id, other = (project(client, name)["project_id"] for name in ("Commerce", "Payments"))
    assert client.put("/api/plans/plan/project", json={"project_id": project_id}).status_code == 200
    path = f"/api/projects/{project_id}/ci-publishers"
    config = {
        "name": "Staging",
        "provider": "azure",
        "plan_id": "plan",
        "environment": "qa",
        "target": "https://fixture.test",
    }
    response = client.post(path, json=config)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    publisher = response.json()
    assert "token" not in client.get(path).json()["publishers"][0]
    assert client.post(f"/api/projects/{other}/ci-publishers", json=config).status_code == 404

    endpoint = f"/api/ci-publishers/{publisher['id']}/results"
    summary = {
        "metrics": {
            "http_reqs": {"count": 2, "rate": 1},
            "http_req_duration": {"p(95)": 95, "thresholds": {"p(95)<90": True}},
            "http_req_failed": {"value": 0},
        }
    }

    def upload(token):
        return client.post(
            endpoint,
            headers={"Authorization": f"Bearer {token}"},
            data={"release": "ci-42", "environment": "override"},
            files={"file": ("summary.json", json.dumps(summary), "application/json")},
        )

    assert upload("incorrect").status_code == 401
    result = upload(publisher["token"])
    assert result.status_code == 200, result.text
    run_id = result.json()["run_id"]
    assert upload(publisher["token"]).json()["reused"] is True
    assert client.get(path).json()["publishers"][0]["last_run_id"] == run_id
    report = client.get(f"/api/runs/{run_id}/saved-report").json()
    assert report["execution"]["environment"] == "qa"
    assert report["verdict"]["overall_passed"] is False
    assert client.delete(f"/api/projects/{other}/ci-publishers/{publisher['id']}").status_code == 404
    assert client.delete(f"{path}/{publisher['id']}").status_code == 200
    assert upload(publisher["token"]).status_code == 401
    assert client.get(f"/api/runs/{run_id}/saved-report").status_code == 200


def test_admin_dashboard_requires_server_token(setup, monkeypatch):
    from perfagent.api import projects

    client, _, _, _, _ = setup
    project(client, "Commerce")
    monkeypatch.setattr(projects, "get_settings", lambda: SimpleNamespace(admin_api_token=SecretStr("test-only-key")))
    assert client.get("/api/admin/dashboard").status_code == 403
    assert client.get("/api/admin/dashboard?role=engineer").status_code == 403
    assert client.get("/api/admin/dashboard", headers={"X-Perfagent-Admin": "wrong"}).status_code == 403
    response = client.get("/api/admin/dashboard", headers={"X-Perfagent-Admin": "test-only-key"})
    assert response.status_code == 200
    assert response.json()["projects"][0]["name"] == "Commerce"
    monkeypatch.setattr(projects, "get_settings", lambda: SimpleNamespace(admin_api_token=SecretStr("")))
    assert client.get("/api/admin/dashboard", headers={"X-Perfagent-Admin": "test-only-key"}).status_code == 403


def test_saved_workloads_do_not_mutate_test_or_script_snapshot(setup):
    client, engine, _, script_id, model = setup
    from perfagent.db.models import ScriptSnapshotRow

    with Session(engine) as s:
        before = s.get(ScriptSnapshotRow, script_id).load_model_json
    for name, users in [("Average", 20), ("Stress", 100)]:
        payload = {
            "name": name,
            "load_profile": {"stages": [{"duration_seconds": 60, "target_users": users}]},
            "thresholds": [{"metric": "p95_ms", "op": "<", "value": 500}],
        }
        assert client.post("/api/plans/plan/workloads", json=payload).status_code == 200
    workloads = client.get("/api/plans/plan/workloads").json()["workloads"]
    assert len(workloads) == 2 and {w["name"] for w in workloads} == {"Average", "Stress"}
    with Session(engine) as s:
        assert s.get(ScriptSnapshotRow, script_id).load_model_json == before
        assert json.loads(s.get(PlanRow, "plan").load_model_json)["load_profile"]["stages"][0]["target_users"] == 3


def test_project_defaults_drive_framework_zip(setup):
    client, _, _, script_id, _ = setup
    a = project(client, "Commerce")
    client.put("/api/plans/plan/project", json={"project_id": a["project_id"]})
    response = client.post("/api/scripts/" + script_id + "/export/zip", json={})
    assert response.status_code == 200, response.text
    with ZipFile(BytesIO(response.content)) as archive:
        assert any(name.endswith("commerce/tests/plan/loadtest.js") for name in archive.namelist())


def test_git_sync_updates_the_same_test_within_a_project(setup, monkeypatch, tmp_path):
    from perfagent.api import git_import_routes as routes

    client, _, _, _, model = setup
    a = project(client, "Commerce")

    @contextmanager
    def clone(target):
        yield tmp_path, "abcdef12"

    monkeypatch.setattr(routes, "cloned_repo", clone)
    monkeypatch.setattr(
        routes,
        "import_test",
        lambda *args: SimpleNamespace(
            model=model.model_copy(deep=True),
            warnings=[],
            framework="commerce",
            test="checkout",
            data_file=None,
            missing_secrets=[],
            edited_in_git=False,
        ),
    )
    body = {
        "repo_url": "https://github.com/org/tests.git",
        "framework_path": "commerce",
        "test": "checkout",
        "project_id": a["project_id"],
    }
    first = client.post("/api/git/import", json=body)
    assert first.status_code == 200, first.text
    second = client.post("/api/git/import", json=body)
    assert second.status_code == 200, second.text
    assert first.json()["plan_id"] == second.json()["plan_id"]
    assert len(client.get("/api/plans?project_id=" + a["project_id"]).json()["plans"]) == 1


def test_migration_preserves_unassigned_tests(setup):
    _, engine, _, _, _ = setup
    from perfagent.db.migrate import prepare_database

    prepare_database(engine)
    with Session(engine) as s:
        assert s.get(PlanRow, "plan").project_id == "legacy"
        assert s.get(ProjectRow, "legacy").name == "Imported workspace"


def test_invalid_project_configuration_is_rejected(setup):
    client, _, _, _, _ = setup
    assert client.post("/api/projects", json={"name": "  "}).status_code == 422
    assert (
        client.post(
            "/api/projects", json={"name": "Test", "repo_url": "https://user:secret@github.com/org/repo"}
        ).status_code
        == 422
    )


def test_managed_grants_scope_lists_and_direct_resource_access(setup, monkeypatch):
    from perfagent.api import access
    from perfagent.config import Settings

    client, engine, api, script_id, _ = setup
    allowed = project(client, "Commerce")["project_id"]
    denied = project(client, "Payments")["project_id"]
    assert client.put("/api/plans/plan/project", json={"project_id": allowed}).status_code == 200
    imported = client.post(
        "/api/scripts/upload",
        json={
            "project_id": denied,
            "test_name": "Other test",
            "filename": "other.js",
            "content": "export default function(){}",
        },
    )
    assert imported.status_code == 200, imported.text
    other_plan = imported.json()["plan_id"]
    with Session(engine) as session:
        session.add(RunResultRow(id="other-run", plan_id=other_plan))
        session.add(RunResultRow(id="visible-run", plan_id="plan", report_json='{"status":"finished"}'))
        session.commit()

    settings = Settings(
        perfagent_access_mode="managed",
        perfagent_gateway_secret=SecretStr("fixture-" * 5),
        perfagent_workspace_members={"viewer", "editor"},
        perfagent_project_grants={"viewer": {allowed: "viewer"}, "editor": {allowed: "editor"}},
    )
    monkeypatch.setattr(access, "get_settings", lambda: settings)

    def headers(subject):
        return {
            "X-PerfAgent-Gateway-Secret": "fixture-" * 5,
            "X-PerfAgent-Subject": subject,
            "X-PerfAgent-Assurance": "mfa",
        }

    viewer, editor = headers("viewer"), headers("editor")
    projects = client.get("/api/projects", headers=viewer).json()["projects"]
    assert [item["project_id"] for item in projects] == [allowed]
    assert client.get("/api/plans", headers=viewer).status_code == 403
    listed = client.get("/api/plans", params={"project_id": allowed}, headers=viewer)
    assert listed.status_code == 200
    assert [item["latest_report"]["run_id"] for item in listed.json()["plans"]] == ["visible-run"]
    assert client.get("/api/plans", params={"project_id": denied}, headers=editor).status_code == 404
    assert client.get("/api/plans/plan", headers=viewer).status_code == 404
    assert client.get("/api/plans/plan", headers=editor).status_code == 200
    assert client.get(f"/api/plans/{other_plan}", headers=editor).status_code == 404
    assert client.get(f"/api/scripts/{script_id}/download", headers=viewer).status_code == 404
    assert client.get(f"/api/scripts/{script_id}/download", headers=editor).status_code == 200
    assert client.get("/api/runs/other-run/saved-report", headers=editor).status_code == 404
    report = client.get("/api/runs/visible-run/saved-report", headers=viewer)
    assert report.json()["project_id"] == allowed
    assert (
        client.put(
            "/api/runs/visible-run/release-policy", headers=viewer, json={"budgets": {"max_p95_ms": 100}}
        ).status_code
        == 404
    )
    # The activity log covers every project in the organization, so people limited to
    # some projects by PERFAGENT_PROJECT_GRANTS cannot read it (security review finding
    # 20); organization members can (tests/test_org_members.py).
    for path in ("/api/audit", "/api/traces", "/api/usage/total", "/api/ai-quality", "/api/organization/members"):
        assert client.get(path, headers=editor).status_code == 403, path
    settings.perfagent_managed_k6_image = "grafana/k6@sha256:" + "1" * 64
    calls = []

    def inspect_image(image, content, filename, data):
        calls.append((image, content))
        return {"ok": True, "status": "ok"}

    monkeypatch.setattr(api, "validate_isolated", inspect_image)
    validate_path = f"/api/scripts/{script_id}/validate"
    assert client.post(validate_path, headers=viewer).status_code == 404
    assert client.post(validate_path, headers=editor).json()["ok"] is True
    assert len(calls) == 1
    assert calls[0][0] == settings.perfagent_managed_k6_image
    assert client.post(f"/api/scripts/{script_id}/run", headers=editor).status_code == 403


def test_delete_project_removes_its_tests_runs_and_reports(setup):
    client, engine, _, _, _ = setup
    doomed, kept = project(client, "Commerce"), project(client, "Payments")
    script = {"filename": "checkout.js", "content": "export default function(){}"}
    first = client.post(
        "/api/scripts/upload", json={**script, "project_id": doomed["project_id"], "test_name": "Checkout"}
    ).json()
    other = client.post(
        "/api/scripts/upload", json={**script, "project_id": kept["project_id"], "test_name": "Pay"}
    ).json()
    with Session(engine) as s:
        s.add(RunResultRow(id="doomed-run", plan_id=first["plan_id"], requests=5, verdict="pass", report_json="{}"))
        s.add(RunResultRow(id="kept-run", plan_id=other["plan_id"], requests=5, verdict="pass", report_json="{}"))
        s.commit()

    response = client.delete("/api/projects/" + doomed["project_id"])
    assert response.status_code == 200, response.text
    assert response.json() == {"deleted": doomed["project_id"], "name": "Commerce", "tests": 1}
    assert [p["project_id"] for p in client.get("/api/projects").json()["projects"]] == [kept["project_id"]]
    assert client.get("/api/plans/" + first["plan_id"]).status_code == 404
    assert client.get("/api/runs/doomed-run/saved-report").status_code == 404
    assert client.get("/api/runs/kept-run/saved-report").status_code == 200
    assert client.get("/api/plans/plan").status_code == 200  # tests outside the project stay
    assert [p["plan_id"] for p in client.get("/api/plans?project_id=" + kept["project_id"]).json()["plans"]] == [
        other["plan_id"]
    ]
    with Session(engine) as s:
        assert s.get(ProjectRow, doomed["project_id"]) is None
        assert s.query(PlanRow).filter(PlanRow.project_id == doomed["project_id"]).count() == 0
    events = client.get("/api/audit").json()["events"]
    assert any(
        e["action"] == "project.deleted" and "Commerce" in e["summary"] and "1 test" in e["summary"] for e in events
    )
    assert client.delete("/api/projects/" + doomed["project_id"]).status_code == 404


def test_delete_project_waits_for_a_run_in_progress(setup):
    import time

    from perfagent.db.models import RunCheckpointRow

    client, engine, _, _, _ = setup
    busy = project(client, "Busy")
    uploaded = client.post(
        "/api/scripts/upload",
        json={
            "project_id": busy["project_id"],
            "test_name": "Load",
            "filename": "load.js",
            "content": "export default function(){}",
        },
    ).json()
    with Session(engine) as s:
        s.add(
            RunCheckpointRow(run_id="live", script_id=uploaded["script_id"], updated_at=time.time(), payload_json="{}")
        )
        s.commit()
    response = client.delete("/api/projects/" + busy["project_id"])
    assert response.status_code == 409
    assert "in progress" in response.json()["detail"]
    assert client.get("/api/plans/" + uploaded["plan_id"]).status_code == 200


def test_readiness_reads_the_load_an_imported_script_sets(setup):
    client, _, _, _, _ = setup
    content = (
        "import http from 'k6/http';\nexport const options = { vus: 3, duration: '30s' };\n"
        "export default function () { http.get('http://fixture.test/'); }\n"
    )
    uploaded = client.post(
        "/api/scripts/upload", json={"test_name": "Imported", "filename": "imported.js", "content": content}
    )
    assert uploaded.status_code == 200, uploaded.text
    execution = client.get("/api/scripts/" + uploaded.json()["script_id"] + "/readiness").json()["execution"]
    assert execution["load_source"] == "script"
    assert (execution["duration_seconds"], execution["peak_users"]) == (30, 3)
    silent = client.post(
        "/api/scripts/upload",
        json={"test_name": "Bare", "filename": "bare.js", "content": "export default function(){}"},
    ).json()
    bare = client.get("/api/scripts/" + silent["script_id"] + "/readiness").json()["execution"]
    assert bare["load_source"] == "script" and bare["duration_seconds"] is None and bare["peak_users"] is None


def test_project_list_shows_each_projects_latest_run(setup):
    client, engine, _, _, _ = setup
    shop = project(client, "Shop")
    project(client, "Quiet")
    script = {"filename": "checkout.js", "content": "export default function(){}"}
    plan = client.post(
        "/api/scripts/upload", json={**script, "project_id": shop["project_id"], "test_name": "Checkout"}
    ).json()
    with Session(engine) as s:
        s.add(
            RunResultRow(
                id="old",
                plan_id=plan["plan_id"],
                requests=5,
                verdict="pass",
                report_json="{}",
                created_at=datetime(2026, 1, 1),
            )
        )
        s.add(
            RunResultRow(
                id="new",
                plan_id=plan["plan_id"],
                requests=5,
                verdict="fail",
                report_json="{}",
                created_at=datetime(2026, 2, 1),
            )
        )
        s.commit()

    listed = {p["name"]: p for p in client.get("/api/projects").json()["projects"]}
    assert listed["Shop"]["last_run"] == {"verdict": "fail", "at": "2026-02-01T00:00:00"}
    assert listed["Quiet"]["last_run"] is None
