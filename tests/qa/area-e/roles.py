import sys, json
sys.path.insert(0, ".")
from harness import setup, new_org, join, seed_run
call, client, settings, GW = setup(2)
from perfagent.db import get_session
from perfagent.db import models as m
from perfagent.tenancy import unscoped, organization
from sqlalchemy import select
from datetime import timedelta
def P(k, v): print(k, "=>", v)
acme = new_org(call, "acme"); beta = new_org(call, "betaco", who="bfounder")
join(call, acme, "v@x.com", "viewer", "viewer1")
join(call, acme, "mm@x.com", "member", "member1")
join(call, acme, "ad@x.com", "admin", "admin1")
A = seed_run(acme); B = seed_run(beta)
users = ["viewer1", "member1", "admin1", "founder"]
routes = [
 ("GET", f"/api/projects/{A['project']}/dashboard", None),
 ("PUT", f"/api/projects/{A['project']}", {"name": "renamed"}),
 ("GET", f"/api/plans/{A['plan']}", None),
 ("GET", f"/api/runs/{A['run']}/summary", None),
 ("GET", f"/api/runs/{A['run']}/report/download", None),
 ("PUT", f"/api/projects/{A['project']}/report-branding", {"company_name": "x"}),
 ("GET", "/api/organization/members", None),
 ("POST", "/api/organization/invitations", {"email": "zz@x.com", "role": "viewer"}),
 ("PUT", "/api/organization/sharing", {"enabled": True}),
 ("PUT", "/api/organization/limits", {}),
 ("GET", "/api/organization/usage", None),
 ("GET", "/api/organization/export", None),
 ("GET", "/api/audit", None),
 ("GET", "/api/ai-settings", None),
 ("DELETE", "/api/ai-cache", None),
 ("POST", "/api/organization/targets", {"url": "https://shop.example.com"}),
 ("GET", "/api/timings", None),
 ("POST", "/api/scripts/explain", {"script": "import http from 'k6/http'"}),
 ("POST", "/api/plan-review", {}),
 ("POST", "/api/explore", {"url": "http://169.254.169.254/"}),
 ("POST", "/api/projects", {"name": "new"}),
 ("DELETE", f"/api/projects/{A['project']}", None),
]
for meth, path, body in routes:
    row = []
    for u in users:
        r = call(meth, path, u, acme, json=body) if body is not None else call(meth, path, u, acme)
        row.append(r.status_code)
        if r.status_code >= 500: print("  500!", meth, path, u, r.text[:200])
    P(f"{meth} {path.replace(A['project'],'{P}').replace(A['plan'],'{plan}').replace(A['run'],'{run}')} viewer/member/admin/owner", row)
# cross-org by id: acme founder reaches beta ids with acme header
for meth, path in [("GET", f"/api/projects/{B['project']}/dashboard"), ("GET", f"/api/plans/{B['plan']}"), ("GET", f"/api/runs/{B['run']}/summary"),
                   ("GET", f"/api/runs/{B['run']}/report/download"), ("GET", f"/api/runs/{B['run']}/saved-report"), ("GET", f"/api/plans?project_id={B['project']}"),
                   ("GET", f"/api/runs?project_id={B['project']}"), ("PUT", f"/api/projects/{B['project']}"), ("DELETE", f"/api/projects/{B['project']}"),
                   ("GET", f"/api/projects/{B['project']}/share-links"), ("GET", f"/api/projects/{B['project']}/release-timeline")]:
    r = call(meth, path, "founder", acme, json={"name": "pwn"} if meth == "PUT" else None)
    P(f"cross-org {meth} {path.split('/')[2]}..{path.split('/')[-1][:20]}", (r.status_code, r.text[:80]))
P("founder asks beta org header", call("GET", "/api/projects", "founder", beta).status_code)
P("unknown subject", call("GET", "/api/projects", "stranger").status_code)
P("onboarding create org", call("GET", "/api/me", "stranger").status_code)
P("org list beta has acme projects?", A['project'] in call("GET", "/api/projects", "bfounder", beta).text)
# Invitations
inv = call("POST", "/api/organization/invitations", "founder", acme, json={"email": "Dana@x.com", "role": "admin"}).json()
P("member invites", call("POST", "/api/organization/invitations", "member1", acme, json={"email": "e@x.com"}).status_code)
P("admin invites owner", call("POST", "/api/organization/invitations", "admin1", acme, json={"email": "o@x.com", "role": "owner"}).status_code)
P("bad role", call("POST", "/api/organization/invitations", "founder", acme, json={"email": "q@x.com", "role": "god"}).status_code)
P("bad email", call("POST", "/api/organization/invitations", "founder", acme, json={"email": "nope"}).status_code)
P("wrong email accept", call("POST", "/api/invitations/accept", "eve", email="eve@x.com", json={"token": inv["token"]}).status_code)
P("no email accept (require_email default?)", (settings.perfagent_invitations_require_email, call("POST", "/api/invitations/accept", "eve2", json={"token": inv["token"]}).status_code))
P("correct accept (case)", call("POST", "/api/invitations/accept", "dana", email="DANA@x.com", json={"token": inv["token"]}).status_code)
P("reuse", call("POST", "/api/invitations/accept", "dana2", email="dana@x.com", json={"token": inv["token"]}).status_code)
P("dup email header", call("GET", "/api/me", "dana", headers=[]).status_code)
r = client.get("/api/me", headers=[("X-PerfAgent-Gateway-Secret", GW), ("X-PerfAgent-Subject", "dana"), ("X-PerfAgent-Assurance", "mfa"), ("X-PerfAgent-Email", "a@x.com"), ("X-PerfAgent-Email", "b@x.com")])
P("two emails", r.status_code)
inv2 = call("POST", "/api/organization/invitations", "founder", acme, json={"email": "exp@x.com", "role": "member"}).json()
with unscoped(), get_session() as s:
    row = s.get(m.InvitationRow, inv2["id"]); row.expires_at = row.expires_at - timedelta(days=30); s.commit()
P("expired accept", call("POST", "/api/invitations/accept", "exp", email="exp@x.com", json={"token": inv2["token"]}).status_code)
# beta admin revokes acme invitation
inv3 = call("POST", "/api/organization/invitations", "founder", acme, json={"email": "r@x.com"}).json()
P("other org revokes invitation", call("DELETE", f"/api/organization/invitations/{inv3['id']}", "bfounder", beta).status_code)
# Role changes
mem = call("GET", "/api/organization/members", "founder", acme).json()
P("members keys", list(mem.keys()) if isinstance(mem, dict) else type(mem))
items = mem.get("members", mem) if isinstance(mem, dict) else mem
fid = next(x for x in items if x.get("role") == "owner")
uid_admin = next(x for x in items if x.get("role") == "admin")
P("admin demotes owner", call("PATCH", f"/api/organization/members/{fid['user_id'] if 'user_id' in fid else fid['id']}", "admin1", acme, json={"role": "viewer"}).status_code)
P("admin self-promote owner", call("PATCH", f"/api/organization/members/{uid_admin.get('user_id', uid_admin.get('id'))}", "admin1", acme, json={"role": "owner"}).status_code)
P("owner demote last owner", call("PATCH", f"/api/organization/members/{fid.get('user_id', fid.get('id'))}", "founder", acme, json={"role": "admin"}).status_code)
P("beta owner changes acme member", call("PATCH", f"/api/organization/members/{uid_admin.get('user_id', uid_admin.get('id'))}", "bfounder", beta, json={"role": "viewer"}).status_code)
A = seed_run(acme)
with organization(acme), get_session() as s:
    p = s.get(m.ProjectRow, A["project"]); st = json.loads(p.settings_json or "{}"); st["apm"] = {"api_key": "SECRET-APM-123", "token": "SECRET-TOK-456"}; p.settings_json = json.dumps(st); s.commit()
call("POST", f"/api/projects/{A['project']}/share-links", "founder", acme, json={"kind": "run", "run_id": A["run"]})
ex = call("GET", "/api/organization/export", "founder", acme)
P("export status", ex.status_code)
P("export leaks secrets", [k for k in ("SECRET-APM-123", "SECRET-TOK-456") if k in ex.text])
P("export tables", list(ex.json()["tables"].keys())[:60] if ex.status_code == 200 else None)
P("export has share html", '"html"' in ex.text and "share_links" in ex.text)
P("export beta rows leak", B["project"] in ex.text)
# org deletion
P("admin deletes org", call("DELETE", "/api/organization", "admin1", acme).status_code)
r = call("DELETE", "/api/organization", "founder", acme); P("owner deletes org (no body)", (r.status_code, r.text[:150]))
P("after scheduled: list projects", call("GET", "/api/projects", "member1", acme).status_code)
P("after scheduled: create share", call("POST", f"/api/projects/{A['project']}/share-links", "founder", acme, json={"kind": "run", "run_id": A["run"]}).status_code)
P("cancel by admin", call("POST", "/api/organization/deletion/cancel", "admin1", acme).status_code)
P("cancel by owner", call("POST", "/api/organization/deletion/cancel", "founder", acme).status_code)
# Websocket hosted
try:
    with client.websocket_connect("/ws/runs/x") as ws:
        P("ws", "connected!")
except Exception as e:
    P("ws hosted no headers", type(e).__name__ + str(e)[:80])
