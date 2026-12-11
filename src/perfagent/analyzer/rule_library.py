"""Requirements library (SCR-3): which tests use each saved pass-rule set, and whether they meet it.

A saved set ("Checkout p95 under 800 ms") is a list of pass rules. A test *uses* a set when its
own pass rules contain every rule of the set (same metric, scope, comparison and limit), or
*partly* when it has some of them. For every test that uses a set, the latest finished full
run is judged against the set's own rules from the values the run measured, so a test whose
rule was later loosened still shows that it misses the requirement. Nothing here calls AI.
"""

from __future__ import annotations

import json

from perfagent import fastjson
from perfagent.analyzer.verdict import _compare

MAX_PLANS = 2000
MAX_RUNS = 5000


def rule_key(rule: dict) -> tuple:
    return (
        str(rule.get("metric") or ""),
        str(rule.get("op") or ""),
        round(float(rule.get("value", rule.get("target", 0)) or 0), 6),
        str(rule.get("step") or ""),
        str(rule.get("journey") or ""),
        str(rule.get("tag") or ""),
        str(rule.get("page") or ""),
    )


def _scope_key(rule: dict) -> tuple:
    return (
        str(rule.get("metric") or ""),
        str(rule.get("step") or ""),
        str(rule.get("journey") or ""),
        str(rule.get("tag") or ""),
        str(rule.get("page") or ""),
    )


def rule_label(rule: dict) -> str:
    """'p95 ≤ 800 ms', 'error rate < 1%', with ' for <step>' when scoped."""
    op = {"<=": "≤", ">=": "≥"}.get(rule.get("op", ""), rule.get("op", ""))
    metric = str(rule.get("metric") or "")
    value = float(rule.get("value", 0) or 0)
    if metric in ("error_rate", "checks_rate"):
        text = f"{'error rate' if metric == 'error_rate' else 'checks passed'} {op} {value * 100:g}%"
    elif metric == "page_error_rate":
        text = f"page errors {op} {value * 100:g}%"
    elif metric == "ws_session_error_rate":
        text = f"failed WebSocket sessions {op} {value * 100:g}%"
    elif metric == "grpc_error_rate":
        text = f"failed gRPC calls {op} {value * 100:g}%"
    elif metric.startswith("grpc_"):
        text = f"gRPC call {metric.removeprefix('grpc_').removesuffix('_ms')} {op} {value:g} ms"
    elif metric.startswith("ws_"):
        text = f"WebSocket {metric.removeprefix('ws_').removesuffix('_ms').replace('_', ' ')} {op} {value:g} ms"
    elif metric == "cls_p75":
        text = f"CLS p75 {op} {value:g}"
    elif metric.endswith(("_p75_ms", "_p95_ms")) and metric.split("_")[0] in ("lcp", "fcp", "ttfb"):
        text = f"{metric.split('_')[0].upper()} {metric.split('_')[1]} {op} {value:g} ms"
    else:
        text = f"{metric.removesuffix('_ms')} {op} {value:g} ms"
    scope = (
        rule.get("step")
        or rule.get("journey")
        or (f"requests tagged {rule['tag']}" if rule.get("tag") else "")
        or (f"page {rule['page']}" if rule.get("page") else "")
    )
    return text + (f" for {scope}" if scope else "")


def uses(plan_rules: list[dict], set_rules: list[dict]) -> str | None:
    """'all' when the plan has every rule of the set, 'some' for part of it, else None."""
    if not set_rules:
        return None
    have = {rule_key(rule) for rule in plan_rules}
    found = sum(rule_key(rule) in have for rule in set_rules)
    return "all" if found == len(set_rules) else "some" if found else None


def judge(set_rules: list[dict], checks: list[dict]) -> dict:
    """Judge a set against a run's measured checks: met, missed, or unknown (not measured)."""
    actual = {_scope_key(check): check.get("actual") for check in checks if check.get("actual") is not None}
    missed, unknown = [], []
    for rule in set_rules:
        value = actual.get(_scope_key(rule))
        if value is None:
            unknown.append(rule_label(rule))
        elif not _compare(float(value), str(rule.get("op")), float(rule.get("value", 0) or 0)):
            missed.append(rule_label(rule))
    outcome = "missed" if missed else "unknown" if unknown else "met"
    return {"outcome": outcome, "missed": missed, "unknown": unknown}


def _latest_full_runs(session, plan_ids: set[str]) -> dict[str, tuple]:
    from perfagent.db import RunResultRow

    latest: dict[str, tuple] = {}
    if not plan_ids:
        return latest
    rows = (
        session.query(RunResultRow)
        .filter(RunResultRow.plan_id.in_(plan_ids))
        .order_by(RunResultRow.created_at.desc(), RunResultRow.id.desc())
        .limit(MAX_RUNS)
        .all()
    )
    for row in rows:
        if row.plan_id in latest:
            continue
        try:
            report = fastjson.loads(row.report_json or "{}")
        except ValueError:
            continue
        execution = report.get("execution") or {}
        if report.get("status", "finished") != "finished" or execution.get("mode", "full") != "full":
            continue
        latest[row.plan_id] = (row, (report.get("verdict") or {}).get("checks") or [])
    return latest


def library_usage(session, profiles: list[dict]) -> list[dict]:
    """For each saved set: the tests that use it and how their latest full run measures up."""
    from perfagent.db import PlanRow
    from perfagent.db.models import ProjectRow

    projects = {row.id: row.name for row in session.query(ProjectRow).all()}
    plans = []
    for plan in (
        session.query(PlanRow)
        .filter(PlanRow.project_id.is_not(None))
        .order_by(PlanRow.created_at.desc())
        .limit(MAX_PLANS)
    ):
        try:
            model = json.loads(plan.load_model_json or "{}")
        except ValueError:
            continue
        plans.append((plan, model))

    matches: list[tuple[dict, list[tuple]]] = []
    wanted: set[str] = set()
    for profile in profiles:
        found = []
        for plan, model in plans:
            how = uses(model.get("thresholds") or [], profile.get("thresholds") or [])
            if how:
                found.append((plan, model, how))
                wanted.add(plan.id)
        matches.append((profile, found))

    latest = _latest_full_runs(session, wanted)
    result = []
    for profile, found in matches:
        tests = []
        for plan, model, how in found:
            entry = {
                "plan_id": plan.id,
                "project_id": plan.project_id,
                "project_name": projects.get(plan.project_id, ""),
                "test_name": model.get("test_name") or plan.goal or "Test " + plan.id[:8],
                "uses": how,
                "latest": None,
            }
            if plan.id in latest:
                row, checks = latest[plan.id]
                entry["latest"] = {
                    "run_id": row.id,
                    "at": row.created_at.isoformat(),
                    **judge(profile.get("thresholds") or [], checks),
                }
            tests.append(entry)
        outcomes = [t["latest"]["outcome"] for t in tests if t["latest"]]
        result.append(
            {
                "id": profile["id"],
                "tests": tests,
                "met": outcomes.count("met"),
                "missed": outcomes.count("missed"),
                "not_run": len(tests) - len(outcomes),
            }
        )
    return result


__all__ = ["judge", "library_usage", "rule_key", "rule_label", "uses"]
