import json, os, sys, time, urllib.request, urllib.error, uuid
BASE = os.environ.get("QA_BASE", "http://127.0.0.1:8091")
# Outputs go outside the repo: QA_OUT/area-g/gen (scripts), zips (exports), fixtures (generated inputs and replies).
OUT = os.path.join(os.environ.get("QA_OUT", "/tmp/perfagent-qa/out"), "area-g", "gen")
os.makedirs(OUT, exist_ok=True)
os.makedirs(OUT.replace("/gen", "/zips"), exist_ok=True)
os.makedirs(OUT.replace("/gen", "/fixtures"), exist_ok=True)
PID = os.environ.get("QA_PROJECT", "")

def api(method, path, body=None, raw=False, files=None, ctype=None, data=None):
    headers = {}
    payload = None
    if files is not None:
        boundary = "----qa" + uuid.uuid4().hex
        parts = []
        for name, (fname, content, ct) in files.items():
            if isinstance(content, str):
                content = content.encode()
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="{fname}"\r\nContent-Type: {ct}\r\n\r\n'.encode() + content + b"\r\n")
        for k, v in (data or {}).items():
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
        payload = b"".join(parts) + f"--{boundary}--\r\n".encode()
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    elif body is not None:
        payload = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    for attempt in range(2):
        req = urllib.request.Request(BASE + path, data=payload, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                content = r.read()
                status, hdrs = r.status, dict(r.headers)
        except urllib.error.HTTPError as e:
            content = e.read(); status, hdrs = e.code, dict(e.headers)
        if status == 500 and b"locked" in content and attempt == 0:
            time.sleep(2); continue
        break
    if raw:
        return status, content, hdrs
    try:
        return status, json.loads(content)
    except Exception:
        return status, content.decode(errors="replace")
