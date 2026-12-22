import sys
sys.path.insert(0, ".")
from harness import setup, new_org
call, client, settings, GW = setup(6)
acme = new_org(call, "acme")
for u in ["https://169.254.169.254/", "https://[::ffff:169.254.169.254]/", "https://127.0.0.1:8091/", "https://localhost/", "https://localhost./", "https://0x7f000001/", "https://2130706433/", "https://127.1/", "https://0.0.0.0/", "https://[::1]/", "https://10.0.0.1/", "https://[fd00::1]/", "https://[::]/", "https://100.64.0.1/", "https://foo.localhost/"]:
    r = call("POST", "/api/organization/targets", "founder", acme, json={"url": u})
    tid = r.json().get("id") if r.status_code == 200 else None
    v = call("POST", f"/api/organization/targets/{tid}/verify", "founder", acme).text[:110] if tid else "-"
    print(f"target {u:40} add={r.status_code} {r.text[:90]!r} verify={v}")
for p, body in [("/api/describe/try-request", {"target": "http://169.254.169.254", "method": "GET", "path": "/", "confirmed": True}),
                ("/api/explore", {"target_base_url": "http://169.254.169.254", "endpoints": []}),
                ("/api/request-preview", {"load_model": {}}), ("/api/preflight", {}), ("/api/git/scan", {"url": "http://169.254.169.254/x.git"}),
                ("/api/jenkins/status", {"jenkins_url": "http://169.254.169.254"})]:
    r = call("POST", p, "founder", acme, json=body); print("hosted", p, r.status_code, r.text[:90])
