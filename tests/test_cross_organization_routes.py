"""Every API route, called by one organization with another organization's IDs (phase O3).

Organization "acme" gets a full set of records, each carrying a secret marker. Then every
route in the API registry (api/docs.py, which a separate test keeps complete) is called as
the local organization with acme's real IDs in the path. No response may contain the
marker, and none of acme's records may change.

The routes run in local mode, where there is no route allowlist, so this tests the last
line of defence: the data layer's organization filter. A new route is covered
automatically because it must be documented in the registry.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from perfagent.api.docs import ENDPOINTS
from perfagent.contracts import (
    LoadModel,
    LoadProfile,
    LoadProfileType,
    Scenario,
    Stage,
    Step,
    Threshold,
)
from perfagent.db import get_session
from perfagent.db import models as m
from perfagent.tenancy import organization, unscoped

MARKER = "acme-secret-7f3c"
ACME = "acme"


def _model() -> str:
    return LoadModel(
        target_base_url=f"http://{MARKER}.invalid",
        scenarios=[Scenario(name=f"{MARKER} journey", steps=[Step(name=f"{MARKER} step", method="GET", path="/x")])],
        load_profile=LoadProfile(type=LoadProfileType.RAMP, stages=[Stage(duration_seconds=10, target_users=1)]),
        thresholds=[Threshold(metric="p95_ms", op="<", value=500)],
    ).model_dump_json()


def _seed() -> dict[str, str]:
    """Acme's records, one of each kind a route can address, all carrying the marker."""
    with unscoped(), get_session() as session:
        session.add(m.OrganizationRow(id=ACME, slug=ACME, name=f"Acme {MARKER}"))
        user = m.UserRow(subject=f"{MARKER}-owner", email=f"{MARKER}@acme.example")
        session.add(user)
        session.flush()
        session.add(m.MembershipRow(org_id=ACME, user_id=user.id, role="owner"))
        invitation = m.InvitationRow(
            org_id=ACME,
            email=f"{MARKER}@invite.example",
            role="member",
            token_hash=hashlib.sha256(MARKER.encode()).hexdigest(),
            expires_at=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=1),
        )
        session.add(invitation)
        session.commit()
        ids = {"user_id": user.id, "invitation_id": invitation.id}
    with organization(ACME), get_session() as session:
        project = m.ProjectRow(name=f"{MARKER} project", description=MARKER)
        session.add(project)
        session.flush()
        plan = m.PlanRow(
            project_id=project.id, target_base_url=f"http://{MARKER}.invalid", goal=MARKER, load_model_json=_model()
        )
        script = m.ScriptRow(tool="k6", filename="acme.js", content=f"// {MARKER}")
        plan.scripts.append(script)
        session.add(plan)
        session.flush()
        result = m.RunResultRow(
            plan_id=plan.id,
            target_base_url=f"http://{MARKER}.invalid",
            verdict="pass",
            goal=MARKER,
            report_json=json.dumps({"summary": MARKER}),
        )
        data = m.DataFileRow(filename=f"{MARKER}.csv", content=f"user\n{MARKER}\n", columns_csv="user", row_count=1)
        sla = m.SlaProfileRow(name=f"{MARKER} rules", thresholds_json="[]")
        chat = m.ChatSessionRow(project_id=project.id, title=f"{MARKER} chat")
        publisher = m.CiPublisherRow(
            project_id=project.id,
            token_hash=hashlib.sha256(b"acme-ci").hexdigest(),
            configuration_json=json.dumps({"note": MARKER}),
        )
        session.add_all(
            [
                result,
                data,
                sla,
                chat,
                publisher,
                m.AuditRow(action="plan.created", summary=MARKER),
                m.TraceRow(step="plan", error=MARKER),
                m.IntegrationSettingsRow(plan_id=plan.id, git_json=json.dumps({"repo": MARKER})),
            ]
        )
        session.flush()
        job = m.ExternalRunRow(
            project_id=project.id, plan_id=plan.id, configuration={"note": MARKER}, release=MARKER, detail=MARKER
        )
        target = m.ApprovedTargetRow(origin=f"https://{MARKER}.example", token=MARKER, created_by=MARKER)
        link = m.ShareLinkRow(
            project_id=project.id,
            kind="run",
            run_id=result.id,
            client_name=MARKER,
            token_hash=hashlib.sha256(b"acme-link").hexdigest(),
            html=f"<p>{MARKER}</p>",
            created_by=MARKER,
            expires_at=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=30),
        )
        environment = m.ProjectEnvironmentRow(
            project_id=project.id, name=MARKER[:40], name_lower=MARKER[:40], target_base_url=f"https://{MARKER}.example"
        )
        secret = m.ProjectSecretRow(
            project_id=project.id, name="ACME_KEY", ciphertext=MARKER, key_id="00000000", created_by=MARKER
        )
        session.add_all([job, target, link, environment, secret])
        session.commit()
        ids.update(
            project_id=project.id,
            plan_id=plan.id,
            script_id=script.id,
            run_id=result.id,
            result_id=result.id,
            data_file_id=data.id,
            sla_id=sla.id,
            session_id=chat.id,
            publisher_id=publisher.id,
            job_id=job.id,
            target_id=target.id,
            link_id=link.id,
            environment_id=environment.id,
            secret_id=secret.id,
            stage="describe",
        )
    return ids


def _acme_snapshot() -> dict[str, list]:
    """Every acme row, so any change by a cross-organization call is caught."""
    snapshot = {}
    with unscoped(), get_session() as session:
        for mapper in m.Base.registry.mappers:
            cls = mapper.class_
            if issubclass(cls, m.TenantMixin):
                rows = session.scalars(select(cls).where(cls.org_id == ACME)).all()
                snapshot[cls.__tablename__] = sorted(
                    repr({c.name: getattr(row, c.key, None) for c in mapper.columns if c.name not in ("updated_at",)})
                    for row in rows
                )
        for cls in (m.MembershipRow, m.InvitationRow):
            snapshot[cls.__tablename__] = sorted(
                repr((r.id, r.role, getattr(r, "accepted_at", None)))
                for r in session.scalars(select(cls).where(cls.org_id == ACME))
            )
    return snapshot


@pytest.fixture
def client(monkeypatch):
    from perfagent.api import app as appmod

    with TestClient(appmod.app, raise_server_exceptions=False) as test_client:
        yield test_client


def _call_every_route(client, ids) -> tuple[list[str], list[str], int]:
    leaks, unfilled, called = [], [], 0
    for method, path in sorted(ENDPOINTS):
        params = re.findall(r"{(\w+)}", path)
        missing = [p for p in params if p not in ids]
        if missing:
            unfilled.append(f"{method} {path}: {missing}")
            continue
        url = path.format(**ids)
        body = {"json": {}} if method in {"POST", "PUT", "PATCH"} else {}
        response = client.request(method, url, **body)
        called += 1
        if MARKER in response.text:
            leaks.append(f"{method} {path} -> {response.status_code}: {response.text[:200]}")
    return leaks, unfilled, called


def test_no_route_reads_or_changes_another_organizations_data(client):
    ids = _seed()
    before = _acme_snapshot()
    assert sum(len(rows) for rows in before.values()) >= 14
    leaks, unfilled, called = _call_every_route(client, ids)
    assert called == len(ENDPOINTS)
    assert not unfilled, "Add an acme record for these route parameters:\n" + "\n".join(unfilled)
    assert not leaks, "Another organization's data leaked:\n" + "\n".join(leaks)
    assert _acme_snapshot() == before, "A cross-organization call changed acme's data"


def test_list_routes_return_nothing_of_another_organization(client):
    _seed()
    for path in [
        "/api/projects",
        "/api/plans",
        "/api/runs",
        "/api/audit",
        "/api/traces",
        "/api/sla",
        "/api/chat/sessions",
        "/api/organization/members",
        "/api/me",
    ]:
        response = client.get(path)
        assert MARKER not in response.text, path


def test_the_check_detects_a_leak_when_the_filter_is_off(client, monkeypatch):
    """Guards the guard: with organization filtering switched off, the same calls must leak."""
    ids = _seed()
    monkeypatch.setattr(m, "scoping_disabled", lambda: True)
    leaks, _unfilled, _called = _call_every_route(client, ids)
    assert len(leaks) >= 5, leaks
