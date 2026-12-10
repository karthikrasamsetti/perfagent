"""Pass rules from history: suggest whole-test limits from a test's own earlier runs.

Only finished, full-load runs count (no smoke runs, stopped runs or recorded sample runs).
Three or more are needed. A latency limit leaves headroom over the slowest of them, rounded
to a figure people can read; an error-rate limit allows a little more than the worst run,
never more than 5%. These are suggestions; Review applies one only when the tester asks.
"""

from __future__ import annotations

import json
import math
from statistics import median

MIN_RUNS = 3
MAX_RUNS = 20
LATENCY_HEADROOM = 1.2


def nice_ceiling(value: float) -> float:
    """Round up to a readable figure: 62.4 -> 70, 312 -> 400, 1.3 -> 1.5, 0.0075 -> 0.008."""
    if value <= 0:
        return 0.0
    power = 10 ** math.floor(math.log10(value))
    for step in (1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 7, 8, 9, 10):
        if value <= step * power + 1e-9:
            return round(step * power, 6)
    return round(10 * power, 6)


def usable(report: dict) -> bool:
    execution = report.get("execution") or {}
    return (
        report.get("status", "finished") == "finished"
        and execution.get("mode", "full") == "full"
        and not execution.get("sample")
    )


def suggest_rules(rows: list[dict], current: list[dict]) -> dict:
    """``rows`` newest first: ``{p95_ms, p99_ms, error_rate}``. ``current`` the plan's thresholds."""
    runs = rows[:MAX_RUNS]
    if len(runs) < MIN_RUNS:
        return {
            "runs": len(runs),
            "needed": MIN_RUNS,
            "suggestions": [],
            "message": f"Suggestions appear after {MIN_RUNS} full runs of this test; it has {len(runs)}.",
        }
    whole = {
        (t.get("metric"), t.get("op")): t
        for t in current
        if not t.get("step") and not t.get("journey") and not t.get("tag") and not t.get("page")
    }
    suggestions = []
    for metric, label in (("p95_ms", "p95 latency"), ("p99_ms", "p99 latency")):
        values = [float(r[metric]) for r in runs if isinstance(r.get(metric), int | float) and r[metric] > 0]
        if len(values) < MIN_RUNS:
            continue
        slowest = max(values)
        limit = nice_ceiling(slowest * LATENCY_HEADROOM)
        existing = whole.get((metric, "<")) or whole.get((metric, "<="))
        suggestions.append(
            {
                "metric": metric,
                "op": "<",
                "value": limit,
                "label": label,
                "current": existing.get("value") if existing else None,
                "why": (
                    f"Your last {len(values)} full runs had {label} from {min(values):g} to {slowest:g} ms "
                    f"(median {median(values):g} ms). {limit:g} ms leaves about "
                    f"{round((limit / slowest - 1) * 100)}% headroom over the slowest."
                ),
            }
        )
    errors = [float(r["error_rate"]) for r in runs if isinstance(r.get("error_rate"), int | float)]
    if len(errors) >= MIN_RUNS:
        worst = max(errors)
        limit = 0.01 if worst <= 0.005 else min(0.05, nice_ceiling(worst * 1.5))
        existing = whole.get(("error_rate", "<")) or whole.get(("error_rate", "<="))
        suggestions.append(
            {
                "metric": "error_rate",
                "op": "<",
                "value": limit,
                "label": "error rate",
                "current": existing.get("value") if existing else None,
                "why": (
                    f"Your last {len(errors)} full runs had an error rate of at most {worst * 100:.2f}%. "
                    + (
                        "Below 1% keeps room for an occasional failed request."
                        if limit == 0.01
                        else f"Below {limit * 100:g}% allows a little more than the worst run."
                        + (" Errors this high are worth fixing first." if worst > 0.02 else "")
                    )
                ),
            }
        )
    return {
        "runs": len(runs),
        "needed": MIN_RUNS,
        "suggestions": suggestions,
        "message": f"Based on the last {len(runs)} full runs of this test.",
    }


def history_rows(session, plan_id: str) -> list[dict]:
    from perfagent.db import RunResultRow

    rows = []
    query = (
        session.query(RunResultRow)
        .filter(RunResultRow.plan_id == plan_id)
        .order_by(RunResultRow.created_at.desc(), RunResultRow.id.desc())
    )
    for row in query.yield_per(50):
        try:
            report = json.loads(row.report_json or "{}")
        except ValueError:
            continue
        if not usable(report):
            continue
        rows.append({"p95_ms": row.p95_ms, "p99_ms": row.p99_ms, "error_rate": row.error_rate})
        if len(rows) >= MAX_RUNS:
            break
    return rows


__all__ = ["MIN_RUNS", "history_rows", "nice_ceiling", "suggest_rules", "usable"]
