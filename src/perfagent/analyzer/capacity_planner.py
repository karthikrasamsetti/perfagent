"""Capacity planner (SCR-5): "how much load can this test's system take?" from its past runs.

Every finished full run of a test is split into its planned load stages (see capacity.py).
Each stage that was measured and judged against the test's whole-test p95 and error-rate
rules becomes one point: load, throughput, p95, error rate and whether it stayed within the
rules. From those points:

  proven       the highest load that stayed within the rules, in any run
  first_break  the lowest load that broke them
  points       every judged point, for the what-if calculator in the UI

Nothing is extrapolated beyond the highest load tested, and nothing here calls AI.
Points of the unit the latest run used (VUs, req/s or iterations/s) are kept; a test whose
load model changed unit keeps only the comparable runs.
"""

from __future__ import annotations

from perfagent import fastjson
from perfagent.analyzer.capacity import stage_findings

MAX_RUNS = 40


def _points(report: dict, run_id: str, at: str) -> tuple[list[dict], list[str]]:
    capacity = stage_findings(
        report.get("execution") or {},
        report.get("snapshot") or {},
        report.get("samples") or [],
        report.get("verdict") or {},
        report.get("status", "finished"),
    )
    if not capacity or not capacity.get("rules"):
        return [], []
    points = []
    # A ramp counts only when its target is never held: otherwise the hold measures that load.
    held = {stage["target_load"] for stage in capacity["stages"] if stage["kind"] == "hold"}
    for stage in capacity["stages"]:
        if stage["kind"] == "ramp_up" and stage["target_load"] in held:
            continue
        if not stage.get("covered") or stage.get("within_rules") is None or not stage.get("unit"):
            continue
        if stage["kind"] not in ("hold", "ramp_up") or not stage["target_load"]:
            continue
        points.append(
            {
                "load": stage["target_load"],
                "unit": stage["unit"],
                "kind": stage["kind"],
                "rps": stage["rps"],
                "p95_ms": stage["p95_ms"],
                "error_rate": stage["error_rate"],
                "within": stage["within_rules"],
                "breaches": [f"{b['rule']}: {b['measured']}" for b in stage.get("breaches") or []],
                "run_id": run_id,
                "at": at,
            }
        )
    return points, [rule["label"] for rule in capacity["rules"]]


def test_capacity(session, plan_id: str) -> dict:
    from perfagent.db import RunResultRow

    rows = (
        session.query(RunResultRow)
        .filter(RunResultRow.plan_id == plan_id)
        .order_by(RunResultRow.created_at.desc(), RunResultRow.id.desc())
        .limit(MAX_RUNS)
        .all()
    )
    points: list[dict] = []
    rules: list[str] = []
    runs = 0
    for row in rows:
        try:
            report = fastjson.loads(row.report_json or "{}")
        except ValueError:
            continue
        execution = report.get("execution") or {}
        if report.get("status", "finished") != "finished" or execution.get("mode", "full") != "full":
            continue
        found, labels = _points(report, row.id, row.created_at.isoformat())
        if not found:
            continue
        runs += 1
        rules = rules or labels  # the newest judged run's rules
        points.extend(found)
    unit = points[0]["unit"] if points else None
    points = [point for point in points if point["unit"] == unit]
    passing = [p for p in points if p["within"]]
    failing = [p for p in points if not p["within"]]
    proven = max(passing, key=lambda p: (p["load"], p["at"])) if passing else None
    first_break = min(failing, key=lambda p: (p["load"], p["at"])) if failing else None
    # A load at or below the proven one failed in some run: that load is not reliably fine.
    unstable = bool(proven and first_break and first_break["load"] <= proven["load"])
    return {
        "plan_id": plan_id,
        "unit": unit,
        "rules": rules,
        "runs": runs,
        "points": sorted(points, key=lambda p: (p["load"], p["at"])),
        "proven": proven,
        "first_break": first_break,
        "unstable": unstable,
    }


__all__ = ["test_capacity"]
