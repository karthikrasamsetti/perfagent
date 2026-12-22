import json, os, time, httpx, re, sys
B = os.environ.get("QA_BASE", "http://127.0.0.1:8091")
_out = os.path.join(os.environ.get("QA_OUT", "/tmp/perfagent-qa/out"), "area-e")
os.makedirs(_out, exist_ok=True)
os.chdir(_out)  # outputs go outside the repo
spec = httpx.get(B + "/openapi.json", timeout=30).json()
SKIP = {("DELETE","/api/integrations"),("DELETE","/api/ai-cache"),("POST","/api/sample-project"),("PUT","/api/ai-prices"),
        ("POST","/api/notifications/seen"),("POST","/api/ai-settings/test")}
def resolve(ref):
    node = spec
    for part in ref.lstrip("#/").split("/"): node = node[part]
    return node
def wrong(schema, depth=0):
    if "$ref" in schema: schema = resolve(schema["$ref"])
    if depth > 3: return None
    t = schema.get("type")
    if t == "object" or "properties" in schema:
        return {k: wrong_val(v) for k, v in schema.get("properties", {}).items()}
    return 12345
def wrong_val(s):
    if "$ref" in s: s = resolve(s["$ref"])
    t = s.get("type")
    if t == "string": return {"nested": [1]}
    if t in ("integer", "number"): return "not-a-number"
    if t == "boolean": return "maybe"
    if t == "array": return "not-an-array"
    if t == "object": return ["x"]
    return [[{}]]
c = httpx.Client(timeout=30)
fails = []; results = []
def go(m, url, **kw):
    try:
        r = c.request(m, B + url, **kw)
    except Exception as e:
        results.append((m, url, "EXC", str(e)[:80])); return None
    if r.status_code == 429:
        time.sleep(int(r.headers.get("retry-after", "5")) + 1); return go(m, url, **kw)
    results.append((m, url, r.status_code, r.text[:160]))
    if r.status_code >= 500: fails.append((m, url, kw.get("content", kw.get("json", ""))[:200] if isinstance(kw.get("content", kw.get("json", "")), str) else json.dumps(kw.get("json"))[:200], r.status_code, r.text[:300]))
    return r
for path, ops in spec["paths"].items():
    url = re.sub(r"\{[^}]+\}", "qa-e-nonexistent-0000", path)
    for m, op in ops.items():
        M = m.upper()
        if (M, path) in SKIP or not path.startswith("/api/"): continue
        q = {p["name"]: "abc%%'\"<x>" if p.get("schema",{}).get("type") in ("integer","number","boolean") else "" for p in op.get("parameters", []) if p["in"] == "query"}
        if M == "GET":
            go(M, url);
            if q: go(M, url, params=q)
            continue
        rb = op.get("requestBody", {}).get("content", {})
        go(M, url)
        if "application/json" in rb:
            go(M, url, json={})
            go(M, url, json=wrong(rb["application/json"]["schema"]))
            go(M, url, content='{"a":', headers={"content-type": "application/json"})
            go(M, url, json=[1, "x"])
        elif "multipart/form-data" in rb:
            go(M, url, files={"file": ("../../etc/passwd", b"\x00\xff junk", "application/octet-stream")})
        time.sleep(0.35)
json.dump({"fails": fails, "results": results}, open("fuzz_out.json", "w"), indent=1)
print("requests", len(results), "5xx", len(fails))
for f in fails: print(f)
