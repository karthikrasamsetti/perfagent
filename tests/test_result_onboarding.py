"""Artifact-only onboarding: report on a k6 result without a saved plan or new traffic."""

import json

from pydantic import SecretStr
from sqlalchemy.orm import Session

from perfagent.db.models import PlanRow, RunResultRow, ScriptRow
from tests.test_projects import project
from tests.test_run_reliability import setup  # noqa: F401 - pytest fixture

SUMMARY = {
    "metrics": {
        "http_reqs": {"values": {"count": 400, "rate": 20}},
        "iterations": {"values": {"count": 200, "rate": 10}},
        "http_req_duration": {"values": {"avg": 40, "p(95)": 80}, "thresholds": {"p(95)<100": {"ok": True}}},
        "http_req_failed": {"values": {"rate": 0.01}},
    }
}
FIELDS = {"target": "https://fixture.test", "environment": "qa", "release": "v7"}


def upload(client, project_id, data=None, artifact=SUMMARY, raw=None):
    body = raw if raw is not None else json.dumps(artifact)
    return client.post(
        f"/api/projects/{project_id}/imported-results",
        data={**FIELDS, **(data or {})},
        files={"file": ("summary.json", body, "application/json")},
    )


def test_artifact_import_creates_a_report_only_test_without_plan_claims(setup):
    client, engine, _, _, _ = setup
    project_id = project(client, "Commerce")["project_id"]

    response = upload(client, project_id, {"test_name": "Checkout baseline"})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["reused"] is False and result["plan_id"]
    run_id, plan_id = result["run_id"], result["plan_id"]

    library = client.get(f"/api/plans?project_id={project_id}").json()["plans"]
    assert len(library) == 1
    assert {key: library[0][key] for key in ("plan_id", "test_name", "origin", "script_count")} == {
        "plan_id": plan_id,
        "test_name": "Checkout baseline",
        "origin": "imported_result",
        "script_count": 0,
    }
    assert library[0]["latest_report"]["run_id"] == run_id

    report = client.get(f"/api/runs/{run_id}/saved-report").json()
    execution = report["execution"]
    assert execution["source"] == "ci_summary" and execution["artifact_only"] is True
    assert execution["generated"] is False and execution["mode"] == "external"
    assert execution["test_name"] == "Checkout baseline"
    assert report["project_id"] == project_id and report["plan_id"] == plan_id
    for planned in (
        "target_request_rate",
        "planned_phases",
        "approved_requirements",
        "peak_users",
        "planned_iterations",
        "workload_version",
        "arrival_rate",
        "planned_iteration_rate",
    ):
        assert planned not in execution
    evidence = report["evidence"]
    assert evidence["requirements"] == []
    assert evidence["traffic_delivery"] is None
    assert evidence["metrics"]["target_rps"] is None
    assert report["verdict"]["overall_passed"] is True
    assert report["snapshot"]["requests"] == 400

    # The placeholder test cannot be approved into a runnable script.
    blocked = client.post(f"/api/plan/{plan_id}/generate", json={"tool": "k6"})
    assert blocked.status_code == 409
    with Session(engine) as session:
        assert session.query(ScriptRow).filter_by(plan_id=plan_id).count() == 0


def test_artifact_import_is_idempotent_and_names_default_tests_uniquely(setup):
    client, engine, _, _, _ = setup
    project_id = project(client, "Commerce")["project_id"]
    first = upload(client, project_id).json()
    again = upload(client, project_id, {"test_name": "Another name"}).json()
    assert again == {**first, "reused": True}

    other = {"metrics": {**SUMMARY["metrics"], "http_reqs": {"values": {"count": 500, "rate": 25}}}}
    second = upload(client, project_id, artifact=other).json()
    assert second["reused"] is False and second["plan_id"] != first["plan_id"]
    names = sorted(plan["test_name"] for plan in client.get(f"/api/plans?project_id={project_id}").json()["plans"])
    assert names == ["Imported k6 result", "Imported k6 result 2"]
    with Session(engine) as session:
        assert session.query(RunResultRow).count() == 2
        assert session.query(PlanRow).filter_by(project_id=project_id).count() == 2

    # A supplied name is held to the project's unique-name rule.
    third = {"metrics": {**SUMMARY["metrics"], "http_reqs": {"values": {"count": 600, "rate": 30}}}}
    assert upload(client, project_id, {"test_name": " imported K6 RESULT "}, artifact=third).status_code == 409


def test_artifact_import_is_project_scoped_and_validated(setup, monkeypatch):
    client, engine, _, _, _ = setup
    project_id = project(client, "Commerce")["project_id"]
    assert upload(client, "missing-project").status_code == 404
    assert upload(client, project_id, raw="{not json").status_code == 422
    assert upload(client, project_id, artifact={"metrics": {"http_reqs": []}}).status_code == 422
    assert upload(client, project_id, {"target": "ftp://fixture.test"}).status_code == 422
    assert upload(client, project_id, {"pipeline_url": "https://fixture.test/?token=secret"}).status_code == 422
    assert upload(client, project_id, {"environment": " "}).status_code == 422
    assert upload(client, project_id, raw="{" + "x" * (2 * 1024 * 1024)).status_code == 413  # an oversized k6 summary
    with Session(engine) as session:
        assert session.query(PlanRow).filter_by(project_id=project_id).count() == 0

    # Same fingerprint in another project is a separate result.
    other = project(client, "Payments")["project_id"]
    a, b = upload(client, project_id).json(), upload(client, other).json()
    assert a["run_id"] != b["run_id"] and b["reused"] is False

    # Managed workspaces deny it exactly like the plan-bound CI import.
    from perfagent.api import access
    from perfagent.config import Settings

    settings = Settings(
        perfagent_access_mode="managed",
        perfagent_gateway_secret=SecretStr("fixture-" * 5),
        perfagent_workspace_members={"editor"},
        perfagent_project_grants={"editor": {project_id: "editor"}},
    )
    monkeypatch.setattr(access, "get_settings", lambda: settings)
    headers = {
        "X-PerfAgent-Gateway-Secret": "fixture-" * 5,
        "X-PerfAgent-Subject": "editor",
        "X-PerfAgent-Assurance": "mfa",
    }
    for path in ("imported-results", "ci-results"):
        denied = client.post(
            f"/api/projects/{project_id}/{path}",
            headers=headers,
            data={**FIELDS, "plan_id": "plan"},
            files={"file": ("summary.json", json.dumps(SUMMARY), "application/json")},
        )
        assert denied.status_code == 403, path
