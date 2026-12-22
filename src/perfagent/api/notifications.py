"""Build project-scoped notifications from the audit trail and pipeline runs."""

import json
import re
from datetime import UTC, datetime
from urllib.parse import quote, urlsplit, urlunsplit

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import and_, case, func, or_, select, update

from perfagent.ai_budget import month_start, monthly_cap, spend_this_month
from perfagent.api.docs import doc
from perfagent.api.organizations import membership
from perfagent.api.project_access import project_grants
from perfagent.db import AuditRow, PlanRow, RunResultRow, ScriptRow, get_session
from perfagent.db.models import ExternalRunRow, MembershipRow, ProjectRow, UserRow

router = APIRouter()
PATH = "/api/notifications"
RUN_ACTIONS = ("run.finished", "release.budget_breached")
GIT_ACTIONS = ("git.pushed", "git.push_unchanged", "git.push_auth_failed")
ACTIONS = (*RUN_ACTIONS, *GIT_ACTIONS, "jenkins.finished")


def _utc(value: datetime) -> datetime:
    return value.astimezone(UTC).replace(tzinfo=None) if value.tzinfo else value


def _iso(value: datetime | None) -> str | None:
    return _utc(value).isoformat(timespec="microseconds") + "Z" if value is not None else None


def _restrict(query, project_id, grants):
    if grants is None or getattr(grants, "whole_organization", False):
        return query
    return query.where(project_id.in_([key for key, role in grants.items() if role in {"viewer", "editor"}]))


def _item(source, identifier, project_id, created_at, kind, level, title, detail, link):
    return dict(
        id=f"{source}:{identifier}",
        kind=kind,
        level=level,
        title=title,
        detail=detail,
        link=link,
        project_id=project_id,
        created_at=_iso(created_at),
    )


def _pipeline_outcome(conclusion):
    result = conclusion.lower()
    if result in {"success", "succeeded"}:
        return "passed", "ok"
    if result in {"failure", "failed", "timed_out", "unstable"}:
        return "failed", "fail"
    if result in {"cancelled", "canceled", "aborted"}:
        return "stopped", "warn"
    return "finished", "warn"


def _jenkins_link(value, fallback):
    try:
        url = urlsplit(value)
        if url.scheme in {"http", "https"} and url.hostname and url.username is None and url.password is None:
            return urlunsplit((url.scheme, url.netloc, url.path, "", ""))
    except ValueError:
        pass
    return fallback


def _test_name(model, fallback):
    try:
        return str(json.loads(model).get("test_name") or fallback or "Load test")[:120]
    except (ValueError, AttributeError):
        return str(fallback or "Load test")[:120]


def _percent(rate) -> str:
    """0.002 -> '0.2%', 1.0 -> '100%': never scientific notation."""
    return f"{(rate or 0) * 100:.2f}".rstrip("0").rstrip(".") + "%"


def _audit_item(row, project_id, model, goal, verdict, p95, error_rate, requests):
    base = "/projects/" + quote(project_id, safe="")
    report = base + "/runs/" + quote(row.entity_id, safe="")
    kind, level, detail, link = "run", "warn", "", report
    if row.action == "run.finished":
        outcome, level = {"pass": ("passed", "ok"), "fail": ("failed", "fail")}.get(
            verdict, ("was inconclusive", "warn")
        )
        title = f"{_test_name(model, goal)} {outcome}"
        detail = (
            f"p95 {p95:g} ms · {_percent(error_rate)} errors"
            if p95 > 0
            else (f"{requests:,} requests · {_percent(error_rate)} errors")
        )
    elif row.action == "release.budget_breached":
        kind, level, title = "release", "fail", "Release budget breached"
        detail = _test_name(model, goal)
    elif row.action == "jenkins.finished":
        # Build details are external input. Display the known verdict and a verified build URL.
        match = re.search(r"(?:verdict (pass|fail|inconclusive)|#\d+: ([A-Z_]+))$", row.summary)
        outcome, level = _pipeline_outcome(next((part for part in match.groups() if part), "") if match else "")
        if match and match[1] in {"pass", "fail"}:
            outcome, level = ("passed", "ok") if match[1] == "pass" else ("failed", "fail")
        kind, title, link = "pipeline", f"Jenkins run {outcome}", _jenkins_link(row.target, base + "/integrations")
    else:
        kind, link = "git", base + "/settings"
        if row.action == "git.push_auth_failed":
            level, title, detail = "fail", "Push failed: sign in again", "Check project push access."
        elif row.action == "git.push_unchanged":
            level, title = "info", "Already up to date in Git"
        else:
            level, title = "ok", "Committed to Git"
            match = re.fullmatch(r"([\w./-]+) -> (.+)@([\w./-]+) \(([0-9a-f]{7,40})\)", row.summary, re.ASCII)
            if match:
                detail, repository, branch, commit = match.groups()
                title = f"Committed to {branch}"
                github = re.fullmatch(
                    r"(?:https://|ssh://git@|git@)?github\.com[/:]([\w.-]+/[\w.-]+?)(?:\.git)?",
                    repository,
                    re.ASCII | re.I,
                )
                if github:
                    link = f"https://github.com/{github[1]}/commit/{commit}"
    return _item("audit", row.id, project_id, row.created_at, kind, level, title, detail, link)


def _membership(request):
    principal = getattr(request.state, "principal", None)
    organization = getattr(request.state, "organization", None)
    if principal is None or organization is None:
        raise HTTPException(403, "Open an organization to see its notifications.")
    return (
        MembershipRow.org_id == organization["org_id"],
        MembershipRow.user_id == select(UserRow.id).where(UserRow.subject == principal.subject).scalar_subquery(),
    )


@router.get(PATH, **doc("GET", PATH))
def notifications(request: Request, since: datetime | None = None, limit: int = Query(30, ge=1, le=30)):
    grants = project_grants(request)
    member = membership(request)
    stamp = ExternalRunRow.finished_at
    audit_query = (
        select(
            AuditRow,
            ProjectRow.id,
            PlanRow.load_model_json,
            PlanRow.goal,
            RunResultRow.verdict,
            RunResultRow.p95_ms,
            RunResultRow.error_rate,
            RunResultRow.requests,
        )
        .outerjoin(RunResultRow, and_(AuditRow.action.in_(RUN_ACTIONS), RunResultRow.id == AuditRow.entity_id))
        .outerjoin(ScriptRow, and_(AuditRow.action.in_(GIT_ACTIONS), ScriptRow.id == AuditRow.entity_id))
        .join(
            PlanRow,
            PlanRow.id
            == func.coalesce(
                RunResultRow.plan_id,
                ScriptRow.plan_id,
                case((and_(AuditRow.action == "jenkins.finished", AuditRow.entity == "plan"), AuditRow.entity_id)),
            ),
        )
        .join(ProjectRow, ProjectRow.id == PlanRow.project_id)
        .where(
            or_(
                RunResultRow.id.is_not(None),
                ScriptRow.id.is_not(None),
                and_(AuditRow.action == "jenkins.finished", AuditRow.entity == "plan"),
            )
        )
        .where(AuditRow.action.in_(ACTIONS))
    )
    pipeline_query = (
        select(
            ExternalRunRow.id,
            ProjectRow.id,
            stamp,
            ExternalRunRow.conclusion,
            ExternalRunRow.configuration["provider"].as_string(),
        )
        .join(ProjectRow, ProjectRow.id == ExternalRunRow.project_id)
        .where(ExternalRunRow.conclusion.is_not(None), ExternalRunRow.conclusion != "", stamp.is_not(None))
    )
    if since is not None:
        audit_query = audit_query.where(AuditRow.created_at > _utc(since))
        pipeline_query = pipeline_query.where(stamp > _utc(since))
    audit_query = _restrict(audit_query, ProjectRow.id, grants).order_by(AuditRow.created_at.desc(), AuditRow.id.desc())
    pipeline_query = _restrict(pipeline_query, ProjectRow.id, grants).order_by(stamp.desc(), ExternalRunRow.id.desc())

    with get_session() as session:
        items = [_audit_item(*row) for row in session.execute(audit_query.limit(limit))]
        for identifier, project, created_at, conclusion, provider in session.execute(pipeline_query.limit(limit)):
            provider = "Azure" if provider == "Azure Pipelines" else "GitHub"
            outcome, level = _pipeline_outcome(conclusion)
            link = f"/projects/{quote(project, safe='')}/external-runs/{quote(identifier, safe='')}"
            items.append(
                _item(
                    "pipeline",
                    identifier,
                    project,
                    created_at,
                    "pipeline",
                    level,
                    f"{provider} run {outcome}",
                    "",
                    link,
                )
            )
        items.sort(key=lambda item: (item["created_at"], item["id"]), reverse=True)
        response = {"items": items[:limit]}
        if grants is not None:
            response["seen_at"] = _iso(
                session.scalar(select(MembershipRow.notifications_seen_at).where(*_membership(request)))
            )
    if grants is not None:
        response["preference_scope"] = f"{member['org_id']}:{member['user_id']}"
    if member["role"] in {"admin", "owner"} and (grants is None or getattr(grants, "whole_organization", False)):
        cap = monthly_cap(member["org_id"])
        if cap:
            spent = spend_this_month()
            if spent >= cap * 0.9:
                response["budget_warning"] = {
                    "key": f"{member['org_id']}:{month_start():%Y-%m}",
                    "percent": int(spent / cap * 100),
                }
    return response


class Seen(BaseModel):
    seen_at: datetime


@router.post(PATH + "/seen", **doc("POST", PATH + "/seen"))
def mark_seen(body: Seen, request: Request):
    if project_grants(request) is None:
        return {}
    scope = _membership(request)
    seen_at = min(_utc(body.seen_at), datetime.now(UTC).replace(tzinfo=None))
    column = MembershipRow.notifications_seen_at
    with get_session() as session:
        session.execute(
            update(MembershipRow)
            .where(*scope, or_(column.is_(None), column < seen_at))
            .values(notifications_seen_at=seen_at)
        )
        value = session.scalar(select(column).where(*scope))
        session.commit()
    return {"seen_at": _iso(value)}
