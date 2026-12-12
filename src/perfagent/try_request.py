"""Try one request from Describe: send it once, after the tester confirms, and show both sides.

Used by Quick start (a request's panel) and the Manual form (each request row). The request
goes to the site address the tester gave, exactly once, with no redirects, proxies or
retries, and a 10-second limit. DELETE is never sent from here; Verify sends it in the test.

What comes back is safe to show and to hand to the AI for check suggestions:
- the request as sent, with secret headers, query values and body fields hidden;
- the start of the reply (8 KB), with data-file values, secret fields and personal data
  hidden (the same masking as Verify's failed replies);
- the reply's JSON fields, for one-click checks.
Nothing is saved.
"""

from __future__ import annotations

import json
import time
from typing import Literal
from urllib.parse import urlencode, urlsplit

import httpx
from pydantic import BaseModel, Field, field_validator

from perfagent.guardrails.redaction import is_secret_key, redact_value
from perfagent.planner.sample_request import _fields
from perfagent.request_data import resolve, resolve_text, unresolved_tokens
from perfagent.verify_reply import HIDDEN, hidden_values, mask_reply

SHOWN_REPLY = 8 * 1024
MAX_READ = 256 * 1024
TIMEOUT = 10.0


class TryRequestBody(BaseModel):
    target: str = Field(min_length=8, max_length=500)
    method: Literal["GET", "POST", "PUT", "PATCH", "HEAD", "OPTIONS"]
    path: str = Field(min_length=1, max_length=2000)
    query: dict[str, str] = Field(default_factory=dict, max_length=50)
    headers: dict[str, str] = Field(default_factory=dict, max_length=50)
    body: dict | list | None = None
    # One example row of the test's data file, for ${column} values. Its values are hidden
    # in what comes back.
    data_row: dict[str, str] | None = None
    confirmed: bool = False

    @field_validator("target")
    @classmethod
    def _site(cls, value: str) -> str:
        parts = urlsplit(value.strip())
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise ValueError("Enter the site address, starting with http:// or https://.")
        if parts.username or parts.password or parts.query or parts.fragment:
            raise ValueError("Use a site address without a user name, password, query or fragment.")
        return value.strip().rstrip("/")

    @field_validator("path")
    @classmethod
    def _path(cls, value: str) -> str:
        value = value.strip()
        if not value.startswith("/") or value.startswith("//") or "://" in value:
            raise ValueError("Enter a path that starts with /, for example /products.")
        return value


def _shown_headers(headers: dict[str, str], hidden: list[str]) -> dict[str, str]:
    shown = {}
    for name, value in headers.items():
        secret = is_secret_key(name) or name.lower() in ("authorization", "cookie", "proxy-authorization")
        shown[name] = HIDDEN if secret or value in hidden else value
    return shown


def _shown_body(body, hidden: list[str]):
    if body is None:
        return None
    text = json.dumps(body, ensure_ascii=False)
    for value in hidden:
        text = text.replace(json.dumps(value)[1:-1], HIDDEN)
    return redact_value(json.loads(text), {}, {})


def try_request(request: TryRequestBody) -> dict:
    """Send the request once and return both sides, masked. Raises ValueError for a refusal."""
    if not request.confirmed:
        raise ValueError("Confirm before sending one request to the site.")
    row = request.data_row or None
    path = resolve_text(request.path, row)
    query = {key: str(resolve_text(value, row)) for key, value in request.query.items()}
    headers = {key: str(resolve_text(value, row)) for key, value in request.headers.items()}
    body = resolve(request.body, row) if request.method in ("POST", "PUT", "PATCH") else None
    unresolved = sorted(
        set(unresolved_tokens(path) + unresolved_tokens(json.dumps(query)) + unresolved_tokens(json.dumps(headers)))
        | set(unresolved_tokens(body) if body is not None else [])
    )
    hidden = hidden_values([row] if row else [], [])
    url = request.target + str(path)
    started = time.monotonic()
    content = bytearray()
    truncated = False
    with httpx.Client(timeout=TIMEOUT, follow_redirects=False, trust_env=False) as client:
        with client.stream(
            request.method,
            url,
            params=query or None,
            headers={**headers, "Accept-Encoding": "identity"},
            **({"json": body} if body is not None else {}),
        ) as response:
            status = response.status_code
            content_type = response.headers.get("content-type", "")
            location = response.headers.get("location", "")
            for chunk in response.iter_raw():
                content.extend(chunk)
                if len(content) > MAX_READ:
                    truncated = True
                    break
    elapsed = round((time.monotonic() - started) * 1000)
    text = bytes(content[:MAX_READ]).decode("utf-8", errors="replace")
    reply = mask_reply({"type": content_type, "body": text, "size": len(content)}, hidden, SHOWN_REPLY)
    fields: list[str] = []
    if "json" in content_type.lower() and not truncated:
        try:
            fields = _fields(json.loads(text))
        except (ValueError, RecursionError):
            fields = []
    shown_query = {key: (HIDDEN if is_secret_key(key) or value in hidden else value) for key, value in query.items()}
    return {
        "status": status,
        "elapsed_ms": elapsed,
        "request": {
            "method": request.method,
            "url": request.target + str(path) + (("?" + urlencode(shown_query)) if shown_query else ""),
            "headers": _shown_headers(headers, hidden),
            "body": _shown_body(body, hidden),
        },
        "response": {
            **reply,
            "truncated": reply["truncated"] or truncated,
            "redirect": location[:300] if 300 <= status < 400 else "",
        },
        "fields": fields,
        "unresolved": unresolved,
    }


__all__ = ["TryRequestBody", "try_request"]
