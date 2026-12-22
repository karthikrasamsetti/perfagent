"""Usage, limits and scheduled deletion for organizations (phase O5).

Usage is this month's activity in the current organization. Limits are optional caps an
owner sets; they are checked before a run starts, so a run that would exceed one never
sends load. Deleting an organization schedules it: owners can cancel until the date, and
purge_due_organizations() removes the data afterwards.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select

from perfagent.api.docs import doc
from perfagent.api.organizations import (
    _hosted,
    _naive_utc,
    _tenant_tables,
    membership,
    require_role,
)
from perfagent.api.projects import sample_plan_ids
from perfagent.api.rate_limits import describe_limits
from perfagent.db import get_session
from perfagent.db.models import (
    AuditRow,
    InvitationRow,
    MembershipRow,
    OrganizationRow,
    PlanRow,
    ProjectRow,
    RunResultRow,
)
from perfagent.tenancy import LOCAL_ORG_ID, organization, unscoped

router = APIRouter()

LIMITS = {
    "max_runs_per_month": "Runs per month",
    "max_virtual_users": "Virtual users in one run",
    "max_requests_per_second": "Requests per second in one run",
    "max_run_seconds": "Length of one run (seconds)",
    "max_ai_cost_usd_per_month": "AI spend per month (US dollars)",
}
DELETION_DAYS = 7


def limits_of(org: OrganizationRow | None) -> dict[str, int | None]:
    saved = json.loads(org.limits_json or "{}") if org else {}
    return {key: saved.get(key) for key in LIMITS}


def _month_start() -> datetime:
    now = _naive_utc()
    return datetime(now.year, now.month, 1)


def _own_runs_this_month(start: datetime):
    """This month's runs, without the sample project's recorded runs (they used no capacity)."""
    return (RunResultRow.created_at >= start, RunResultRow.plan_id.not_in(sample_plan_ids()))


def runs_this_month(session) -> int:
    return (
        session.scalar(select(func.count()).select_from(RunResultRow).where(*_own_runs_this_month(_month_start()))) or 0
    )


def check_run_limits(model, org_id: str) -> None:
    """Refuse a run before it starts when it would exceed one of the organization's limits."""
    with unscoped(), get_session() as session:
        limits = limits_of(session.get(OrganizationRow, org_id))
    if not any(value is not None for value in limits.values()):
        return
    profile = model.load_profile
    rate = profile.target_request_rate or profile.arrival_rate
    if profile.executor_options and profile.executor_options.rate_stages:
        rate = max([rate or 0] + [s.target_rate for s in profile.executor_options.rate_stages])
    planned = {
        "max_virtual_users": profile.peak_users + getattr(model, "browser_vus", 0),
        "max_requests_per_second": rate,
        "max_run_seconds": profile.total_seconds,
    }
    for key, value in planned.items():
        if limits[key] is not None and value is not None and value > limits[key]:
            raise HTTPException(
                403,
                f"This run needs {value} for “{LIMITS[key]}”, above your organization's limit of "
                f"{limits[key]}. Lower the workload in Review or ask an owner to raise the limit.",
            )
    if limits["max_runs_per_month"] is not None:
        with get_session() as session:
            used = runs_this_month(session)
        if used >= limits["max_runs_per_month"]:
            raise HTTPException(
                403, f"Your organization has used all {limits['max_runs_per_month']} runs for this month."
            )


class LimitsIn(BaseModel):
    max_runs_per_month: int | None = Field(default=None, ge=1, le=1_000_000)
    max_virtual_users: int | None = Field(default=None, ge=1, le=1_000_000)
    max_requests_per_second: int | None = Field(default=None, ge=1, le=1_000_000)
    max_run_seconds: int | None = Field(default=None, ge=1, le=7 * 24 * 3600)
    max_ai_cost_usd_per_month: int | None = Field(default=None, ge=1, le=1_000_000)


@router.get("/api/organization/usage", **doc("GET", "/api/organization/usage"))
def usage(request: Request) -> dict:
    """This month's activity in the current organization, its limits and any scheduled deletion."""
    current = membership(request)
    start = _month_start()
    with get_session() as session:  # organization-scoped
        runs = runs_this_month(session)
        requests = (
            session.scalar(
                select(func.coalesce(func.sum(RunResultRow.requests), 0)).where(*_own_runs_this_month(start))
            )
            or 0
        )
        tokens, cost = session.execute(
            select(func.coalesce(func.sum(AuditRow.tokens), 0), func.coalesce(func.sum(AuditRow.cost_usd), 0.0)).where(
                AuditRow.created_at >= start
            )
        ).one()
        # The sample project is not the organization's own work, so it is left out like its runs.
        sample_projects = select(PlanRow.project_id).where(PlanRow.id.in_(sample_plan_ids()))
        projects = (
            session.scalar(select(func.count()).select_from(ProjectRow).where(ProjectRow.id.not_in(sample_projects)))
            or 0
        )
        tests = (
            session.scalar(
                select(func.count())
                .select_from(PlanRow)
                .where(PlanRow.project_id.is_not(None), PlanRow.id.not_in(sample_plan_ids()))
            )
            or 0
        )
    with unscoped(), get_session() as session:
        org = session.get(OrganizationRow, current["org_id"])
        members = (
            session.scalar(
                select(func.count()).select_from(MembershipRow).where(MembershipRow.org_id == current["org_id"])
            )
            or 0
        )
        limits = limits_of(org)
        deletion = org.deletion_after.isoformat() if org and org.deletion_after else None
    return {
        "period_start": start.date().isoformat(),
        "usage": {
            "runs": runs,
            "requests": int(requests),
            "ai_tokens": int(tokens),
            "ai_cost_usd": round(float(cost), 4),
            "projects": projects,
            "tests": tests,
            "members": members,
        },
        "limits": limits,
        "limit_labels": LIMITS,
        "rate_limits": describe_limits(),
        "deletion_after": deletion,
    }


@router.put("/api/organization/limits", **doc("PUT", "/api/organization/limits"))
def set_limits(body: LimitsIn, request: Request) -> dict:
    """Set or clear the current organization's limits. Owners only; empty means no limit."""
    current = require_role(request, "owner")
    with unscoped(), get_session() as session:
        org = session.get(OrganizationRow, current["org_id"])
        saved = json.loads(org.limits_json or "{}")
        kept = {"share_links": saved["share_links"]} if "share_links" in saved else {}  # set on its own route
        org.limits_json = json.dumps({**kept, **{k: v for k, v in body.model_dump().items() if v is not None}})
        session.commit()
        return {"limits": limits_of(org)}


class DeleteIn(BaseModel):
    confirm: str = Field(min_length=1, max_length=64)


@router.delete("/api/organization", **doc("DELETE", "/api/organization"))
def schedule_deletion(body: DeleteIn, request: Request) -> dict:
    """Schedule the current organization for deletion after a waiting period. Owners only; type its address name."""
    _hosted(request)
    current = require_role(request, "owner")
    if current["org_id"] == LOCAL_ORG_ID:
        raise HTTPException(409, "The built-in local organization cannot be deleted.")
    with unscoped(), get_session() as session:
        org = session.get(OrganizationRow, current["org_id"])
        if org is None:
            raise HTTPException(404, "Organization not found.")
        if body.confirm.strip().lower() != org.slug:
            raise HTTPException(422, f"Type the organization's address name ({org.slug}) to confirm.")
        org.deletion_after = _naive_utc() + timedelta(days=DELETION_DAYS)
        session.commit()
        return {"scheduled": org.slug, "deletion_after": org.deletion_after.isoformat()}


@router.post("/api/organization/deletion/cancel", **doc("POST", "/api/organization/deletion/cancel"))
def cancel_deletion(request: Request) -> dict:
    """Cancel a scheduled deletion of the current organization. Owners only."""
    current = require_role(request, "owner")
    with unscoped(), get_session() as session:
        org = session.get(OrganizationRow, current["org_id"])
        if org is None or org.deletion_after is None:
            raise HTTPException(409, "No deletion is scheduled.")
        org.deletion_after = None
        session.commit()
        return {"cancelled": org.slug}


def purge_organization(org_id: str) -> None:
    """Remove every record of one organization: its data, invitations, memberships, itself."""
    with organization(org_id), get_session() as session:  # scoped deletes, children first
        for cls in reversed(_tenant_tables()):
            session.execute(delete(cls))
        session.commit()
    with unscoped(), get_session() as session:
        session.execute(delete(InvitationRow).where(InvitationRow.org_id == org_id))
        session.execute(delete(MembershipRow).where(MembershipRow.org_id == org_id))
        session.execute(delete(OrganizationRow).where(OrganizationRow.id == org_id))
        session.commit()


def purge_due_organizations(now: datetime | None = None) -> list[str]:
    """Delete organizations whose waiting period has ended. Returns their address names."""
    moment = _naive_utc(now or datetime.now(timezone.utc))
    with unscoped(), get_session() as session:
        due = [
            (org.id, org.slug)
            for org in session.scalars(
                select(OrganizationRow).where(
                    OrganizationRow.deletion_after.is_not(None), OrganizationRow.deletion_after <= moment
                )
            )
            if org.id != LOCAL_ORG_ID
        ]
    for org_id, _slug in due:
        purge_organization(org_id)
    return [slug for _org_id, slug in due]
