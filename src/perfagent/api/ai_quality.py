"""AI quality (AI-6): evaluation scores over time, AI cost per test and the cases that failed.

GET /api/ai-quality   scores of the evaluation sets without AI (computed now, cached),
                      saved runs (``--save``), and AI calls, tokens and cost over the last 30 days
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter
from sqlalchemy import func, select

from perfagent.api.docs import doc
from perfagent.db import PlanRow, get_session
from perfagent.db.models import AuditRow

router = APIRouter()
_CACHE: dict[str, tuple[float, dict]] = {}
CACHE_SECONDS = 600
SETS = {
    "plan": "Plan quality",
    "describe": "Describe accuracy",
    "report": "Report narratives",
    "verify": "Verify diagnoses",
}


def rules_scores() -> dict:
    """Every set scored without AI. Cheap, deterministic, cached for ten minutes."""
    cached = _CACHE.get("rules")
    if cached and time.monotonic() - cached[0] < CACHE_SECONDS:
        return cached[1]
    from perfagent.evaluation.describe_set import load_describe_cases, rules_chooser, run_describe_set
    from perfagent.evaluation.history import failed_checks
    from perfagent.evaluation.plan_set import load_cases, rules_planner, run_set
    from perfagent.evaluation.report_set import load_report_cases, rules_writer, run_report_set
    from perfagent.evaluation.verify_set import load_verify_cases, rules_diagnoser, run_verify_set

    results = {
        "plan": run_set(rules_planner, load_cases(), name="rules").to_dict(),
        "describe": run_describe_set(rules_chooser, load_describe_cases(), name="rules").to_dict(),
        "report": run_report_set(rules_writer, load_report_cases(), name="rules").to_dict(),
        "verify": run_verify_set(rules_diagnoser, load_verify_cases(), name="rules").to_dict(),
    }
    scores = {
        key: {"score": value["score"], "cases": len(value["cases"]), "failed": failed_checks(value)}
        for key, value in results.items()
    }
    _CACHE["rules"] = (time.monotonic(), scores)
    return scores


def ai_cost(days: int = 30) -> dict:
    since = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=days)
    with get_session() as session:
        rows = session.execute(
            select(
                AuditRow.action,
                func.count(),
                func.coalesce(func.sum(AuditRow.tokens), 0),
                func.coalesce(func.sum(AuditRow.cost_usd), 0.0),
            )
            .where(AuditRow.created_at >= since, AuditRow.tokens > 0)
            .group_by(AuditRow.action)
        ).all()
        tests = (
            session.scalar(
                select(func.count())
                .select_from(PlanRow)
                .where(PlanRow.created_at >= since, PlanRow.project_id.is_not(None))
            )
            or 0
        )
    by_step = sorted(
        (
            {"action": action, "calls": calls, "tokens": int(tokens), "cost_usd": round(float(cost), 4)}
            for action, calls, tokens, cost in rows
        ),
        key=lambda row: -row["cost_usd"],
    )
    total = sum(row["cost_usd"] for row in by_step)
    return {
        "days": days,
        "calls": sum(row["calls"] for row in by_step),
        "tokens": sum(row["tokens"] for row in by_step),
        "cost_usd": round(total, 4),
        "tests_created": tests,
        "cost_per_test_usd": round(total / tests, 4) if tests else None,
        "by_step": by_step[:12],
    }


@router.get("/api/ai-quality", **doc("GET", "/api/ai-quality"))
def ai_quality() -> dict:
    from perfagent.evaluation.history import latest_by_model, load_history, score_drops

    history = load_history()
    rules = rules_scores()
    sets = []
    for key, title in SETS.items():
        runs = [entry for entry in history if entry["set"] == key]
        ai_runs = [entry for entry in runs if entry.get("planner") == "ai"]
        sets.append(
            {
                "set": key,
                "title": title,
                "rules": rules[key],
                "latest_ai": ai_runs[-1] if ai_runs else None,
                "history": [
                    {"at": e["at"], "planner": e["planner"], "model": e.get("model", ""), "score": e["score"]}
                    for e in runs[-30:]
                ],
            }
        )
    titles = dict(SETS)
    models = [{**row, "title": titles.get(row["set"], row["set"])} for row in latest_by_model(history)]
    drops = [{**row, "title": titles.get(row["set"], row["set"])} for row in score_drops(history)]
    return {"sets": sets, "cost": ai_cost(), "saved_runs": len(history), "models": models, "drops": drops}


__all__ = ["ai_cost", "router", "rules_scores"]
