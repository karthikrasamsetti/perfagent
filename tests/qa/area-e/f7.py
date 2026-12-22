import sys, json, hashlib, logging, io
sys.path.insert(0, ".")
from harness import setup, new_org, join, seed_run
call, client, settings, GW = setup(1)
from perfagent.db import get_session
from perfagent.db import models as m
from perfagent.tenancy import unscoped, organization
from sqlalchemy import select
out = {}
def P(k, v): out[k] = v; print(k, "=>", v)

# Gateway checks
P("no headers /api/projects", client.get("/api/projects").status_code)
P("wrong secret", client.get("/api/projects", headers={"X-PerfAgent-Gateway-Secret": "x"*40, "X-PerfAgent-Subject": "founder", "X-PerfAgent-Assurance": "mfa"}).status_code)
P("non-mfa", client.get("/api/projects", headers={"X-PerfAgent-Gateway-Secret": GW, "X-PerfAgent-Subject": "founder", "X-PerfAgent-Assurance": "pwd"}).status_code)
P("dup subject header", client.get("/api/projects", headers=[("X-PerfAgent-Gateway-Secret", GW), ("X-PerfAgent-Subject", "founder"), ("X-PerfAgent-Subject", "x"), ("X-PerfAgent-Assurance", "mfa")]).status_code)
P("founder ok", call("GET", "/api/projects", "founder").status_code)
P("websocket hosted", "skipped")

acme = new_org(call, "acme"); beta = new_org(call, "betaco")
join(call, acme, "v@x.com", "viewer", "viewer1")
join(call, acme, "mm@x.com", "member", "member1")
join(call, beta, "b@x.com", "owner", "bowner")

xss = '<script>alert(1)</script><img src=x onerror=alert(2)>"\'</title>'
branding = {"report_branding": {"company_name": xss, "client_name": xss, "footer": xss, "accent": "red;}</style><script>alert(3)</script>"}}
ids = seed_run(acme, project_name=xss, release=xss, environment="prod", settings_json=branding)
idsB = seed_run(beta)

# create as viewer / member / founder
r = call("POST", f"/api/projects/{ids['project']}/share-links", "viewer1", acme, json={"kind": "run", "run_id": ids["run"]})
P("viewer create", (r.status_code, r.text[:120]))
r = call("POST", f"/api/projects/{ids['project']}/share-links", "member1", acme, json={"kind": "run", "run_id": ids["run"], "client_name": xss[:80], "expires_days": 7})
P("member create", (r.status_code, r.text[:200]))
link = r.json(); token = link["path"].split("/")[-1]
with unscoped(), get_session() as s:
    row = s.scalars(select(m.ShareLinkRow)).one()
    P("hash stored only", row.token_hash == hashlib.sha256(token.encode()).hexdigest() and token not in str([getattr(row, c.key) for c in m.ShareLinkRow.__table__.columns]))
    P("row org", row.org_id)
# list: token not in list
lst = call("GET", f"/api/projects/{ids['project']}/share-links", "viewer1", acme)
P("viewer list", (lst.status_code, token in lst.text, "path" in lst.text))
# open
pg = client.get(link["path"])
P("open status", pg.status_code)
P("open headers", {k: pg.headers.get(k) for k in ["content-security-policy","cache-control","x-robots-tag","referrer-policy","x-frame-options","x-content-type-options","cross-origin-opener-policy","permissions-policy"]})
html = pg.text
open("share_page.html", "w").write(html)
P("raw <script>alert in page", "<script>alert" in html)
P("onerror= raw", "<img src=x onerror" in html)
P("ids in page", [k for k in ("project","plan","run") if ids[k] in html])
P("org id in page", acme in html)
import re
P("title", re.findall(r"<title>(.*?)</title>", html))
P("script tags", re.findall(r"<script[^>]*>", html))
# HEAD
h = client.head(link["path"]); P("HEAD", (h.status_code, len(h.content)))
# uniform 404 bytes
bad = client.get("/share/" + "A"*43)
base = (bad.status_code, bad.content, sorted((k,v) for k,v in bad.headers.items() if k not in ("date","content-length")))
def same(resp): return (resp.status_code, resp.content, sorted((k,v) for k,v in resp.headers.items() if k not in ("date","content-length"))) == base
paths = {
 "42": "/share/" + token[:42], "44": "/share/" + token + "A", "trail": link["path"] + "/x", "slash": link["path"] + "/",
 "enc slash": "/share/" + token[:20] + "%2F" + token[23:], "case": "/share/" + token.swapcase(), "query": link["path"] + "?a=1",
 "dotdot": "/share/../api/projects", "enc dotdot": "/share/%2e%2e/api/projects", "double slash": "//share/" + token,
}
for k, p in paths.items():
    rr = client.get(p)
    P("path " + k, (rr.status_code, same(rr), rr.text[:60].replace("\n"," ")))
P("POST share", client.post(link["path"]).status_code)
P("OPTIONS share", client.options(link["path"]).status_code)
# cross-org list/revoke
P("org B list A's project", call("GET", f"/api/projects/{ids['project']}/share-links", "bowner", beta).status_code)
P("org B revoke A link", call("DELETE", f"/api/projects/{ids['project']}/share-links/{link['id']}", "bowner", beta).status_code)
P("org B revoke via own project id", call("DELETE", f"/api/projects/{idsB['project']}/share-links/{link['id']}", "bowner", beta).status_code)
P("org B header org=acme", call("GET", f"/api/projects/{ids['project']}/share-links", "bowner", acme).status_code)
P("viewer revoke", call("DELETE", f"/api/projects/{ids['project']}/share-links/{link['id']}", "viewer1", acme).status_code)
# expiry validations
for d in (0, 91, -1, "7", 7.5, None, True):
    rr = call("POST", f"/api/projects/{ids['project']}/share-links", "founder", acme, json={"kind": "run", "run_id": ids["run"], "expires_days": d})
    P(f"expires {d!r}", (rr.status_code, rr.text[:100]))
for body in ({"kind": "x"}, {"kind": "run"}, {"kind": "run", "run_id": "nope"}, {"kind": "run", "run_id": idsB["run"]}, {"kind": "releases"}, {"kind": "releases", "environment": " "}, {"kind": "run", "run_id": ids["run"], "client_name": "a"*81}, [], "x"):
    rr = call("POST", f"/api/projects/{ids['project']}/share-links", "founder", acme, json=body)
    P(f"create body {str(body)[:40]}", (rr.status_code, rr.text[:110]))
P("create on unknown project", call("POST", "/api/projects/nope/share-links", "founder", acme, json={"kind":"releases","environment":"prod"}).status_code)
# releases kind with XSS env
rr = call("POST", f"/api/projects/{ids['project']}/share-links", "founder", acme, json={"kind": "releases", "environment": xss[:100], "client_name": xss[:80]})
P("releases create", (rr.status_code, rr.text[:120]))
if rr.status_code == 200:
    rp = client.get(rr.json()["path"]); open("share_releases.html","w").write(rp.text)
    P("releases xss raw", ("<script>alert" in rp.text, "<img src=x onerror" in rp.text))
    P("releases ids", [k for k in ("project","plan","run") if ids[k] in rp.text])
# sharing off switch
P("member set sharing", call("PUT", "/api/organization/sharing", "member1", acme, json={"enabled": False}).status_code)
P("owner set sharing off", call("PUT", "/api/organization/sharing", "founder", acme, json={"enabled": False}).status_code)
rr = client.get(link["path"]); P("open while off uniform", same(rr))
P("create while off", call("POST", f"/api/projects/{ids['project']}/share-links", "founder", acme, json={"kind": "run", "run_id": ids["run"]}).status_code)
call("PUT", "/api/organization/sharing", "founder", acme, json={"enabled": True})
P("open after on", client.get(link["path"]).status_code)
# revoke
P("member revoke", call("DELETE", f"/api/projects/{ids['project']}/share-links/{link['id']}", "member1", acme).status_code)
P("open revoked uniform", same(client.get(link["path"])))
# project delete kills link
l2 = call("POST", f"/api/projects/{ids['project']}/share-links", "founder", acme, json={"kind": "run", "run_id": ids["run"]}).json()
P("l2 open", client.get(l2["path"]).status_code)
dr = call("DELETE", f"/api/projects/{ids['project']}", "founder", acme); P("project delete", (dr.status_code, dr.text[:100]))
P("open after project delete uniform", same(client.get(l2["path"])))
with unscoped(), get_session() as s:
    P("links left after delete", s.scalar(select(__import__('sqlalchemy').func.count()).select_from(m.ShareLinkRow)))
# org deletion
l3 = call("POST", f"/api/projects/{idsB['project']}/share-links", "bowner", beta, json={"kind": "run", "run_id": idsB["run"]}).json()
P("l3 open", client.get(l3["path"]).status_code)
od = call("DELETE", "/api/organization", "bowner", beta, json={"confirm": "betaco"}); P("org delete", (od.status_code, od.text[:200]))
P("open after org deletion scheduled uniform", same(client.get(l3["path"])))
json.dump(out, open("f7_out.json", "w"), indent=1, default=str)
