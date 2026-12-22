"""F7: read-only client links. Hosted workspace behind a simulated gateway, throw-away database.

The public page is the first customer data served without sign-in, so most of these tests
try to make it say more than it should: other paths, other organizations, ended links.
"""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select

from perfagent.db import get_session
from perfagent.db import models as m
from perfagent.tenancy import organization, unscoped
from tests.test_client_summary import EVIDENCE, PAYLOAD
from tests.test_org_members import _join, _new_org
from tests.test_run_reliability import setup  # noqa: F401 - pytest fixture

GATEWAY = "gateway-" * 5
WHEN = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)


@pytest.fixture
def hub(monkeypatch):
    """(call, client): call(method, path, who, org) goes through the gateway; client is a stranger."""
    from perfagent import config
    from perfagent.api import access, share_links
    from perfagent.config import Settings

    settings = Settings(
        _env_file=None,
        perfagent_access_mode="managed",
        perfagent_gateway_secret=SecretStr(GATEWAY),
        perfagent_workspace_members={"founder"},
    )
    monkeypatch.setattr(access, "get_settings", lambda: settings)
    monkeypatch.setattr(config, "get_settings", lambda: settings)
    monkeypatch.setattr(share_links, "get_settings", lambda: settings)
    share_links.opens.reset()
    import perfagent.api.app as app_module

    def inputs(run_id):
        payload = {**PAYLOAD, "run_id": run_id, "plan_id": "plan-id-hidden"}
        return payload, EVIDENCE, None, "Shop project", None, WHEN

    monkeypatch.setattr(app_module, "_client_report_inputs", inputs)
    with TestClient(app_module.app) as client:

        def call(method, path, who, org=None, email=None, **kwargs):
            headers = {
                "X-PerfAgent-Gateway-Secret": GATEWAY,
                "X-PerfAgent-Subject": who,
                "X-PerfAgent-Assurance": "mfa",
            }
            if org:
                headers["X-PerfAgent-Org"] = org
            if email:
                headers["X-PerfAgent-Email"] = email
            return client.request(method, path, headers=headers, **kwargs)

        yield call, client, settings


def _seed_run(org_id: str, *, status: str = "finished", release: str = "", environment: str = "") -> dict:
    with organization(org_id), get_session() as session:
        project = m.ProjectRow(name="Shop project")
        session.add(project)
        session.flush()
        plan = m.PlanRow(
            project_id=project.id, target_base_url="https://shop.example.com", goal="Peak", load_model_json="{}"
        )
        session.add(plan)
        session.flush()
        run = m.RunResultRow(
            plan_id=plan.id,
            target_base_url="https://shop.example.com",
            verdict="pass",
            report_json=_report(status=status, release=release, environment=environment),
            p95_ms=210.0,
            rps=12.5,
        )
        session.add(run)
        session.commit()
        return {"org": org_id, "project": project.id, "plan": plan.id, "run": run.id}


def _report(*, status="finished", release="", environment="") -> str:
    execution = {**PAYLOAD["execution"], "release_label": release, "environment": environment}
    return json.dumps({**PAYLOAD, "status": status, "execution": execution})


def _share(call, ids, who="founder", **body):
    payload = {"kind": "run", "run_id": ids["run"], **body}
    return call("POST", f"/api/projects/{ids['project']}/share-links", who, ids["org"], json=payload)


def _made(call, ids, **body) -> dict:
    response = _share(call, ids, **body)
    assert response.status_code == 200, response.text
    return response.json()


# ---- creating and storing -----------------------------------------------------------------


def test_a_link_is_shown_once_and_only_its_hash_is_stored(hub):
    call, client, _ = hub
    ids = _seed_run("local")
    made = _made(call, ids, client_name="  Shop   Ltd ", expires_days=7)
    token = made["path"].removeprefix("/share/")
    assert len(token) == 43 and made["state"] == "active" and made["client_name"] == "Shop Ltd"
    with unscoped(), get_session() as session:
        row = session.scalars(select(m.ShareLinkRow)).one()
        assert row.token_hash == hashlib.sha256(token.encode()).hexdigest()
        assert token not in json.dumps({c.name: str(getattr(row, c.key)) for c in m.ShareLinkRow.__table__.columns})
        assert row.org_id == "local" and row.created_by == "founder"
        assert (row.expires_at - row.created_at).days == 7
    listed = call("GET", f"/api/projects/{ids['project']}/share-links", "founder").json()
    assert token not in json.dumps(listed) and listed["links"][0]["id"] == made["id"]
    assert listed["enabled"] is True and listed["expiry_days"] == [1, 7, 30, 90]
    actions = [r.action for r in _audit("local")]
    assert "share.created" in actions and not any(token in r.summary for r in _audit("local"))


def test_the_snapshot_names_no_ids_and_has_a_neutral_title(hub):
    call, client, _ = hub
    ids = _seed_run("local")
    page = client.get(_made(call, ids)["path"])
    assert page.status_code == 200
    text = page.text
    for hidden in (ids["run"], ids["plan"], ids["project"], "plan-id-hidden", "local", "/orders?"):
        assert hidden not in text, hidden
    assert "<title>Performance report</title>" in text and 'name="robots" content="noindex' in text
    assert "shop.example.com" in text and "Prepared for<b>Shop project</b>" in text
    assert "og:" not in text


def test_the_page_is_a_snapshot(hub, monkeypatch):
    call, client, _ = hub
    ids = _seed_run("local")
    path = _made(call, ids, client_name="Shop Ltd")["path"]
    import perfagent.api.app as app_module

    monkeypatch.setattr(app_module, "_client_report_inputs", lambda run_id: (_ for _ in ()).throw(AssertionError()))
    assert "Prepared for<b>Shop Ltd</b>" in client.get(path).text


def test_bad_requests_are_refused_with_reasons(hub, monkeypatch):
    call, _, _ = hub
    ids = _seed_run("local")
    for days in (0, 2, 91):
        assert _share(call, ids, expires_days=days).status_code == 422
    assert _share(call, ids, run_id=None).status_code == 422
    assert _share(call, {**ids, "run": "missing"}).status_code == 404
    other = _seed_run("local")
    assert _share(call, {**ids, "run": other["run"]}).status_code == 404  # run of another project
    running = _seed_run("local", status="running")
    assert _share(call, running).status_code == 409
    assert (
        call("POST", f"/api/projects/{ids['project']}/share-links", "founder", json={"kind": "releases"}).status_code
        == 422
    )
    assert (
        call("POST", f"/api/projects/{ids['project']}/share-links", "founder", json={"kind": "all"}).status_code == 422
    )
    from perfagent.api import share_links

    monkeypatch.setattr(share_links, "MAX_ACTIVE_LINKS", 2)
    _made(call, ids)
    _made(call, ids)
    capped = _share(call, ids)
    assert capped.status_code == 409 and "2 active links" in capped.json()["detail"]


def test_local_mode_explains_instead_of_sharing(setup):
    client, *_ = setup
    created = client.post("/api/projects", json={"name": "Local"}).json()
    response = client.post(
        f"/api/projects/{created['project_id']}/share-links", json={"kind": "releases", "environment": "staging"}
    )
    assert response.status_code == 403 and "hosted PerfAgent" in response.json()["detail"]
    listed = client.get(f"/api/projects/{created['project_id']}/share-links").json()
    assert listed["hosted"] is False and listed["enabled"] is False
    assert client.get("/share/" + "a" * 43).status_code == 404


# ---- roles and organizations --------------------------------------------------------------


def test_viewers_list_and_members_share(hub):
    call, _, _ = hub
    acme = _new_org(call)
    _join(call, acme, "vic@example.test", "viewer", "vic")
    _join(call, acme, "meg@example.test", "member", "meg")
    ids = _seed_run(acme)
    assert _share(call, ids, who="vic").status_code in (403, 404)  # hidden, like other editor routes
    made = _share(call, ids, who="meg").json()
    assert "path" in made
    path = f"/api/projects/{ids['project']}/share-links"
    assert call("GET", path, "vic", acme).status_code == 200
    assert call("DELETE", f"{path}/{made['id']}", "vic", acme).status_code in (403, 404)
    assert call("DELETE", f"{path}/{made['id']}", "meg", acme).json()["state"] == "revoked"
    assert [r.actor for r in _audit(acme) if r.action.startswith("share.")] == ["meg", "meg"]


def test_another_organization_cannot_see_or_revoke_a_link(hub):
    call, client, _ = hub
    acme = _new_org(call, slug="acme")
    other = _new_org(call, slug="other")
    ids = _seed_run(acme)
    made = _made(call, ids)
    path = f"/api/projects/{ids['project']}/share-links"
    assert call("GET", path, "founder", other).status_code == 404
    assert call("DELETE", f"{path}/{made['id']}", "founder", other).status_code == 404
    assert client.get(made["path"]).status_code == 200


def test_opens_are_counted_in_the_links_own_organization(hub):
    call, client, _ = hub
    acme = _new_org(call)
    ids = _seed_run(acme)
    made = _made(call, ids)
    for _ in range(3):
        assert client.get(made["path"]).status_code == 200
    listed = call("GET", f"/api/projects/{ids['project']}/share-links", "founder", acme).json()["links"][0]
    assert listed["view_count"] == 1 and listed["last_opened_at"]  # at most one count a minute
    assert [r.action for r in _audit(acme)].count("share.opened") == 1
    assert not any(r.action.startswith("share.") for r in _audit("local"))
    with unscoped(), get_session() as session:
        assert session.scalars(select(m.AuditRow).where(m.AuditRow.actor == "client link")).one().org_id == acme


def _audit(org_id):
    with organization(org_id), get_session() as session:
        return session.scalars(select(m.AuditRow).order_by(m.AuditRow.created_at)).all()


# ---- the public page: one answer for every refusal ----------------------------------------


def _refusal(response):
    keep = ("content-type", "cache-control", "x-robots-tag", "referrer-policy", "content-security-policy")
    return response.status_code, response.content, {k: response.headers.get(k) for k in keep}


def test_every_refusal_looks_the_same(hub, monkeypatch):
    call, client, settings = hub
    acme = _new_org(call)
    baseline = _refusal(client.get("/share/" + "x" * 43))
    assert baseline[0] == 404 and b"expired or was turned off" in baseline[1]
    assert baseline[2]["referrer-policy"] == "no-referrer" and "noindex" in baseline[2]["x-robots-tag"]

    def fresh():
        ids = _seed_run(acme)
        return ids, _made(call, ids)

    cases = {}
    ids, made = fresh()
    call("DELETE", f"/api/projects/{ids['project']}/share-links/{made['id']}", "founder", acme)
    cases["revoked"] = made["path"]
    ids, made = fresh()
    with organization(acme), get_session() as session:
        session.get(m.ShareLinkRow, made["id"]).expires_at = datetime.now(timezone.utc).replace(tzinfo=None)
        session.commit()
    cases["expired"] = made["path"]
    ids, made = fresh()
    with organization(acme), get_session() as session:
        session.delete(session.get(m.RunResultRow, ids["run"]))
        session.commit()
    cases["run deleted"] = made["path"]
    ids, made = fresh()
    with organization(acme), get_session() as session:
        session.get(m.ShareLinkRow, made["id"]).render_version = 0
        session.commit()
    cases["old snapshot"] = made["path"]
    for reason, path in cases.items():
        assert _refusal(client.get(path)) == baseline, reason
    assert _refusal(client.get("/share/" + "x" * 43)) == baseline

    ids, made = fresh()
    assert call("DELETE", f"/api/projects/{ids['project']}", "founder", acme).status_code == 200
    assert _refusal(client.get(made["path"])) == baseline, "project deleted"

    ids, made = fresh()
    assert call("PUT", "/api/organization/sharing", "founder", acme, json={"enabled": False}).json() == {
        "enabled": False
    }
    assert _refusal(client.get(made["path"])) == baseline, "sharing off"
    assert _share(call, ids).status_code == 403
    # Setting limits keeps the switch; turning sharing on again revives the link.
    assert call("PUT", "/api/organization/limits", "founder", acme, json={"max_runs_per_month": 5}).status_code == 200
    assert _refusal(client.get(made["path"])) == baseline
    call("PUT", "/api/organization/sharing", "founder", acme, json={"enabled": True})
    assert client.get(made["path"]).status_code == 200

    with unscoped(), get_session() as session:
        session.get(m.OrganizationRow, acme).deletion_after = datetime.now(timezone.utc).replace(tzinfo=None)
        session.commit()
    assert _refusal(client.get(made["path"])) == baseline, "organization being deleted"


def test_only_the_exact_share_path_is_public(hub):
    call, client, _ = hub
    ids = _seed_run("local")
    path = _made(call, ids)["path"]
    token = path.removeprefix("/share/")
    page = client.get(path)
    assert page.status_code == 200
    assert page.headers["referrer-policy"] == "no-referrer" and page.headers["cache-control"] == "no-store, private"
    assert "frame-ancestors 'none'" in page.headers["content-security-policy"]
    assert page.headers["x-frame-options"] == "DENY" and "noindex" in page.headers["x-robots-tag"]
    assert client.head(path).status_code == 200
    for probe in (
        f"{path}/x",
        f"{path}%2F..%2Fapi%2Fprojects",
        f"/share/{token}/../../api/projects",
        f"/share/{token[:-1]}",
        f"/share/{token}a",
        "/share/",
        "/api/projects",
        f"/api/projects/{ids['project']}/share-links",
    ):
        response = client.get(probe)
        assert response.status_code in (401, 404) and "shop.example.com" not in response.text, probe
        if probe.startswith("/api/"):
            assert response.status_code == 401, probe
    assert client.post(path).status_code in (401, 405)
    # Not a link at all: the uniform not-found page, answered before the app (QA E-8).
    from perfagent.api.share_links import not_found

    wrong = client.get(f"/share/{token[:-1]}")
    assert wrong.status_code == 404 and wrong.text == not_found().body.decode()


def test_opens_are_rate_limited_per_address(hub, monkeypatch):
    call, client, _ = hub
    from perfagent.api import share_links

    path = _made(call, _seed_run("local"))["path"]
    for _ in range(share_links.OPENS_PER_MINUTE_PER_ADDRESS):
        assert client.get(path).status_code == 200
    refused = client.get(path)
    assert refused.status_code == 429 and int(refused.headers["retry-after"]) >= 1
    assert client.get("/share/" + "y" * 43).status_code == 429  # by address, whatever the link


def test_the_token_never_reaches_the_access_log(hub):
    from perfagent.api.share_links import HideShareTokens

    token = "t" * 43
    record = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        __file__,
        1,
        '%s - "%s %s HTTP/%s" %d',
        ("127.0.0.1:5000", "GET", f"/share/{token}?x=1", "1.1", 200),
        None,
    )
    HideShareTokens().filter(record)
    assert token not in record.getMessage() and "/share/…" in record.getMessage()
    assert any(isinstance(f, HideShareTokens) for f in logging.getLogger("uvicorn.access").filters)


# ---- release comparison -------------------------------------------------------------------


def test_release_comparison_page_for_one_environment(hub):
    call, client, _ = hub
    first = _seed_run("local", release="1.0", environment="staging")
    with organization("local"), get_session() as session:
        session.add(
            m.RunResultRow(
                plan_id=first["plan"],
                target_base_url="https://shop.example.com",
                verdict="pass",
                report_json=_report(release="1.1", environment="staging"),
                p95_ms=252.0,
                rps=12.0,
                created_at=datetime.now(timezone.utc) + timedelta(seconds=5),
            )
        )
        session.add(
            m.RunResultRow(
                plan_id=first["plan"],
                target_base_url="https://shop.example.com",
                verdict="pass",
                report_json=_report(release="9.9-prod", environment="production"),
                p95_ms=1.0,
            )
        )
        session.commit()
    response = call(
        "POST",
        f"/api/projects/{first['project']}/share-links",
        "founder",
        json={"kind": "releases", "environment": "staging", "client_name": "Shop Ltd"},
    )
    assert response.status_code == 200, response.text
    page = client.get(response.json()["path"]).text
    assert "Release comparison" in page and "Prepared for<b>Shop Ltd</b>" in page
    assert "1.1" in page and "1.0" in page and "9.9-prod" not in page and "Slower by 20%" in page
    for hidden in (first["plan"], first["run"], first["project"]):
        assert hidden not in page


def test_release_comparison_is_deterministic():
    from perfagent.analyzer.release_comparison import render_release_comparison

    timeline = {
        "releases": [
            {
                "release": "2.0",
                "environment": "Staging",
                "date": "2026-12-01T10:00:00",
                "decision": "blocked",
                "tests": [
                    {
                        "plan_id": "p1",
                        "run_id": "r1",
                        "test_name": "<b>Checkout</b>",
                        "release_status": "blocked",
                        "p95_ms": 900,
                        "p95_change": -0.25,
                        "error_rate": 0.012,
                        "rps": 4.0,
                    }
                ],
                "missing": [{"plan_id": "p2", "test_name": "Search"}],
            }
        ]
    }
    page = render_release_comparison(timeline, environment="staging", prepared_for="Shop", generated_at=WHEN)
    assert page == render_release_comparison(timeline, environment="staging", prepared_for="Shop", generated_at=WHEN)
    assert "Not ready" in page and "Faster by 25%" in page and "1.20%" in page and "Search" in page
    assert "&lt;b&gt;Checkout" in page and "p1" not in page and "r1" not in page
    empty = render_release_comparison(timeline, environment="prod", prepared_for="Shop", generated_at=WHEN)
    assert "No release in this environment" in empty
