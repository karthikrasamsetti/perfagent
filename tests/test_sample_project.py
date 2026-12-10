"""The sample project: added on request, once per organization, with working reports and trends."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from perfagent import sample_project
from perfagent.api.org_limits import runs_this_month
from perfagent.api.projects import summary
from perfagent.db import DataFileRow, PlanRow, RunResultRow, ScriptRow, get_session
from perfagent.db import models as m
from perfagent.tenancy import organization, unscoped


@pytest.fixture
def client():
    from perfagent.api.app import app

    with TestClient(app) as test_client:
        yield test_client


def _add(client) -> dict:
    response = client.post("/api/sample-project")
    assert response.status_code == 200, response.text
    return response.json()


def _fixture_version() -> str:
    _, _, runs = sample_project._fixtures()
    return runs["1.5"]["report"]["execution"]["workload_version"]


def test_adding_twice_gives_one_project_and_status_reports_it(client):
    assert client.get("/api/sample-project").json() == {"exists": False}
    first = _add(client)
    assert first["created"] is True
    second = _add(client)
    assert second == {**first, "created": False}
    assert client.get("/api/sample-project").json() == {
        "exists": True,
        "project_id": first["project_id"],
        "plan_id": first["plan_id"],
        "latest_run_id": first["latest_run_id"],
    }
    projects = client.get("/api/projects").json()["projects"]
    assert [(p["name"], p["is_sample"]) for p in projects] == [("Sample shop", True)]
    assert "sample" not in projects[0]
    actions = [row["action"] for row in client.get("/api/audit").json()["events"]]
    assert actions.count("sample.added") == 1


def test_a_taken_name_gets_a_number(client):
    assert client.post("/api/projects", json={"name": "Sample shop"}).status_code == 200
    added = _add(client)
    names = {p["project_id"]: p["name"] for p in client.get("/api/projects").json()["projects"]}
    assert names[added["project_id"]] == "Sample shop 2"


def test_another_organizations_sample_is_invisible(client):
    with unscoped(), get_session() as session:
        session.add(m.OrganizationRow(id="acme", slug="acme", name="Acme"))
        session.commit()
    with organization("acme"), get_session() as session:
        acme = sample_project.seed_sample_project(session)
        session.commit()
    assert client.get("/api/sample-project").json() == {"exists": False}
    assert client.get(f"/api/runs/{acme['latest_run_id']}/saved-report").status_code == 404
    ours = _add(client)
    assert ours["created"] is True and ours["project_id"] != acme["project_id"]


def test_every_report_opens_and_the_latest_release_is_ready(client):
    added = _add(client)
    runs = client.get(f"/api/runs?project_id={added['project_id']}").json()["runs"]
    assert [(r["mode"], r["release_label"]) for r in runs] == [
        ("full", "1.5"),
        ("full", "1.4"),
        ("full", "1.3"),
        ("smoke", ""),
    ]
    assert runs[0]["run_id"] == added["latest_run_id"]
    for run in runs:
        for path in ("report", "saved-report"):
            report = client.get(f"/api/runs/{run['run_id']}/{path}")
            assert report.status_code == 200, report.text
            body = report.json()
            assert body["run_id"] == run["run_id"] and body["plan_id"] == added["plan_id"]
            assert body["execution"]["sample"] is True and body["verdict"]["overall_passed"] is True
            assert body["evidence"]
    latest = client.get(f"/api/runs/{added['latest_run_id']}/saved-report").json()
    readiness = latest["release_readiness"]
    assert readiness["status"] == "ready", readiness
    assert readiness["baseline_release"] == "1.4" and readiness["candidate_release"] == "1.5"
    assert latest["baseline_id"] == runs[1]["run_id"]  # compared with the run before it, remapped
    baseline = client.get(f"/api/runs/{runs[1]['run_id']}/saved-report").json()["release_readiness"]
    assert baseline["status"] == "needs_evidence"  # the approved baseline itself
    policies = client.get(f"/api/plans/{added['plan_id']}/release-policies").json()["policies"]
    assert [p["baseline_release"] for p in policies] == ["1.4"]
    plans = client.get(f"/api/plans?project_id={added['project_id']}").json()["plans"]
    assert plans[0]["latest_report"]["release_status"] == "ready"


def test_trend_and_dashboard_are_filled(client):
    added = _add(client)
    with get_session() as session:
        script = session.query(ScriptRow).filter_by(plan_id=added["plan_id"]).one()
    readiness = client.get(f"/api/scripts/{script.id}/readiness").json()
    version = readiness["execution"]["workload_version"]
    assert readiness["smoke"]["passed"] is True
    trend = client.get(f"/api/runs/trend?plan_id={added['plan_id']}&workload_version={version}").json()["points"]
    assert len(trend) == 3 and all(point["verdict"] == "pass" for point in trend)
    dashboard = client.get(f"/api/projects/{added['project_id']}/dashboard").json()
    assert dashboard["project"]["is_sample"] is True
    assert dashboard["summary"]["runs"] == 4 and dashboard["summary"]["requests"] > 900


def test_sample_runs_are_not_the_organizations_usage(client):
    client.post("/api/projects", json={"name": "Mine"})
    _add(client)
    with get_session() as session:
        assert runs_this_month(session) == 0
        assert summary(session) == {"tests": 0, "runs": 0, "requests": 0, "pass_rate": None}
    usage = client.get("/api/organization/usage")
    assert usage.status_code == 200, usage.text
    assert usage.json()["usage"]["runs"] == 0 and usage.json()["usage"]["requests"] == 0
    assert usage.json()["usage"]["projects"] == 1 and usage.json()["usage"]["tests"] == 0  # "Mine" only


def test_saving_the_project_form_keeps_it_a_sample(client):
    added = _add(client)
    saved = client.put(
        f"/api/projects/{added['project_id']}", json={"name": "My demo shop", "target_url": "http://localhost:8010"}
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["is_sample"] is True and saved.json()["name"] == "My demo shop"
    assert _add(client) == {**added, "created": False}


def test_deleting_removes_every_sample_row(client):
    added = _add(client)
    assert client.delete(f"/api/projects/{added['project_id']}").status_code == 200
    with get_session() as session:
        for model in (
            m.ProjectRow,
            PlanRow,
            ScriptRow,
            m.ScriptSnapshotRow,
            RunResultRow,
            m.ReleasePolicyRow,
            DataFileRow,
        ):
            assert session.query(model).count() == 0, model.__tablename__
    assert client.get("/api/sample-project").json() == {"exists": False}
    assert _add(client)["created"] is True  # it can be added again


def test_reseeding_after_a_generator_change_still_matches_the_workload(client, monkeypatch):
    real = sample_project.generate_script

    def changed(plan, tool="k6"):
        script = real(plan, tool=tool)
        script.content += "\n// generator changed\n"
        return script

    monkeypatch.setattr(sample_project, "generate_script", changed)
    added = _add(client)
    with get_session() as session:
        script = session.query(ScriptRow).filter_by(plan_id=added["plan_id"]).one()
        snapshot = session.get(m.ScriptSnapshotRow, script.id)
        version = json.loads(snapshot.metadata_json)["workload_version"]
        reports = [json.loads(row.report_json) for row in session.query(RunResultRow)]
    assert "generator changed" in script.content and version != _fixture_version()
    assert {report["execution"]["workload_version"] for report in reports} == {version}
    trend = client.get(f"/api/runs/trend?plan_id={added['plan_id']}&workload_version={version}").json()
    assert len(trend["points"]) == 3
    latest = client.get(f"/api/runs/{added['latest_run_id']}/saved-report").json()
    assert latest["release_readiness"]["status"] == "ready"


def test_practice_shop_status_probes_only_the_fixed_local_address(client, monkeypatch):
    from perfagent.api import sample_routes

    calls = []

    class Reply:
        status_code = 200

    monkeypatch.setattr(sample_routes.httpx, "get", lambda url, **kw: calls.append((url, kw["timeout"])) or Reply())
    status = client.get("/api/sample-project/practice-shop?url=http://evil.example").json()
    assert status == {
        "running": True,
        "url": "http://localhost:8010",
        "command": "uv run python -m perfagent.practice_api --port 8010",
    }
    assert calls == [("http://127.0.0.1:8010/health", 1.0)]

    def refused(url, **kw):
        raise sample_routes.httpx.ConnectError("refused")

    monkeypatch.setattr(sample_routes.httpx, "get", refused)
    assert client.get("/api/sample-project/practice-shop").json()["running"] is False


def test_hosted_workspace_gets_no_shop_and_the_project_rule(hosted, monkeypatch):
    from perfagent.api import sample_routes

    monkeypatch.setattr(sample_routes.httpx, "get", lambda *a, **k: pytest.fail("probed in a hosted workspace"))
    shop = hosted("GET", "/api/sample-project/practice-shop", "founder", "local")
    assert shop.status_code == 200 and shop.json() == {"running": False, "hosted": True}
    assert hosted("GET", "/api/sample-project", "founder", "local").json() == {"exists": False}
    # Adding follows the same rule as creating a project in a hosted workspace.
    project = hosted("POST", "/api/projects", "founder", "local", json={"name": "Hosted"})
    sample = hosted("POST", "/api/sample-project", "founder", "local")
    assert sample.status_code == project.status_code
