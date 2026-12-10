"""Release timeline (SCR-4): each release's decision and key numbers, newest first.

One entry per release label and environment: the latest full run of each test for that
release, its release decision (ready, blocked or needs evidence) and its p95, error rate and
throughput, with the change in p95 from the previous release of the same test.
"""

from __future__ import annotations

import json

MAX_RUNS = 500
MAX_RELEASES = 30
_ORDER = {"blocked": 0, "needs_evidence": 1, "ready": 2}


def build_timeline(session, project_id: str, readiness) -> dict:
    from perfagent.db import PlanRow, RunResultRow

    rows = (
        session.query(RunResultRow, PlanRow)
        .join(PlanRow, PlanRow.id == RunResultRow.plan_id)
        .filter(PlanRow.project_id == project_id)
        .order_by(RunResultRow.created_at.desc(), RunResultRow.id.desc())
        .limit(MAX_RUNS)
        .all()
    )
    releases: dict[tuple[str, str], dict] = {}
    seen: set[tuple[str, str, str]] = set()
    for row, plan in rows:
        try:
            report = json.loads(row.report_json or "{}")
        except ValueError:
            continue
        execution = report.get("execution") or {}
        if report.get("status", "finished") != "finished" or execution.get("mode", "full") != "full":
            continue
        label = (execution.get("release_label") or "").strip()
        if not label:
            continue
        environment = (execution.get("environment") or "Unlabeled").strip()
        key = (label, environment)
        if (label, environment, row.plan_id) in seen:
            continue  # an earlier run of the same test for this release: the latest one decides
        seen.add((label, environment, row.plan_id))
        entry = releases.setdefault(
            key,
            {"release": label, "environment": environment, "date": row.created_at.isoformat(), "tests": []},
        )
        try:
            status = readiness(session, row, report)["status"]
        except Exception:  # noqa: BLE001 - one bad report must not hide the timeline
            status = None
        model = json.loads(plan.load_model_json or "{}")
        entry["tests"].append(
            {
                "plan_id": row.plan_id,
                "test_name": model.get("test_name") or plan.goal or "Test " + row.plan_id[:8],
                "run_id": row.id,
                "verdict": row.verdict,
                "release_status": status,
                "p95_ms": row.p95_ms,
                "error_rate": row.error_rate,
                "rps": row.rps,
            }
        )
        if len(releases) > MAX_RELEASES:
            break
    timeline = sorted(releases.values(), key=lambda r: r["date"], reverse=True)[:MAX_RELEASES]
    # Change in p95 from the previous (older) release of the same test and environment.
    previous: dict[tuple[str, str], float] = {}
    for entry in reversed(timeline):
        for test in entry["tests"]:
            key = (test["plan_id"], entry["environment"])
            before = previous.get(key)
            test["p95_change"] = (test["p95_ms"] / before - 1) if before else None
            if test["p95_ms"]:
                previous[key] = test["p95_ms"]
    for entry in timeline:
        statuses = [t["release_status"] for t in entry["tests"]]
        known = [s for s in statuses if s in _ORDER]
        entry["decision"] = min(known, key=_ORDER.get) if known else None
        entry["tests"].sort(key=lambda t: (_ORDER.get(t["release_status"], 3), t["test_name"].casefold()))
    return {"releases": timeline}


__all__ = ["build_timeline"]
