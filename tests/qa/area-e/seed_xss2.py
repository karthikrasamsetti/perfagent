import httpx, json, os
B = os.environ.get("QA_BASE", "http://127.0.0.1:8091")
_out = os.path.join(os.environ.get("QA_OUT", "/tmp/perfagent-qa/out"), "area-e")
os.makedirs(_out, exist_ok=True)
os.chdir(_out)  # outputs go outside the repo

X = lambda tag, n=80: (f'<i class="qaexss">{tag}</i><img src=x onerror="window.qaexss=1"><script>window.qaexss2=1</script>')[:n]
c = httpx.Client(base_url=B, timeout=30)
pid = json.load(open("seed_xss.json"))["project"]
# logo: svg with script
br = c.put(f"/api/projects/{pid}/report-branding", json={"company_name": X("company"), "client_name": X("client"), "footer": X("footer", 200), "prepared_by": X("by"), "accent": "#123456"})
print("branding", br.status_code, br.text[:300])
svg = b'<svg xmlns="http://www.w3.org/2000/svg" onload="window.qaexss4=1"><script>window.qaexss5=1</script><rect width="10" height="10"/></svg>'
for name, data, ct in [("logo.svg", svg, "image/svg+xml"), ("logo.png", svg, "image/png"), ("logo.html", b"<script>alert(1)</script>", "text/html")]:
    lr = c.post(f"/api/projects/{pid}/report-branding/logo", files={"file": (name, data, ct)})
    print("logo", name, lr.status_code, lr.text[:200])
SUMMARY = {"metrics": {"http_reqs": {"values": {"count": 400, "rate": 20}}, "iterations": {"values": {"count": 200, "rate": 10}},
  "http_req_duration": {"values": {"avg": 40, "p(95)": 80}, "thresholds": {"p(95)<100": {"ok": True}}}, "http_req_failed": {"values": {"rate": 0.01}}}}
runs = []
for i, rel in enumerate(["v1" + X("rel1", 60), "v2" + X("rel2", 60)]):
    S = json.loads(json.dumps(SUMMARY)); S["metrics"]["http_reqs"]["values"]["count"] = 400 + i
    r = c.post(f"/api/projects/{pid}/imported-results", data={"test_name": X("test"), "target": "https://shop.example.com", "environment": "qa" + X("env", 40), "release": rel},
               files={"file": ("summary.json", json.dumps(S), "application/json")})
    print("import", r.status_code, r.text[:300]); runs.append(r.json())
json.dump({"project": pid, "runs": runs}, open("seed_xss.json", "w"))
