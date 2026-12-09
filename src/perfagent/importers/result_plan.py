"""Turn an imported result into a draft plan (GAPS: imported results to plans).

A result file from k6, JMeter, Gatling or Locust names its requests but rarely describes them.
A label that states a path ("GET /api/cart", "/login", "https://shop.test/api/cart?page=2")
becomes a request of the draft, weighted by how often it ran, with the success statuses the run
saw. Any other label ("Open home page", "request_1") is listed so the tester can add that
request in Review: nothing is guessed. The load starts at the throughput the run measured.
Nothing here calls AI.
"""

from __future__ import annotations

import re
from urllib.parse import parse_qsl, urlsplit

_METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS")
_LABEL = re.compile(r"^(?:(?P<method>[A-Za-z]+)\s+)?(?P<target>(?:https?://\S+)|/\S*)$")
MAX_ENDPOINTS = 30
MIN_SECONDS, MAX_SECONDS = 60, 3600


def parse_label(label: str) -> tuple[str, str, dict[str, str]] | None:
    """(method, path, query) when a label names a request, else None."""
    match = _LABEL.match((label or "").strip())
    if not match:
        return None
    method = (match.group("method") or "GET").upper()
    if method not in _METHODS:
        return None
    parts = urlsplit(match.group("target"))
    path = parts.path or "/"
    if not path.startswith("/") or any(ch in path for ch in "{}<> "):
        return None
    return method, path, dict(parse_qsl(parts.query, keep_blank_values=True))


def plan_request_from_result(payload: dict, test_name: str):
    """A PlanRequest for the imported run, plus the labels that could not become requests."""
    from perfagent.planner.spec import EndpointSpec, PlanRequest

    snapshot = payload.get("snapshot") or {}
    endpoints: dict[tuple[str, str], EndpointSpec] = {}
    unmatched: list[str] = []
    for entry in snapshot.get("per_endpoint") or []:
        label = str(entry.get("name") or "")
        parsed = parse_label(label)
        if parsed is None:
            unmatched.append(label)
            continue
        method, path, query = parsed
        statuses = sorted(int(code) for code in (entry.get("status_codes") or {}) if str(code)[:1] in "23")
        count = int(entry.get("requests") or 0)
        key = (method, path)
        if key in endpoints:
            existing = endpoints[key]
            existing.call_count = (existing.call_count or 0) + count or None
            continue
        if len(endpoints) >= MAX_ENDPOINTS:
            unmatched.append(label)
            continue
        endpoints[key] = EndpointSpec(
            method=method,
            path=path,
            query_params=query,
            call_count=count or None,
            expected_statuses=statuses[:20] or None,
        )
    if not endpoints:
        return None, unmatched
    rps = float(snapshot.get("rps") or 0)
    requests = int(snapshot.get("requests") or 0)
    duration = int(min(MAX_SECONDS, max(MIN_SECONDS, requests / rps))) if rps > 0 else 300
    request = PlanRequest(
        target_base_url=payload.get("target") or "",
        endpoints=list(endpoints.values()),
        test_name=test_name,
        goal=f"Rebuilt from an imported {payload.get('tool') or 'k6'} result",
        duration_seconds=duration,
        target_request_rate=max(1, round(rps)) if rps >= 0.5 else None,
    )
    return request, unmatched


__all__ = ["parse_label", "plan_request_from_result"]
