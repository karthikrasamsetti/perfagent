"""QA 2026-12-22, batch 2: secrets, safety, audit and hosted mode.

Each test names the QA finding it covers (docs/status/qa-2026-12-22). Every test runs on the
throw-away database conftest sets up.
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
from base64 import b64encode
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

import perfagent.api.app  # noqa: F401 - imported before a fixture patches the settings
from perfagent.db import get_session
from perfagent.db.models import AuditRow, PlanRow, ProjectRow
from perfagent.tenancy import organization
from tests.test_org_members import _join, _new_org
from tests.test_projects import project
from tests.test_run_reliability import setup  # noqa: F401 - pytest fixture
from tests.test_share_links import _seed_run, _share, hub  # noqa: F401 - pytest fixture


def _local_client():
    from perfagent.api.app import app

    return TestClient(app)


def _actions(client) -> list[dict]:
    response = client.get("/api/audit?limit=200")
    assert response.status_code == 200, response.text
    body = response.json()
    return body["events"] if isinstance(body, dict) else body


# ---- E-2: the organization export removes every secret-looking key -------------------------


def test_organization_export_removes_api_keys_headers_and_cookies(hosted):
    acme = _new_org(hosted)
    settings = {
        "apm": {"vendor": "datadog", "api_key": "SECRET-APM-123", "token": "SECRET-TOK-456"},
        "headers": {"Authorization": "Basic SECRET-BASIC-7", "X-Api-Key": "SECRET-XKEY-8", "Accept": "text/html"},
        "cookies": [{"name": "session", "value": "SECRET-COOKIE-3"}, {"name": "theme", "value": "dark"}],
        "note": "call with Bearer SECRET-BEARER-4 then ghp_" + "a" * 36,
        "auth": {"type": "bearer", "token": "SECRET-AUTH-5"},
    }
    with organization(acme), get_session() as session:
        row = ProjectRow(name="Acme", settings_json=json.dumps(settings))
        session.add(row)
        session.flush()
        model = {"scenarios": [{"steps": [{"headers": {"Cookie": "sid=SECRET-COOKIE-6", "Accept": "x/y"}}]}]}
        session.add(
            PlanRow(project_id=row.id, target_base_url="https://a.test", goal="g", load_model_json=json.dumps(model))
        )
        session.commit()
    response = hosted("GET", "/api/organization/export", "founder", acme)
    assert response.status_code == 200, response.text
    assert "SECRET" not in response.text and "ghp_" not in response.text
    exported = response.json()["tables"]["projects"][0]["settings_json"]
    assert exported["apm"]["vendor"] == "datadog" and exported["headers"]["Accept"] == "text/html"
    assert exported["auth"]["type"] == "bearer"
    assert exported["cookies"][1] == {"name": "theme", "value": "dark"}


# ---- E-3: a non-ASCII admin header is a refusal, not a server error ----------------------


def test_admin_dashboard_refuses_a_non_ascii_token(setup, monkeypatch):
    from perfagent.api import projects

    client, _, _, _, _ = setup
    monkeypatch.setattr(projects, "get_settings", lambda: SimpleNamespace(admin_api_token=SecretStr("test-only-key")))
    for value in ("é".encode(), "\xe9".encode("latin-1"), "test-only-kéy".encode()):
        assert client.get("/api/admin/dashboard", headers={"X-PerfAgent-Admin": value}).status_code == 403
    assert client.get("/api/admin/dashboard", headers={"X-PerfAgent-Admin": "test-only-key"}).status_code == 200


# ---- E-4: viewers cannot spend the organization's AI budget ------------------------------


@pytest.mark.parametrize(
    "path, body",
    [
        ("/api/scripts/explain", {"script": "export default function () {}"}),
        ("/api/validation/explain", {}),
    ],
)
def test_viewers_cannot_call_ai_routes(hosted, path, body):
    acme = _new_org(hosted)
    _join(hosted, acme, "vic@example.com", "viewer", "vic")
    _join(hosted, acme, "mo@example.com", "member", "mo")
    refused = hosted("POST", path, "vic", acme, json=body)
    assert refused.status_code == 403
    assert "viewer" in refused.json()["detail"].lower()
    assert hosted("POST", path, "mo", acme, json=body).status_code != 403


def test_viewers_cannot_ask_ai_about_a_run(hosted):
    acme = _new_org(hosted)
    _join(hosted, acme, "vic@example.com", "viewer", "vic")
    ids = _seed_run(acme)
    refused = hosted("POST", f"/api/runs/{ids['run']}/ask", "vic", acme, json={"question": "Did it pass?"})
    assert refused.status_code == 403
    # Reading the run is still allowed.
    assert hosted("GET", f"/api/runs/{ids['run']}/saved-report", "vic", acme).status_code == 200


# ---- E-5: /docs works under its own narrow policy; /legacy loads no third-party fonts -----


def test_api_docs_page_allows_exactly_its_own_assets():
    response = _local_client().get("/docs")
    assert response.status_code == 200
    policy = response.headers["content-security-policy"]
    inline = re.findall(r"<script>(.*?)</script>", response.text, re.S)
    assert len(inline) == 1
    digest = b64encode(hashlib.sha256(inline[0].encode()).digest()).decode()
    assert f"'sha256-{digest}'" in policy
    for src in re.findall(r'<script src="([^"]+)"', response.text):
        assert src in policy
    for href in re.findall(r'<link type="text/css" rel="stylesheet" href="([^"]+)"', response.text):
        assert href in policy
    assert "'unsafe-inline'" not in policy.split("style-src")[0]  # never for scripts
    assert "frame-ancestors 'none'" in policy and "connect-src 'self'" in policy
    assert "fastapi.tiangolo.com" not in response.text  # the favicon stays local


def test_legacy_page_loads_no_third_party_fonts():
    response = _local_client().get("/legacy")
    assert response.status_code == 200
    assert "fonts.googleapis.com" not in response.text and "fonts.gstatic.com" not in response.text


# ---- E-7: share-link expiry must be a real whole number --------------------------------


def test_share_link_expiry_is_strictly_an_integer(hub):
    call, _, _ = hub
    ids = _seed_run("local")
    for days in (True, "7", 7.0):
        assert _share(call, ids, expires_days=days).status_code == 422, days
    assert _share(call, ids, expires_days=7).status_code == 200


# ---- E-8: every malformed /share/ path gets the uniform 404 page ------------------------


def test_malformed_share_paths_get_the_uniform_not_found_page(hub):
    from perfagent.api import share_links

    _, client, _ = hub
    unknown = client.get("/share/" + secrets.token_urlsafe(32))
    assert unknown.status_code == 404
    token = "A" * 43
    for path in ("/share/" + "A" * 42, "/share/" + "A" * 44, f"/share/{token}/", f"/share/{token}/x", "/share/a%2Fb"):
        response = client.get(path)
        assert response.status_code == 404, path
        assert response.text == unknown.text == share_links.not_found().body.decode()
        assert response.headers["content-security-policy"] == unknown.headers["content-security-policy"]
        assert client.head(path).status_code == 404
    # Writes and other paths still need the gateway.
    assert client.post("/share/" + "A" * 42).status_code == 401
    assert client.get("/sharex/" + "A" * 43).status_code == 401


# ---- D-3: the Azure connect refusal never echoes the access token ------------------------


def test_azure_connect_refusal_never_echoes_the_token():
    client = _local_client()
    created = client.post("/api/projects", json={"name": "Azure QA"})
    assert created.status_code == 200, created.text
    path = f"/api/projects/{created.json()['project_id']}/azure-pipelines"
    for body in (
        {"url": "https://evil.example.com/org/proj", "token": "QADFAKETOKEN12345"},
        {"url": "https://dev.azure.com/org/proj", "token": "short"},
        {"organization": "bad org!", "project": "p", "token": "QADFAKETOKEN12345"},
        {"token": "QADFAKETOKEN12345"},
        {"url": "https://dev.azure.com/org/proj"},
    ):
        response = client.put(path, json=body)
        assert response.status_code == 422, body
        detail = response.json()["detail"]
        assert isinstance(detail, str) and detail
        assert "QADFAKE" not in response.text and "short" not in response.text


# ---- D-2: reading a script to show it is not a download ---------------------------------


def test_viewing_a_saved_script_is_not_audited_as_a_download():
    client = _local_client()
    uploaded = client.post(
        "/api/scripts/upload",
        json={"content": "export default function () {}", "target_base_url": "https://shop.test"},
    )
    assert uploaded.status_code == 200, uploaded.text
    url = f"/api/scripts/{uploaded.json()['script_id']}/download"
    viewed = client.get(url + "?view=true")
    assert viewed.status_code == 200 and viewed.text == "export default function () {}"
    assert not [e for e in _actions(client) if e["action"] == "script.downloaded"]
    downloaded = client.get(url)
    assert "attachment" in downloaded.headers["content-disposition"]
    assert len([e for e in _actions(client) if e["action"] == "script.downloaded"]) == 1


# ---- D-5: imported results and CI publisher tokens leave an audit trail ------------------


_SUMMARY = {
    "metrics": {
        "http_reqs": {"values": {"count": 10, "rate": 5}},
        "http_req_duration": {"values": {"p(95)": 80}, "thresholds": {"p(95)<100": {"ok": True}}},
        "http_req_failed": {"values": {"rate": 0.1}},
    }
}


def _file():
    return {"file": ("summary.json", json.dumps(_SUMMARY), "application/json")}


def _published():
    """Other measurements, so the published result is a new run rather than the imported one."""
    return {"metrics": {**_SUMMARY["metrics"], "http_reqs": {"values": {"count": 12, "rate": 6}}}}


def test_imports_and_publisher_tokens_are_audited(setup):
    client, _, _, _, _ = setup
    project_id = project(client, "Commerce")["project_id"]
    assert client.put("/api/plans/plan/project", json={"project_id": project_id}).status_code == 200
    fields = {"plan_id": "plan", "target": "https://fixture.test", "environment": "qa", "release": "v2"}
    imported = client.post(f"/api/projects/{project_id}/ci-results", data=fields, files=_file())
    assert imported.status_code == 200, imported.text
    artifact = client.post(
        f"/api/projects/{project_id}/imported-results",
        data={"target": "https://fixture.test", "environment": "qa", "release": "v3", "pipeline_url": ""},
        files={"file": ("summary.json", json.dumps(_SUMMARY), "application/json")},
    )
    assert artifact.status_code == 200, artifact.text

    path = f"/api/projects/{project_id}/ci-publishers"
    config = {
        "name": "Staging",
        "provider": "azure",
        "plan_id": "plan",
        "environment": "qa",
        "target": "https://fixture.test",
    }
    publisher = client.post(path, json=config).json()
    published = client.post(
        f"/api/ci-publishers/{publisher['id']}/results",
        headers={"Authorization": f"Bearer {publisher['token']}"},
        data={"release": "ci-42"},
        files={"file": ("summary.json", json.dumps(_published()), "application/json")},
    )
    assert published.status_code == 200, published.text
    assert client.delete(f"{path}/{publisher['id']}").status_code == 200

    events = _actions(client)
    by_action: dict[str, list[dict]] = {}
    for event in events:
        by_action.setdefault(event["action"], []).append(event)
    assert {e["entity_id"] for e in by_action["result.imported"]} == {
        imported.json()["run_id"],
        artifact.json()["run_id"],
    }
    assert [e["entity_id"] for e in by_action["result.published"]] == [published.json()["run_id"]]
    assert "Staging" in by_action["result.published"][0]["summary"]
    for action in ("ci_publisher.created", "ci_publisher.revoked"):
        [event] = by_action[action]
        assert event["entity"] == "project" and event["entity_id"] == project_id
        assert event["target"] == publisher["id"] and "Staging" in event["summary"]
    assert publisher["token"] not in json.dumps(events)
    with get_session() as session:
        assert session.query(AuditRow).filter_by(action="ci_publisher.created").one().actor == "local"
    # A repeated import reuses the saved run and is not logged again.
    assert client.post(f"/api/projects/{project_id}/ci-results", data=fields, files=_file()).json()["reused"]
    assert len([e for e in _actions(client) if e["action"] == "result.imported"]) == 2


# ---- D-8: an uploaded script's target must be an http(s) URL ----------------------------


@pytest.mark.parametrize(
    "target", ["not a url", "javascript:alert(1)", "ftp://shop.test", "https://user:pw@shop.test", "https://"]
)
def test_script_upload_refuses_a_target_that_is_not_a_web_address(target):
    response = _local_client().post(
        "/api/scripts/upload", json={"content": "export default function () {}", "target_base_url": target}
    )
    assert response.status_code == 422
    assert "http" in response.json()["detail"].lower()


def test_script_upload_keeps_a_blank_or_valid_target():
    client = _local_client()
    for target in ("", "https://shop.test", " http://127.0.0.1:8010 "):
        response = client.post(
            "/api/scripts/upload", json={"content": "export default function () {}", "target_base_url": target}
        )
        assert response.status_code == 200, (target, response.text)


def test_redoc_is_not_served():
    """/docs is the one API reference; ReDoc's CDN page could not load under the CSP."""
    client = _local_client()
    assert client.get("/docs").status_code == 200
    page = client.get("/redoc")  # falls through to the app, which shows its not-found page
    assert "redoc" not in page.text.lower() and "cdn.jsdelivr" not in page.text
