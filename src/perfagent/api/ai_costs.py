"""AI spend per month, job, model, project and run, and the AI price table.

GET /api/ai-costs?month=YYYY-MM   this organization's AI spend for a month (default: this one)
GET /api/ai-prices                the price table: shipped list prices and saved changes
PUT /api/ai-prices                replace the saved changes (local workspaces only)
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import datetime

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select

from perfagent import ai_prices
from perfagent.ai_budget import LIMIT_KEY, month_start, next_month_start
from perfagent.api.docs import doc
from perfagent.config import get_settings
from perfagent.db import PlanRow, RunResultRow, get_session
from perfagent.db.models import ProjectRow, TraceRow
from perfagent.providers.factory import JOBS, job_for_step

router = APIRouter()
_MONTH = re.compile(r"(\d{4})-(0[1-9]|1[0-2])")
NO_PROJECT = "Not tied to a project"
# Calls that produced an answer: fresh ones and replies reused from the AI reply cache.
SERVED = ("ok", "cached")


def _month(value: str | None) -> datetime:
    if not value:
        return month_start()
    match = _MONTH.fullmatch(value)
    if not match:
        raise HTTPException(422, "Give the month as YYYY-MM, for example 2026-12.")
    return datetime(int(match.group(1)), int(match.group(2)), 1)


def _previous(start: datetime, count: int) -> list[datetime]:
    months = [start]
    for _ in range(count - 1):
        last = months[-1]
        months.append(datetime(last.year - (last.month == 1), (last.month - 2) % 12 + 1, 1))
    return months


def _test_name(load_model_json: str) -> str:
    try:
        name = json.loads(load_model_json or "{}").get("test_name")
    except (ValueError, AttributeError):
        return ""
    return name if isinstance(name, str) else ""


def _rounded(value: float) -> float:
    return round(value, 4)


@router.get("/api/ai-costs", **doc("GET", "/api/ai-costs"))
def ai_costs(month: str | None = Query(default=None, max_length=7)) -> dict:
    """What AI cost this organization in one month, and the five months before it."""
    from perfagent.ai_budget import monthly_cap
    from perfagent.tenancy import current_org_id

    start = _month(month)
    end = next_month_start(start)
    months = _previous(start, 6)
    with get_session() as session:
        rows = session.execute(
            select(
                TraceRow.job,
                TraceRow.step,
                TraceRow.provider,
                TraceRow.model,
                TraceRow.prompt_tokens + TraceRow.completion_tokens,
                TraceRow.cost_usd,
                TraceRow.project_id,
                TraceRow.plan_id,
                TraceRow.run_id,
                TraceRow.status,
                TraceRow.saved_usd,
            ).where(TraceRow.created_at >= start, TraceRow.created_at < end, TraceRow.status.in_(SERVED))
        ).all()
        history = []
        for first in months:
            total, calls = session.execute(
                select(func.coalesce(func.sum(TraceRow.cost_usd), 0.0), func.count()).where(
                    TraceRow.created_at >= first,
                    TraceRow.created_at < next_month_start(first),
                    TraceRow.status.in_(SERVED),
                )
            ).one()
            history.append({"month": f"{first:%Y-%m}", "cost_usd": _rounded(float(total)), "calls": calls})

        run_plans = dict(
            session.execute(
                select(RunResultRow.id, RunResultRow.plan_id).where(
                    RunResultRow.id.in_({row.run_id for row in rows if row.run_id})
                )
            ).all()
        )
        plan_ids = {row.plan_id for row in rows if row.plan_id} | set(run_plans.values())
        plans = {
            plan_id: (project_id, _test_name(model_json) or goal)
            for plan_id, project_id, model_json, goal in session.execute(
                select(PlanRow.id, PlanRow.project_id, PlanRow.load_model_json, PlanRow.goal).where(
                    PlanRow.id.in_(plan_ids)
                )
            ).all()
        }
        project_ids = {row.project_id for row in rows if row.project_id} | {
            project for project, _ in plans.values() if project
        }
        projects = dict(
            session.execute(select(ProjectRow.id, ProjectRow.name).where(ProjectRow.id.in_(project_ids))).all()
        )

    by_job: dict[str, dict] = defaultdict(lambda: {"calls": 0, "cost_usd": 0.0})
    by_model: dict[tuple[str, str], dict] = defaultdict(lambda: {"calls": 0, "tokens": 0, "cost_usd": 0.0})
    by_project: dict[str, dict] = defaultdict(lambda: {"calls": 0, "cost_usd": 0.0})
    by_run: dict[str, dict] = defaultdict(lambda: {"calls": 0, "cost_usd": 0.0})
    unpriced = 0
    cached = [row for row in rows if row.status == "cached"]
    saved = sum(row.saved_usd or 0.0 for row in cached)
    for job, step, provider, model, tokens, cost, project_id, plan_id, run_id, status, _saved in rows:
        job = job or job_for_step(step)  # traces from before jobs were recorded
        # No cost on a call means its model had no price (or it predates prices).
        unknown = cost is None and status != "cached"
        unpriced += unknown
        cost = cost or 0.0
        plan_id = plan_id or run_plans.get(run_id)
        project_id = project_id or (plans.get(plan_id) or (None, ""))[0]
        for bucket in (by_job[job], by_project[project_id or ""]):
            bucket["calls"] += 1
            bucket["cost_usd"] += cost
        model_bucket = by_model[(provider or "", model or "")]
        model_bucket["calls"] += 1
        model_bucket["tokens"] += int(tokens or 0)
        model_bucket["cost_usd"] += cost
        model_bucket["price_known"] = model_bucket.get("price_known", True) and not unknown
        if run_id:
            by_run[run_id]["calls"] += 1
            by_run[run_id]["cost_usd"] += cost
            by_run[run_id]["test"] = (plans.get(plan_id) or (None, ""))[1]

    total = sum(bucket["cost_usd"] for bucket in by_job.values())
    try:
        cap = monthly_cap(current_org_id())
    except Exception:  # noqa: BLE001 - spend is still worth showing without the cap
        cap = None
    return {
        "month": f"{start:%Y-%m}",
        "cost_usd": _rounded(total),
        "calls": len(rows),
        "tokens": sum(bucket["tokens"] for bucket in by_model.values()),
        "unpriced_calls": unpriced,
        "cached_calls": len(cached),
        "saved_usd": _rounded(saved),
        "cap_usd": cap,
        "cap_key": LIMIT_KEY,
        "months": history,
        "by_job": sorted(
            (
                {"job": job, "label": JOBS.get(job, job), "calls": v["calls"], "cost_usd": _rounded(v["cost_usd"])}
                for job, v in by_job.items()
            ),
            key=lambda item: -item["cost_usd"],
        ),
        "by_model": sorted(
            (
                {
                    "provider": provider,
                    "model": model,
                    "calls": v["calls"],
                    "tokens": v["tokens"],
                    "cost_usd": _rounded(v["cost_usd"]),
                    "price_known": v.get("price_known", True),
                }
                for (provider, model), v in by_model.items()
            ),
            key=lambda item: (-item["cost_usd"], -item["calls"]),
        ),
        "by_project": sorted(
            (
                {
                    "project_id": project_id or None,
                    "name": projects.get(project_id, NO_PROJECT if not project_id else "Deleted project"),
                    "calls": v["calls"],
                    "cost_usd": _rounded(v["cost_usd"]),
                }
                for project_id, v in by_project.items()
            ),
            key=lambda item: -item["cost_usd"],
        ),
        "top_runs": sorted(
            (
                {"run_id": run_id, "test": v["test"], "calls": v["calls"], "cost_usd": _rounded(v["cost_usd"])}
                for run_id, v in by_run.items()
            ),
            key=lambda item: -item["cost_usd"],
        )[:10],
    }


class PricesIn(BaseModel):
    prices: dict[str, list[float]]


def _price_view() -> dict:
    saved = ai_prices.saved_prices()
    table = {**ai_prices.DEFAULT_PRICES, **saved}
    return {
        "as_of": ai_prices.PRICES_AS_OF,
        "editable": get_settings().perfagent_access_mode == "local",
        "prices": [
            {
                "model": key,
                "input": value[0],
                "output": value[1],
                "source": "saved" if key in saved else "default",
            }
            for key, value in sorted(table.items())
        ],
    }


@router.get("/api/ai-prices", **doc("GET", "/api/ai-prices"))
def get_prices() -> dict:
    return _price_view()


@router.put("/api/ai-prices", **doc("PUT", "/api/ai-prices"))
def put_prices(body: PricesIn) -> dict:
    if get_settings().perfagent_access_mode != "local":
        raise HTTPException(403, "In hosted workspaces the server operator sets AI prices in ai-prices.json.")
    try:
        ai_prices.save_prices(body.prices)
    except ai_prices.PriceError as exc:
        raise HTTPException(422, str(exc)) from exc
    return _price_view()
