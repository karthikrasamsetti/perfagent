"""Members, roles and invitations in hosted workspaces (phase O2).

Runs the real app in managed mode behind a simulated sign-in gateway. Each test has its
own throw-away database (conftest safety net).
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from perfagent.db import get_session
from perfagent.db.models import InvitationRow, ProjectRow
from perfagent.tenancy import organization, unscoped


def _new_org(call, who="founder", slug="acme"):
    response = call("POST", "/api/organizations", who, json={"name": slug.title(), "slug": slug})
    assert response.status_code == 200, response.text
    return response.json()["id"]


def _join(call, org_id, email, role, who):
    invited = call("POST", "/api/organization/invitations", "founder", org_id, json={"email": email, "role": role})
    assert invited.status_code == 200, invited.text
    accepted = call("POST", "/api/invitations/accept", who, email=email, json={"token": invited.json()["token"]})
    assert accepted.status_code == 200, accepted.text
    return accepted.json()


def test_configured_members_start_as_owners_of_the_local_organization(hosted):
    me = hosted("GET", "/api/me", "founder").json()
    assert me["mode"] == "managed"
    assert me["organization"] == {"id": "local", "slug": "local", "name": "Local workspace", "role": "owner"}


def test_someone_with_no_organization_can_only_onboard(hosted):
    assert hosted("GET", "/api/me", "newcomer").json()["organizations"] == []
    assert hosted("GET", "/api/projects", "newcomer").status_code == 403
    assert hosted("GET", "/api/organization/members", "newcomer").status_code == 403
    # The app itself must load so an invitation link can be accepted.
    assert hosted("GET", "/workspace", "newcomer").status_code == 200
    assert hosted("GET", "/api/workspace/session", "newcomer").json() == {"managed": True}


def test_creating_an_organization_makes_you_its_owner(hosted):
    acme = _new_org(hosted)
    me = hosted("GET", "/api/me", "founder", acme).json()
    assert me["organization"]["id"] == acme and me["organization"]["role"] == "owner"
    assert {o["slug"] for o in me["organizations"]} == {"local", "acme"}
    assert hosted("POST", "/api/organizations", "founder", json={"name": "Again", "slug": "acme"}).status_code == 409
    assert hosted("POST", "/api/organizations", "founder", json={"name": "Bad", "slug": "No Spaces"}).status_code == 422


def test_an_invitation_works_once_and_only_its_hash_is_stored(hosted):
    acme = _new_org(hosted)
    invited = hosted(
        "POST", "/api/organization/invitations", "founder", acme, json={"email": "Dana@Example.com", "role": "member"}
    ).json()
    token = invited["token"]
    assert invited["email"] == "dana@example.com" and invited["accept_path"].endswith(token)
    with unscoped(), get_session() as session:
        stored = session.scalars(select(InvitationRow)).one()
        assert stored.token_hash != token and len(stored.token_hash) == 64
    dana, eve = "dana@example.com", "eve@example.com"
    assert (
        hosted("POST", "/api/invitations/accept", "dana", email=dana, json={"token": token}).json()["role"] == "member"
    )
    assert hosted("POST", "/api/invitations/accept", "eve", email=eve, json={"token": token}).status_code == 404
    assert hosted("POST", "/api/invitations/accept", "eve", email=eve, json={"token": "x" * 40}).status_code == 404


def test_one_waiting_invitation_per_address(hosted):
    acme = _new_org(hosted)

    def invite(email, org=acme):
        return hosted("POST", "/api/organization/invitations", "founder", org, json={"email": email})

    first = invite("dana@example.com")
    assert first.status_code == 200
    again = invite("  DANA@Example.com ")
    assert again.status_code == 409
    assert again.json()["detail"] == (
        "An invitation to dana@example.com is already waiting. Revoke it to send a new link."
    )
    # Another organization can still invite the same address.
    other = _new_org(hosted, slug="other")
    assert invite("dana@example.com", other).status_code == 200

    # A revoked invitation no longer blocks a new one.
    assert hosted("DELETE", f"/api/organization/invitations/{first.json()['id']}", "founder", acme).status_code == 200
    second = invite("dana@example.com")
    assert second.status_code == 200

    # Nor does an expired one.
    with unscoped(), get_session() as session:
        row = session.get(InvitationRow, second.json()["id"])
        row.expires_at = row.expires_at - timedelta(days=30)
        session.commit()
    third = invite("dana@example.com")
    assert third.status_code == 200

    # Once accepted, the address is a member and cannot be invited again.
    accepted = hosted(
        "POST", "/api/invitations/accept", "dana", email="dana@example.com", json={"token": third.json()["token"]}
    )
    assert accepted.status_code == 200
    member = invite(" Dana@example.com")
    assert member.status_code == 409
    assert member.json()["detail"] == "dana@example.com is already a member of this organization."


def test_members_only_see_their_own_organization(hosted):
    acme = _new_org(hosted)
    _join(hosted, acme, "dana@example.com", "member", "dana")
    with organization("local"), get_session() as session:
        session.add(ProjectRow(name="Founder's private project"))
        session.commit()
    with organization(acme), get_session() as session:
        session.add(ProjectRow(name="Acme checkout"))
        session.commit()
    names = [p["name"] for p in hosted("GET", "/api/projects", "dana").json()["projects"]]
    assert names == ["Acme checkout"]
    assert hosted("GET", "/api/projects", "dana", "local").status_code == 404
    assert hosted("GET", "/api/me", "dana", "not-an-org").status_code == 404
    founder_local = [p["name"] for p in hosted("GET", "/api/projects", "founder", "local").json()["projects"]]
    assert founder_local == ["Founder's private project"]


def test_project_access_follows_the_organization_role(hosted):
    acme = _new_org(hosted)
    _join(hosted, acme, "vic@example.com", "viewer", "vic")
    with organization(acme), get_session() as session:
        project = ProjectRow(name="Acme")
        session.add(project)
        session.commit()
        acme_project = project.id
    with organization("local"), get_session() as session:
        other = ProjectRow(name="Local only")
        session.add(other)
        session.commit()
        local_project = other.id
    assert hosted("GET", f"/api/projects/{acme_project}/dashboard", "vic").status_code == 200
    assert hosted("PUT", f"/api/projects/{acme_project}", "vic", json={"name": "Renamed"}).status_code == 404
    assert hosted("GET", f"/api/projects/{local_project}/dashboard", "vic").status_code == 404


def test_roles_limit_who_can_manage_members(hosted):
    acme = _new_org(hosted)
    _join(hosted, acme, "vic@example.com", "viewer", "vic")
    _join(hosted, acme, "mo@example.com", "member", "mo")
    admin = _join(hosted, acme, "ada@example.com", "admin", "ada")
    assert admin["role"] == "admin"
    for who in ("vic", "mo"):
        response = hosted("POST", "/api/organization/invitations", who, json={"email": "x@example.com"})
        assert response.status_code == 403
    assert (
        hosted(
            "POST", "/api/organization/invitations", "ada", json={"email": "x@example.com", "role": "owner"}
        ).status_code
        == 403
    )
    members = hosted("GET", "/api/organization/members", "vic").json()
    assert {m["role"] for m in members["members"]} == {"owner", "viewer", "member", "admin"}
    assert members["invitations"] == []
    assert len(hosted("GET", "/api/organization/members", "ada").json()["invitations"]) == 0


def test_an_organization_always_keeps_an_owner(hosted):
    acme = _new_org(hosted)
    _join(hosted, acme, "ada@example.com", "admin", "ada")
    members = hosted("GET", "/api/organization/members", "founder", acme).json()["members"]
    founder = next(m["user_id"] for m in members if m["role"] == "owner")
    ada = next(m["user_id"] for m in members if m["role"] == "admin")
    assert (
        hosted("PATCH", f"/api/organization/members/{founder}", "founder", acme, json={"role": "admin"}).status_code
        == 409
    )
    assert hosted("DELETE", f"/api/organization/members/{founder}", "founder", acme).status_code == 409
    assert hosted("PATCH", f"/api/organization/members/{founder}", "ada", json={"role": "member"}).status_code == 403
    assert (
        hosted("PATCH", f"/api/organization/members/{ada}", "founder", acme, json={"role": "owner"}).json()["role"]
        == "owner"
    )
    assert (
        hosted("PATCH", f"/api/organization/members/{founder}", "founder", acme, json={"role": "member"}).status_code
        == 200
    )
    assert hosted("DELETE", f"/api/organization/members/{founder}", "ada").status_code == 200
    assert hosted("GET", "/api/projects", "founder", acme).status_code == 404


def test_local_mode_has_one_organization_and_no_invitations(monkeypatch):
    from perfagent.api.app import app

    client = TestClient(app)  # no lifespan: the background tracker is not needed here
    me = client.get("/api/me").json()
    assert me["mode"] == "local" and me["organization"]["role"] == "owner"
    assert client.post("/api/organizations", json={"name": "X", "slug": "xyz"}).status_code == 403
    assert client.post("/api/invitations/accept", json={"token": "x" * 40}).status_code == 403
    assert client.get("/api/organization/members").status_code == 200


def test_signed_in_members_can_check_workspace_health(hosted):
    response = hosted("GET", "/api/health", "founder")
    assert response.status_code == 200 and response.json()["status"] == "ok"


def test_activity_and_ai_traces_show_only_your_organization(hosted):
    from perfagent.db.models import AuditRow, TraceRow

    acme = _new_org(hosted)
    _join(hosted, acme, "dana@example.com", "member", "dana")
    for org, label in (("local", "founder-only"), (acme, "acme-visible")):
        with organization(org), get_session() as session:
            session.add_all([AuditRow(action="plan.created", summary=label), TraceRow(step="plan", error=label)])
            session.commit()
    audit = hosted("GET", "/api/audit", "dana")
    traces = hosted("GET", "/api/traces", "dana")
    assert audit.status_code == 200 and traces.status_code == 200
    assert "acme-visible" in audit.text and "founder-only" not in audit.text
    assert "acme-visible" in traces.text and "founder-only" not in traces.text
    assert hosted("GET", "/api/usage/total", "dana").status_code == 200


def _project(org, name, settings="{}"):
    with organization(org), get_session() as session:
        row = ProjectRow(name=name, settings_json=settings)
        session.add(row)
        session.commit()
        return row.id


def test_owners_export_their_organization_without_secrets(hosted):
    acme = _new_org(hosted)
    _join(hosted, acme, "ada@example.com", "admin", "ada")
    _project(acme, "Acme checkout", '{"github": {"repo": "acme/shop", "sealed_token": "gAAAA-secret"}}')
    _project("local", "Founder's private project")
    assert hosted("GET", "/api/organization/export", "ada").status_code == 403
    response = hosted("GET", "/api/organization/export", "founder", acme)
    assert response.status_code == 200
    assert "attachment" in response.headers["content-disposition"]
    data = response.json()
    assert data["organization"]["slug"] == "acme"
    assert [p["name"] for p in data["tables"]["projects"]] == ["Acme checkout"]
    assert data["tables"]["projects"][0]["settings_json"]["github"] == {
        "repo": "acme/shop",
        "sealed_token": "[removed]",
    }
    assert "gAAAA-secret" not in response.text and "Founder's private project" not in response.text
    assert {m["role"] for m in data["members"]} == {"owner", "admin"}


def test_deleting_an_organization_waits_and_can_be_cancelled(hosted):
    from datetime import datetime, timedelta, timezone

    from perfagent.api.org_limits import purge_due_organizations

    acme = _new_org(hosted)
    _join(hosted, acme, "mo@example.com", "member", "mo")
    _project(acme, "Acme checkout")
    _project("local", "Founder's private project")
    assert hosted("DELETE", "/api/organization", "mo", json={"confirm": "acme"}).status_code == 403
    assert hosted("DELETE", "/api/organization", "founder", acme, json={"confirm": "wrong"}).status_code == 422
    assert hosted("DELETE", "/api/organization", "founder", "local", json={"confirm": "local"}).status_code == 409
    scheduled = hosted("DELETE", "/api/organization", "founder", acme, json={"confirm": "acme"}).json()
    assert scheduled["scheduled"] == "acme" and scheduled["deletion_after"]
    assert hosted("GET", "/api/organization/usage", "mo").json()["deletion_after"] == scheduled["deletion_after"]
    assert purge_due_organizations() == []  # still inside the waiting period
    assert hosted("POST", "/api/organization/deletion/cancel", "founder", acme).json() == {"cancelled": "acme"}
    hosted("DELETE", "/api/organization", "founder", acme, json={"confirm": "acme"})
    later = datetime.now(timezone.utc) + timedelta(days=8)
    assert purge_due_organizations(later) == ["acme"]
    with unscoped(), get_session() as session:
        assert [p.name for p in session.scalars(select(ProjectRow))] == ["Founder's private project"]
    assert hosted("GET", "/api/me", "founder", acme).status_code == 404
    assert hosted("GET", "/api/projects", "mo").status_code == 403


def test_usage_counts_this_month_in_your_organization(hosted):
    from perfagent.db.models import AuditRow, RunResultRow

    acme = _new_org(hosted)
    for org, requests in ((acme, 120), ("local", 999)):
        with organization(org), get_session() as session:
            session.add_all(
                [
                    RunResultRow(plan_id="p", requests=requests),
                    AuditRow(action="plan.created", tokens=50, cost_usd=0.01),
                ]
            )
            session.commit()
    body = hosted("GET", "/api/organization/usage", "founder", acme).json()
    assert body["usage"]["runs"] == 1 and body["usage"]["requests"] == 120
    assert body["usage"]["ai_tokens"] == 50 and body["usage"]["members"] == 1
    assert body["limits"] == {
        "max_runs_per_month": None,
        "max_virtual_users": None,
        "max_requests_per_second": None,
        "max_run_seconds": None,
        "max_ai_cost_usd_per_month": None,
    }


def test_only_owners_set_limits(hosted):
    acme = _new_org(hosted)
    _join(hosted, acme, "ada@example.com", "admin", "ada")
    assert hosted("PUT", "/api/organization/limits", "ada", json={"max_virtual_users": 5}).status_code == 403
    saved = hosted(
        "PUT", "/api/organization/limits", "founder", acme, json={"max_virtual_users": 5, "max_run_seconds": 600}
    )
    assert saved.json()["limits"]["max_virtual_users"] == 5
    assert hosted("PUT", "/api/organization/limits", "founder", acme, json={"max_virtual_users": 0}).status_code == 422


def test_runs_over_an_organization_limit_are_refused_before_they_start():
    from fastapi import HTTPException

    from perfagent.api.org_limits import check_run_limits
    from perfagent.contracts import LoadModel, LoadProfile, LoadProfileType, Scenario, Stage, Step
    from perfagent.db.models import OrganizationRow

    model = LoadModel(
        target_base_url="http://127.0.0.1:8000",
        scenarios=[Scenario(name="s", steps=[Step(name="s", method="GET", path="/")])],
        load_profile=LoadProfile(type=LoadProfileType.RAMP, stages=[Stage(duration_seconds=60, target_users=20)]),
    )
    with unscoped(), get_session() as session:
        session.add(OrganizationRow(id="acme", slug="acme", name="Acme", limits_json='{"max_virtual_users": 10}'))
        session.commit()
    with pytest.raises(HTTPException) as refused:
        check_run_limits(model, "acme")
    assert refused.value.status_code == 403 and "20" in refused.value.detail and "10" in refused.value.detail
    check_run_limits(model, "local")  # no limits: allowed
