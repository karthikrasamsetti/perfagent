"""Local opt-in schedules pin a reviewed GitHub workload and emit workspace alerts."""

import hashlib
import json
import logging
import time

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError

from perfagent import fastjson
from perfagent.api.access import require_local_execution
from perfagent.api.docs import doc
from perfagent.api.github_actions import LaunchBody, _configuration, dispatch_github_run, github_prelaunch
from perfagent.api.projects import begin_name_write
from perfagent.api.release_policies import release_readiness
from perfagent.db import PlanRow, RunResultRow, get_session
from perfagent.db.models import AuditRow, ProjectRow

logger = logging.getLogger(__name__)
router = APIRouter()
PATH = "/api/projects/{project_id}/schedules/{plan_id}"
KEY = "regression_schedules"


class ScheduleBody(BaseModel):
    interval_hours: int = Field(ge=1, le=168)
    script_id: str = Field(min_length=1, max_length=32)
    commit: str = Field(pattern=r"^[a-f0-9]{40}$")


def _scope(session, project_id, plan_id, lock=False):
    require_local_execution()
    query = session.query(ProjectRow).filter_by(id=project_id)
    project = (query.with_for_update() if lock else query).first()
    plan = session.get(PlanRow, plan_id)
    if not project or not plan or plan.project_id != project_id:
        raise HTTPException(404, "Test not found.")
    return project


def _digest(config):
    return hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()


@router.get(PATH, **doc("GET", PATH))
def read_schedule(project_id: str, plan_id: str):
    with get_session() as session:
        project = _scope(session, project_id, plan_id)
        value = json.loads(project.settings_json).get(KEY, {}).get(plan_id)
    return {"schedule": value}


@router.put(PATH, **doc("PUT", PATH))
def save_schedule(project_id: str, plan_id: str, body: ScheduleBody):
    read_schedule(project_id, plan_id)
    configured = _configuration(plan_id)
    if not configured:
        raise HTTPException(409, "Connect a workflow in Verify before scheduling.")
    reviewed = github_prelaunch(plan_id, body.script_id)
    if not reviewed["ready"] or reviewed["commit"] != body.commit or reviewed["script_identity"] != "matched":
        raise HTTPException(409, "Review a matching committed script before enabling a schedule.")
    value = {
        **body.model_dump(),
        "configuration_hash": _digest(configured[0]),
        "next_at": int(time.time()) + 3600 * body.interval_hours,
        "last_status": "Scheduled",
    }
    _store(project_id, plan_id, value)
    return {"schedule": value}


def _store(project_id, plan_id, value, expected=None):
    with get_session() as session:
        begin_name_write(session)
        project = _scope(session, project_id, plan_id, True)
        settings = json.loads(project.settings_json)
        schedules = settings.setdefault(KEY, {})
        if expected is not None and schedules.get(plan_id) != expected:
            return False
        if value is None:
            schedules.pop(plan_id, None)
        else:
            schedules[plan_id] = value
        project.settings_json = json.dumps(settings)
        session.commit()
        return True


@router.delete(PATH, **doc("DELETE", PATH))
def delete_schedule(project_id: str, plan_id: str):
    _store(project_id, plan_id, None)
    return {"disabled": True}


def _pause_or_discard(project_id, plan_id, value):
    """Stop retrying an unusable entry; drop it when its test left the project."""
    with get_session() as session:
        begin_name_write(session)
        project = session.query(ProjectRow).filter_by(id=project_id).with_for_update().first()
        if not project:
            return
        settings = json.loads(project.settings_json)
        schedules = settings.get(KEY, {})
        if schedules.get(plan_id) != value:
            return
        plan = session.get(PlanRow, plan_id)
        if not plan or plan.project_id != project_id or not isinstance(value, dict):
            schedules.pop(plan_id, None)
        else:
            schedules[plan_id] = {
                **value,
                "next_at": None,
                "last_status": "Paused. Review and save the schedule again.",
            }
        project.settings_json = json.dumps(settings)
        session.commit()


def reconcile_schedules():
    require_local_execution()
    now = int(time.time())
    with get_session() as session:
        projects = (
            session.query(ProjectRow.id, ProjectRow.settings_json)
            .filter(ProjectRow.settings_json.contains('"regression_schedules"'))
            .all()
        )
    for project_id, raw in projects:
        for plan_id, value in json.loads(raw).get(KEY, {}).items():
            if not isinstance(value, dict) or not value.get("next_at") or value["next_at"] > now:
                continue
            # Claim before network I/O. A restart skips ambiguous work instead of replaying load.
            try:
                claimed = {
                    **value,
                    "next_at": now + int(value["interval_hours"]) * 3600,
                    "last_status": "Dispatch requested",
                }
                if not _store(project_id, plan_id, claimed, expected=value):
                    continue
            except Exception:
                logger.exception("schedules.entry_invalid")
                _pause_or_discard(project_id, plan_id, value)
                continue
            try:
                config = _configuration(plan_id)
                if not config or _digest(config[0]) != value["configuration_hash"]:
                    raise HTTPException(409, "Workflow settings changed. Review and enable the schedule again.")
                result = dispatch_github_run(
                    plan_id,
                    LaunchBody(
                        release=f"scheduled-{value['next_at']}",
                        expected_commit=value["commit"],
                        expected_mapping=value["configuration_hash"],
                        script_id=value["script_id"],
                    ),
                )
                updated = {**claimed, "last_status": "Dispatched", "tracking_id": result["tracking_id"]}
            except Exception as error:
                detail = (
                    str(error.detail)
                    if isinstance(error, HTTPException)
                    else "Check the provider before enabling again."
                )
                updated = {**claimed, "next_at": None, "last_status": "Paused. " + detail[:300]}
            _store(project_id, plan_id, updated, expected=claimed)
            return


def notify_release_breach(report_id):
    """Put a blocked release decision in the bell for any finished run; never fails the run."""
    try:
        notify_regression(report_id)
    except Exception:  # noqa: BLE001 - a missing alert must not lose the saved report
        logger.warning("release alert failed for %s", report_id, exc_info=True)


def notify_regression(report_id):
    with get_session() as session:
        row = session.get(RunResultRow, report_id)
        if not row:
            return
        decision = release_readiness(session, row, fastjson.loads(row.report_json))
        if decision["status"] != "blocked":
            return
        alert_id = hashlib.sha256(("release-alert:" + report_id).encode()).hexdigest()[:32]
        if session.get(AuditRow, alert_id):
            return
        session.add(
            AuditRow(
                id=alert_id,
                action="release.budget_breached",
                entity="run",
                entity_id=report_id,
                target=row.target_base_url,
                summary=decision["reason"],
            )
        )
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            if not session.get(AuditRow, alert_id):
                raise
