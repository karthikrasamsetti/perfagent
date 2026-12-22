"""Notification projection, project access and per-membership read time."""

from datetime import datetime

from pydantic import SecretStr

from perfagent.db import get_session
from perfagent.db.models import AuditRow, ExternalRunRow, OrganizationRow, PlanRow, ProjectRow, RunResultRow, ScriptRow
from perfagent.tenancy import organization
from tests.test_org_members import _join, _new_org
from tests.test_run_reliability import setup  # noqa: F401


def _seed(name, org="local"):
    with organization(org), get_session() as session:
        if org != "local":
            session.add(OrganizationRow(id=org, slug=org, name=org))
            session.flush()
        session.add(ProjectRow(id=name, name=name))
        session.flush()
        session.add(
            PlanRow(
                id=name,
                project_id=name,
                target_base_url="https://fixture.test",
                load_model_json='{"test_name":"Checkout load"}',
            )
        )
        session.flush()
        session.add(ScriptRow(id=name, plan_id=name, filename="load.js", tool="k6", content="fixture-secret"))
        session.add_all(
            [
                RunResultRow(id=name, plan_id=name, verdict="pass", p95_ms=412, error_rate=0.002, requests=1000),
                RunResultRow(id=name + "-failed", plan_id=name, verdict="fail", error_rate=0.12, requests=100),
            ]
        )
        session.add_all(
            [
                ExternalRunRow(
                    id=name + "-github",
                    project_id=name,
                    plan_id=name,
                    phase="report_ready",
                    conclusion="success",
                    configuration={"provider": "GitHub Actions", "repository": "org/repo"},
                    release="",
                    updated_at=datetime(2026, 12, 8, 12, 0, 10),
                    finished_at=datetime(2026, 12, 8, 12, 0, 10),
                ),
                ExternalRunRow(
                    id=name + "-azure",
                    project_id=name,
                    plan_id=name,
                    phase="import_failed",
                    conclusion="failed",
                    configuration={"provider": "Azure Pipelines"},
                    release="",
                    updated_at=datetime(2026, 12, 8, 12, 0, 9),
                    finished_at=datetime(2026, 12, 8, 12, 0, 9),
                    detail="fixture-secret",
                ),
                ExternalRunRow(
                    id=name + "-active",
                    project_id=name,
                    plan_id=name,
                    phase="in_progress",
                    configuration={"provider": "Azure Pipelines"},
                    release="",
                ),
            ]
        )
        actions = [
            ("run.finished", "run", name, "fixture-secret"),
            ("run.finished", "run", name + "-failed", "fixture-secret"),
            ("release.budget_breached", "run", name, "fixture-secret"),
            ("git.pushed", "script", name, "shop/tests/checkout -> github.com/org/repo.git@main (0123456789abcdef)"),
            ("git.push_unchanged", "script", name, "fixture-secret"),
            ("git.push_auth_failed", "script", name, "fixture-secret"),
            ("jenkins.finished", "plan", name, "Job 'fixture-secret' #3: SUCCESS, verdict pass"),
            ("jenkins.finished", "jenkins", "3", "Job 'fixture-secret' #3: SUCCESS"),
        ]
        for index, (action, entity, entity_id, summary) in enumerate(actions):
            session.add(
                AuditRow(
                    action=action,
                    entity=entity,
                    entity_id=entity_id,
                    summary=summary,
                    created_at=datetime(2026, 12, 8, 12, 0, index),
                    target="https://ci.fixture.test/job/shop/3/?token=fixture-secret",
                )
            )
        session.commit()


def test_notifications_builds_every_kind_and_links_without_raw_details(setup):
    client, *_ = setup
    _seed("shop")
    response = client.get("/api/notifications")
    assert response.status_code == 200, response.text
    assert "fixture-secret" not in response.text
    assert set(response.json()) == {"items"}
    items = {item["title"]: item for item in response.json()["items"]}
    assert len(items) == 9
    assert items["Checkout load passed"]["detail"] == "p95 412 ms · 0.2% errors"
    assert items["Checkout load passed"]["link"] == "/projects/shop/runs/shop"
    assert items["Checkout load failed"]["level"] == "fail"
    assert items["Release budget breached"]["kind"] == "release"
    assert items["Committed to main"]["link"] == "https://github.com/org/repo/commit/0123456789abcdef"
    assert items["Already up to date in Git"]["level"] == "info"
    assert items["Push failed: sign in again"]["link"] == "/projects/shop/settings"
    assert items["GitHub run passed"]["link"] == "/projects/shop/external-runs/shop-github"
    assert items["Azure run failed"]["kind"] == "pipeline"
    assert items["Jenkins run passed"]["link"] == "https://ci.fixture.test/job/shop/3/"
    assert all(item["created_at"].endswith("Z") for item in items.values())
    assert client.post("/api/notifications/seen", json={"seen_at": "2026-12-08T12:00:09Z"}).json() == {}
    assert "seen_at" not in client.get("/api/notifications").json()


def test_notifications_since_and_limit_apply_across_sources(setup):
    client, *_ = setup
    _seed("shop")
    response = client.get("/api/notifications", params={"limit": 2, "since": "2026-12-08T17:30:06+05:30"})
    assert [item["title"] for item in response.json()["items"]] == ["GitHub run passed", "Azure run failed"]
    assert (
        client.get("/api/notifications", params={"since": "2026-12-08T12:00:09Z"}).json()["items"][0]["title"]
        == "GitHub run passed"
    )
    assert len(client.get("/api/notifications", params={"since": "2026-12-08T12:00:09Z"}).json()["items"]) == 1
    assert client.get("/api/notifications", params={"limit": 31}).status_code == 422


def test_notifications_filter_projects_and_tenants(setup, monkeypatch):
    from types import SimpleNamespace

    from perfagent.api import access

    client, *_ = setup
    _seed("readable")
    _seed("private")
    _seed("other-tenant", org="another")
    settings = SimpleNamespace(
        perfagent_access_mode="managed",
        perfagent_gateway_secret=SecretStr("fixture-" * 5),
        perfagent_workspace_members={"viewer"},
        perfagent_project_grants={"viewer": {"readable": "viewer"}},
    )
    monkeypatch.setattr(access, "get_settings", lambda: settings)
    response = client.get(
        "/api/notifications",
        headers={
            "X-PerfAgent-Gateway-Secret": "fixture-" * 5,
            "X-PerfAgent-Subject": "viewer",
            "X-PerfAgent-Assurance": "mfa",
        },
    )
    assert response.status_code == 200, response.text
    assert {item["project_id"] for item in response.json()["items"]} == {"readable"}
    assert response.json()["seen_at"] is None
    headers = {
        "X-PerfAgent-Gateway-Secret": "fixture-" * 5,
        "X-PerfAgent-Subject": "viewer",
        "X-PerfAgent-Assurance": "mfa",
    }
    assert client.get("/api/projects/readable/external-runs/readable-github", headers=headers).status_code == 200
    assert client.get("/api/projects/private/external-runs/private-github", headers=headers).status_code == 404


def test_seen_only_moves_forward_and_is_scoped_to_member_and_organization(hosted):
    acme = _new_org(hosted)
    other = _new_org(hosted, slug="another")
    _join(hosted, acme, "dana@example.test", "viewer", "dana")
    first = "2026-12-08T12:00:09.000000Z"

    def seen(who, org, value):
        response = hosted("POST", "/api/notifications/seen", who, org, json={"seen_at": value})
        assert response.status_code == 200, response.text
        return response.json()["seen_at"]

    assert seen("founder", acme, first) == first
    assert seen("founder", acme, "2026-12-07T12:00:09Z") == first
    assert hosted("GET", "/api/notifications", "founder", acme).json()["seen_at"] == first
    assert hosted("GET", "/api/notifications", "dana", acme).json()["seen_at"] is None
    assert hosted("GET", "/api/notifications", "founder", other).json()["seen_at"] is None


def test_ai_budget_warning_starts_at_ninety_percent_for_admins(setup, monkeypatch):
    from perfagent.api import notifications

    client, *_ = setup
    monkeypatch.setattr(notifications, "monthly_cap", lambda _: 100)
    monkeypatch.setattr(notifications, "spend_this_month", lambda: 89.99)
    assert "budget_warning" not in client.get("/api/notifications").json()
    monkeypatch.setattr(notifications, "spend_this_month", lambda: 90)
    assert client.get("/api/notifications").json()["budget_warning"]["percent"] == 90

    monkeypatch.setattr(
        notifications, "membership", lambda _: {"org_id": "local", "role": "viewer", "user_id": "viewer"}
    )
    assert "budget_warning" not in client.get("/api/notifications").json()


def test_a_pipeline_run_keeps_its_finish_time_through_import_retries(setup):
    from perfagent.api.external_runs import update_run

    client, *_ = setup
    _seed("shop")
    with get_session() as session:
        session.add(
            ExternalRunRow(
                id="retried", project_id="shop", plan_id="shop", configuration={}, release="", phase="in_progress"
            )
        )
        session.commit()
    update_run("retried", phase="completed", conclusion="success")
    with get_session() as session:
        finished = session.get(ExternalRunRow, "retried").finished_at
    assert finished is not None
    update_run("retried", phase="import_failed", conclusion="success")
    update_run("retried", phase="report_ready", conclusion="success")
    with get_session() as session:
        row = session.get(ExternalRunRow, "retried")
        assert row.finished_at == finished
        assert row.updated_at >= finished
    item = next(item for item in client.get("/api/notifications").json()["items"] if item["id"] == "pipeline:retried")
    assert item["created_at"].startswith(finished.isoformat()[:19])


def test_error_share_never_uses_scientific_notation():
    """QA C-6: a run with every request failed read "1e+02% errors"."""
    from perfagent.api.notifications import _percent

    assert [_percent(rate) for rate in (1.0, 0.002, 0.12, 0, None, 0.5)] == ["100%", "0.2%", "12%", "0%", "0%", "50%"]
