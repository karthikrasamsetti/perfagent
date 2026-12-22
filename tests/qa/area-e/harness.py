"""Hosted-mode harness: in-process TestClient against a throw-away SQLite DB."""
import os, sys, json, pathlib
# Throw-away hosted databases live in QA_OUT/area-e, never in the repo or the .env database.
AREA = os.path.join(os.environ.get("QA_OUT", "/tmp/perfagent-qa/out"), "area-e")
os.makedirs(AREA, exist_ok=True)
REPO = os.environ.get("QA_REPO") or str(pathlib.Path(__file__).resolve().parents[3])

def setup(n, **overrides):
    db = f"{AREA}/hosted-{n}.db"
    if os.path.exists(db):
        os.remove(db)
    os.environ["DATABASE_URL"] = f"sqlite:///{db}"
    os.environ.setdefault("PERFAGENT_RATE_LIMITS_ENABLED", "true")
    sys.path.insert(0, REPO)
    os.chdir(AREA)  # so a stray .env lookup finds nothing
    from pydantic import SecretStr
    from perfagent import config
    from perfagent.config import Settings
    from perfagent.api import access, share_links
    from perfagent.db import models as dbmodels
    from perfagent.db.connection import build_engine
    from perfagent.db.migrate import prepare_database
    GW = "gateway-" * 5
    kw = dict(_env_file=None, perfagent_access_mode="managed", perfagent_gateway_secret=SecretStr(GW),
              perfagent_workspace_members={"founder"}, database_url=f"sqlite:///{db}")
    kw.update(overrides)
    settings = Settings(**kw)
    access.get_settings = lambda: settings
    config.get_settings = lambda: settings
    share_links.get_settings = lambda: settings
    engine = build_engine(f"sqlite:///{db}")
    prepare_database(engine)
    dbmodels._engine = engine
    dbmodels.get_engine = lambda *a, **k: engine
    print("ENGINE URL:", engine.url, "| settings db:", settings.database_url)
    assert str(engine.url).startswith("sqlite") and AREA in str(engine.url)
    from fastapi.testclient import TestClient
    import perfagent.api.app as app_module
    client = TestClient(app_module.app, raise_server_exceptions=False)
    client.__enter__()
    def call(method, path, who, org=None, email=None, headers=None, **kwargs):
        h = {"X-PerfAgent-Gateway-Secret": GW, "X-PerfAgent-Subject": who, "X-PerfAgent-Assurance": "mfa"}
        if org: h["X-PerfAgent-Org"] = org
        if email: h["X-PerfAgent-Email"] = email
        if headers: h.update(headers)
        return client.request(method, path, headers=h, **kwargs)
    return call, client, settings, GW

def new_org(call, slug, who="founder"):
    r = call("POST", "/api/organizations", who, json={"name": slug.title(), "slug": slug})
    assert r.status_code == 200, r.text
    return r.json()["id"]

def join(call, org_id, email, role, who, inviter="founder"):
    inv = call("POST", "/api/organization/invitations", inviter, org_id, json={"email": email, "role": role})
    assert inv.status_code == 200, inv.text
    acc = call("POST", "/api/invitations/accept", who, email=email, json={"token": inv.json()["token"]})
    assert acc.status_code == 200, acc.text
    return acc.json()

def seed_run(org_id, project_name="Shop project", release="", environment="", settings_json=None, status="finished"):
    from tests.test_client_summary import PAYLOAD
    from perfagent.db import get_session
    from perfagent.db import models as m
    from perfagent.tenancy import organization
    with organization(org_id), get_session() as s:
        p = m.ProjectRow(name=project_name)
        if settings_json is not None:
            p.settings_json = json.dumps(settings_json)
        s.add(p); s.flush()
        plan = m.PlanRow(project_id=p.id, target_base_url="https://shop.example.com", goal="Peak", load_model_json="{}")
        s.add(plan); s.flush()
        execution = {**PAYLOAD["execution"], "release_label": release, "environment": environment}
        run = m.RunResultRow(plan_id=plan.id, target_base_url="https://shop.example.com", verdict="pass",
                             report_json=json.dumps({**PAYLOAD, "run_id": "", "plan_id": plan.id, "status": status, "execution": execution}),
                             p95_ms=210.0, rps=12.5)
        s.add(run); s.commit()
        d = {"org": org_id, "project": p.id, "plan": plan.id, "run": run.id}
    with organization(org_id), get_session() as s:
        r = s.get(m.RunResultRow, d["run"]); rep = json.loads(r.report_json); rep["run_id"] = r.id
        r.report_json = json.dumps(rep); s.commit()
    return d
