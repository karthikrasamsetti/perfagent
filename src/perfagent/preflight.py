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


def _file_bytes(part) -> bytes:
    import base64

    return base64.b64decode(part.content) if part.encoding == "base64" else part.content.encode()


def _websocket_handshake(base: str, step, headers: dict, sample_row: dict | None, timeout: float) -> dict:
    """Open and close one WebSocket connection, sending nothing."""
    url = "ws" + base.removeprefix("http") + _fill_placeholders(step.path, sample_row)
    result = {"method": "WS", "path": step.path, "step": step.name, "status": None, "ok": False, "error": ""}
    try:
        from websockets.exceptions import InvalidStatus
        from websockets.sync.client import connect
    except ImportError:
        result["error"] = "WebSocket check unavailable on this computer; the run will try it."
        return result
    step_headers = {**headers, **(_fill_body(step.headers, sample_row) or {})}
    try:
        with connect(url, open_timeout=timeout, additional_headers=step_headers or None, max_size=2**16):
            result.update(status=101, ok=True)
    except InvalidStatus as exc:
        status = exc.response.status_code
        result["status"] = status
        result["error"] = (
            "Redirect returned; use the final WebSocket path."
            if 300 <= status < 400
            else f"The server answered {status} instead of opening a WebSocket."
        )
    except Exception as exc:  # noqa: BLE001
        result["error"] = f"WebSocket connection failed ({type(exc).__name__})."
    return result


def _grpc_port_probe(base: str, step, timeout: float) -> dict:
    """Open and close one TCP connection to the gRPC port; sends no call."""
    import socket
    from urllib.parse import urlsplit

    parts = urlsplit(base)
    port = step.grpc.port or parts.port or (443 if parts.scheme == "https" else 80)
    result = {"method": "gRPC", "path": step.path, "step": step.name, "status": None, "ok": False, "error": ""}
    try:
        with socket.create_connection((parts.hostname or "localhost", port), timeout=timeout):
            result["ok"] = True
    except OSError as exc:
        result["error"] = f"Nothing answered on port {port} ({type(exc).__name__}). Check the gRPC port."
    return result


def preflight(model: LoadModel, sample_row: dict | None = None, timeout: float = 5.0) -> dict:
    """Send one request per unique endpoint. Returns a summary with per-endpoint status."""
    base = model.target_base_url.rstrip("/")
    headers = dict(getattr(model, "headers", {}) or {})

    # collect unique (method, path) pairs across all scenarios/steps
    seen = set()
    endpoints = []
    for sc in model.scenarios:
        for st in sc.steps:
            key = (st.kind, st.method.value, st.path)
            if key in seen:
                continue
            seen.add(key)
            endpoints.append(st)

    results = []
    ok_count = 0
    with httpx.Client(timeout=timeout, follow_redirects=False) as client:
        for st in endpoints:
            if st.kind == "grpc":
                result = _grpc_port_probe(base, st, timeout)
                results.append(result)
                ok_count += int(bool(result["ok"]))
                continue
            if st.kind == "websocket":
                result = _websocket_handshake(base, st, headers, sample_row, timeout)
                results.append(result)
                ok_count += int(bool(result["ok"]))
                continue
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
                elif st.body_format == "raw":
                    req_headers.setdefault("Content-Type", st.content_type or "text/plain")
                    resp = client.request(
                        method, url, headers=req_headers, content=_fill_placeholders(st.raw_body, sample_row)
                    )
                elif st.body_format == "multipart":
                    req_headers = {k: v for k, v in req_headers.items() if k.lower() != "content-type"}
                    files = [(part.field, (part.filename, _file_bytes(part), part.content_type)) for part in st.files]
                    resp = client.request(
                        method,
                        url,
                        headers=req_headers,
                        data={k: str(v) for k, v in (body or {}).items()},
                        files=files or None,
                    )
                else:
                    req_headers.setdefault("Content-Type", "application/json")
                    resp = client.request(method, url, headers=req_headers, content=json.dumps(body or {}))
                status = resp.status_code
                ok = 200 <= status < 300
                results.append(
                    {
                        "method": method,
                        "path": st.path,
                        "status": status,
                        "ok": ok,
                        "error": "Redirect returned; use the final endpoint URL." if resp.has_redirect_location else "",
                    }
                )
                if ok:
                    ok_count += 1
            except Exception as e:  # noqa: BLE001
                results.append(
                    {
                        "method": method,
                        "path": st.path,
                        "status": None,
                        "ok": False,
                        "error": f"Request failed ({type(e).__name__}).",
                    }
                )

        for page in model.browser.pages if model.browser else []:
            # A page timed in the browser must answer with HTML, without a redirect.
            try:
                resp = client.get(base + page.path, headers={"Accept": "text/html"})
                html = resp.headers.get("content-type", "").lower().startswith("text/html")
                ok = 200 <= resp.status_code < 300 and html
                error = "" if ok else f"Page {page.name} did not return HTML."
                status = resp.status_code
            except Exception as e:  # noqa: BLE001
                ok, status, error = False, None, f"Page {page.name} could not be opened ({type(e).__name__})."
            results.append(
                {"method": "GET", "path": page.path, "page": page.name, "status": status, "ok": ok, "error": error}
            )
            ok_count += int(ok)

    total = len(results)
    return {
        "total": total,
        "ok": ok_count,
        "failed": total - ok_count,
        "all_ok": ok_count == total and total > 0,
        "results": results,
    }
