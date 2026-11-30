"""Pre-flight check — fire ONE request per endpoint and report the status.

Before a full load run, this sends a single request to each endpoint (with the
configured headers and a sample data row if present) and reports the HTTP status.
It catches "this data/auth produces errors" before you waste a full run — answering
"will we get valid responses?".

Deterministic, no LLM. Uses httpx with a short timeout. Never generates load — it is
exactly one request per endpoint.
"""

from __future__ import annotations

import json

import httpx

from perfagent.contracts.load_model import LoadModel
from perfagent.request_data import resolve, resolve_text


def _fill_placeholders(text: str, row: dict | None) -> str:
    """Fill ${...} in a path: data-row values and sample generated values.

    Values only known during a run (captured from an earlier response) stay as-is.
    """
    return str(resolve_text(text, row))


def _fill_body(body: dict | None, row: dict | None) -> dict | None:
    """Fill ${...} in a body the same way, so the request looks like a real one
    (a literal "${uuid}" would make many APIs reject it)."""
    if not body:
        return body
    return resolve(body, row)


def preflight(model: LoadModel, sample_row: dict | None = None,
              timeout: float = 5.0) -> dict:
    """Send one request per unique endpoint. Returns a summary with per-endpoint status."""
    base = model.target_base_url.rstrip("/")
    headers = dict(getattr(model, "headers", {}) or {})

    # collect unique (method, path) pairs across all scenarios/steps
    seen = set()
    endpoints = []
    for sc in model.scenarios:
        for st in sc.steps:
            key = (st.method.value, st.path)
            if key in seen:
                continue
            seen.add(key)
            endpoints.append(st)

    results = []
    ok_count = 0
    with httpx.Client(timeout=timeout, follow_redirects=False) as client:
        for st in endpoints:
            method = st.method.value
            path = _fill_placeholders(st.path, sample_row)
            url = base + path
            body = _fill_body(st.body, sample_row)
            req_headers = {**headers, **(_fill_body(st.headers, sample_row) or {})}
            if st.query_params:
                url = str(httpx.URL(url).copy_merge_params(_fill_body(st.query_params, sample_row)))
            try:
                if method in ("GET", "HEAD", "OPTIONS", "DELETE"):
                    resp = client.request(method, url, headers=req_headers)
                elif st.body_format == "form":
                    resp = client.request(method, url, headers=req_headers, data=body or {})
                else:
                    req_headers.setdefault("Content-Type", "application/json")
                    resp = client.request(method, url, headers=req_headers,
                                          content=json.dumps(body or {}))
                status = resp.status_code
                ok = 200 <= status < 300
                results.append({
                    "method": method, "path": st.path, "status": status,
                    "ok": ok, "error": "Redirect returned; use the final endpoint URL."
                    if resp.has_redirect_location else "",
                })
                if ok:
                    ok_count += 1
            except Exception as e:  # noqa: BLE001
                results.append({
                    "method": method, "path": st.path, "status": None,
                    "ok": False, "error": f"Request failed ({type(e).__name__}).",
                })

    total = len(results)
    return {
        "total": total,
        "ok": ok_count,
        "failed": total - ok_count,
        "all_ok": ok_count == total and total > 0,
        "results": results,
    }
