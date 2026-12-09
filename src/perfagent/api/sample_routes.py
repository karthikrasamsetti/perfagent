"""Add the sample project, and tell the UI whether to offer it and the practice shop.

The sample is added only when a person asks for it, never at start-up. Deleting it uses
the ordinary project delete (DELETE /api/projects/{project_id}).
"""

from __future__ import annotations

import httpx
from fastapi import APIRouter, Request

from perfagent import audit
from perfagent.api.access import managed_execution_blocked
from perfagent.api.docs import doc
from perfagent.api.project_access import project_grants
from perfagent.api.projects import begin_name_write
from perfagent.db import get_session
from perfagent.sample_project import latest_run_id, sample_plan, seed_sample_project

router = APIRouter()

PRACTICE_SHOP_URL = "http://localhost:8010"
PRACTICE_SHOP_COMMAND = "uv run python -m perfagent.practice_api --port 8010"
# Fixed address, never taken from the request, so this probe cannot be pointed elsewhere.
_PRACTICE_SHOP_HEALTH = "http://127.0.0.1:8010/health"


@router.get("/api/sample-project", **doc("GET", "/api/sample-project"))
def sample_project_status(request: Request) -> dict:
    """Whether the current organization already has the sample project."""
    grants = project_grants(request)
    with get_session() as session:
        plan = sample_plan(session)
        if plan is None or (
            grants is not None and not getattr(grants, "whole_organization", False) and plan.project_id not in grants
        ):
            return {"exists": False}
        return {
            "exists": True,
            "project_id": plan.project_id,
            "plan_id": plan.id,
            "latest_run_id": latest_run_id(session, plan.id),
        }


@router.post("/api/sample-project", **doc("POST", "/api/sample-project"))
def add_sample_project(request: Request) -> dict:
    """Add the sample project to the current organization; returns the existing one if it is there."""
    with get_session() as session:
        begin_name_write(session)
        result = seed_sample_project(session)
        session.commit()
    if result["created"]:
        principal = getattr(request.state, "principal", None)
        audit.record(
            "sample.added",
            entity="project",
            entity_id=result["project_id"],
            summary="Added the sample project with recorded runs for releases 1.3 to 1.5",
            actor=principal.subject if principal else "local",
        )
    return result


@router.get("/api/sample-project/practice-shop", **doc("GET", "/api/sample-project/practice-shop"))
def practice_shop_status() -> dict:
    """Whether the practice shop is running on this computer, so the sample's test can be run again."""
    if managed_execution_blocked():
        return {"running": False, "hosted": True}
    try:
        running = httpx.get(_PRACTICE_SHOP_HEALTH, timeout=1.0, follow_redirects=False).status_code == 200
    except httpx.HTTPError:
        running = False
    return {"running": running, "url": PRACTICE_SHOP_URL, "command": PRACTICE_SHOP_COMMAND}
