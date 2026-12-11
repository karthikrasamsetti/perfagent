"""The sample project: a finished-looking project a new user adds with one click.

It is copied from fixtures recorded once from real runs against the practice shop
(scripts/record_sample_runs.py): the plan, a smoke run and full runs for releases 1.3,
1.4 and 1.5, with 1.4 approved as the release baseline. Nothing is sent to any site.

The script is generated and frozen here, from the recorded plan, so its workload version
is always the one this build of PerfAgent computes; every copied report is rewritten to
carry it. Otherwise a change to the generator would silently empty trends and comparisons.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from functools import cache
from pathlib import Path

from sqlalchemy import text

from perfagent import fastjson
from perfagent.analyzer.release import ReleaseBudgets, environment
from perfagent.api.projects import SAMPLE_KEY_PREFIX, ProjectBody
from perfagent.api.run_inputs import freeze_script
from perfagent.contracts.artifacts import PlanArtifact
from perfagent.contracts.load_model import LoadModel
from perfagent.data import load_data
from perfagent.db import DataFileRow, PlanRow, RunResultRow, ScriptRow
from perfagent.db.models import ProjectRow, ReleasePolicyRow
from perfagent.generator import generate_script
from perfagent.gitexport import slugify

SAMPLE_VERSION = 1
SAMPLE_KEY = f"{SAMPLE_KEY_PREFIX}v{SAMPLE_VERSION}"
SAMPLE_NAME = "Sample shop"
SAMPLE_DESCRIPTION = (
    "A finished example: a checkout journey on the practice shop, run for releases 1.3, 1.4 and 1.5. "
    "Explore its reports, then delete it when you no longer need it."
)
BASELINE_RELEASE = "1.4"
# Absolute limits a shop checkout should meet, plus the allowed p95 increase over the baseline.
SAMPLE_BUDGETS = {"max_p95_ms": 500.0, "max_error_percent": 1.0, "max_p95_regression_percent": 25.0}
# Run label -> when it finished, before now. The smoke test ran just before release 1.3.
SCHEDULE = {
    "smoke": timedelta(days=6, minutes=20),
    "1.3": timedelta(days=6),
    "1.4": timedelta(days=3),
    "1.5": timedelta(days=1),
}
_FIXTURES = Path(__file__).resolve().parent


@cache
def _fixtures() -> tuple[dict, str, dict[str, dict]]:
    plan = json.loads((_FIXTURES / "plan.json").read_text(encoding="utf-8"))
    accounts = (_FIXTURES / "practice-users.csv").read_text(encoding="utf-8")
    runs = {label: json.loads((_FIXTURES / "runs" / f"{label}.json").read_text(encoding="utf-8")) for label in SCHEDULE}
    return plan, accounts, runs


def sample_plan(session) -> PlanRow | None:
    """The current organization's sample test, if it has added one."""
    return session.query(PlanRow).filter(PlanRow.source_key == SAMPLE_KEY).order_by(PlanRow.created_at).first()


def latest_run_id(session, plan_id: str) -> str | None:
    row = (
        session.query(RunResultRow.id)
        .filter(RunResultRow.plan_id == plan_id)
        .order_by(RunResultRow.created_at.desc(), RunResultRow.id.desc())
        .first()
    )
    return row.id if row else None


def _summary(plan: PlanRow, session, *, created: bool) -> dict:
    return {
        "project_id": plan.project_id,
        "plan_id": plan.id,
        "latest_run_id": latest_run_id(session, plan.id),
        "created": created,
    }


def _free_name(session) -> str:
    taken = {name.strip().casefold() for (name,) in session.query(ProjectRow.name)}
    name, number = SAMPLE_NAME, 2
    while name.casefold() in taken:
        name, number = f"{SAMPLE_NAME} {number}", number + 1
    return name


def seed_sample_project(session) -> dict:
    """Add the sample project to the current organization, once. The caller commits.

    Returns ``{project_id, plan_id, latest_run_id, created}``; ``created`` is false when
    the organization already has it.
    """
    if session.get_bind().dialect.name == "postgresql":
        # The same lock project creation takes, so two clicks cannot add two samples.
        session.execute(text("LOCK TABLE projects IN SHARE ROW EXCLUSIVE MODE"))
    if (existing := sample_plan(session)) is not None:
        return _summary(existing, session, created=False)

    recorded, accounts, runs = _fixtures()
    now = datetime.now(timezone.utc)
    started = now - SCHEDULE["smoke"] - timedelta(minutes=10)
    model = LoadModel.model_validate(recorded["load_model"])
    target = model.target_base_url

    dataset = load_data(model.data_file.filename, accounts)
    data = DataFileRow(
        filename=model.data_file.filename,
        source_format=dataset.source_format,
        columns_csv=",".join(dataset.fields),
        row_count=dataset.row_count,
        content=accounts,
        created_at=started,
    )
    session.add(data)
    session.flush()
    model.data_file.data_file_id = data.id

    name = _free_name(session)
    form = ProjectBody(name=name, description=SAMPLE_DESCRIPTION, target_url=target, environment=model.environment)
    settings = {
        **form.model_dump(exclude={"name", "description"}),
        "framework_name": slugify(name, "framework name"),
        "sample": {"version": SAMPLE_VERSION, "data_file_id": data.id},
    }
    project = ProjectRow(
        name=name, description=SAMPLE_DESCRIPTION, settings_json=json.dumps(settings), created_at=started
    )
    session.add(project)
    session.flush()

    plan = PlanRow(
        project_id=project.id,
        source_key=SAMPLE_KEY,
        target_base_url=target,
        goal=recorded["goal"],
        load_model_json=model.model_dump_json(),
        review_sources_json=json.dumps(recorded["review_sources"]),
        created_at=started,
    )
    session.add(plan)
    session.flush()
    script = generate_script(PlanArtifact(id=plan.id, load_model=model), tool="k6")
    script_row = ScriptRow(
        id=script.id,
        plan_id=plan.id,
        tool=script.tool,
        filename=script.filename,
        content=script.content,
        created_at=started,
    )
    session.add(script_row)
    session.flush()
    frozen = json.loads(freeze_script(session, script_row, model, generated=True).metadata_json)

    ids = {fixture["recorded_run_id"]: uuid.uuid4().hex for fixture in runs.values()}
    rows = {}
    for label, before in SCHEDULE.items():
        fixture = runs[label]
        finished = now - before
        report = json.loads(json.dumps(fixture["report"]))
        execution = report["execution"]
        shift = finished.timestamp() - (execution.get("run_end_ts") or finished.timestamp())
        for key in ("run_start_ts", "run_end_ts"):
            if execution.get(key) is not None:
                execution[key] += shift
        execution.update(
            workload_version=frozen["workload_version"],
            data_version=frozen["data_version"],
            plan_id=plan.id,
            baseline_id=ids.get(execution.get("baseline_id")),
            sample=True,
        )
        report.update(
            run_id=ids[fixture["recorded_run_id"]],
            plan_id=plan.id,
            script_id=script_row.id,
            target=target,
            baseline_id=ids.get(report.get("baseline_id")),
        )
        row = RunResultRow(
            id=report["run_id"],
            plan_id=plan.id,
            target_base_url=target,
            created_at=finished,
            report_json=json.dumps(report, allow_nan=False),
            **{**fixture["row"], "goal": plan.goal},
        )
        session.add(row)
        rows[label] = row
    session.flush()

    baseline = rows[BASELINE_RELEASE]
    session.add(
        ReleasePolicyRow(
            plan_id=plan.id,
            environment=environment(fastjson.loads(baseline.report_json)),
            baseline_id=baseline.id,
            budgets_json=ReleaseBudgets.model_validate(SAMPLE_BUDGETS).model_dump_json(),
            approved_at=(baseline.created_at + timedelta(minutes=30)).replace(tzinfo=None),
        )
    )
    session.flush()
    return {"project_id": project.id, "plan_id": plan.id, "latest_run_id": rows["1.5"].id, "created": True}


__all__ = ["SAMPLE_KEY", "latest_run_id", "sample_plan", "seed_sample_project"]
