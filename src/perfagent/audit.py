"""Audit trail — record consequential actions durably, and log them.

One call, record(...), writes an AuditRow and emits a structured log line, so the
activity log (DB) and the debug logs (file/console) stay in sync. Never pass secrets
or raw bodies here — ids, targets, counts, and a short human summary only.
"""

from __future__ import annotations

import re
from urllib.parse import quote

from perfagent.db import AuditRow, PlanRow, RunResultRow, ScriptRow, get_session
from perfagent.db.models import ProjectRow
from perfagent.logging_config import get_logger

_log = get_logger("perfagent.audit")


def record(
    action: str,
    *,
    entity: str = "",
    entity_id: str = "",
    target: str = "",
    summary: str = "",
    actor: str = "local",
    tokens: int = 0,
    cost_usd: float = 0.0,
) -> None:
    """Write an audit row and log it. Best-effort — never breaks the request."""
    try:
        with get_session() as s:
            s.add(
                AuditRow(
                    action=action,
                    entity=entity,
                    entity_id=entity_id,
                    target=target,
                    summary=summary,
                    actor=actor,
                    tokens=tokens,
                    cost_usd=cost_usd,
                )
            )
            s.commit()
    except Exception as e:  # noqa: BLE001
        _log.warning("audit.write_failed", action=action, error=str(e))
    # always log the event too
    _log.info("audit", action=action, entity=entity, entity_id=entity_id, target=target, summary=summary)


def github_commit_from_summary(summary: str) -> str | None:
    match = re.fullmatch(
        r"[\w./-]+ -> (?:https://|ssh://git@|git@)?github\.com[/:]"
        r"([\w.-]+/[\w.-]+?)(?:\.git)?@[\w./-]+ \(([0-9a-f]{7,40})\)",
        summary,
        re.ASCII | re.I,
    )
    return f"https://github.com/{match[1]}/commit/{match[2]}" if match else None


def record_git_check(plan_id: str, provider: str, *, matches: bool) -> None:
    prefix = f"git.{provider}_files"
    action = prefix + ("_match" if matches else "_differ")
    try:
        with get_session() as session:
            last = (
                session.query(AuditRow.action)
                .filter(
                    AuditRow.entity == "plan",
                    AuditRow.entity_id == plan_id,
                    AuditRow.action.in_((prefix + "_match", prefix + "_differ")),
                )
                .order_by(AuditRow.created_at.desc(), AuditRow.id.desc())
                .first()
            )
    except Exception as e:  # noqa: BLE001
        _log.warning("audit.git_check_failed", error=str(e))
        return
    if last is None or last.action != action:
        record(
            action,
            entity="plan",
            entity_id=plan_id,
            summary=f"{provider} files match." if matches else f"{provider} files differ from the saved script.",
        )


def recent(limit: int = 100, *, project_ids=None) -> list[dict]:
    """Return recent audit events with links to existing, readable targets."""
    with get_session() as s:
        rows = s.query(AuditRow).order_by(AuditRow.created_at.desc(), AuditRow.id.desc()).limit(limit).all()

        def ids(entity):
            return {row.entity_id for row in rows if row.entity == entity and row.entity_id}

        plans = dict(s.query(PlanRow.id, PlanRow.project_id).filter(PlanRow.id.in_(ids("plan"))).all())
        runs = dict(
            s.query(RunResultRow.id, PlanRow.project_id)
            .join(PlanRow, RunResultRow.plan_id == PlanRow.id)
            .filter(RunResultRow.id.in_(ids("run")), RunResultRow.report_json != "")
            .all()
        )
        scripts = {
            script: (plan, project)
            for script, plan, project in s.query(ScriptRow.id, PlanRow.id, PlanRow.project_id)
            .join(PlanRow, ScriptRow.plan_id == PlanRow.id)
            .filter(ScriptRow.id.in_(ids("script")))
        }
        projects = {project for (project,) in s.query(ProjectRow.id).filter(ProjectRow.id.in_(ids("project")))}

        def destination(row):
            ident = row.entity_id
            if row.entity == "run":
                return runs.get(ident), "/runs/" + quote(ident, safe=""), "Open report"
            if row.entity in ("plan", "script"):
                plan, project = (ident, plans.get(ident)) if row.entity == "plan" else scripts.get(ident, ("", None))
                step = "3" if row.entity == "script" or row.action.startswith("git.") else "2"
                return project, "/tests/" + quote(plan, safe="") + "?step=" + step, "Open test"
            if row.entity == "project" and ident in projects:
                return ident, "/settings", "Open project"
            return None, "", ""

        events = []
        for row in rows:
            project, path, label = destination(row)
            if project and project_ids is not None and project not in project_ids:
                continue
            link = "/projects/" + quote(project, safe="") + path if project else None
            if row.action in ("git.pushed", "git.push_unchanged") and link:
                commit = github_commit_from_summary(row.summary)
                if commit:
                    link, label = commit, "View commit"
            events.append(
                {
                    "id": row.id,
                    "created_at": row.created_at.isoformat(),
                    "action": row.action,
                    "entity": row.entity,
                    "entity_id": row.entity_id,
                    "project_id": project,
                    "link": link,
                    "link_label": label if link else None,
                    **({"report_project_id": project} if project and row.entity == "run" else {}),
                    "target": row.target,
                    "summary": row.summary,
                    "actor": row.actor,
                    "tokens": row.tokens,
                    "cost_usd": row.cost_usd,
                }
            )
        return events


def totals() -> dict:
    """Sum of tokens + cost across all audited actions (session/overall)."""
    with get_session() as s:
        rows = s.query(AuditRow).all()
        return {
            "tokens": sum(r.tokens for r in rows),
            "cost_usd": round(sum(r.cost_usd for r in rows), 5),
            "ai_calls": sum(1 for r in rows if r.tokens),
        }
