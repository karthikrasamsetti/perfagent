"""Time every API request and count its database queries (batch 8).

Each response gets a ``Server-Timing`` header (total time, database time and query
count), which the browser's network panel shows. Requests slower than
``PERFAGENT_SLOW_REQUEST_MS`` are logged with their route, so slow screens can be found
in production logs. Per-route totals since the server started are kept in memory and
shown to admins at ``GET /api/timings``. Paths are reduced to their route template, so
no IDs or query strings are kept.
"""

from __future__ import annotations

import contextvars
import threading
import time

from fastapi import APIRouter, Request
from sqlalchemy import event
from sqlalchemy.engine import Engine
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from perfagent.api.docs import doc
from perfagent.logging_config import get_logger

_log = get_logger("perfagent.timing")
_request: contextvars.ContextVar[dict | None] = contextvars.ContextVar("perfagent_request_timing", default=None)
_lock = threading.Lock()
_stats: dict[tuple[str, str], dict] = {}
MAX_ROUTES = 1000
router = APIRouter()


@event.listens_for(Engine, "before_cursor_execute")
def _query_started(conn, cursor, statement, parameters, context, executemany):  # noqa: ANN001
    if _request.get() is not None:
        conn.info.setdefault("perfagent_query_started", []).append(time.perf_counter())


@event.listens_for(Engine, "after_cursor_execute")
def _query_finished(conn, cursor, statement, parameters, context, executemany):  # noqa: ANN001
    current = _request.get()
    started = conn.info.get("perfagent_query_started")
    if current is None or not started:
        return
    current["queries"] += 1
    current["db_ms"] += (time.perf_counter() - started.pop()) * 1000


def _slow_ms() -> int:
    try:
        from perfagent.config import get_settings

        return int(get_settings().perfagent_slow_request_ms)
    except Exception:  # noqa: BLE001
        return 1000


def _route(scope: Scope) -> str:
    route = scope.get("route")
    path = getattr(route, "path", None)
    if path:
        return path
    raw = scope.get("path", "")
    return raw if not raw.startswith("/api/") else "/api/(unmatched)"


class RequestTiming:
    """Outermost middleware: measures the whole request, including the other middleware."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not scope.get("path", "").startswith("/api/"):
            await self.app(scope, receive, send)
            return
        current = {"queries": 0, "db_ms": 0.0}
        token = _request.set(current)
        started = time.perf_counter()
        status = 500

        async def send_with_timing(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                total = (time.perf_counter() - started) * 1000
                header = (
                    f'app;dur={total:.1f}, db;dur={current["db_ms"]:.1f};desc="{current["queries"]} queries"'
                ).encode()
                message.setdefault("headers", [])
                message["headers"] = [*message["headers"], (b"server-timing", header)]
            await send(message)

        try:
            await self.app(scope, receive, send_with_timing)
        finally:
            _request.reset(token)
            elapsed = (time.perf_counter() - started) * 1000
            _record(scope.get("method", ""), _route(scope), elapsed, current, status)


def _record(method: str, route: str, elapsed: float, current: dict, status: int) -> None:
    key = (method, route)
    with _lock:
        row = _stats.get(key)
        if row is None:
            if len(_stats) >= MAX_ROUTES:
                return
            row = _stats[key] = {
                "count": 0,
                "total_ms": 0.0,
                "max_ms": 0.0,
                "queries": 0,
                "max_queries": 0,
                "errors": 0,
            }
        row["count"] += 1
        row["total_ms"] += elapsed
        row["max_ms"] = max(row["max_ms"], elapsed)
        row["queries"] += current["queries"]
        row["max_queries"] = max(row["max_queries"], current["queries"])
        row["errors"] += int(status >= 500)
    if elapsed >= _slow_ms():
        _log.warning(
            "request.slow",
            method=method,
            route=route,
            ms=round(elapsed),
            queries=current["queries"],
            db_ms=round(current["db_ms"]),
        )


def timings() -> list[dict]:
    with _lock:
        rows = [(key, dict(value)) for key, value in _stats.items()]
    return sorted(
        (
            {
                "method": method,
                "route": route,
                "count": row["count"],
                "avg_ms": round(row["total_ms"] / row["count"], 1),
                "max_ms": round(row["max_ms"], 1),
                "avg_queries": round(row["queries"] / row["count"], 1),
                "max_queries": row["max_queries"],
                "errors": row["errors"],
            }
            for (method, route), row in rows
            if row["count"]
        ),
        key=lambda item: -item["avg_ms"] * item["count"],
    )


def reset() -> None:
    with _lock:
        _stats.clear()


@router.get("/api/timings", **doc("GET", "/api/timings"))
def api_timings(request: Request) -> dict:
    """Per-route request times and database queries since this server started."""
    from perfagent.api.organizations import require_role

    require_role(request, "admin")
    return {"slow_request_ms": _slow_ms(), "routes": timings()}


__all__ = ["RequestTiming", "reset", "router", "timings"]
