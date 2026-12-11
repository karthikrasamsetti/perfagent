"""The monthly AI budget: an optional cap on what one organization spends on AI.

Spend is the sum of priced AI calls this calendar month (UTC). Calls whose model has no
known price add nothing, so the cap only counts what PerfAgent can price; the spend
screen shows how many calls were left out. When the cap is reached, AI requests are
refused with a plain message until an owner raises it or the month ends.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select

from perfagent.db import get_session
from perfagent.db.models import TraceRow

LIMIT_KEY = "max_ai_cost_usd_per_month"


class AIBudgetReached(RuntimeError):
    """This organization's AI budget for the month is used up."""


def month_start(now: datetime | None = None) -> datetime:
    now = now or datetime.now(timezone.utc).replace(tzinfo=None)
    return datetime(now.year, now.month, 1)


def next_month_start(now: datetime | None = None) -> datetime:
    start = month_start(now)
    return datetime(start.year + (start.month == 12), start.month % 12 + 1, 1)


def spend_this_month() -> float:
    """Priced AI spend of the current organization since the start of the month."""
    with get_session() as session:
        total = session.scalar(
            select(func.coalesce(func.sum(TraceRow.cost_usd), 0.0)).where(TraceRow.created_at >= month_start())
        )
    return float(total or 0.0)


def monthly_cap(org_id: str) -> int | None:
    from perfagent.api.org_limits import limits_of
    from perfagent.db.models import OrganizationRow
    from perfagent.tenancy import unscoped

    with unscoped(), get_session() as session:
        return limits_of(session.get(OrganizationRow, org_id)).get(LIMIT_KEY)


def budget_problem(org_id: str | None = None) -> str | None:
    """A message when the organization's AI budget for this month is used up, else None."""
    from perfagent.tenancy import current_org_id, organization

    org_id = org_id or current_org_id()
    cap = monthly_cap(org_id)
    if cap is None:
        return None
    with organization(org_id):
        spent = spend_this_month()
    if spent < cap:
        return None
    resets = next_month_start()
    resets = f"{resets.day} {resets:%B %Y}"
    return (
        f"This month's AI budget of ${cap:,} is used up (${spent:,.2f} spent). "
        f"An owner can raise it under Usage and limits; it starts again on {resets}."
    )


def check_budget(org_id: str | None = None) -> None:
    problem = budget_problem(org_id)
    if problem:
        raise AIBudgetReached(problem)
