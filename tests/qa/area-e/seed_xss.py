import httpx, json, os
B = os.environ.get("QA_BASE", "http://127.0.0.1:8091")
_out = os.path.join(os.environ.get("QA_OUT", "/tmp/perfagent-qa/out"), "area-e")
os.makedirs(_out, exist_ok=True)
os.chdir(_out)  # outputs go outside the repo

X = lambda tag: f'QA-E {tag}<i class="qaexss">{tag}</i><img src=x onerror="window.qaexss=1">"\'><script>window.qaexss2=1</script>'
c = httpx.Client(base_url=B, timeout=30)
p = c.post("/api/projects", json={"name": X("proj")[:120], "description": X("desc"), "environment": X("env")[:60]})
print("project", p.status_code, p.text[:200])
pid = p.json().get("project_id") or p.json().get("id")
br = c.put(f"/api/projects/{pid}/report-branding", json={"company_name": X("company")[:100], "client_name": X("client")[:100], "footer": X("footer")[:200], "accent_color": "#123456\"><i class=qaexss>accent</i>", "prepared_by": X("by")[:100]})
print("branding", br.status_code, br.text[:300])
SUMMARY = {"metrics": {"http_reqs": {"values": {"count": 400, "rate": 20}}, "iterations": {"values": {"count": 200, "rate": 10}},
  "http_req_duration": {"values": {"avg": 40, "p(95)": 80}, "thresholds": {"p(95)<100": {"ok": True}}}, "http_req_failed": {"values": {"rate": 0.01}}}}
runs = []
for i, rel in enumerate(["v1" + X("rel1")[:80], "v2" + X("rel2")[:80]]):
    S = json.loads(json.dumps(SUMMARY)); S["metrics"]["http_reqs"]["values"]["count"] = 400 + i
    r = c.post(f"/api/projects/{pid}/imported-results", data={"test_name": X("test")[:100], "target": "https://shop.example.com", "environment": "qa", "release": rel, "pipeline_url": "javascript:window.qaexss3=1//"},
               files={"file": ("summary.json", json.dumps(S), "application/json")})
    print("import", r.status_code, r.text[:300]); runs.append(r.json())
json.dump({"project": pid, "runs": runs}, open("seed_xss.json", "w"))
