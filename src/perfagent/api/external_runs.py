"""Durable external run tracking. Poll leases expire after an interrupted worker."""
import asyncio
import json
import logging
import time
from contextlib import asynccontextmanager

from fastapi import APIRouter, HTTPException
from sqlalchemy import select, update
from starlette.concurrency import run_in_threadpool

from perfagent.api.docs import doc
from perfagent.api.access import require_local_execution
from perfagent.config import get_settings
from perfagent.db import PlanRow, get_session
from perfagent.db.models import ExternalRunRow, ProjectRow

router = APIRouter()
logger = logging.getLogger(__name__)


def record_dispatch(plan_id, config, release):
    with get_session() as session:
        plan = session.get(PlanRow, plan_id)
        if plan is None or not plan.project_id:
            return None
        row = ExternalRunRow(project_id=plan.project_id, plan_id=plan_id,
                             configuration=dict(config), release=release, phase="dispatching",
                             detail="Awaiting the provider run ID. Check the pipeline before relaunching.")
        session.add(row)
        session.commit()
        return row.id


def update_run(tracking_id, **changes):
    if not tracking_id:
        return
    with get_session() as session:
        session.execute(update(ExternalRunRow).where(ExternalRunRow.id == tracking_id).values(**changes))
        session.commit()


def _public(row):
    config = row.configuration
    provider = config.get("provider", "GitHub Actions")
    url = config.get("pipeline_url", "")
    if provider == "GitHub Actions":
        url = "https://github.com/" + config["repository"] + "/actions"
        if row.provider_run:
            url += "/runs/" + row.provider_run
    return {
        "id": row.id, "project_id": row.project_id, "plan_id": row.plan_id, "provider": provider,
        "created_at": row.created_at.isoformat(), "configuration": config, "release": row.release, "latest_telemetry": row.latest_telemetry,
        "status": row.phase, "conclusion": row.conclusion, "report_id": row.report_id,
        "detail": row.detail, "url": url, "run_id": row.provider_run,
    }


@router.get("/api/external-runs", **doc("GET", "/api/external-runs"))
def recent_external_runs():
    require_local_execution()
    with get_session() as session:
        return {"runs": [_public(row) for row in session.scalars(select(ExternalRunRow)
            .order_by(ExternalRunRow.created_at.desc()).limit(100))]}


def _scoped(session, project_id, job_id):
    row = session.get(ExternalRunRow, job_id)
    if row is None or row.project_id != project_id:
        raise HTTPException(404, "External run not found.")
    return row


@router.get("/api/projects/{project_id}/external-runs/{job_id}", **doc("GET", "/api/projects/{project_id}/external-runs/{job_id}"))
def external_run(project_id: str, job_id: str):
    require_local_execution()
    with get_session() as session:
        return _public(_scoped(session, project_id, job_id))


@router.post("/api/projects/{project_id}/external-runs/{job_id}/retry", **doc("POST", "/api/projects/{project_id}/external-runs/{job_id}/retry"))
def retry_external_run(project_id: str, job_id: str):
    require_local_execution()
    with get_session() as session:
        row = _scoped(session, project_id, job_id)
        if not row.provider_run or row.phase not in ("tracking_failed", "import_failed"):
            raise HTTPException(409, "This run is not awaiting a retry.")
        row.phase = "importing" if row.conclusion else "queued"
        row.next_check = time.time()
        row.failures = 0
        row.detail = ""
        session.commit()
        return _public(row)


def _claim():
    now = time.time()
    with get_session() as session:
        row = session.scalars(select(ExternalRunRow).where(ExternalRunRow.next_check <= now)
                              .order_by(ExternalRunRow.next_check).limit(1)).first()
        if row is None:
            return None
        # The deadline is also a fencing token for a slow or restarted worker.
        lease = now + 300
        changed = session.execute(update(ExternalRunRow).where(
            ExternalRunRow.id == row.id, ExternalRunRow.next_check == row.next_check
        ).values(next_check=lease))
        if changed.rowcount != 1:
            session.rollback()
            return None
        data = _public(row)
        data.update(failures=row.failures, lease=lease)
        session.commit()
        return data


def _finish(job, **changes):
    with get_session() as session:
        session.execute(update(ExternalRunRow).where(ExternalRunRow.id == job["id"],
            ExternalRunRow.next_check == job["lease"]).values(**changes))
        session.commit()


async def reconcile_one():
    from perfagent.api import github_actions as github
    require_local_execution()
    job = await run_in_threadpool(_claim)
    if not job:
        return False
    changes = {}
    try:
        config = job["configuration"]
        if config.get("provider") == "Azure Pipelines":
            from perfagent.api.azure_pipelines import reconcile_azure
            changes = await reconcile_azure(job)
            await run_in_threadpool(_finish, job, **changes)
            return True
        with get_session() as session:
            project = session.get(ProjectRow, job["project_id"])
            connection = json.loads(project.settings_json).get(github.CONNECTION)
        if not connection and config.get("uses_saved_connection"):
            raise HTTPException(409, "Reconnect the repository used to start this run.")
        if connection and connection["repository"].casefold() != config["repository"].casefold():
            raise HTTPException(409, "Reconnect the repository used to start this run.")
        status = await run_in_threadpool(github._run_status, config, connection, int(job["run_id"]))
        changes.update(phase=status["status"], conclusion=status.get("conclusion"), detail="")
        if status["status"] == "completed":
            changes["phase"] = "importing"
            result = await github._import_run(job["plan_id"], int(job["run_id"]), config,
                                              connection, job["release"], status)
            if job["release"].startswith("scheduled-"):
                from perfagent.api.schedules import notify_regression
                await run_in_threadpool(notify_regression, result["run_id"])
            changes.update(phase="report_ready", report_id=result["run_id"], next_check=None, failures=0)
            if config.get("reviewed_commit") and status.get("commit") != config["reviewed_commit"]:
                changes["detail"] = "The runner commit differs from the commit reviewed at launch."
        else:
            changes.update(next_check=time.time()+5, failures=0)
    except Exception as error:
        failures = job["failures"] + 1
        if not isinstance(error, HTTPException):
            logger.exception("external_run.poll_failed", extra={"external_run": job["id"]})
        detail = str(error.detail) if isinstance(error, HTTPException) else "Could not retrieve the external run."
        importing = changes.get("phase") == "importing" or job.get("conclusion")
        changes.update(detail=detail[:500], failures=failures, next_check=time.time()+min(60, 2**failures))
        if failures >= 5:
            changes.update(phase="import_failed" if importing else "tracking_failed", next_check=None)
    await run_in_threadpool(_finish, job, **changes)
    return True


async def _wait_for_stop(stop, seconds):
    try:
        await asyncio.wait_for(stop.wait(), timeout=seconds)
    except TimeoutError:
        pass


async def _watch(stop):
    while not stop.is_set():
        try:
            if get_settings().perfagent_access_mode == "local" and await reconcile_one():
                continue
        except Exception:
            logger.exception("external_run.reconcile_failed")
        await _wait_for_stop(stop, 3)


@asynccontextmanager
async def tracker_lifespan(app):
    from perfagent.api.schedules import reconcile_schedules
    stop = asyncio.Event()

    async def schedule_loop():
        while not stop.is_set():
            await _wait_for_stop(stop, 15)
            if not stop.is_set() and get_settings().perfagent_access_mode == "local":
                try:
                    await run_in_threadpool(reconcile_schedules)
                except Exception:
                    logger.exception("schedules.reconcile_failed")

    scheduler = asyncio.create_task(schedule_loop())
    task = asyncio.create_task(_watch(stop))
    try:
        yield
    finally:
        stop.set()
        await asyncio.gather(task, scheduler)
