"""AI reply cache: the same redacted request to the same models gets the stored reply.

Only steps whose answer should not change for the same input are cached: explanations
of scripts and checks, report narratives and questions about a finished run. Describe,
suggestions, drafting and the conversation always ask again, because asking again there
means asking for a better answer.

The key hashes the organization, the models that would answer, the reply schema and the
redacted system and user prompts. Replies are stored as the model returned them, before
identifiers are restored, and go through the same restore and scrub as a fresh reply.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from typing import TypeVar

from pydantic import BaseModel, ValidationError
from sqlalchemy import delete, func, select

from perfagent.db import get_session
from perfagent.db.models import AICacheRow
from perfagent.logging_config import get_logger

T = TypeVar("T", bound=BaseModel)
_log = get_logger("perfagent.ai_cache")

# Steps whose answer is a fixed read of fixed input. Describe, suggestions, drafting and
# the conversation are left out: people ask again there to get a better answer.
CACHEABLE_STEPS = frozenset(
    {
        "explain_script",
        "explain_validation",
        "narrate",
        "ask_about_run",
        "ci_analysis",
    }
)
MAX_REPLY_CHARS = 200_000


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def settings():
    from perfagent.config import get_settings

    return get_settings()


def enabled_for(step: str) -> bool:
    config = settings()
    return bool(config.perfagent_ai_cache_enabled) and step in CACHEABLE_STEPS


def cache_key(*, org_id: str, models: str, response_model: type[BaseModel], system: str, user: str) -> str:
    schema = json.dumps(response_model.model_json_schema(), sort_keys=True)
    payload = json.dumps([org_id, models, response_model.__name__, schema, system, user], ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def lookup(key: str, response_model: type[T]) -> tuple[T, AICacheRow] | None:
    """The stored reply for ``key``, if it is still fresh and still fits the schema."""
    try:
        with get_session() as session:
            row = session.get(AICacheRow, key)
            if row is None or row.expires_at <= _now():
                return None
            reply = response_model.model_validate_json(row.reply_json)
            row.hits += 1
            session.commit()
            session.refresh(row)
            session.expunge(row)
            return reply, row
    except ValidationError:
        return None
    except Exception as exc:  # noqa: BLE001 - the cache must never break an AI call
        _log.warning("ai_cache.lookup_failed", error=type(exc).__name__)
        return None


def store(key: str, reply: BaseModel, *, step: str, provider: str, model: str, cost_usd: float | None) -> None:
    body = reply.model_dump_json()
    if len(body) > MAX_REPLY_CHARS:
        return
    now = _now()
    try:
        with get_session() as session:
            session.execute(delete(AICacheRow).where(AICacheRow.expires_at <= now))
            row = session.get(AICacheRow, key) or AICacheRow(key=key)
            row.created_at = now
            row.expires_at = now + timedelta(seconds=settings().perfagent_ai_cache_ttl_seconds)
            row.step, row.provider, row.model = step, provider[:30], model[:80]
            row.reply_json, row.cost_usd, row.hits = body, cost_usd, 0
            session.add(row)
            session.commit()
    except Exception as exc:  # noqa: BLE001
        _log.warning("ai_cache.store_failed", error=type(exc).__name__)


def stats() -> dict:
    with get_session() as session:
        entries, hits = session.execute(
            select(func.count(), func.coalesce(func.sum(AICacheRow.hits), 0)).where(AICacheRow.expires_at > _now())
        ).one()
    return {"entries": int(entries), "hits": int(hits)}


def clear() -> int:
    """Remove this organization's stored replies; returns how many."""
    with get_session() as session:
        removed = session.execute(delete(AICacheRow)).rowcount or 0
        session.commit()
    return removed
