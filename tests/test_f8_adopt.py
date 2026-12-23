"""F8 batch B4: the B-4 fix (no plain client secret in drafts or plan responses) and "Move to secret store".

Each test has its own throw-away database (conftest) and a temp PERFAGENT_HOME, so the local key
file is never written under the real home folder. No server is started: the API runs in a
TestClient and k6 is a small Python script (the fake-k6 pattern of test_f8_run.py).
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select

from perfagent.config import Settings
from perfagent.contracts.load_model import LoadModel
from perfagent.contracts.secret_refs import KEPT_CLIENT_SECRET, PLAIN_CLIENT_SECRET_MESSAGE, plain_secret_fields
from perfagent.db import get_session
from perfagent.db import models as m
from perfagent.secret_store import keys, store
from perfagent.tenancy import organization
from tests.test_f8_store import KEY_A, _caller, _hosted_client
from tests.test_org_members import _join, _new_org

VALUE = "QA-SECRET-abc123-Zq9"  # the B-4 report's kind of value; never allowed in any response
NEW_VALUE = "typed-New-Secret-77x"
HEADER_VALUE = "hdr-Value-5150-plain"
STEP_VALUE = "step-Value-6262-plain"
TARGET = "https://staging.shop.test"


def _settings(**overrides) -> Settings:
    return Settings(_env_file=None, **overrides)


@pytest.fixture
def app_client(monkeypatch, tmp_path):
    from perfagent import config
    from perfagent.api import access
    from perfagent.api import app as api

    settings = _settings(perfagent_home=str(tmp_path / "home"))
    monkeypatch.setattr(config, "get_settings", lambda: settings)
    monkeypatch.setattr(access, "get_settings", lambda: settings)
    monkeypatch.setattr(api, "build_provider", lambda: None)
    monkeypatch.setattr(api, "k6_available", lambda: True)
    with TestClient(api.app) as client:
        yield client, api


def _project(org_id: str = "local") -> str:
    with organization(org_id), get_session() as session:
        project = m.ProjectRow(name="Shop")
        session.add(project)
        session.commit()
        return project.id


def _model_data(secret=VALUE, **overrides) -> dict:
    data = {
        "target_base_url": TARGET,
        "environment": "staging",
        "headers": {"X-Api-Key": HEADER_VALUE},
        "auth": {
            "kind": "client_credentials",
            "token_url": "/oauth/token",
            "client_id": "shop-client",
            "client_secret": secret,
        },
        "scenarios": [
            {
                "name": "browse",
                "steps": [{"name": "products", "path": "/products", "headers": {"X-Step-Key": STEP_VALUE}}],
            }
        ],
        "load_profile": {"stages": [{"duration_seconds": 5, "target_users": 2}]},
        "thresholds": [{"metric": "p95_ms", "op": "<", "value": 500}],
    }
    data.update(overrides)
    return data


def _plan(project_id, data: dict | None = None, plan_id="plan", org_id="local") -> str:
    model = LoadModel.model_validate(data or _model_data())
    with organization(org_id), get_session() as session:
        session.add(
            m.PlanRow(
                id=plan_id,
                project_id=project_id,
                target_base_url=model.target_base_url,
                goal="fixture",
                load_model_json=model.model_dump_json(),
            )
        )
        session.commit()
    return plan_id


def _saved(plan_id) -> dict:
    with get_session() as session:
        return json.loads(session.get(m.PlanRow, plan_id).load_model_json)


def _draft_path(project_id, plan_id, stage="review"):
    return f"/api/projects/{project_id}/drafts/{stage}?plan_id={plan_id}"


def _audit_text() -> str:
    with get_session() as session:
        return "\n".join(
            json.dumps({"action": row.action, "summary": row.summary, "target": row.target}, default=str)
            for row in session.scalars(select(m.AuditRow))
        )


def _secret_row(project_id, name) -> m.ProjectSecretRow:
    with get_session() as session:
        row = store.find_secret(session, project_id, "", name)
        session.expunge(row)
        return row


# ------------------------------------------------------------- B-4: drafts and plans ----


def test_rev24_rev40_draft_get_and_plan_get_hold_no_value(app_client):
    client, _ = app_client
    project_id = _project()
    plan_id = _plan(project_id)
    path = _draft_path(project_id, plan_id)

    # The old Review page sends the saved value back: it is kept as the marker, not stored.
    saved = client.put(path, json={"payload": {"model": _model_data()}})
    assert saved.status_code == 200, saved.text
    with get_session() as session:
        stored = session.get(m.WorkspaceDraftRow, (project_id, f"review:{plan_id}")).payload_json
    assert VALUE not in stored and KEPT_CLIENT_SECRET in stored

    got = client.get(path)
    assert got.status_code == 200 and VALUE not in got.text
    assert got.json()["draft"]["model"]["auth"]["client_secret"] == KEPT_CLIENT_SECRET

    # A draft written before the migration still never sends the value.
    with get_session() as session:
        session.get(m.WorkspaceDraftRow, (project_id, f"review:{plan_id}")).payload_json = json.dumps(
            {"model": _model_data()}
        )
        session.commit()
    got = client.get(path)
    assert VALUE not in got.text and got.json()["draft"]["model"]["auth"]["client_secret"] == KEPT_CLIENT_SECRET

    plan = client.get(f"/api/plans/{plan_id}")
    assert plan.status_code == 200 and VALUE not in plan.text
    assert plan.json()["load_model"]["auth"]["client_secret"] == KEPT_CLIENT_SECRET
    # The plan itself still holds the value until it is moved to the store.
    assert _saved(plan_id)["auth"]["client_secret"] == VALUE


def test_ai_draft_and_changes_hold_no_value(app_client):
    client, _ = app_client
    project_id = _project()
    plan_id = _plan(project_id)
    with get_session() as session:
        row = session.get(m.PlanRow, plan_id)
        row.ai_draft_json = LoadModel.model_validate(_model_data(secret="ai-" + VALUE)).model_dump_json()
        session.commit()
    plan = client.get(f"/api/plans/{plan_id}")
    assert plan.status_code == 200
    assert VALUE not in plan.text
    assert plan.json()["ai_draft"]["auth"]["client_secret"] == KEPT_CLIENT_SECRET


def test_marker_is_restored_on_save_and_approve(app_client):
    client, _ = app_client
    project_id = _project()
    plan_id = _plan(project_id)
    edited = _model_data(secret=KEPT_CLIENT_SECRET, test_name="Edited in Review")

    saved = client.put(_draft_path(project_id, plan_id), json={"payload": {"model": edited}})
    assert saved.status_code == 200 and "still_to_fix" not in saved.json()

    approved = client.post(f"/api/plan/{plan_id}/generate", json={"tool": "k6", "load_model": edited})
    assert approved.status_code == 200, approved.text
    assert VALUE not in approved.text
    plan = _saved(plan_id)
    assert plan["auth"]["client_secret"] == VALUE and plan["test_name"] == "Edited in Review"
    with get_session() as session:
        snapshot = session.get(m.ScriptSnapshotRow, approved.json()["script_id"])
        assert json.loads(snapshot.load_model_json)["auth"]["client_secret"] == VALUE
    assert KEPT_CLIENT_SECRET not in approved.json()["content"]


def test_marker_without_a_saved_secret_is_refused(app_client):
    client, _ = app_client
    project_id = _project()
    data = _model_data()
    del data["auth"]
    plan_id = _plan(project_id, data)
    refused = client.post(
        f"/api/plan/{plan_id}/generate", json={"tool": "k6", "load_model": _model_data(secret=KEPT_CLIENT_SECRET)}
    )
    assert refused.status_code == 422
    assert "no saved client secret" in refused.json()["detail"]


def test_a_new_plain_value_is_refused_without_echo(app_client):
    client, _ = app_client
    project_id = _project()
    plan_id = _plan(project_id)

    for path in (_draft_path(project_id, plan_id), f"/api/projects/{project_id}/drafts/describe"):
        refused = client.put(path, json={"payload": {"model": _model_data(secret=NEW_VALUE)}})
        assert refused.status_code == 422
        assert refused.json()["detail"] == PLAIN_CLIENT_SECRET_MESSAGE
        assert NEW_VALUE not in refused.text and VALUE not in refused.text

    refused = client.post(
        f"/api/plan/{plan_id}/generate", json={"tool": "k6", "load_model": _model_data(secret=NEW_VALUE)}
    )
    assert refused.status_code == 422 and refused.json()["detail"] == PLAIN_CLIENT_SECRET_MESSAGE
    assert NEW_VALUE not in refused.text
    assert _saved(plan_id)["auth"]["client_secret"] == VALUE
    with get_session() as session:
        assert session.get(m.WorkspaceDraftRow, (project_id, f"review:{plan_id}")) is None

    # An empty value still means no secret: the draft keeps it as unfinished work.
    empty = client.put(_draft_path(project_id, plan_id), json={"payload": {"model": _model_data(secret="")}})
    assert empty.status_code == 200 and empty.json().get("still_to_fix")
    # A reference is not a plain value.
    reference = _model_data(secret="${secret:CLIENT_SECRET}")
    assert client.put(_draft_path(project_id, plan_id), json={"payload": {"model": reference}}).status_code == 200


# ------------------------------------------------------------------------- adopt ----


def _adopt(client, project_id, plan_id="plan", field="auth.client_secret", name="CLIENT_SECRET", environment_id=""):
    return client.post(
        f"/api/projects/{project_id}/secrets/adopt",
        json={"plan_id": plan_id, "field": field, "name": name, "environment_id": environment_id},
    )


@pytest.mark.parametrize(
    ("field", "path", "value"),
    [
        ("auth.client_secret", ("auth", "client_secret"), VALUE),
        ("headers.X-Api-Key", ("headers", "X-Api-Key"), HEADER_VALUE),
        ("scenarios.0.steps.0.headers.X-Step-Key", ("scenarios", 0, "steps", 0, "headers", "X-Step-Key"), None),
    ],
)
def test_adopt_rewrites_each_field_kind_without_returning_the_value(app_client, field, path, value):
    client, _ = app_client
    value = value or STEP_VALUE
    project_id = _project()
    plan_id = _plan(project_id, _model_data(guided_post_revision="rev-1"))
    client.put(
        _draft_path(project_id, plan_id),
        json={"payload": {"model": _model_data(secret=KEPT_CLIENT_SECRET, guided_post_revision="rev-1")}},
    )

    adopted = _adopt(client, project_id, field=field)
    assert adopted.status_code == 200, adopted.text
    body = adopted.json()
    assert body["plan_id"] == plan_id and body["field"] == field
    assert body["reference"] == "${secret:CLIENT_SECRET}"
    assert body["secret"]["name"] == "CLIENT_SECRET" and body["secret"]["environment_id"] == ""
    assert adopted.headers["cache-control"] == "no-store"

    plan = _saved(plan_id)
    found = plan
    for part in path:
        found = found[part]
    assert found == "${secret:CLIENT_SECRET}"
    assert plan["guided_post_revision"] not in (None, "rev-1")  # saved as a new revision
    LoadModel.model_validate(plan)
    assert store.reveal(_secret_row(project_id, "CLIENT_SECRET")) == value

    # The open Review draft follows: the reference in place of the value, and the new revision.
    draft = client.get(_draft_path(project_id, plan_id)).json()["draft"]["model"]
    found = draft
    for part in path:
        found = found[part]
    assert found == "${secret:CLIENT_SECRET}"
    assert draft["guided_post_revision"] == plan["guided_post_revision"]

    outputs = {
        "adopt": adopted.text,
        "plan": client.get(f"/api/plans/{plan_id}").text,
        "draft": client.get(_draft_path(project_id, plan_id)).text,
        "secrets": client.get(f"/api/projects/{project_id}/secrets").text,
        "audit api": client.get("/api/audit").text,
        "audit rows": _audit_text(),
    }
    for where, text in outputs.items():
        assert value not in text, f"the value leaked into {where}"
    assert "secret.adopted" in outputs["audit rows"]
    assert f"CLIENT_SECRET (all environments) from {field}" in outputs["audit rows"]


def test_adopt_into_an_environment_and_approve_uses_the_reference(app_client):
    client, _ = app_client
    project_id = _project()
    plan_id = _plan(project_id)
    staging = client.post(
        f"/api/projects/{project_id}/environments", json={"name": "Staging", "target_base_url": TARGET}
    ).json()
    adopted = _adopt(client, project_id, environment_id=staging["id"])
    assert adopted.status_code == 200, adopted.text
    assert adopted.json()["secret"]["environment_id"] == staging["id"]
    assert "CLIENT_SECRET (Staging) from auth.client_secret" in _audit_text()

    # A Review page opened before the move still sends the marker: it now keeps the reference.
    approved = client.post(
        f"/api/plan/{plan_id}/generate", json={"tool": "k6", "load_model": _model_data(secret=KEPT_CLIENT_SECRET)}
    )
    assert approved.status_code == 200, approved.text
    assert _saved(plan_id)["auth"]["client_secret"] == "${secret:CLIENT_SECRET}"
    assert "PERF_FILL_CLIENT_SECRET" in approved.json()["content"]
    # Sending the old plain value back is now a newly typed value.
    refused = client.post(f"/api/plan/{plan_id}/generate", json={"tool": "k6", "load_model": _model_data()})
    assert refused.status_code == 422 and VALUE not in refused.text


def test_adopt_unknown_or_foreign_plan_is_404(app_client):
    client, _ = app_client
    project_id = _project()
    other = _project()
    _plan(other, plan_id="theirs")
    for plan_id in ("missing", "theirs", "x" * 40, 7):
        refused = _adopt(client, project_id, plan_id=plan_id)
        assert refused.status_code == 404, (plan_id, refused.text)
    assert _adopt(client, "nope", plan_id="theirs").status_code == 404
    _plan(project_id)
    assert _adopt(client, project_id, environment_id="nope").status_code == 404
    assert _saved("theirs")["auth"]["client_secret"] == VALUE


def test_adopt_name_taken_is_409(app_client):
    client, _ = app_client
    project_id = _project()
    plan_id = _plan(project_id)
    made = client.post(f"/api/projects/{project_id}/secrets", json={"name": "CLIENT_SECRET", "value": "other-1"})
    assert made.status_code == 200
    refused = _adopt(client, project_id)
    assert refused.status_code == 409 and VALUE not in refused.text
    assert _saved(plan_id)["auth"]["client_secret"] == VALUE


@pytest.mark.parametrize("secret", ["", "${secret:OTHER}", KEPT_CLIENT_SECRET, "${env:PERF_FILL_OTHER}"])
def test_adopt_a_field_without_a_plain_value_is_422(app_client, monkeypatch, secret):
    client, _ = app_client
    project_id = _project()
    data = _model_data(secret=secret or "placeholder")
    plan_id = _plan(project_id, data)
    if secret != "placeholder":
        # Write the saved shape directly: an empty or marker value is what an old row may hold.
        with get_session() as session:
            row = session.get(m.PlanRow, plan_id)
            saved = json.loads(row.load_model_json)
            saved["auth"]["client_secret"] = secret
            row.load_model_json = json.dumps(saved)
            session.commit()
    refused = _adopt(client, project_id)
    if secret == "":
        # An empty client secret does not pass the plan checks at all.
        assert refused.status_code == 422
    else:
        assert refused.status_code == 422 and "no plain value" in refused.json()["detail"], refused.text
    with get_session() as session:
        assert store.count_secrets(session, project_id) == 0


@pytest.mark.parametrize(
    "field",
    ["headers.X-Missing", "scenarios.3.steps.0.headers.X-Step-Key", "scenarios.0.steps.0.headers.X-Api-Key"],
)
def test_adopt_a_missing_field_is_422(app_client, field):
    client, _ = app_client
    project_id = _project()
    _plan(project_id)
    assert _adopt(client, project_id, field=field).status_code == 422


@pytest.mark.parametrize("field", ["auth.client_id", "target_base_url", "headers.", "", 5])
def test_adopt_refuses_other_fields(app_client, field):
    client, _ = app_client
    project_id = _project()
    _plan(project_id)
    refused = _adopt(client, project_id, field=field)
    assert refused.status_code == 422 and "field is" in refused.json()["detail"]


def test_adopt_a_header_holding_a_saved_value_is_422(app_client):
    client, _ = app_client
    project_id = _project()
    _plan(project_id, _model_data(headers={"Authorization": "Bearer ${token}"}))
    assert _adopt(client, project_id, field="headers.Authorization").status_code == 422


def test_adopt_without_keys_is_503(app_client, monkeypatch):
    client, _ = app_client
    project_id = _project()
    plan_id = _plan(project_id)

    def no_keys():
        raise keys.KeysUnavailable("The secret store has no key. Set PERFAGENT_SECRET_KEYS.")

    monkeypatch.setattr(keys, "load_keys", no_keys)
    refused = _adopt(client, project_id)
    assert refused.status_code == 503 and VALUE not in refused.text
    assert _saved(plan_id)["auth"]["client_secret"] == VALUE


def test_hosted_viewer_and_editor_without_admin_cannot_adopt(monkeypatch, tmp_path):
    with _hosted_client(
        monkeypatch, perfagent_secret_keys=SecretStr(KEY_A), perfagent_home=str(tmp_path / "home")
    ) as client:
        call = _caller(client)
        acme = _new_org(call)
        _join(call, acme, "ada@example.com", "admin", "ada")
        _join(call, acme, "mo@example.com", "member", "mo")
        _join(call, acme, "vi@example.com", "viewer", "vi")
        project = _project(acme)
        plan_id = _plan(project, org_id=acme)
        path = f"/api/projects/{project}/secrets/adopt"
        body = {"plan_id": plan_id, "field": "auth.client_secret", "name": "CLIENT_SECRET", "environment_id": ""}

        viewer = call("POST", path, "vi", acme, json=body)
        # A viewer is refused before the handler: the project access layer answers 404 for every editor
        # route of the project, as for the other secret writes (B1).
        assert viewer.status_code == 404 and VALUE not in viewer.text
        member = call("POST", path, "mo", acme, json=body)
        assert member.status_code == 403 and VALUE not in member.text
        with organization(acme):
            assert _saved(plan_id)["auth"]["client_secret"] == VALUE

        admin = call("POST", path, "ada", acme, json=body)
        assert admin.status_code == 200, admin.text
        assert VALUE not in admin.text
        with organization(acme):
            assert _saved(plan_id)["auth"]["client_secret"] == "${secret:CLIENT_SECRET}"


# ------------------------------------------------------- old versions and readiness ----


FAKE_K6 = r"""
import json, os, sys
seen, args = sys.argv[1], sys.argv[2:]
with open(seen, "w") as out:
    out.write(os.environ.get("PERF_OAUTH_CLIENT_SECRET", ""))
summary = args[args.index("--summary-export") + 1]
point = {"type": "Point", "metric": "http_reqs", "data": {"time": "2026-12-23T10:00:00Z", "value": 1, "tags": {}}}
sys.stdout.write(json.dumps(point) + "\n")
with open(summary, "w") as out:
    json.dump({"metrics": {"http_reqs": {"count": 1}}}, out)
"""


def test_an_old_snapshot_with_a_plain_secret_still_runs(app_client, monkeypatch, tmp_path):
    client, _ = app_client
    from perfagent.runner import k6_runner

    project_id = _project()
    plan_id = _plan(project_id)
    old = client.post(f"/api/plan/{plan_id}/generate", json={"tool": "k6"})
    assert old.status_code == 200, old.text
    script_id = old.json()["script_id"]
    assert _adopt(client, project_id).status_code == 200
    with get_session() as session:
        # Snapshots are never scrubbed (decision 5).
        snapshot = session.get(m.ScriptSnapshotRow, script_id)
        assert json.loads(snapshot.load_model_json)["auth"]["client_secret"] == VALUE

    fake = tmp_path / "fake_k6.py"
    fake.write_text(FAKE_K6, encoding="utf-8")
    seen = tmp_path / "seen"
    real_popen = subprocess.Popen

    def popen(cmd, **kwargs):
        if not (isinstance(cmd, list) and cmd[:2] == [sys.executable, "run"]):
            return real_popen(cmd, **kwargs)
        return real_popen([sys.executable, str(fake), str(seen), *cmd[1:]], **kwargs)

    monkeypatch.setattr(k6_runner, "ensure_k6", lambda: sys.executable)
    monkeypatch.setattr(k6_runner, "find_k6", lambda: sys.executable)
    monkeypatch.setattr(k6_runner.subprocess, "Popen", popen)

    started = client.post(f"/api/scripts/{script_id}/run")
    assert started.status_code == 200, started.text
    run_id = started.json()["run_id"]
    deadline = time.time() + 20
    while time.time() < deadline:
        with get_session() as session:
            if session.get(m.RunResultRow, run_id) is not None:
                break
        time.sleep(0.05)
    k6_runner._RUNS.pop(run_id, None)
    assert Path(seen).read_text() == VALUE


def test_readiness_warns_with_the_count_of_plain_saved_versions(app_client):
    client, _ = app_client
    project_id = _project()
    plan_id = _plan(project_id)
    first = client.post(f"/api/plan/{plan_id}/generate", json={"tool": "k6"}).json()["script_id"]

    def plain_row(script_id):
        checks = client.get(f"/api/scripts/{script_id}/readiness").json()["checks"]
        return next((check for check in checks if check["key"] == "plain_secrets"), None)

    row = plain_row(first)
    assert row == {
        "key": "plain_secrets",
        "name": "Plain-text secrets",
        "ok": True,
        "warn": True,
        "detail": "The client secret is plain text in this plan and in 1 saved version. Use Move to secret store.",
    }
    changed = _model_data(secret=KEPT_CLIENT_SECRET)
    changed["load_profile"] = {"stages": [{"duration_seconds": 10, "target_users": 3}]}
    second = client.post(f"/api/plan/{plan_id}/generate", json={"tool": "k6", "load_model": changed})
    assert second.status_code == 200 and not second.json()["reused"]
    row = plain_row(second.json()["script_id"])
    assert (
        row["detail"]
        == "The client secret is plain text in this plan and in 2 saved versions. Use Move to secret store."
    )
    assert VALUE not in client.get(f"/api/scripts/{first}/readiness").text

    assert _adopt(client, project_id).status_code == 200
    assert plain_row(first) is None


def test_plain_secret_fields():
    assert plain_secret_fields(LoadModel.model_validate(_model_data())) == ["auth.client_secret"]
    for secret in ("${secret:CLIENT_SECRET}", "${env:PERF_FILL_X}", KEPT_CLIENT_SECRET):
        assert plain_secret_fields(LoadModel.model_validate(_model_data(secret=secret))) == []
    data = _model_data()
    del data["auth"]
    assert plain_secret_fields(LoadModel.model_validate(data)) == []


def test_request_validation_errors_never_repeat_the_input():
    """FastAPI's default 422 echoes the body; PerfAgent's keeps only loc, msg and type."""
    from fastapi.testclient import TestClient

    from perfagent.api.app import app

    secret = "sk-live-echo-check-0123456789"
    with TestClient(app, base_url="http://127.0.0.1") as client:
        response = client.post("/api/plan", json={"description": {"text": secret}, "target_url": 12345})
    assert response.status_code == 422
    assert secret not in response.text
    assert all(set(error) <= {"loc", "msg", "type"} for error in response.json()["detail"])
