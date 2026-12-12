"""Optional single-request evidence from the project's own site address."""

from __future__ import annotations

import json
import re
import time
from urllib.parse import urlsplit

import httpx

from perfagent.request_data import resolve

_MAX_RESPONSE = 16_384
_SAFE_SEGMENT = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_SENSITIVE_SEGMENT = re.compile(r"token|secret|passw|authoriz|cookie|credential|api.?key", re.I)


def _origin(url):
    parts = urlsplit(url)
    return parts.scheme, parts.hostname, parts.port or (443 if parts.scheme == "https" else 80)


def sample_request(inputs, request, rows, configured_target: str) -> dict:
    """Send once, without redirects, proxies, DNS, response values or credentials."""
    try:
        origin = _origin(inputs.target)
        if not origin[1] or origin != _origin(configured_target):
            raise ValueError
    except (ValueError, TypeError):
        raise ValueError(
            "A sample goes only to the project's site address. Use that address here, or change it in Project settings."
        ) from None

    endpoint = request.endpoints[0]
    body = resolve(endpoint.example_body, rows[0] if rows else None)
    started = time.monotonic()
    size = 0
    content = bytearray()
    truncated = False
    with httpx.Client(timeout=5, follow_redirects=False, trust_env=False) as client:
        kwargs = {"json": body} if inputs.method == "POST" else {}
        with client.stream(
            inputs.method,
            inputs.target.rstrip("/") + inputs.path,
            headers={**endpoint.headers, "Accept-Encoding": "identity"},
            **kwargs,
        ) as response:
            status = response.status_code
            if "json" in response.headers.get("content-type", "").lower() and (
                response.headers.get("content-encoding", "").lower() in ("", "identity")
            ):
                for chunk in response.iter_raw():
                    size += len(chunk)
                    if size > _MAX_RESPONSE or time.monotonic() - started > 5:
                        truncated = True
                        break
                    content.extend(chunk)
    fields: list[str] = []
    response_preview = None
    if content and not truncated:
        try:
            payload = json.loads(content)
            response_preview = _masked_structure(payload)
            if 200 <= status < 300:
                fields = _fields(payload)
        except (ValueError, RecursionError):
            pass
    return {
        "status": status,
        "elapsed_ms": round((time.monotonic() - started) * 1000),
        "request_preview": {
            "method": inputs.method,
            "path": inputs.path,
            "body": _masked_structure(body, include_sensitive_keys=True) if inputs.method == "POST" else None,
        },
        "response_preview": response_preview,
        "response_fields": fields,
        "response_truncated": truncated,
    }


def _masked_structure(body, *, include_sensitive_keys=False):
    """Return a compact structural preview. Scalar values never leave the server."""
    remaining = 120

    def visit(value, depth):
        nonlocal remaining
        remaining -= 1
        if depth >= 6:
            return "[nested values hidden]"
        if isinstance(value, dict):
            preview = {}
            for key, child in value.items():
                if remaining <= 0:
                    break
                if _SAFE_SEGMENT.fullmatch(key) and (include_sensitive_keys or not _SENSITIVE_SEGMENT.search(key)):
                    preview[key] = visit(child, depth + 1)
            return preview
        if isinstance(value, list):
            preview = []
            for child in value[:2]:
                if remaining <= 0:
                    break
                preview.append(visit(child, depth + 1))
            return preview
        return "[masked]"

    return visit(body, 0)


def _fields(body) -> list[str]:
    fields: list[str] = []
    pending = [(body, "", 0)]
    while pending and len(fields) < 30:
        value, path, depth = pending.pop()
        if depth > 6:
            continue
        if isinstance(value, dict):
            for key, item in list(value.items())[:30]:
                # Names only, never values: a secret-named leaf such as access_token is listed, so
                # "access_token exists" is one click, but nothing inside a secret-named object is.
                if not _SAFE_SEGMENT.fullmatch(key):
                    continue
                if _SENSITIVE_SEGMENT.search(key) and isinstance(item, dict | list):
                    continue
                pending.append((item, f"{path}.{key}" if path else key, depth + 1))
        elif isinstance(value, list) and value:
            pending.append((value[0], f"{path}.0" if path else "0", depth + 1))
        elif path and value is not None and len(path) <= 160:
            fields.append(path)
    return sorted(fields)
