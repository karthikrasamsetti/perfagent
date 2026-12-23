"""Organizations are kept apart by the data layer itself (phase O1).

Every customer row carries org_id. Reads, updates and deletes see only the current
organization; new rows are stamped with it; rows of another organization are never
written; hosted mode refuses to touch customer data with no organization selected.
"""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine, delete, func, select, update
from sqlalchemy.orm import Session

from perfagent.db.migrate import prepare_database
from perfagent.db.models import (
    IntegrationSettingsRow,
    OrganizationRow,
    PlanRow,
    ProjectRow,
    ScriptRow,
    SlaProfileRow,
    TenantMixin,
)
from perfagent.tenancy import (
    LOCAL_ORG_ID,
    OrganizationRequired,
    current_org_id,
    organization,
    unscoped,
)


@pytest.fixture
def engine(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'orgs.db'}")
    prepare_database(engine)
    yield engine
    engine.dispose()


def _seed(engine, org: str, name: str) -> str:
    with organization(org), Session(engine) as session:
        project = ProjectRow(name=name)
        plan = PlanRow(project_id=None, target_base_url="https://" + org + ".test", load_model_json="{}")
        plan.scripts.append(ScriptRow(tool="k6", filename="t.js", content="// " + org))
        session.add_all([project, plan, SlaProfileRow(name=name + " rules")])
        session.commit()
        return plan.id


def test_every_customer_table_carries_an_organization():
    tenant = {
        mapper.class_.__tablename__
        for mapper in TenantMixin.__subclasses__()[0].registry.mappers
        if issubclass(mapper.class_, TenantMixin)
    }
    assert len(tenant) == 24  # 0029 added project_environments and project_secrets, with row-level security
    assert "organizations" not in tenant


def test_new_database_has_the_local_organization(engine):
    with Session(engine) as session:
        local = session.get(OrganizationRow, LOCAL_ORG_ID)
    assert local is not None and local.slug == "local"


def test_new_rows_belong_to_the_current_organization(engine):
    _seed(engine, "acme", "Shop")
    with unscoped(), Session(engine) as session:
        assert {row.org_id for row in session.scalars(select(ProjectRow))} == {"acme"}
        assert {row.org_id for row in session.scalars(select(ScriptRow))} == {"acme"}


def test_one_organization_never_reads_another(engine):
    acme_plan = _seed(engine, "acme", "Shop")
    globex_plan = _seed(engine, "globex", "Bank")
    with organization("globex"), Session(engine) as session:
        assert [p.name for p in session.scalars(select(ProjectRow))] == ["Bank"]
        assert session.get(PlanRow, acme_plan) is None
        assert session.scalar(select(func.count()).select_from(ScriptRow)) == 1
        joined = session.scalars(select(ScriptRow).join(PlanRow)).all()
        assert [s.content for s in joined] == ["// globex"]
        plan = session.get(PlanRow, globex_plan)
        assert [s.content for s in plan.scripts] == ["// globex"]


def test_bulk_updates_and_deletes_stay_inside_the_organization(engine):
    _seed(engine, "acme", "Shop")
    _seed(engine, "globex", "Bank")
    with organization("globex"), Session(engine) as session:
        session.execute(update(ProjectRow).values(name="Renamed"))
        session.execute(delete(SlaProfileRow))
        session.commit()
    with organization("acme"), Session(engine) as session:
        assert [p.name for p in session.scalars(select(ProjectRow))] == ["Shop"]
        assert session.scalar(select(func.count()).select_from(SlaProfileRow)) == 1


def test_a_row_of_another_organization_is_never_written(engine):
    _seed(engine, "acme", "Shop")
    with unscoped(), Session(engine) as session:
        acme_project = session.scalars(select(ProjectRow)).one()
        session.expunge(acme_project)
    with organization("globex"), Session(engine) as session:
        session.add(acme_project)
        acme_project.name = "Hijacked"
        with pytest.raises(PermissionError, match="another organization"):
            session.commit()
    with organization("acme"), Session(engine) as session:
        assert session.scalars(select(ProjectRow)).one().name == "Shop"
    with organization("globex"), Session(engine) as session:
        session.add(ProjectRow(name="Forged", org_id="acme"))
        with pytest.raises(PermissionError, match="another organization"):
            session.commit()


def test_saved_integration_defaults_are_per_organization(engine):
    for org in ("acme", "globex"):
        with organization(org), Session(engine) as session:
            session.add(IntegrationSettingsRow(plan_id="__last__", git_json='{"repo": "' + org + '"}'))
            session.commit()
    with organization("acme"), Session(engine) as session:
        assert session.scalars(select(IntegrationSettingsRow)).one().git_json == '{"repo": "acme"}'


def test_hosted_mode_refuses_customer_data_without_an_organization(engine, monkeypatch):
    from perfagent import tenancy

    monkeypatch.setattr(tenancy, "_managed", lambda: True)
    with pytest.raises(OrganizationRequired):
        current_org_id()
    with Session(engine) as session, pytest.raises(OrganizationRequired):
        session.scalars(select(ProjectRow)).all()
    with organization("acme"), Session(engine) as session:
        assert session.scalars(select(ProjectRow)).all() == []


def test_organization_ids_are_validated():
    with pytest.raises(ValueError):
        with organization("Bad Org!"):
            pass


def test_api_requests_run_as_the_local_organization(tmp_path, monkeypatch):
    import importlib

    from fastapi.testclient import TestClient

    from perfagent.db import models as dbmodels

    db_engine = create_engine(f"sqlite:///{tmp_path / 'api.db'}")
    prepare_database(db_engine)
    monkeypatch.setattr(dbmodels, "_engine", None)
    monkeypatch.setattr(dbmodels, "get_engine", lambda *_a, **_k: db_engine)
    from perfagent.api import app as appmod

    importlib.reload(appmod)
    client = TestClient(appmod.app)
    created = client.post("/api/projects", json={"name": "Local shop"})
    assert created.status_code in (200, 201), created.text
    with unscoped(), Session(db_engine) as session:
        assert session.scalars(select(ProjectRow.org_id)).all() == [LOCAL_ORG_ID]
    _seed(db_engine, "acme", "Not yours")
    names = [p["name"] for p in client.get("/api/projects").json()["projects"]]
    assert names == ["Local shop"]


def test_upgrading_keeps_existing_data_in_the_local_organization(tmp_path):
    from alembic import command
    from sqlalchemy import text

    from perfagent.db import migrate

    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with engine.begin() as conn:
        command.upgrade(migrate.alembic_config(conn), "0014_plan_ai_draft")
        conn.execute(
            text(
                "INSERT INTO projects (id, created_at, name, description, settings_json) "
                "VALUES ('p1', '2026-11-01 00:00:00', 'Existing shop', '', '{}')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO integration_settings (id, plan_id, updated_at, git_json, jenkins_json) "
                "VALUES ('i1', '__last__', '2026-11-01 00:00:00', '{}', '{}')"
            )
        )
    prepare_database(engine)
    with Session(engine) as session:
        assert [(p.name, p.org_id) for p in session.scalars(select(ProjectRow))] == [("Existing shop", "local")]
        assert session.scalars(select(IntegrationSettingsRow)).one().org_id == "local"
    with organization("acme"), Session(engine) as session:
        assert session.scalars(select(ProjectRow)).all() == []
        session.add(IntegrationSettingsRow(plan_id="__last__"))
        session.commit()
    engine.dispose()


@pytest.mark.skipif(not __import__("os").environ.get("PERFAGENT_TEST_DATABASE_URL"), reason="needs PostgreSQL")
def test_postgres_refuses_other_organizations_rows_even_without_the_orm_filter(engine):
    """Row-level security (migration 0017): the database itself keeps organizations apart."""
    from sqlalchemy import text

    _seed(engine, "acme", "Shop")
    _seed(engine, "globex", "Bank")
    # Raw SQL is not touched by the ORM filter, so only the database's policy applies here.
    with organization("globex"), Session(engine) as session:
        names = session.execute(text("SELECT name FROM projects")).scalars().all()
        assert names == ["Bank"]
        assert session.execute(text("UPDATE projects SET name = 'Hijacked' WHERE name = 'Shop'")).rowcount == 0
        with pytest.raises(Exception, match="row-level security"):
            session.execute(
                text(
                    "INSERT INTO projects (id, created_at, name, description, settings_json, org_id) "
                    "VALUES ('x', now(), 'Forged', '', '{}', 'acme')"
                )
            )
    with unscoped(), Session(engine) as session:
        assert sorted(session.execute(text("SELECT name FROM projects")).scalars()) == ["Bank", "Shop"]
