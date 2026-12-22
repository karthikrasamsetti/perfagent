"""Release timeline (SCR-4): each release's decision and key numbers, newest first.

One entry per release label and environment: the latest full run of each test for that
release (local, CI or imported; never a smoke run), its release decision (ready, blocked or needs evidence) and its p95, error rate and
throughput, with the change in p95 from the previous release of the same test.

A test with an approved baseline in that environment that has no run for the release is listed
under "missing", and the release cannot be Ready until it runs: otherwise a release could look
ready while one of its tests was never run.
"""

from __future__ import annotations

import json

from perfagent import fastjson

MAX_RUNS = 500
MAX_RELEASES = 30
_ORDER = {"blocked": 0, "needs_evidence": 1, "ready": 2}


def _test_name(plan) -> str:
    try:
        model = json.loads(plan.load_model_json or "{}")
    except ValueError:
        model = {}
    return model.get("test_name") or plan.goal or "Test " + plan.id[:8]


def build_timeline(session, project_id: str, readiness) -> dict:
    from perfagent.db import PlanRow, RunResultRow
    from perfagent.db.models import ReleasePolicyRow

    rows = (
        session.query(RunResultRow, PlanRow)
        .join(PlanRow, PlanRow.id == RunResultRow.plan_id)
        .filter(
            PlanRow.project_id == project_id,
            RunResultRow.run_status == "finished",
            # Full local runs, and CI or imported results (mode "external"); smoke runs never decide.
            RunResultRow.run_mode.in_(("full", "external")),
            RunResultRow.release_label != "",
        )
        .order_by(RunResultRow.created_at.desc(), RunResultRow.id.desc())
        .limit(MAX_RUNS)
        .all()
    )
    releases: dict[tuple[str, str], dict] = {}
    seen: set[tuple[str, str, str]] = set()
    for row, plan in rows:
        # The summary columns pick the runs; a report is read only for a run that is shown.
        label = row.release_label
        environment = row.environment or "Unlabeled"
        key = (label, environment)
        if (label, environment, row.plan_id) in seen:
            continue  # an earlier run of the same test for this release: the latest one decides
        try:
            report = fastjson.loads(row.report_json or "{}")
        except ValueError:
            continue
        if (report.get("execution") or {}).get("tier", "load") != "load":
            continue  # a pipeline's smoke tier checks the journey works, not the release's load
        seen.add((label, environment, row.plan_id))
        entry = releases.setdefault(
            key,
            {"release": label, "environment": environment, "date": row.created_at.isoformat(), "tests": []},
        )
        entry.setdefault("_scope", row.environment.lower())
        entry.setdefault("_latest", row.created_at)
        try:
            status = readiness(session, row, report)["status"]
        except Exception:  # noqa: BLE001 - one bad report must not hide the timeline
            status = None
        entry["tests"].append(
            {
                "plan_id": row.plan_id,
                "test_name": _test_name(plan),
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
    policies = (
        session.query(ReleasePolicyRow, PlanRow)
        .join(PlanRow, PlanRow.id == ReleasePolicyRow.plan_id)
        .filter(PlanRow.project_id == project_id)
        .all()
    )
    for entry in timeline:
        scope, latest = entry.pop("_scope"), entry.pop("_latest")
        ran = {test["plan_id"] for test in entry["tests"]}
        entry["missing"] = sorted(
            (
                {"plan_id": plan.id, "test_name": _test_name(plan)}
                for policy, plan in policies
                if policy.environment == scope and policy.approved_at <= latest and plan.id not in ran
            ),
            key=lambda test: test["test_name"].casefold(),
        )
        statuses = [t["release_status"] for t in entry["tests"]] + ["needs_evidence"] * len(entry["missing"])
        known = [s for s in statuses if s in _ORDER]
        entry["decision"] = min(known, key=_ORDER.get) if known else None
        entry["tests"].sort(key=lambda t: (_ORDER.get(t["release_status"], 3), t["test_name"].casefold()))
    return {"releases": timeline}


__all__ = ["build_timeline"]
