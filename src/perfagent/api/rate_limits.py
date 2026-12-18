"""Per-person request rate limits for the API.

Each limited request counts against a kind (AI, fetching a web address, uploads, starting
runs, invitations, CI publishing) and every request that changes something also counts
against ``write``. Limits are requests per minute for one person in one organization (in
local mode, for the whole workspace), refilled smoothly: a limit of 30 allows a burst of 30,
then one more every two seconds.

Counters live in this process. Several API processes each keep their own counters, so the
effective limit is the per-process limit times the number of processes; a shared store is
a follow-up for multi-server hosting.
"""

from __future__ import annotations

import math
import re
import threading
import time
from dataclasses import dataclass

from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from perfagent import config

DEFAULT_LIMITS: dict[str, int] = {
    "ai": 30,
    "fetch": 30,
    "upload": 30,
    "run": 10,
    "invitation": 10,
    "publisher": 60,
    "write": 300,
}

LABELS: dict[str, str] = {
    "ai": "AI requests",
    "fetch": "Requests that fetch a web address",
    "upload": "Uploads",
    "run": "Runs and pipeline starts",
    "invitation": "Invitation attempts",
    "publisher": "CI results sent to one publisher",
    "write": "Changes of any kind",
}

_NOUNS: dict[str, str] = {
    "ai": "AI requests",
    "fetch": "requests that fetch a web address",
    "upload": "uploads",
    "run": "runs started",
    "invitation": "invitation attempts",
    "publisher": "results sent to this publisher",
    "write": "changes",
}

_ROUTES: dict[str, tuple[str, ...]] = {
    "ai": (
        "/api/plan",
        "/api/dynamize",
        "/api/suggest-checks",
        "/api/guided-post/notes",
        "/api/projects/{id}/describe/read",
        "/api/runs/{id}/ask",
        "/api/plan/{id}/refine",
        "/api/plans/{id}/improvements/ai",
        "/api/scripts/{id}/diagnose",
        "/api/scripts/{id}/diagnose-run",
        "/api/scripts/explain",
        "/api/validation/explain",
        "/api/chat/sessions/{id}/messages",
        "/api/chat/sessions/{id}/build",
        "/api/runs/{id}/ci-analysis",
        "/api/ai-settings/test",
    ),
    "fetch": (
        "/api/explore",
        "/api/preflight",
        "/api/describe/try-request",
        "/api/request-preview",
        "/api/import-endpoints",
        "/api/projects/{id}/describe/read",
        "/api/git/scan",
        "/api/git/import",
        "/api/git/script",
        "/api/projects/{id}/azure-pipelines/{id}/recheck",
        "/api/scripts/{id}/export/git",
        "/api/organization/targets/{id}/verify",
        "/api/projects/{id}/apm/test",
        "/api/runs/{id}/server-metrics/refresh",
    ),
    "upload": (
        "/api/scripts/upload",
        "/api/scripts/{id}/edit",
        "/api/data",
        "/api/describe/import",
        "/api/guided-post/columns",
        "/api/projects/{id}/guided-post",
        "/api/projects/{id}/ci-results",
        "/api/projects/{id}/imported-results",
    ),
    "run": (
        "/api/scripts/{id}/run",
        "/api/scripts/{id}/validate",
        "/api/scripts/{id}/browser-try",
        "/api/plans/{id}/github-actions",
        "/api/projects/{id}/azure-pipelines/{id}/dispatch",
        "/api/projects/{id}/external-runs/{id}/retry",
        "/api/jenkins/trigger",
    ),
    "invitation": ("/api/invitations/accept",),
    # The feed is a read, like /api/audit. The seen marker uses the ordinary write bucket.
    "write": ("/api/notifications/seen",),
    "publisher": (
        "/api/ci-publishers/{id}/results",
        "/api/ci-publishers/{id}/telemetry",
    ),
}

_READ_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def _pattern(template: str) -> re.Pattern[str]:
    return re.compile(re.escape(template).replace(re.escape("{id}"), "[^/]+") + "/?")


_MATCHERS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (kind, _pattern(path)) for kind, paths in _ROUTES.items() for path in paths
)


def kinds_for(method: str, path: str) -> list[str]:
    """The limits a request counts against, most specific first; empty for reads."""
    if method in _READ_METHODS or not path.startswith("/api/"):
        return []
    kinds = [kind for kind, pattern in _MATCHERS if pattern.fullmatch(path)]
    return list(dict.fromkeys([*kinds, "write"]))


def get_settings():
    return config.get_settings()


def configured_limits() -> dict[str, int]:
    """Requests per minute for each kind; 0 means that kind is not limited."""
    settings = get_settings()
    if not settings.perfagent_rate_limits_enabled:
        return dict.fromkeys(DEFAULT_LIMITS, 0)
    overrides = {k: max(0, int(v)) for k, v in settings.perfagent_rate_limits.items() if k in DEFAULT_LIMITS}
    return {**DEFAULT_LIMITS, **overrides}


def describe_limits() -> list[dict]:
    """The limits in force, for the Usage and limits screen."""
    return [
        {"kind": kind, "label": LABELS[kind], "per_minute": limit}
        for kind, limit in configured_limits().items()
        if limit > 0
    ]


@dataclass
class _Bucket:
    tokens: float
    updated: float


class RateLimiter:
    """Token buckets keyed by (kind, identity); safe to share between threads."""

    MAX_KEYS = 20_000

    def __init__(self, clock=time.monotonic) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._buckets: dict[tuple[str, str], _Bucket] = {}

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()

    def take(self, checks: list[tuple[str, str, int]]) -> tuple[str, float] | None:
        """Count one request against every (kind, identity, per_minute) check.

        Returns None when all allow it, or (kind, seconds to wait) for the first that does
        not; a refused request counts against nothing.
        """
        now = self._clock()
        with self._lock:
            buckets = []
            for kind, identity, limit in checks:
                rate = limit / 60.0
                bucket = self._buckets.get((kind, identity))
                if bucket is None:
                    bucket = _Bucket(float(limit), now)
                else:
                    bucket.tokens = min(float(limit), bucket.tokens + (now - bucket.updated) * rate)
                    bucket.updated = now
                if bucket.tokens < 1:
                    return kind, (1 - bucket.tokens) / rate
                buckets.append(((kind, identity), bucket))
            if len(self._buckets) + len(buckets) > self.MAX_KEYS:
                self._buckets.clear()
            for key, bucket in buckets:
                bucket.tokens -= 1
                self._buckets[key] = bucket
        return None


limiter = RateLimiter()


def _identity(scope: Scope, kind: str) -> str:
    state = scope.get("state") or {}
    principal = state.get("principal")
    organization = state.get("organization") or {}
    who = f"{organization.get('org_id', '')}:{principal.subject}" if principal else "local"
    if kind == "publisher":
        # Publisher calls carry a CI token, not a person: limit per publisher and caller.
        client = (scope.get("client") or ("", 0))[0]
        return f"{scope['path'].split('/')[3]}:{client}"
    return who


def refusal(kind: str, wait_seconds: float) -> JSONResponse:
    seconds = max(1, math.ceil(wait_seconds))
    unit = "second" if seconds == 1 else "seconds"
    return JSONResponse(
        {"detail": f"Too many {_NOUNS[kind]} in a minute. Try again in {seconds} {unit}."},
        status_code=429,
        headers={"Retry-After": str(seconds)},
    )


class RateLimit:
    """Refuse requests over their per-minute limits with 429 and Retry-After."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        kinds = kinds_for(scope["method"], scope["path"])
        if kinds:
            limits = configured_limits()
            checks = [(kind, _identity(scope, kind), limits[kind]) for kind in kinds if limits[kind] > 0]
            refused = limiter.take(checks) if checks else None
            if refused:
                await refusal(*refused)(scope, receive, send)
                return
            if "ai" in kinds:
                problem = await run_in_threadpool(_budget_problem, scope)
                if problem:
                    await JSONResponse({"detail": problem}, status_code=403)(scope, receive, send)
                    return
        await self.app(scope, receive, send)


def _budget_problem(scope: Scope) -> str | None:
    """The monthly AI budget message for this request's organization, if it is used up."""
    from perfagent.ai_budget import budget_problem
    from perfagent.tenancy import LOCAL_ORG_ID

    organization = (scope.get("state") or {}).get("organization") or {}
    try:
        return budget_problem(organization.get("org_id") or LOCAL_ORG_ID)
    except Exception:  # noqa: BLE001 - a failed lookup must not block AI use
        return None
