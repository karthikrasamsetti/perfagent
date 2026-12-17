"""Durable external run tracking. Poll leases expire after an interrupted worker."""

import asyncio
import json
import logging
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select, update
from starlette.concurrency import run_in_threadpool

from perfagent import fastjson
from perfagent.api.access import require_local_execution
from perfagent.api.docs import doc
from perfagent.api.provider_errors import UpstreamError
from perfagent.config import get_settings
from perfagent.db import PlanRow, get_session
from perfagent.db.models import ExternalRunRow, ProjectRow, RunResultRow

router = APIRouter()
logger = logging.getLogger(__name__)


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def record_dispatch(plan_id, config, release):
    with get_session() as session:
        plan = session.get(PlanRow, plan_id)
        if plan is None or not plan.project_id:
            return None
        row = ExternalRunRow(
            project_id=plan.project_id,
            plan_id=plan_id,
            configuration=dict(config),
            release=release,
            phase="dispatching",
            detail="Awaiting the provider run ID. Check the pipeline before relaunching.",
            updated_at=_now(),
        )
        session.add(row)
        session.commit()
        return row.id


def update_run(tracking_id, **changes):
    if not tracking_id:
        return
    now = _now()
    if changes.get("conclusion"):
        # The first conclusion fixes when the run finished; later updates keep it.
        changes.setdefault("finished_at", func.coalesce(ExternalRunRow.finished_at, now))
    with get_session() as session:
        session.execute(
            update(ExternalRunRow).where(ExternalRunRow.id == tracking_id).values(updated_at=now, **changes)
        )
        session.commit()


# Provider phases (GitHub run status, Azure ``in_progress``) and PerfAgent's own phases,
# collapsed into the stages a UI can show without knowing which provider ran the job.
STAGES = {
    "dispatching": "dispatching",
    "requested": "queued",
    "queued": "queued",
    "pending": "queued",
    "waiting": "queued",
    "in_progress": "running",
    "completed": "collecting",
    "importing": "collecting",
    "report_ready": "ready",
    "accepted": "attention",
    "dispatch_error": "attention",
    "tracking_failed": "attention",
    "import_failed": "attention",
}
RUNNING_PHASES = {"in_progress", "completed", "importing", "report_ready"}


def stage_of(phase: str | None) -> str:
    # An unknown provider phase is still being polled; show it as running rather than failed.
    return STAGES.get(phase or "", "running")


def _iso(value):
    return value.isoformat() if value else None


def _public(row, report_verdict=None, report_metrics=None):
    config = row.configuration
    provider = config.get("provider", "GitHub Actions")
    url = config.get("pipeline_url", "")
    if provider == "GitHub Actions":
        url = "https://github.com/" + config["repository"] + "/actions"
        if row.provider_run:
            url += "/runs/" + row.provider_run
    return {
        "id": row.id,
        "project_id": row.project_id,
        "plan_id": row.plan_id,
        "provider": provider,
        "created_at": row.created_at.isoformat(),
        "configuration": config,
        "release": row.release,
        "latest_telemetry": row.latest_telemetry,
        "status": row.phase,
        "stage": stage_of(row.phase),
        "conclusion": row.conclusion,
        "report_id": row.report_id,
        "report_verdict": report_verdict,
        "report_metrics": report_metrics,
        "detail": row.detail,
        "url": url,
        "run_id": row.provider_run,
        "started_at": _iso(row.started_at),
        "updated_at": _iso(row.updated_at or row.created_at),
        "reviewed_commit": config.get("reviewed_commit"),
        "commit": row.run_commit,
        "pins_commit": bool(config.get("pinned_commit")),
        "commit_mismatch": bool(
            config.get("reviewed_commit") and row.run_commit and row.run_commit != config["reviewed_commit"]
        ),
    }


def _elapsed(report_json):
    """The test's own duration from its saved report, as the single-run page shows it."""
    try:
        return (fastjson.loads(report_json or "{}").get("snapshot") or {}).get("elapsed_s")
    except ValueError:
        return None


def _list(project_id=None, limit=100):
    query = select(
        ExternalRunRow, RunResultRow.verdict, RunResultRow.p95_ms, RunResultRow.error_rate, RunResultRow.report_json
    ).outerjoin(
        RunResultRow,
        (RunResultRow.id == ExternalRunRow.report_id)
        & (RunResultRow.org_id == ExternalRunRow.org_id)
        & (RunResultRow.plan_id == ExternalRunRow.plan_id),
    )
    if project_id is not None:
        query = query.where(ExternalRunRow.project_id == project_id)
    with get_session() as session:
        rows = session.execute(query.order_by(ExternalRunRow.created_at.desc(), ExternalRunRow.id.desc()).limit(limit))
        return {
            "runs": [
                _public(
                    row,
                    verdict,
                    {"p95_ms": p95, "error_rate": errors, "duration_s": _elapsed(report)}
                    if verdict is not None
                    else None,
                )
                for row, verdict, p95, errors, report in rows
            ]
        }


@router.get("/api/external-runs", **doc("GET", "/api/external-runs"))
def recent_external_runs(project_id: str | None = Query(default=None, max_length=32)):
    require_local_execution()
    return _list(project_id)


@router.get("/api/projects/{project_id}/external-runs", **doc("GET", "/api/projects/{project_id}/external-runs"))
def project_external_runs(project_id: str, limit: int = Query(default=50, ge=1, le=200)):
    require_local_execution()
    with get_session() as session:
        if session.get(ProjectRow, project_id) is None:
            raise HTTPException(404, "Project not found.")
    return _list(project_id, limit)


def _scoped(session, project_id, job_id):
    row = session.get(ExternalRunRow, job_id)
    if row is None or row.project_id != project_id:
        raise HTTPException(404, "External run not found.")
    return row


@router.get(
    "/api/projects/{project_id}/external-runs/{job_id}",
    **doc("GET", "/api/projects/{project_id}/external-runs/{job_id}"),
)
def external_run(project_id: str, job_id: str):
    with get_session() as session:
        row = _scoped(session, project_id, job_id)
        result = (
            session.scalar(
                select(RunResultRow).where(
                    RunResultRow.id == row.report_id,
                    RunResultRow.org_id == row.org_id,
                    RunResultRow.plan_id == row.plan_id,
                )
            )
            if row.report_id
            else None
        )
        if result is None:
            return _public(row)
        snapshot = fastjson.loads(result.report_json or "{}").get("snapshot") or {}
        return _public(
            row,
            result.verdict,
            {
                "p95_ms": result.p95_ms,
                "error_rate": result.error_rate,
                "duration_s": snapshot.get("elapsed_s"),
            },
        )


@router.post(
    "/api/projects/{project_id}/external-runs/{job_id}/retry",
    **doc("POST", "/api/projects/{project_id}/external-runs/{job_id}/retry"),
)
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
        row.updated_at = _now()
        session.commit()
        return _public(row)


def _claim():
    now = time.time()
    with get_session() as session:
        row = session.scalars(
            select(ExternalRunRow).where(ExternalRunRow.next_check <= now).order_by(ExternalRunRow.next_check).limit(1)
        ).first()
        if row is None:
            return None
        # The deadline is also a fencing token for a slow or restarted worker.
        lease = now + 300
        changed = session.execute(
            update(ExternalRunRow)
            .where(ExternalRunRow.id == row.id, ExternalRunRow.next_check == row.next_check)
            .values(next_check=lease)
        )
        if changed.rowcount != 1:
            session.rollback()
            return None
        data = _public(row)
        data.update(failures=row.failures, lease=lease)
        session.commit()
        return data


_STATE = {"phase": "status", "conclusion": "conclusion", "report_id": "report_id", "detail": "detail"}


def _finish(job, **changes):
    if any(column in changes and changes[column] != job.get(key) for column, key in _STATE.items()):
        changes["updated_at"] = _now()
    if changes.get("phase") in RUNNING_PHASES and not job.get("started_at"):
        changes["started_at"] = _now()
    with get_session() as session:
        session.execute(
            update(ExternalRunRow)
            .where(ExternalRunRow.id == job["id"], ExternalRunRow.next_check == job["lease"])
            .values(**changes)
        )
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
        tested = config.get("pinned_commit") or status.get("commit")
        changes.update(phase=status["status"], conclusion=status.get("conclusion"), detail="", run_commit=tested)
        if status["status"] == "completed":
            changes["phase"] = "importing"
            result = await github._import_run(
                job["plan_id"], int(job["run_id"]), config, connection, job["release"], status
            )
            if job["release"].startswith("scheduled-"):
                from perfagent.api.schedules import notify_regression

                await run_in_threadpool(notify_regression, result["run_id"])
            # The runner's workload manifest, when present, records the commit it checked out.
            changes["run_commit"] = tested = result.get("commit") or tested
            changes.update(phase="report_ready", report_id=result["run_id"], next_check=None, failures=0)
        if config.get("reviewed_commit") and tested and tested != config["reviewed_commit"]:
            changes["detail"] = "The runner commit differs from the commit reviewed at launch."
        if status["status"] != "completed":
            changes.update(next_check=time.time() + 5, failures=0)
    except Exception as error:
        failures = job["failures"] + 1
        if not isinstance(error, HTTPException):
            logger.exception("external_run.poll_failed", extra={"external_run": job["id"]})
        detail = str(error.detail) if isinstance(error, HTTPException) else "Could not retrieve the external run."
        importing = changes.get("phase") == "importing" or job.get("conclusion")
        delay = retry_delay(error, failures)
        if delay is None:
            detail += f" Stopped after {failures} attempts. Fix the cause, then retry tracking."
            changes.update(phase="import_failed" if importing else "tracking_failed", next_check=None)
        else:
            detail += f" Retrying automatically in {round(delay)} s (attempt {failures})."
            changes.update(next_check=time.time() + delay)
        changes.update(detail=detail[:500], failures=failures)
    await run_in_threadpool(_finish, job, **changes)
    return True


# Transient provider failures (unreachable, rate limited, 5xx) retry with capped exponential
# backoff for about ten minutes. Authorization, not-found and configuration problems will not
# fix themselves, so they stop after a few attempts.
BACKOFF_CAP = 60
TRANSIENT_BUDGET = 600
PERMANENT_ATTEMPTS = 3


def backoff(failures: int) -> float:
    return min(BACKOFF_CAP, 2**failures)


# The failing attempt that stops tracking comes after the waits scheduled by earlier failures.
TRANSIENT_ATTEMPTS = next(n for n in range(2, 100) if sum(backoff(k) for k in range(1, n)) >= TRANSIENT_BUDGET)


def is_transient(error: Exception) -> bool:
    if isinstance(error, UpstreamError):
        return error.upstream is None or error.upstream in (408, 429) or error.upstream >= 500
    # PerfAgent's own HTTP errors describe configuration or content problems; anything else
    # (a database hiccup, an unexpected payload) is retried within the transient budget.
    return not isinstance(error, HTTPException)


def retry_delay(error: Exception, failures: int) -> float | None:
    """Seconds until the next attempt, or None when the job should stop retrying."""
    if not is_transient(error):
        return None if failures >= PERMANENT_ATTEMPTS else backoff(failures)
    if failures >= TRANSIENT_ATTEMPTS:
        return None
    wait = getattr(error, "retry_after", None)
    return min(BACKOFF_CAP, max(backoff(failures), wait)) if wait else backoff(failures)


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

    async def purge_loop():
        """Delete organizations whose deletion waiting period has ended (all access modes)."""
        from perfagent.api.org_limits import purge_due_organizations

        while not stop.is_set():
            try:
                removed = await run_in_threadpool(purge_due_organizations)
                if removed:
                    logger.info("organizations.purged", organizations=removed)
            except Exception:
                logger.exception("organizations.purge_failed")
            await _wait_for_stop(stop, 900)

    purger = asyncio.create_task(purge_loop())
    scheduler = asyncio.create_task(schedule_loop())
    task = asyncio.create_task(_watch(stop))
    try:
        yield
    finally:
        stop.set()
        await asyncio.gather(task, scheduler, purger)
