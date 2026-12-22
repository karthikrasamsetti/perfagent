import sys, json, re
sys.path.insert(0, ".")
from pydantic import SecretStr
SENT = {"anthropic_api_key": "sk-ant-QAESENTINEL1", "openai_api_key": "sk-QAESENTINEL2", "admin_api_token": "QAE-ADMIN-SENTINEL-3",
        "perfagent_github_token": "ghp_QAESENTINEL4", "perfagent_prometheus_token": "QAE-PROM-5"}
from harness import setup, new_org, join, seed_run
call, client, settings, GW = setup(4, **{k: SecretStr(v) for k, v in SENT.items()}, llm_provider="anthropic")
def P(k, v): print(k, "=>", v)
acme = new_org(call, "acme"); A = seed_run(acme)
spec = client.get("/openapi.json", headers={"X-PerfAgent-Gateway-Secret": GW, "X-PerfAgent-Subject": "founder", "X-PerfAgent-Assurance": "mfa"}).json()
hits = []; fives = []; n = 0
for path, ops in spec["paths"].items():
    if "get" not in ops: continue
    url = path.replace("{project_id}", A["project"]).replace("{plan_id}", A["plan"]).replace("{run_id}", A["run"]).replace("{result_id}", A["run"])
    url = re.sub(r"\{[^}]+\}", "nonexistent", url)
    for org in (acme, None):
        r = call("GET", url, "founder", org); n += 1
        body = r.text + json.dumps(dict(r.headers))
        for k, v in list(SENT.items()) + [("gateway", GW)]:
            if v in body: hits.append((url, k))
        if r.status_code >= 500: fives.append((url, org, r.status_code, r.text[:150]))
P("GET routes probed", n); P("secret hits", hits); P("5xx", fives)
# admin token route
for hv in ["QAE-ADMIN-SENTINEL-3", "wrong", "é", "ÿ" * 3]:
    try:
        r = call("GET", "/api/admin/dashboard", "founder", acme, headers={"X-PerfAgent-Admin": hv.encode("latin-1").decode("latin-1")})
        P(f"admin dashboard hdr={hv!r}", (r.status_code, r.text[:100]))
    except Exception as e: P("admin exc", e)
