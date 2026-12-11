"""Tracing: record each AI call (step, job, model, tokens, cost, latency, status).

Context variables tell the GuardedProvider which step it serves (plan, chat, narrate...)
and what the call is for (project, test, run), so AI spend can be shown per run, test,
project and month. ``AISubject`` reads the ids from the request path; a route that only
learns its test after the AI call (creating a test) calls ``attribute`` afterwards.
"""

from __future__ import annotations

import contextvars
import json
import re

from starlette.types import ASGIApp, Receive, Scope, Send

from perfagent.db import TraceRow, get_session
from perfagent.logging_config import get_logger

_log = get_logger("perfagent.trace")

# the current AI step (set by the API before a provider call)
_current_step: contextvars.ContextVar[str] = contextvars.ContextVar("ai_step", default="")
_subject: contextvars.ContextVar[dict[str, str] | None] = contextvars.ContextVar("ai_subject", default=None)
_recorded: contextvars.ContextVar[list[str] | None] = contextvars.ContextVar("ai_recorded", default=None)

_SUBJECT_PATHS = (
    ("project_id", re.compile(r"/api/projects/([A-Za-z0-9_-]{1,64})(?:/|$)")),
    ("plan_id", re.compile(r"/api/plans?/([A-Za-z0-9_-]{1,64})(?:/|$)")),
    ("run_id", re.compile(r"/api/runs/([A-Za-z0-9_-]{1,64})(?:/|$)")),
)


def set_step(step: str) -> None:
    _current_step.set(step)


def current_step() -> str:
    return _current_step.get()


def subject_from_path(path: str) -> dict[str, str]:
    found = {}
    for key, pattern in _SUBJECT_PATHS:
        match = pattern.match(path)
        if match:
            found[key] = match.group(1)
    return found


def set_subject(**ids: str | None) -> None:
    """Say what the next AI calls are for (project_id, plan_id, run_id)."""
    _subject.set({key: value for key, value in ids.items() if value})
    _recorded.set([])


def current_subject() -> dict[str, str]:
    return dict(_subject.get() or {})


class AISubject:
    """Tie the AI calls of each API request to the project, test or run in its path."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"].startswith("/api/"):
            subject_token = _subject.set(subject_from_path(scope["path"]))
            recorded_token = _recorded.set([])
            try:
                await self.app(scope, receive, send)
            finally:
                _subject.reset(subject_token)
                _recorded.reset(recorded_token)
            return
        await self.app(scope, receive, send)


def record(
    *,
    step: str,
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    latency_ms: int,
    status: str = "ok",
    redactions: int = 0,
    error: str = "",
    provider: str = "",
    cost_usd: float | None = None,
    saved_usd: float | None = None,
    guard: dict | None = None,
) -> None:
    """Record a trace of one LLM call. Best-effort — never breaks the request."""
    from perfagent.providers.factory import job_for_step

    subject = current_subject()
    try:
        with get_session() as s:
            row = TraceRow(
                step=step or "llm",
                job=job_for_step(step),
                provider=provider[:30],
                model=model,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                cost_usd=cost_usd,
                saved_usd=saved_usd,
                latency_ms=latency_ms,
                status=status,
                redactions=redactions,
                guard_json=_guard_json(guard),
                error=error[:500],
                project_id=subject.get("project_id"),
                plan_id=subject.get("plan_id"),
                run_id=subject.get("run_id"),
            )
            s.add(row)
            s.flush()
            row_id = row.id
            s.commit()
        recorded = _recorded.get()
        if recorded is not None:
            recorded.append(row_id)
    except Exception as e:  # noqa: BLE001
        _log.warning("trace.write_failed", error=str(e))
    _log.info(
        "trace", step=step, model=model, tokens=prompt_tokens + completion_tokens, latency_ms=latency_ms, status=status
    )


def _guard_json(guard: dict | None) -> str:
    """What the guardrails did on one call, kept only when they did something."""
    if not guard or not (
        guard.get("hidden") or guard.get("flagged") or guard.get("blocked_hosts") or guard.get("refused")
    ):
        return ""
    return json.dumps(guard, sort_keys=True)[:4000]


def attribute(**ids: str | None) -> None:
    """Tie the AI calls already made in this request to a test or project found later."""
    recorded = _recorded.get() or []
    values = {key: value for key, value in ids.items() if value and key in {"project_id", "plan_id", "run_id"}}
    if not recorded or not values:
        return
    try:
        with get_session() as s:
            for row in s.query(TraceRow).filter(TraceRow.id.in_(recorded)).all():
                for key, value in values.items():
                    if not getattr(row, key):
                        setattr(row, key, value)
            s.commit()
    except Exception as e:  # noqa: BLE001
        _log.warning("trace.attribute_failed", error=str(e))


def recent(limit: int = 100) -> list[dict]:
    """Return recent traces (newest first) for the Traces view."""
    with get_session() as s:
        rows = s.query(TraceRow).order_by(TraceRow.created_at.desc()).limit(limit).all()
        return [
            {
                "id": r.id,
                "created_at": r.created_at.isoformat(),
                "step": r.step,
                "job": r.job,
                "provider": r.provider,
                "model": r.model,
                "prompt_tokens": r.prompt_tokens,
                "completion_tokens": r.completion_tokens,
                "total_tokens": r.prompt_tokens + r.completion_tokens,
                "cost_usd": None if r.cost_usd is None else round(r.cost_usd, 5),
                "latency_ms": r.latency_ms,
                "status": r.status,
                "redactions": r.redactions,
                "error": r.error,
            }
            for r in rows
        ]
