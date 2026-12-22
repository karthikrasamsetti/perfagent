import sys
sys.path.insert(0, ".")
from pydantic import SecretStr
from harness import setup
call, client, settings, GW = setup(5, perfagent_access_mode="local", admin_api_token=SecretStr("QAE-ADMIN-TOKEN-xyz"), perfagent_allowed_hosts=["testserver"])
for hv in [b"QAE-ADMIN-TOKEN-xyz", b"wrong", b"\xe9", b"\xc3\xa9"]:
    r = client.get("/api/admin/dashboard", headers=[(b"X-PerfAgent-Admin", hv)])
    print("admin", hv, r.status_code, r.text[:120])
