"""Home queue: bounded, server-filtered lists for the Home page."""

import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from pydantic import SecretStr

from perfagent.db import get_session
from perfagent.db.models import AuditRow, PlanRow, ProjectRow, RunResultRow, ScriptRow
from perfagent.tenancy import organization
from tests.test_run_reliability import setup  # noqa: F401

REPORT = '{"execution": {"test_name": "Checkout load"}}'


def _report(status):
    return json.dumps({"status": status, "execution": {"test_name": "Checkout load"}})


def _seed(name, org="local", *, failed=1):
    now = datetime.now(UTC).replace(tzinfo=None)
    with organization(org), get_session() as session:
        session.add(ProjectRow(id=name, name=name))
        session.flush()
        for plan, test_name in ((name, "Checkout load"), (name + "-draft", "Draft browse")):
            session.add(
                PlanRow(
                    id=plan,
                    project_id=name,
                    target_base_url="https://fixture.test",
                    load_model_json=f'{{"test_name":"{test_name}"}}',
                )
            )
        session.flush()
        session.add(ScriptRow(id=name, plan_id=name, filename="load.js", tool="k6", content="fixture-secret"))
        rows = [RunResultRow(id=name + "-pass", plan_id=name, verdict="pass", report_json=REPORT, created_at=now)]
        rows += [
            RunResultRow(
                id=f"{name}-fail-{index}",
                plan_id=name,
                verdict="fail",
                report_json=REPORT,
                created_at=now - timedelta(minutes=index + 1),
            )
            for index in range(failed)
        ]
        rows += [
            RunResultRow(id=name + "-error", plan_id=name, verdict="none", report_json=_report("error")),
            RunResultRow(id=name + "-stopped", plan_id=name, verdict="none", report_json=_report("stopped")),
            RunResultRow(
                id=name + "-old", plan_id=name, verdict="fail", report_json=REPORT, created_at=now - timedelta(days=9)
            ),
            RunResultRow(id=name + "-unsaved", plan_id=name, verdict="fail"),
        ]
        session.add_all(rows)
        events = [
            ("git.github_files_differ", "plan", name, now - timedelta(minutes=5)),
            ("git.azure_files_differ", "plan", name, now - timedelta(minutes=4)),
            ("git.azure_files_match", "plan", name, now - timedelta(minutes=3)),
            ("git.pushed", "script", name, now - timedelta(minutes=2)),
            ("git.push_auth_failed", "script", name, now - timedelta(minutes=1)),
        ]
        session.add_all(
            AuditRow(action=action, entity=entity, entity_id=ident, summary="fixture-secret", created_at=at)
            for action, entity, ident, at in events
        )
        session.commit()


def test_home_queue_lists_each_kind_from_saved_reports(setup):
    client, *_ = setup
    _seed("shop")
    response = client.get("/api/home/queue")
    assert response.status_code == 200, response.text
    body = response.json()
    assert "fixture-secret" not in response.text
    assert {run["run_id"] for run in body["attention"]} == {"shop-fail-0", "shop-error"}
    assert all(run["test_name"] == "Checkout load" for run in body["attention"])
    assert "shop-unsaved" not in {run["run_id"] for run in body["recent"]}
    assert [plan["test_name"] for plan in body["drafts"]] == ["Draft browse"]
    # The latest check per provider wins: Azure matched after it differed.
    assert [(item["provider"], item["test_name"]) for item in body["git_differs"]] == [("github", "Checkout load")]
    assert body["push_failures"] == [{"project_id": "shop", "created_at": body["push_failures"][0]["created_at"]}]


def test_home_queue_is_bounded(setup):
    client, *_ = setup
    _seed("shop", failed=30)
    body = client.get("/api/home/queue").json()
    assert len(body["attention"]) == 20
    assert len(body["recent"]) == 8


def test_home_queue_shows_only_readable_projects_when_hosted(setup, monkeypatch):
    from perfagent.api import access

    client, *_ = setup
    _seed("readable")
    _seed("private")
    secret = "fixture-" * 5
    settings = SimpleNamespace(
        perfagent_access_mode="managed",
        perfagent_gateway_secret=SecretStr(secret),
        perfagent_workspace_members={"viewer"},
        perfagent_project_grants={"viewer": {"readable": "viewer"}},
    )
    monkeypatch.setattr(access, "get_settings", lambda: settings)
    headers = {"X-PerfAgent-Gateway-Secret": secret, "X-PerfAgent-Subject": "viewer", "X-PerfAgent-Assurance": "mfa"}
    response = client.get("/api/home/queue", headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()
    projects = {
        item["project_id"]
        for key in ("recent", "attention", "drafts", "git_differs", "push_failures")
        for item in body[key]
    }
    assert projects == {"readable"}
    assert body["active_runs"] == []


def test_latest_smoke_tolerates_a_report_with_null_checks(setup):
    from perfagent.api.app import _latest_smoke

    _seed("shop")
    with get_session() as session:
        session.add(
            RunResultRow(
                id="smoke",
                plan_id="shop",
                verdict="fail",
                report_json='{"execution":{"mode":"smoke","workload_version":"v1"},"verdict":{"checks":null}}',
            )
        )
        session.add(
            RunResultRow(
                id="smoke-odd",
                plan_id="shop-draft",
                verdict="fail",
                report_json='{"execution":{"mode":"smoke","workload_version":"v2"},"verdict":{"checks":["x",{"passed":false,"metric":"p95"}]}}',
            )
        )
        session.commit()
        assert _latest_smoke(session, "shop", "v1")["failed_rules"] == []
        assert [rule["metric"] for rule in _latest_smoke(session, "shop-draft", "v2")["failed_rules"]] == ["p95"]
