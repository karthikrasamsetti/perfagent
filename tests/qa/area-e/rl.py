import sys, json, logging
sys.path.insert(0, ".")
from harness import setup, new_org, join, seed_run
call, client, settings, GW = setup(3)
def P(k, v): print(k, "=>", v)
from perfagent.api import share_links
acme = new_org(call, "acme")
A = seed_run(acme)
link = call("POST", f"/api/projects/{A['project']}/share-links", "founder", acme, json={"kind": "run", "run_id": A["run"]}).json()
codes = [client.get("/share/" + ("Z"*42) + chr(65 + i % 26)).status_code for i in range(31)]
P("31 random tokens from one address", codes[-3:])
r = client.get(link["path"]); P("valid link after address exhausted", (r.status_code, r.headers.get("retry-after"), r.headers.get("content-security-policy")))
P("HEAD while limited", client.head(link["path"]).status_code)
# different address
from fastapi.testclient import TestClient
import perfagent.api.app as app_module
c2 = TestClient(app_module.app, client=("10.0.0.9", 1234), raise_server_exceptions=False)
P("other address", c2.get(link["path"]).status_code)
# X-Forwarded-For spoof (no proxy headers in TestClient)
P("XFF spoof", client.get(link["path"], headers={"X-Forwarded-For": "1.2.3.4"}).status_code)
# Invitation accept brute force
codes = [call("POST", "/api/invitations/accept", "bruter", json={"token": "x"*30 + str(i)}) for i in range(12)]
P("invitation accept x12", [c.status_code for c in codes][-3:], ) if False else P("invitation accept x12", ([c.status_code for c in codes][-3:], codes[-1].headers.get("retry-after"), codes[-1].text[:100]))
# AI kind via /api/scripts/explain (ai 30)
codes = [call("POST", "/api/scripts/explain", "founder", acme, json={"script": "x"}).status_code for i in range(32)]
P("ai explain x32 last", codes[-3:])
# Log filter
f = share_links.HideShareTokens()
rec = logging.LogRecord("uvicorn.access", 20, "", 0, '%s - "%s %s HTTP/%s" %d', ("1.2.3.4:1", "GET", link["path"] + "?x=1", "1.1", 200), None)
f.filter(rec); P("access log message", rec.getMessage())
P("filter attached", [type(x).__name__ for x in logging.getLogger("uvicorn.access").filters])
# Token in app logs? capture all log records during open
seen = []
class H(logging.Handler):
    def emit(self, r):
        try: seen.append(r.getMessage())
        except Exception: seen.append(str(r.msg))
root = logging.getLogger(); h = H(); root.addHandler(h)
import structlog
tok = link["path"].split("/")[-1]
c3 = TestClient(app_module.app, client=("10.0.0.10", 1), raise_server_exceptions=False)
c3.get(link["path"])
P("token in non-httpx log records", [s[:120] for s in seen if tok in s and "HTTP Request" not in s])
# audit rows contain token?
from perfagent.db import get_session
from perfagent.db import models as m
from perfagent.tenancy import unscoped
from sqlalchemy import select
with unscoped(), get_session() as s:
    rows = s.scalars(select(m.AuditRow)).all() if hasattr(m, "AuditRow") else []
    P("audit rows w/ token", sum(1 for r in rows if tok in json.dumps({c.name: str(getattr(r, c.key)) for c in r.__table__.columns})))
    P("audit share rows orgs", sorted({(r.action, r.org_id) for r in rows if r.action.startswith("share")}))
