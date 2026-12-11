"""The guardrail report for a run: what was hidden from the AI and what was blocked.

Built from the traces of the AI calls tied to the run (its report, answers and CI
analysis) and to the test it ran (planning, Describe, refining). Only counts, kinds,
short redacted snippets and host names are stored, never the values that were hidden.
"""

from __future__ import annotations

import json

from sqlalchemy import or_

from perfagent.db import TraceRow, get_session
from perfagent.plan_summary import REDACTION_LABELS

REFUSALS = {
    "input_too_large": "The request was over the size limit and was not sent.",
    "output_too_large": "The reply was over the size limit and was not used.",
    "unverified_host": "The reply pointed at a host you had not given and was not used.",
}
FLAG_LABELS = {
    "ignore_instructions": "Asks the AI to ignore its instructions",
    "new_role": "Tries to give the AI a new role",
    "reveal_prompt": "Asks the AI to reveal its instructions",
    "chat_markup": "Contains chat control markers",
    "role_label": "Pretends to be a system or assistant message",
    "exfiltrate": "Asks the AI to send data to an address",
    "hide_from_user": "Asks the AI to hide something from you",
}


def guardrail_report(*, run_ids: list[str] | None = None, plan_id: str | None = None) -> dict:
    """Totals for the AI calls of a run and of the test it ran."""
    filters = []
    run_ids = [value for value in (run_ids or []) if value]
    if run_ids:
        filters.append(TraceRow.run_id.in_(run_ids))
    if plan_id:
        filters.append(TraceRow.plan_id == plan_id)
    rows: list[TraceRow] = []
    if filters:
        with get_session() as s:
            rows = s.query(TraceRow).filter(or_(*filters)).order_by(TraceRow.created_at).all()
            s.expunge_all()

    hidden: dict[str, int] = {}
    flagged: list[dict] = []
    blocked_hosts: set[str] = set()
    refused: list[dict] = []
    for row in rows:
        guard = _guard(row)
        for kind, count in (guard.get("hidden") or {}).items():
            hidden[kind] = hidden.get(kind, 0) + int(count)
        if not guard.get("hidden") and row.redactions:
            hidden["other"] = hidden.get("other", 0) + row.redactions
        for item in guard.get("flagged") or []:
            kind = item.get("kind", "")
            flagged.append(
                {
                    "step": row.step,
                    "kind": kind,
                    "label": FLAG_LABELS.get(kind, kind),
                    "snippet": str(item.get("snippet", ""))[:120],
                    "at": row.created_at.isoformat(),
                }
            )
        blocked_hosts.update(guard.get("blocked_hosts") or [])
        if guard.get("refused"):
            refused.append(
                {
                    "step": row.step,
                    "reason": guard["refused"],
                    "label": REFUSALS.get(guard["refused"], guard["refused"]),
                    "at": row.created_at.isoformat(),
                }
            )
    return {
        "plan_id": plan_id,
        "calls": len(rows),
        "hidden_total": sum(hidden.values()),
        "hidden": [
            {"kind": kind, "label": REDACTION_LABELS.get(kind, kind.lower()), "count": count}
            for kind, count in sorted(hidden.items(), key=lambda item: (-item[1], item[0]))
        ],
        "flagged": flagged[:50],
        "blocked_hosts": sorted(blocked_hosts),
        "refused": refused,
    }


def _guard(row: TraceRow) -> dict:
    try:
        value = json.loads(row.guard_json or "{}")
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}
