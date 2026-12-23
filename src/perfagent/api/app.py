"""FastAPI service — the agent's API plus the web UI.

Endpoints:
  GET  /                          -> the web UI (HTML)
  GET  /api/tools                 -> supported tools (k6 first)
  POST /api/data                  -> upload + parse + validate a test-data file
  POST /api/plan                  -> AI drafts a LoadModel, saved; returns it for review
  POST /api/plan/{id}/generate    -> render a saved (possibly edited) plan to a script
  GET  /api/plans                 -> list saved plans
  GET  /api/plans/{id}            -> one plan + its scripts (lineage)
  GET  /api/scripts/{id}/download -> download a script file
  POST /api/scripts/{id}/run      -> launch a live run
  GET  /api/runs/{id}             -> live status + metrics
  POST /api/runs/{id}/stop        -> stop a run
  GET  /api/runs/{id}/report      -> verdict + narrative
  /api/chat/sessions...           -> conversational planning (see api/chat_routes.py)
  POST /api/load-profile          -> build the load stages (deterministic)
  POST /api/request-preview       -> the requests a plan will send (nothing is sent)
  GET  /api/data/{id}             -> columns + first rows of an uploaded data file

Every endpoint is documented in api/docs.py (group, summary, access level).
  GET  /api/health                -> app + database status (which database is in use)

Start with:  uv run uvicorn perfagent.api.app:app --reload
Then open:   http://127.0.0.1:8080
"""

from __future__ import annotations

import json
import re
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from urllib.parse import urlencode, urlsplit

import httpx
from fastapi import Depends, FastAPI, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from instructor.core.exceptions import InstructorRetryException
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool
from starlette.convertors import Convertor, register_url_convertor
from starlette.middleware.gzip import DEFAULT_EXCLUDED_CONTENT_TYPES, GZipMiddleware

from perfagent import __version__, audit, fastjson, tracing
from perfagent.analyzer.baseline import compare, metrics_from_snapshot, no_baseline, refresh_baseline_display
from perfagent.analyzer.capacity import stage_findings
from perfagent.analyzer.diagnostics import diagnose, server_findings
from perfagent.analyzer.report_evidence import report_evidence, traffic_delivery
from perfagent.analyzer.requirements import TRAFFIC_REF, approved_requirements, requirement_catalog
from perfagent.analyzer.verdict import evaluate_k6_summary, no_http_responses, withhold_unmeasured_latency
from perfagent.api import access
from perfagent.api.access import (
    MANAGED_EXECUTION_DETAIL,
    WorkspaceAccess,
    managed_execution_blocked,
    require_local_execution,
)
from perfagent.api.ai_costs import router as ai_costs_router
from perfagent.api.ai_quality import router as ai_quality_router
from perfagent.api.ai_settings import router as ai_settings_router
from perfagent.api.apm_settings import router as apm_router
from perfagent.api.assist_routes import router as assist_router
from perfagent.api.azure_pipelines import router as azure_router
from perfagent.api.browser_security import LEGACY_CONTENT_SECURITY_POLICY, BrowserWriteProtection, page_policy
from perfagent.api.chat_routes import router as chat_router
from perfagent.api.data_generate import router as data_generate_router
from perfagent.api.docs import API_DESCRIPTION, API_TITLE, TAGS, doc
from perfagent.api.export_routes import router as export_router
from perfagent.api.external_runs import router as external_runs_router
from perfagent.api.external_runs import tracker_lifespan
from perfagent.api.git_import_routes import router as git_import_router
from perfagent.api.git_push_access import router as git_push_router
from perfagent.api.github_actions import router as github_actions_router
from perfagent.api.github_connection import router as github_connection_router
from perfagent.api.integration_routes import router as integration_router
from perfagent.api.jenkins_routes import router as jenkins_router
from perfagent.api.notifications import router as notifications_router
from perfagent.api.org_limits import check_run_limits
from perfagent.api.org_limits import router as org_limits_router
from perfagent.api.organizations import router as organizations_router
from perfagent.api.project_access import enforce_project_access
from perfagent.api.projects import begin_name_write, check_test_name, is_imported_result_plan, require_project
from perfagent.api.projects import router as projects_router
from perfagent.api.rate_limits import RateLimit
from perfagent.api.release_policies import release_readiness
from perfagent.api.release_policies import router as release_policy_router
from perfagent.api.report_branding import router as report_branding_router
from perfagent.api.reporting_routes import router as reporting_router
from perfagent.api.run_checkpoints import (
    OWNER_LEASE_SECONDS,
    checkpoint_run,
    discard_launch,
    expired_project_runs,
    record_launch,
    saved_checkpoint,
)
from perfagent.api.run_inputs import (
    freeze_script,
    planned_peak_users,
    planned_phases,
    planned_stages,
    script_workload_version,
)
from perfagent.api.sample_routes import router as sample_router
from perfagent.api.schedules import router as schedule_router
from perfagent.api.secret_store import router as secret_store_router
from perfagent.api.share_links import router as share_links_router
from perfagent.api.targets import router as targets_router
from perfagent.api.targets import verified_origins
from perfagent.api.test_data import router as test_data_router
from perfagent.api.test_identity import saved_identity
from perfagent.api.timing import RequestTiming
from perfagent.api.timing import router as timing_router
from perfagent.check_suggest import (
    CHECK_SUGGEST_SYSTEM_PROMPT,
    SuggestedChecks,
    build_check_suggest_prompt,
)
from perfagent.contracts.artifacts import PlanArtifact
from perfagent.contracts.load_model import (
    ROW_MODES,
    DataFile,
    ExecutorOptions,
    LoadModel,
    LoadProfileType,
    RateStage,
    SuccessCriterion,
    journey_names,
    page_names,
)
from perfagent.contracts.secret_refs import (
    InventedSecret,
    PlainClientSecret,
    SecretsNeedK6,
    check_not_invented,
    hide_client_secrets,
    hide_model_client_secret,
    kept_client_secret,
)
from perfagent.data import load_data
from perfagent.data.filenames import safe_filename, safe_runner_data_filename
from perfagent.data.run_data import rows_for_run
from perfagent.data.stats import MAX_DATA_BYTES, column_stats, row_limit_problem
from perfagent.db import DataFileRow, PlanRow, RunResultRow, ScriptRow, SlaProfileRow, get_session
from perfagent.db.models import (
    ProjectRow,
    ReleasePolicyRow,
    RunCheckpointRow,
    ScriptSnapshotRow,
    ScriptVerificationRow,
    WorkspaceDraftRow,
)
from perfagent.dynamize import DYNAMIZE_SYSTEM_PROMPT, DynamizedBody, build_dynamize_user_prompt
from perfagent.evaluation import evaluate_plan, evaluate_report
from perfagent.explorer import ExploreRequest, explore
from perfagent.explorer import mask as explorer_mask
from perfagent.generator import generate_script, supported_tools
from perfagent.generator.catalog import tool_details, tool_info
from perfagent.guardrails.redaction import redact
from perfagent.importers import ImportError_, import_endpoints
from perfagent.importers.k6_script import script_load
from perfagent.logging_config import configure as _configure_logging
from perfagent.logging_config import get_logger
from perfagent.observability.correlation import correlate
from perfagent.plan_summary import (
    guardrail_summary as _guardrail_summary,
)
from perfagent.plan_summary import (
    plan_rationale as _plan_rationale,
)
from perfagent.plan_summary import (
    summarize_redactions as _summarize_redactions,
)
from perfagent.plan_summary import (
    usage_summary as _usage_summary,
)
from perfagent.planner import PlanRequest, draft_plan
from perfagent.planner.assumptions import plan_assumptions
from perfagent.planner.diff import diff_dicts
from perfagent.planner.guided_post import (
    GUIDED_NOTES_PROMPT,
    GuidedNotesSuggestion,
    GuidedPost,
    compile_inputs,
    ground_notes_suggestion,
)
from perfagent.planner.planner import DraftEndpointMismatch, draft_plan_without_ai
from perfagent.planner.profile import build_profile
from perfagent.planner.review import blocking, review_plan
from perfagent.planner.review_sources import draft_review_sources, update_review_sources
from perfagent.planner.sample_request import sample_request
from perfagent.preflight import preflight
from perfagent.providers import build_provider
from perfagent.request_data import preview_requests
from perfagent.runner import get_run, k6_available, start_run, stop_run
from perfagent.runner.admission import admission_checks
from perfagent.runner.browser_binary import BROWSER_MISSING, find_browser
from perfagent.runner.isolated_validation import validate_isolated
from perfagent.runner.k6_runner import RunCapacityExceeded
from perfagent.runner.load_machine import load_machine_check, raise_open_file_limit, total_memory_mb
from perfagent.runner.validator import preflight_script, validate_script
from perfagent.tenancy import OrganizationContext, current_org_id
from perfagent.tracing import AISubject
from perfagent.transactions import TransactionsRequest, analyse

app = FastAPI(
    lifespan=tracker_lifespan,
    title=API_TITLE,
    description=API_DESCRIPTION,
    version=__version__,
    openapi_tags=TAGS,
    dependencies=[Depends(enforce_project_access)],
    docs_url=None,  # served below with its own Content-Security-Policy
    redoc_url=None,  # /docs is the one API reference; ReDoc's CDN page is blocked by the CSP
)


@app.exception_handler(RequestValidationError)
async def _request_invalid(request: Request, exc: RequestValidationError):
    """FastAPI's default 422 repeats what was sent, which can be a typed secret. Keep only
    where the problem is and what it is (loc, msg, type); never the input or its context."""
    errors = [{key: error[key] for key in ("loc", "msg", "type") if key in error} for error in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": errors})


@app.exception_handler(ValidationError)
async def _saved_data_invalid(request: Request, exc: ValidationError):
    """A saved item that no longer passes the current checks: say why, not a 500."""
    first = exc.errors()[0] if exc.errors() else {}
    reason = str(first.get("msg", "")).removeprefix("Value error, ") or "it does not pass the current checks"
    _log.warning("saved_data.invalid", path=request.url.path, model=exc.title, reason=reason)
    return JSONResponse(
        status_code=422,
        content={"detail": f"This saved {_saved_kind(exc.title)} no longer passes PerfAgent's checks: {reason}"},
    )


def _saved_kind(model_name: str) -> str:
    return "test" if model_name in ("LoadModel", "LoadProfile") else "item"


_COMPRESSION_EXCLUDED = frozenset(
    {
        *DEFAULT_EXCLUDED_CONTENT_TYPES,  # event streams, images, fonts, zip and gzip
        "application/pdf",
        "application/x-7z-compressed",
        "application/x-zip-compressed",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    }
)

app.add_middleware(OrganizationContext)
app.add_middleware(AISubject)
# Inside WorkspaceAccess, so limits apply per signed-in person and organization.
app.add_middleware(RateLimit)
app.add_middleware(WorkspaceAccess)
app.add_middleware(BrowserWriteProtection)
# Gzip for the screens' JS and CSS, HTML and API JSON when the browser asks (about 4x fewer
# bytes on a first visit). Small replies, partial (Range) replies, event streams and files
# that are compressed already are sent as they are.
app.add_middleware(
    GZipMiddleware,
    minimum_size=1024,
    compresslevel=6,
    exclude_content_types=tuple(sorted(_COMPRESSION_EXCLUDED)),
)
# Outermost: times the whole request, including the middleware above.
app.add_middleware(RequestTiming)
app.include_router(timing_router)
app.include_router(notifications_router)
app.include_router(export_router)
app.include_router(git_import_router)
app.include_router(jenkins_router)
app.include_router(integration_router)
app.include_router(chat_router)
app.include_router(reporting_router)
app.include_router(release_policy_router)
app.include_router(projects_router)
app.include_router(github_actions_router)
app.include_router(external_runs_router)
app.include_router(organizations_router)
app.include_router(org_limits_router)
app.include_router(targets_router)
app.include_router(schedule_router)
app.include_router(azure_router)
app.include_router(apm_router)
app.include_router(report_branding_router)
app.include_router(assist_router)
app.include_router(github_connection_router)
app.include_router(git_push_router)
app.include_router(sample_router)
app.include_router(ai_quality_router)
app.include_router(test_data_router)
app.include_router(data_generate_router)
app.include_router(ai_costs_router)
app.include_router(ai_settings_router)
app.include_router(share_links_router)
app.include_router(secret_store_router)
_configure_logging()
_log = get_logger("perfagent.api")

_WEB_DIR = Path(__file__).resolve().parent.parent / "web"
_SPA_DIR = _WEB_DIR / "spa"


# Vite names built files after their content (index-mGVFglg7.js), so a name never changes
# meaning: browsers may keep them for a year without asking again.
_HASHED_ASSET = re.compile(r".+-[A-Za-z0-9_-]{8}\.(?:js|css|woff2?|png|jpg|svg)")


class _FrontendAssets(StaticFiles):
    def file_response(self, full_path, stat_result, scope, status_code: int = 200):
        response = super().file_response(full_path, stat_result, scope, status_code)
        if _HASHED_ASSET.fullmatch(Path(full_path).name):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        else:
            response.headers["Cache-Control"] = "no-cache"
        return response

    async def check_config(self) -> None:
        if self.directory and not Path(self.directory).is_dir():
            return  # A source checkout without a frontend build still uses /legacy.
        await super().check_config()


app.mount("/assets", _FrontendAssets(directory=str(_SPA_DIR / "assets"), check_dir=False), name="spa-assets")


# ---------- request/response models ----------


class GenerateBody(BaseModel):
    tool: str = "k6"
    # Optional: the (possibly human-edited) LoadModel to use instead of the stored one.
    load_model: LoadModel | None = None
    # Optional: id of an uploaded data file to attach to this plan for the run.
    data_file_id: str | None = None
    # Optional: how its rows are handed out — random | sequential | unique.
    data_row_mode: str | None = None
    # Optional: global headers to apply to every request (e.g. Authorization).
    headers: dict[str, str] | None = None
    # Where the approval came from: Review, or a fix accepted on Verify (shown in Activity).
    approved_from: Literal["review", "verify_fix"] = "review"


# ---------- guardrail / usage / rationale summaries ----------
# Shared with the conversational chat — see perfagent/plan_summary.py.

# ---------- health ----------


@app.get("/api/health", **doc("GET", "/api/health"))
def health() -> dict:
    """Is the app up and can it reach its database? Also says WHICH database is in
    use (SQLite or Postgres) and whether its schema is current — handy after
    switching DATABASE_URL, and usable as a container health check."""
    from alembic.runtime.migration import MigrationContext
    from sqlalchemy import text

    from perfagent.db import models as dbmodels
    from perfagent.db.migrate import head_revision

    try:
        engine = dbmodels.get_engine()
        with engine.connect() as conn:  # one connection for both checks
            conn.execute(text("SELECT 1"))
            revision = MigrationContext.configure(conn).get_current_revision() or ""
    except Exception as e:  # noqa: BLE001
        _log.error("health.database_unavailable", error=f"{type(e).__name__}: {e}"[:300])
        raise HTTPException(status_code=503, detail="database unavailable") from e
    url = engine.url
    database = {
        "backend": engine.dialect.name,  # 'sqlite' | 'postgresql'
        "schema_up_to_date": revision == head_revision(),
    }
    if access.get_settings().perfagent_access_mode == "local":
        # Where the data lives is for the person running PerfAgent, not hosted members.
        database.update({"host": url.host or "", "name": url.database or "", "schema_revision": revision})
    return {"status": "ok", "database": database}


# ---------- UI ----------


def _spa_html() -> HTMLResponse:
    html = (_SPA_DIR / "index.html").read_text(encoding="utf-8")
    mode = access.get_settings().perfagent_access_mode
    html = html.replace(
        'name="perfagent-access-mode" content="local"', f'name="perfagent-access-mode" content="{mode}"', 1
    )
    # The page names this build's hashed files, so browsers must check it on every visit.
    return HTMLResponse(html, headers={"Cache-Control": "no-cache"})


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def index():
    frontend = access.get_settings().perfagent_frontend_url.strip().rstrip("/")
    if frontend:
        return RedirectResponse(frontend + "/", status_code=307)  # API-only backend
    if (_SPA_DIR / "index.html").is_file():
        return _spa_html()
    return legacy_workspace()


@app.get("/legacy", response_class=HTMLResponse, include_in_schema=False)
def legacy_workspace() -> HTMLResponse:
    """Preserved fallback during the React migration. Its inline handlers need 'unsafe-inline'."""
    return HTMLResponse(
        (_WEB_DIR / "index.html").read_text(encoding="utf-8"),
        headers={"Content-Security-Policy": LEGACY_CONTENT_SECURITY_POLICY},
    )


SWAGGER_JS = "https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui-bundle.js"
SWAGGER_CSS = "https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui.css"


@app.get("/docs", response_class=HTMLResponse, include_in_schema=False)
def api_docs(request: Request) -> HTMLResponse:
    """Swagger UI. Its policy allows exactly the two CDN files and the page's own inline script."""
    from fastapi.openapi.docs import get_swagger_ui_html

    root_path = request.scope.get("root_path", "").rstrip("/")
    page = get_swagger_ui_html(
        openapi_url=root_path + app.openapi_url,
        title=f"{app.title} - Swagger UI",
        swagger_js_url=SWAGGER_JS,
        swagger_css_url=SWAGGER_CSS,
        swagger_favicon_url="data:,",  # no request to a third-party site for an icon
        oauth2_redirect_url=None,
    )
    html = bytes(page.body).decode()
    return HTMLResponse(
        html,
        headers={"Content-Security-Policy": page_policy(html, scripts=(SWAGGER_JS,), styles=(SWAGGER_CSS,))},
    )


# ---------- API ----------


class WorkspaceSession(BaseModel):
    managed: bool


@app.get("/api/workspace/session", response_model=WorkspaceSession, **doc("GET", "/api/workspace/session"))
def workspace_session(request: Request) -> WorkspaceSession:
    """Report whether the current workspace request was authenticated by the gateway."""
    return WorkspaceSession(managed=isinstance(getattr(request.state, "principal", None), access.Principal))


@app.get("/api/tools", **doc("GET", "/api/tools"))
def tools() -> dict:
    names = supported_tools()
    return {"tools": names, "details": tool_details(names)}


@app.get("/api/audit", **doc("GET", "/api/audit"))
def get_audit(request: Request, limit: int = Query(100, ge=1, le=500)) -> dict:
    """Return recent audit events for the activity log."""
    from perfagent.api.project_access import project_grants

    grants = project_grants(request)
    readable = None if grants is None or getattr(grants, "whole_organization", False) else grants
    return {"events": audit.recent(limit=limit, project_ids=readable)}


@app.get("/api/usage/total", **doc("GET", "/api/usage/total"))
def usage_total() -> dict:
    """Total LLM token usage + rough cost across all AI calls (for the top-bar chip)."""
    return audit.totals()


@app.get("/api/traces", **doc("GET", "/api/traces"))
def get_traces(limit: int = Query(100, ge=1, le=500)) -> dict:
    """Recent AI-call traces (step, model, tokens, latency, status) for debugging."""
    return {"traces": tracing.recent(limit=limit)}


@app.get("/api/runs", **doc("GET", "/api/runs"))
def list_runs(
    limit: int = Query(50, ge=1, le=500), project_id: str | None = None, include_active: bool = False
) -> dict:
    """List past runs (with their saved report) — newest first, for the Runs history."""
    with get_session() as s:
        # Read checkpoints first so finalizing a report between queries cannot hide the run.
        active = _active_local_runs(s, project_id) if include_active and not managed_execution_blocked() else []
        query = s.query(RunResultRow)
        if project_id:
            query = query.join(PlanRow, PlanRow.id == RunResultRow.plan_id).filter(PlanRow.project_id == project_id)
        rows = query.order_by(RunResultRow.created_at.desc()).limit(limit).all()
        owners = (
            dict(s.query(PlanRow.id, PlanRow.project_id).filter(PlanRow.id.in_({r.plan_id for r in rows})).all())
            if rows
            else {}
        )
        runs = []
        for r in rows:
            report = fastjson.loads(r.report_json or "{}")
            runs.append(
                {
                    **saved_identity(r, s, report=report),
                    "duration_s": (report.get("snapshot") or {}).get("elapsed_s"),
                    "project_id": owners.get(r.plan_id),
                    "environment": r.environment,
                    "release_label": r.release_label,
                    "run_id": r.id,
                    "created_at": r.created_at.isoformat(),
                    "target": r.target_base_url,
                    "goal": r.goal,
                    "verdict": r.verdict,
                    "requests": r.requests,
                    "error_rate": r.error_rate,
                    "p95_ms": r.p95_ms,
                    "rps": r.rps,
                    "has_report": bool(r.report_json),
                    "status": r.run_status,
                    "mode": r.run_mode,
                }
            )
        if include_active:
            saved_ids = {run["run_id"] for run in runs}
            return {"runs": runs, "active_runs": [run for run in active if run["run_id"] not in saved_ids]}
        return {"runs": runs}


def _active_local_runs(session, project_id: str | None) -> list[dict]:
    query = (
        session.query(RunCheckpointRow, PlanRow.id, PlanRow.project_id)
        .join(ScriptRow, ScriptRow.id == RunCheckpointRow.script_id)
        .join(PlanRow, PlanRow.id == ScriptRow.plan_id)
    )
    if project_id:
        query = query.filter(PlanRow.project_id == project_id)
    activity = []
    now = time.time()
    for checkpoint, plan_id, owner in query.order_by(RunCheckpointRow.updated_at.desc()).limit(100):
        payload = json.loads(checkpoint.payload_json)
        metadata = payload.get("metadata", {})
        live = get_run(checkpoint.run_id)
        expired = now - checkpoint.updated_at >= OWNER_LEASE_SECONDS
        if live and live.status in {"starting", "preparing", "running"}:
            stage = "running" if live.status == "running" else "queued"
        elif expired:
            stage = "attention"
        elif live and live.status in {"finished", "stopped", "error"}:
            stage = "collecting"
        else:
            stage = "running" if payload.get("run_start_ts") else "queued"
        activity.append(
            {
                "run_id": checkpoint.run_id,
                "plan_id": plan_id,
                "project_id": owner,
                "created_at": datetime.fromtimestamp(
                    payload.get("started_at", checkpoint.updated_at), timezone.utc
                ).isoformat(),
                "stage": stage,
                "active_vus": ((live.snapshot if live else payload.get("snapshot")) or {}).get("active_vus"),
                "mode": metadata.get("mode", "full"),
                "target": payload.get("target"),
                "test_name": metadata.get("test_name"),
                "release_label": metadata.get("release_label"),
                "environment": metadata.get("environment"),
            }
        )
    return activity


HOME_WINDOW_DAYS = 7
HOME_LIMIT = 20


@app.get("/api/home/queue", **doc("GET", "/api/home/queue"))
def home_queue(request: Request) -> dict:
    """What Home lists: recent results, runs to fix, drafts, Git differences and push failures.

    One bounded query per source, filtered on the server to the projects the caller can read,
    so Home neither loads every run nor needs organization-wide routes.
    """
    from datetime import timedelta

    from perfagent.api.notifications import _restrict
    from perfagent.api.project_access import project_grants
    from perfagent.api.projects import is_imported_result_plan
    from perfagent.db.models import AuditRow, ProjectRow

    grants = project_grants(request)
    readable = (
        None
        if grants is None or getattr(grants, "whole_organization", False)
        else {key for key, role in grants.items() if role in {"viewer", "editor"}}
    )
    cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=HOME_WINDOW_DAYS)

    def run_item(row, project_id):
        report = fastjson.loads(row.report_json or "{}")
        return {
            "run_id": row.id,
            "project_id": project_id,
            "test_name": saved_identity(row, None, report=report)["test_name"],
            "target": row.target_base_url,
            "verdict": row.verdict,
            "status": row.run_status,
            "created_at": row.created_at.isoformat(),
        }

    def runs(*conditions, limit):
        query = (
            select(RunResultRow, PlanRow.project_id)
            .join(PlanRow, PlanRow.id == RunResultRow.plan_id)
            .join(ProjectRow, ProjectRow.id == PlanRow.project_id)
            .where(RunResultRow.report_json != "", *conditions)
        )
        query = _restrict(query, ProjectRow.id, grants)
        return query.order_by(RunResultRow.created_at.desc(), RunResultRow.id.desc()).limit(limit)

    with get_session() as s:
        recent = [run_item(row, project) for row, project in s.execute(runs(limit=8))]
        attention = [
            run_item(row, project)
            for row, project in s.execute(
                runs(
                    RunResultRow.created_at >= cutoff,
                    (RunResultRow.verdict != "pass") | (RunResultRow.run_status == "error"),
                    RunResultRow.run_status != "stopped",
                    limit=HOME_LIMIT,
                )
            )
        ]
        has_script = select(ScriptRow.id).where(ScriptRow.plan_id == PlanRow.id).exists()
        draft_query = _restrict(
            select(PlanRow).join(ProjectRow, ProjectRow.id == PlanRow.project_id).where(~has_script),
            ProjectRow.id,
            grants,
        ).order_by(PlanRow.created_at.desc())
        drafts = [
            {
                "plan_id": plan.id,
                "project_id": plan.project_id,
                "test_name": _stored_test_name(plan.load_model_json) or plan.goal or "Test " + plan.id[:8],
                "created_at": plan.created_at.isoformat(),
            }
            for plan in s.scalars(draft_query.limit(HOME_LIMIT * 2))
            if not is_imported_result_plan(plan)
        ][:HOME_LIMIT]

        checks = (
            "git.github_files_match",
            "git.github_files_differ",
            "git.azure_files_match",
            "git.azure_files_differ",
        )
        check_query = _restrict(
            select(AuditRow.action, AuditRow.entity_id, AuditRow.created_at, PlanRow)
            .join(PlanRow, (AuditRow.entity == "plan") & (PlanRow.id == AuditRow.entity_id))
            .join(ProjectRow, ProjectRow.id == PlanRow.project_id)
            .where(AuditRow.action.in_(checks)),
            ProjectRow.id,
            grants,
        ).order_by(AuditRow.created_at.desc(), AuditRow.id.desc())
        latest_check: dict = {}
        for action, plan_id, created_at, plan in s.execute(check_query.limit(200)):
            latest_check.setdefault((action.split("_")[0], plan_id), (action, created_at, plan))
        git_differs = [
            {
                "plan_id": plan.id,
                "provider": key[0].removeprefix("git."),
                "project_id": plan.project_id,
                "test_name": _stored_test_name(plan.load_model_json) or plan.goal or "Test " + plan.id[:8],
                "created_at": created_at.isoformat(),
            }
            for key, (action, created_at, plan) in latest_check.items()
            if action.endswith("_differ")
        ][:HOME_LIMIT]

        push_query = _restrict(
            select(AuditRow.action, AuditRow.created_at, PlanRow.project_id)
            .join(ScriptRow, (AuditRow.entity == "script") & (ScriptRow.id == AuditRow.entity_id))
            .join(PlanRow, PlanRow.id == ScriptRow.plan_id)
            .join(ProjectRow, ProjectRow.id == PlanRow.project_id)
            .where(AuditRow.action.in_(("git.pushed", "git.push_unchanged", "git.push_auth_failed"))),
            ProjectRow.id,
            grants,
        ).order_by(AuditRow.created_at.desc(), AuditRow.id.desc())
        latest_push: dict = {}
        for action, created_at, project in s.execute(push_query.limit(200)):
            latest_push.setdefault(project, (action, created_at))
        push_failures = [
            {"project_id": project, "created_at": created_at.isoformat()}
            for project, (action, created_at) in latest_push.items()
            if action == "git.push_auth_failed"
        ]

        active = (
            [run for run in _active_local_runs(s, None) if readable is None or run["project_id"] in readable]
            if not managed_execution_blocked()
            else []
        )
    return {
        "recent": recent,
        "attention": attention,
        "drafts": drafts,
        "git_differs": git_differs,
        "push_failures": push_failures,
        "active_runs": active,
    }


class SlaProfileBody(BaseModel):
    name: str
    thresholds: list[dict]


@app.get("/api/sla", **doc("GET", "/api/sla"))
def list_sla() -> dict:
    """List saved SLA / threshold profiles."""
    with get_session() as s:
        rows = s.query(SlaProfileRow).order_by(SlaProfileRow.created_at.desc()).all()
        import json as _j

        return {
            "profiles": [{"id": r.id, "name": r.name, "thresholds": _j.loads(r.thresholds_json or "[]")} for r in rows]
        }


@app.get("/api/sla/usage", **doc("GET", "/api/sla/usage"))
def sla_usage() -> dict:
    """Requirements library (SCR-3): which tests use each pass-rule set and whether they meet it."""
    import json as _j

    from perfagent.analyzer.rule_library import library_usage

    with get_session() as s:
        profiles = [
            {"id": r.id, "name": r.name, "thresholds": _j.loads(r.thresholds_json or "[]")}
            for r in s.query(SlaProfileRow).all()
        ]
        return {"profiles": library_usage(s, profiles)}


@app.post("/api/sla", **doc("POST", "/api/sla"))
def create_sla(body: SlaProfileBody) -> dict:
    """Save a reusable SLA / threshold profile."""
    if not body.name.strip():
        raise HTTPException(status_code=400, detail="name is required")
    import json as _j

    with get_session() as s:
        row = SlaProfileRow(name=body.name.strip(), thresholds_json=_j.dumps(body.thresholds))
        s.add(row)
        s.commit()
        return {"id": row.id, "name": row.name}


@app.delete("/api/sla/{sla_id}", **doc("DELETE", "/api/sla/{sla_id}"))
def delete_sla(sla_id: str) -> dict:
    with get_session() as s:
        row = s.get(SlaProfileRow, sla_id)
        if row is None:
            raise HTTPException(status_code=404, detail="This pass-rule set was not found.")
        s.delete(row)
        s.commit()
        return {"deleted": sla_id}


@app.get("/api/runs/trend", **doc("GET", "/api/runs/trend"))
def runs_trend(
    plan_id: str = "", limit: int = Query(10, ge=1, le=100), workload_version: str = "", mode: str = "full"
) -> dict:
    """Return recent runs' key metrics for a plan (oldest->newest) for the trend chart."""
    with get_session() as s:
        q = s.query(RunResultRow)
        if plan_id:
            q = q.filter(RunResultRow.plan_id == plan_id)
        q = q.order_by(RunResultRow.created_at.desc(), RunResultRow.id.desc())
        if workload_version:
            rows = []
            for row in q.yield_per(100):
                execution = fastjson.loads(row.report_json or "{}").get("execution", {})
                if execution.get("workload_version") == workload_version and execution.get("mode", "full") == mode:
                    rows.append(row)
                    if len(rows) >= max(1, min(limit, 500)):
                        break
        else:
            rows = q.limit(max(1, min(limit, 500))).all()
        rows = list(reversed(rows))  # oldest first for a left-to-right chart
        return {
            "points": [
                {
                    "created_at": r.created_at.isoformat(),
                    "p95_ms": r.p95_ms,
                    "error_rate": r.error_rate,
                    "rps": r.rps,
                    "verdict": r.verdict,
                }
                for r in rows
            ]
        }


@app.get("/api/runs/{result_id}/saved-report", **doc("GET", "/api/runs/{result_id}/saved-report"))
def get_saved_report(result_id: str) -> dict:
    """Return a previously-saved report so it can be reopened."""
    with get_session() as s:
        r = s.get(RunResultRow, result_id)
        if r is None or not r.report_json:
            raise HTTPException(
                status_code=404,
                detail="This saved report was not found. It may have been deleted, or the link is incomplete.",
            )
        try:
            report = fastjson.loads(r.report_json)
            report.setdefault("plan_id", r.plan_id)
            plan = s.get(PlanRow, r.plan_id)
            report["project_id"] = plan.project_id if plan else None
            report["previous_run_id"] = s.scalar(
                select(RunResultRow.id)
                .where(
                    RunResultRow.plan_id == r.plan_id,
                    RunResultRow.run_mode == r.run_mode,
                    RunResultRow.environment == r.environment,
                    RunResultRow.target_base_url == r.target_base_url,
                    RunResultRow.report_json != "",
                    or_(
                        RunResultRow.created_at < r.created_at,
                        and_(RunResultRow.created_at == r.created_at, RunResultRow.id < r.id),
                    ),
                )
                .order_by(RunResultRow.created_at.desc(), RunResultRow.id.desc())
                .limit(1)
            )
            report["execution"] = {**saved_identity(r, s), **report.get("execution", {})}
            if report["execution"].get("source") == "ci_summary" and not report.get("ci_analysis"):
                from perfagent.analyzer.ci_summary import ci_report_narrative

                report["narrative"] = ci_report_narrative(
                    report["snapshot"], report["verdict"], status=report.get("status", "finished")
                )
            if report.get("baseline"):
                report["baseline"] = refresh_baseline_display(report["baseline"])
            report["release_readiness"] = release_readiness(s, r, report, comparison_details=True)
            return {**report, "evidence": report_evidence(report)}
        except Exception as e:  # noqa: BLE001
            raise HTTPException(status_code=500, detail="corrupt saved report") from e


class AskRunBody(BaseModel):
    question: str = Field(min_length=1, max_length=500)


@app.post("/api/runs/{result_id}/ask", **doc("POST", "/api/runs/{result_id}/ask"))
def ask_about_run(result_id: str, body: AskRunBody) -> dict:
    """Answer a plain question about one saved run from its report. Nothing is saved."""
    from perfagent.analyzer.ask import answer_question
    from perfagent.api.assist_routes import _optional_provider

    report = get_saved_report(result_id)
    provider = _optional_provider()
    tracing.set_step("ask_about_run")
    try:
        result = answer_question(report, body.question, provider)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    if result["source"] == "ai":
        result["usage"] = _usage_summary(provider)
    return result


@app.post("/api/runs/{result_id}/next-experiment", **doc("POST", "/api/runs/{result_id}/next-experiment"))
def create_next_experiment(result_id: str) -> dict:
    """Create the report's proposed follow-up as a new draft test to review and approve."""
    from perfagent.analyzer.next_experiment import apply_to_model

    report = get_saved_report(result_id)
    proposal = (report.get("evidence") or {}).get("next_experiment")
    if not proposal or not proposal.get("loads"):
        raise HTTPException(409, "This report has no follow-up experiment to create.")
    with get_session() as s:
        plan = s.get(PlanRow, report["plan_id"])
        if plan is None:
            raise HTTPException(404, "The tested plan no longer exists.")
        model = apply_to_model(LoadModel.model_validate_json(plan.load_model_json), proposal)
        if model is None:
            raise HTTPException(
                409,
                "This workload shape cannot take the proposed steps automatically. "
                "Open the test and change its load steps in Review.",
            )
        model.test_name = ((model.test_name or "Test") + " follow-up")[:120]
        follow = PlanRow(
            project_id=plan.project_id,
            target_base_url=plan.target_base_url,
            goal=proposal["title"],
            load_model_json=model.model_dump_json(),
        )
        s.add(follow)
        s.commit()
        return {"plan_id": follow.id, "project_id": follow.project_id, "proposal": proposal}


_MAX_UPLOAD_BYTES = 5 * 1024 * 1024


async def _read_text_upload(
    file: UploadFile, default: str, extensions: set[str], limit: int = _MAX_UPLOAD_BYTES
) -> tuple[str, str]:
    try:
        filename = safe_filename(file.filename or default)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if Path(filename).suffix.lower() not in extensions:
        raise HTTPException(415, "Unsupported file extension.")
    raw = await file.read(limit + 1)
    if len(raw) > limit:
        raise HTTPException(413, f"Files must be {limit // (1024 * 1024)} MiB or smaller.")
    try:
        content = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(400, "File must be UTF-8 text.") from None
    if "\x00" in content:
        raise HTTPException(400, "File must be UTF-8 text.")
    return filename, content


_GUIDED_DATA_EXTENSIONS = {".csv", ".tsv", ".txt", ".json", ".jsonl", ".ndjson"}


class GuidedNotesBody(BaseModel):
    notes: str = Field(min_length=1, max_length=4000)


@app.post("/api/guided-post/notes", **doc("POST", "/api/guided-post/notes"))
def suggest_guided_post_notes(body: GuidedNotesBody) -> dict:
    require_local_execution()
    if not body.notes.strip():
        raise HTTPException(422, "Enter test notes first.")
    try:
        provider = build_provider()
    except ValueError:
        raise HTTPException(503, "AI suggestions are unavailable. You can enter the settings directly.") from None
    if provider is None:
        raise HTTPException(503, "AI suggestions are unavailable. You can enter the settings directly.")
    tracing.set_step("guided_post_notes")
    try:
        suggestion = provider.structured(
            response_model=GuidedNotesSuggestion, system=GUIDED_NOTES_PROMPT, user=body.notes
        )
    except (InstructorRetryException, ValidationError, ValueError):
        raise HTTPException(502, "AI could not read these notes. You can enter the settings directly.") from None
    return redact(ground_notes_suggestion(body.notes, suggestion).model_dump()).text


@app.post("/api/guided-post/columns", **doc("POST", "/api/guided-post/columns"))
async def guided_post_columns(file: UploadFile) -> dict:
    require_local_execution()
    filename, content = await _read_text_upload(file, "data.csv", _GUIDED_DATA_EXTENSIONS)
    try:
        dataset = await run_in_threadpool(load_data, filename, content)
    except (ValueError, RecursionError):
        raise HTTPException(422, "Use a supported data file with valid, consistently named columns.") from None
    return {"fields": dataset.fields, "row_count": dataset.row_count}


def _describe_source(session, project_id, plan_id):
    if not plan_id:
        return {}
    row = session.get(WorkspaceDraftRow, (project_id, f"guided:{plan_id}"))
    return json.loads(row.payload_json) if row else {}


def _describe_files(session, source):
    return {
        key: item
        for key, identifier in source.get("files", {}).items()
        if (item := session.get(DataFileRow, identifier)) is not None
    }


async def _read_guided_request(design, file_a, file_b, saved_files=None):
    try:
        inputs = GuidedPost.model_validate_json(design)
    except ValidationError as error:
        message = error.errors(include_input=False)[0]["msg"]
        raise HTTPException(422, "Check the guided inputs. " + message) from None
    used = {binding.source for binding in inputs.bindings}
    files = {key: item for key, item in (saved_files or {}).items() if key in used}
    for key, file in (("file_a", file_a), ("file_b", file_b)):
        if file is not None and key in used:
            files[key] = await _read_text_upload(file, "data.csv", _GUIDED_DATA_EXTENSIONS)
    try:
        return inputs, files, *compile_inputs(inputs, files)
    except (ValueError, RecursionError) as error:
        detail = (
            str(error) if not isinstance(error, RecursionError) else "The request body or data is nested too deeply."
        )
        raise HTTPException(422, detail) from None


@app.post("/api/describe/import", **doc("POST", "/api/describe/import"))
async def describe_import(file: UploadFile) -> dict:
    require_local_execution()
    filename, content = await _read_text_upload(file, "request.curl", {".curl", ".json", ".yaml", ".yml"})
    try:
        result = await run_in_threadpool(import_endpoints, filename, content)
    except (ImportError_, RecursionError):
        raise HTTPException(422, "Could not parse this cURL command or API specification.") from None
    if result.source not in {"curl", "openapi"}:
        raise HTTPException(422, "Choose a cURL command or OpenAPI specification.")
    from perfagent.describe.compose import left_out_headers

    notices = [w for w in result.warnings if not w.startswith("Sign-in values (")]
    notices = [*left_out_headers(result.endpoints), *notices]
    try:
        base = urlsplit(result.base_url)
        if base.username is not None or base.password is not None or base.query or base.fragment:
            raise ValueError
    except ValueError:
        raise HTTPException(422, "Use an import target without credentials or query parameters.") from None
    origin = f"{base.scheme}://{base.netloc}" if base.netloc else ""
    requests, reasons = [], []
    for endpoint in result.endpoints[:100]:
        headers = {key.lower(): value for key, value in endpoint.headers.items()}
        reason = _quick_import_blocker(endpoint, headers)
        if reason:
            reasons.append(f"{endpoint.method} {endpoint.path}: {reason}")
            continue
        body = endpoint.example_body
        safe_body = redact(body).text if body else body
        # Quick start keeps the query in the path ("/search?q=shoes") and splits it when drafting.
        query = "?" + urlencode(endpoint.query_params) if endpoint.query_params else ""
        requests.append(
            {
                "method": endpoint.method,
                "path": base.path.rstrip("/") + endpoint.path + query,
                "body": safe_body,
                "body_redacted": safe_body != body,
            }
        )
    if not requests:
        raise HTTPException(
            422,
            "None of these requests can be added here."
            + (" " + reasons[0][:1].upper() + reasons[0][1:] + "." if reasons else ""),
        )
    return {
        "target": origin,
        "requests": requests,
        "skipped": len(result.endpoints) - len(requests),
        "skipped_reasons": reasons[:5],
        "notices": notices[:10],
    }


_SECRET_QUERY = re.compile(r"token|secret|password|passwd|api[_-]?key|apikey|auth|signature|sig$|session", re.I)


def _quick_import_blocker(endpoint, headers: dict[str, str]) -> str:
    """Why Quick start cannot take this request as it is, or "" when it can."""
    if endpoint.method not in {"GET", "POST"}:
        return "only GET and POST can be added here; use the Manual form"
    if any(_SECRET_QUERY.search(name) for name in endpoint.query_params):
        return "it carries a credential in the address; add a test account under Test data instead"
    if endpoint.files or endpoint.body_format not in {None, "json"}:
        return "its body is not JSON; use the Manual form"
    if any(key not in {"content-type", "accept"} for key in headers) or headers.get("accept", "*/*") not in {
        "*/*",
        "application/json",
    }:
        return "it sends custom headers; use the Manual form"
    if headers.get("content-type", "application/json").split(";")[0] != "application/json":
        return "its body is not JSON; use the Manual form"
    return ""


_URL_IN_TEXT = re.compile(r"https?://[^\s,'\"<>]+")


@app.post("/api/projects/{project_id}/describe/read", **doc("POST", "/api/projects/{project_id}/describe/read"))
async def describe_read(
    project_id: str,
    notes: str = Form(default="", max_length=4000),
    url: str = Form(default="", max_length=2000),
    file: UploadFile | None = None,
) -> dict:
    """Notes, an API description and the project's site, read together into a suggested journey."""
    from perfagent.describe.compose import compose, from_recorded
    from perfagent.describe.discover import fetch_description, origin_of, same_site

    require_local_execution()
    with get_session() as session:
        project_id = require_project(session, project_id)
        project = session.get(ProjectRow, project_id)
        saved_target = json.loads(project.settings_json).get("target_url", "") if project else ""
    hinted = url.strip() or next(iter(_URL_IN_TEXT.findall(notes)), "").rstrip(".:;,)]")
    try:
        project_site = origin_of(saved_target) if saved_target else ""
        # An address the tester typed is the test's target; discovery only ever reads the project's own site.
        target = origin_of(hinted) if hinted else project_site
    except ValueError as error:
        raise HTTPException(422, str(error)) from None

    source: dict = {"kind": "none"}
    endpoints: list = []
    base_path = ""
    warnings: list[str] = []
    if file is not None:
        filename, content = await _read_text_upload(
            file, "api.json", {".json", ".yaml", ".yml", ".har", ".curl", ".txt", ".jmx"}
        )
        try:
            result = import_endpoints(filename, content)
        except (ImportError_, RecursionError):
            raise HTTPException(422, "Could not read this file. Use OpenAPI, Postman, HAR, JMeter or cURL.") from None
        source = {"kind": result.source, "filename": filename, "operations": len(result.endpoints)}
        endpoints = result.endpoints
        # Sign-in headers are named by the read itself (they are left out, not kept hidden).
        warnings = [w for w in result.warnings if not w.startswith("Sign-in values (")]
        if result.base_url:
            try:
                target = target or origin_of(result.base_url)
            except ValueError:
                pass
            base_path = urlsplit(result.base_url).path.rstrip("/")
    elif target and (not project_site or same_site(target, project_site)):
        source["looked_on"] = target
        found = await run_in_threadpool(fetch_description, target)
        tried = ", ".join(f"{path} {status or 'no reply'}" for path, status in found.tried)
        audit.record(
            "describe.discovered",
            entity="project",
            entity_id=project_id,
            target=target,
            summary=("API description found at " + urlsplit(found.url).path if found.url else "No API description")
            + f" ({tried})",
        )
        if found.content:
            try:
                result = import_endpoints("openapi.json", found.content)
            except (ImportError_, RecursionError):
                result = None
            if result is not None and result.source == "openapi":
                endpoints = result.endpoints
                base_path = urlsplit(result.base_url).path.rstrip("/") if result.base_url else ""
                source = {"kind": "openapi", "url": found.url, "operations": len(endpoints)}

    elif target:
        # Discovery reads only the project's own site; say so instead of "not found".
        source["project_site"] = project_site
    if source["kind"] == "openapi":
        try:
            provider = build_provider() if notes.strip() else None
        except ValueError:
            provider = None
        tracing.set_step("describe_compose")
        composed = await run_in_threadpool(compose, endpoints, notes, provider=provider, base_path=base_path)
    else:
        composed = from_recorded(endpoints)
    return {
        "target": target,
        "source": source,
        "steps": composed.steps,
        "left_out": composed.left_out,
        "needs": composed.needs,
        "question": composed.question,
        "chosen_by": composed.chosen_by,
        "notices": [*composed.notices, *warnings][:10],
    }


@app.post("/api/projects/{project_id}/describe/sample", **doc("POST", "/api/projects/{project_id}/describe/sample"))
async def describe_sample(
    project_id: str,
    design: str = Form(max_length=120_000),
    confirmed: bool = Form(False),
    file_a: UploadFile | None = None,
    file_b: UploadFile | None = None,
    draft_id: str | None = Form(default=None, max_length=32),
) -> dict:
    require_local_execution()
    if not confirmed:
        raise HTTPException(422, "Confirm before sending one request to the target.")
    with get_session() as session:
        project_id = require_project(session, project_id)
        project = session.get(ProjectRow, project_id)
        target = json.loads(project.settings_json).get("target_url", "") if project else ""
        source = _describe_source(session, project_id, draft_id)
        saved_files = {key: (item.filename, item.content) for key, item in _describe_files(session, source).items()}
    inputs, _, request, rows, _ = await _read_guided_request(design, file_a, file_b, saved_files)
    try:
        result = await run_in_threadpool(sample_request, inputs, request, rows, target)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    except httpx.HTTPError:
        raise HTTPException(502, "The sample response could not be read. Check the target before retrying.") from None
    audit.record(
        "api.sampled",
        entity="project",
        entity_id=project_id,
        summary=f"One {inputs.method} sample returned HTTP {result['status']}",
    )
    return result


@app.post("/api/describe/try-request", **doc("POST", "/api/describe/try-request"))
async def describe_try_request(body: dict) -> dict:
    """Send one request once, after the tester confirms, and show the request and reply, masked."""
    from perfagent.try_request import TryRequestBody, try_request

    require_local_execution()
    try:
        request = TryRequestBody.model_validate(body)
    except ValidationError as error:
        first = error.errors(include_input=False)[0]
        raise HTTPException(422, str(first["msg"]).removeprefix("Value error, ")) from None
    try:
        result = await run_in_threadpool(try_request, request)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    except httpx.TimeoutException:
        raise HTTPException(504, "The site did not answer within 10 seconds.") from None
    except httpx.HTTPError as error:
        raise HTTPException(
            502, f"The request could not reach {urlsplit(request.target).netloc} ({type(error).__name__})."
        ) from None
    audit.record(
        "api.sampled",
        entity="request",
        entity_id=request.method + " " + request.path[:200],
        target=request.target,
        summary=f"One {request.method} try returned HTTP {result['status']}",
    )
    return result


@app.post("/api/projects/{project_id}/guided-post", **doc("POST", "/api/projects/{project_id}/guided-post"))
async def guided_post(
    project_id: str,
    test_name: str = Form(max_length=120),
    design: str = Form(max_length=120_000),
    file_a: UploadFile | None = None,
    file_b: UploadFile | None = None,
    draft_id: str | None = Form(default=None, max_length=32),
    base_revision: str | None = Form(default=None, max_length=32),
) -> dict:
    require_local_execution()
    with get_session() as session:
        require_project(session, project_id)
        old_files = _describe_files(session, _describe_source(session, project_id, draft_id))
        saved_files = {key: (item.filename, item.content) for key, item in old_files.items()}
    inputs, files, request, rows, sources = await _read_guided_request(design, file_a, file_b, saved_files)
    try:
        plan = draft_plan_without_ai(request)
        model = plan.load_model
        model.test_name = test_name.strip()
        if not model.test_name:
            raise ValueError("Enter a test name.")
        model.guided_post_bindings = sources
        model.guided_post_revision = uuid.uuid4().hex
        model.load_profile.arrival_rate = None
        model.load_profile.executor_options = ExecutorOptions(
            executor="ramping-arrival-rate",
            rate_stages=[
                RateStage(duration_seconds=inputs.ramp_up, target_rate=inputs.rate),
                RateStage(duration_seconds=inputs.hold, target_rate=inputs.rate),
                RateStage(duration_seconds=inputs.ramp_down, target_rate=0),
            ],
        )
        model.success_criteria = [
            SuccessCriterion(
                text=f"Sustain {inputs.rate} requests/s during the hold phase",
                links=[TRAFFIC_REF],
            )
        ]
        model = LoadModel.model_validate(model.model_dump())
        evaluation = evaluate_plan(model, request).summary()
    except ValidationError:
        raise HTTPException(422, "Check the target, body, load stages, and pass rules.") from None
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    except RecursionError:
        raise HTTPException(422, "The request body or dataset is nested too deeply.") from None

    with get_session() as session:
        begin_name_write(session)
        project_id = require_project(session, project_id)
        project = session.get(ProjectRow, project_id)
        model.environment = json.loads(project.settings_json).get("environment", "") if project else ""
        previous = session.query(PlanRow).filter_by(id=draft_id).with_for_update().one_or_none() if draft_id else None
        if draft_id:
            if previous is None or previous.project_id != project_id:
                raise HTTPException(404, "Guided draft not found.")
            old_model = LoadModel.model_validate_json(previous.load_model_json)
            if old_model.guided_post_bindings is None:
                raise HTTPException(409, "This test uses advanced planning. Edit it in Review.")
            if base_revision and base_revision != old_model.guided_post_revision:
                raise HTTPException(409, "This test changed in another tab. Reopen it before saving.")
            if old_model.target_base_url == model.target_base_url:
                model.headers = old_model.headers
                model.auth = old_model.auth
            model.script_filename = old_model.script_filename
            old_source = _describe_source(session, project_id, draft_id)
            if (
                old_source.get("design") == inputs.model_dump()
                and files == saved_files
                and model.test_name == old_model.test_name
            ):
                return {"plan_id": previous.id, "evaluation": evaluation, "unchanged": True}
        check_test_name(session, project_id, model.test_name, plan_id=draft_id)
        if rows:
            dataset = DataFileRow(
                filename="guided-request-data.json",
                source_format="json",
                columns_csv=",".join(sources),
                row_count=len(rows),
                content=json.dumps(rows, ensure_ascii=False),
            )
            session.add(dataset)
            session.flush()
            model.data_file = _attach_data_file(model, dataset, "random")
        problems = blocking(review_plan(model))
        if problems:
            raise HTTPException(422, problems[0].message)
        row = previous or PlanRow(id=plan.id, project_id=project_id)
        row.target_base_url = model.target_base_url
        row.goal = request.goal
        row.load_model_json = model.model_dump_json()
        row.review_sources_json = json.dumps(draft_review_sources(request, model))
        session.add(row)
        session.flush()
        source_ids = {}
        for key, (filename, content) in files.items():
            if key in saved_files and saved_files[key] == (filename, content):
                source_ids[key] = old_files[key].id
                continue
            dataset = load_data(filename, content)
            source_file = DataFileRow(
                filename=filename,
                source_format=dataset.source_format,
                columns_csv=",".join(dataset.fields),
                row_count=dataset.row_count,
                content=content,
            )
            session.add(source_file)
            session.flush()
            source_ids[key] = source_file.id
        session.merge(
            WorkspaceDraftRow(
                project_id=project_id,
                draft_key=f"guided:{row.id}",
                payload_json=json.dumps({"design": inputs.model_dump(), "files": source_ids}),
            )
        )
        review_draft = session.get(WorkspaceDraftRow, (project_id, f"review:{row.id}"))
        if review_draft is not None:
            session.delete(review_draft)
        session.commit()
        plan_id = row.id
    audit.record(
        "plan.updated" if draft_id else "plan.created",
        entity="plan",
        entity_id=plan_id,
        target=model.target_base_url,
        summary="Saved Describe revision" if draft_id else "Saved Describe plan",
    )
    return {"plan_id": plan_id, "evaluation": evaluation}


@app.post("/api/data", **doc("POST", "/api/data"))
async def upload_data(file: UploadFile) -> dict:
    """Upload a test-data file (CSV/TSV/TXT/JSON/JSONL). Parse + validate + store.

    Returns the detected columns and row count. The actual values are stored for the
    runner but never sent to the LLM — only the column names (schema) are used in
    planning.
    """
    filename, content = await _read_text_upload(
        file, "data.csv", {".csv", ".tsv", ".txt", ".json", ".jsonl", ".ndjson"}, limit=MAX_DATA_BYTES
    )
    # Parsing a large file takes a few hundred ms: a worker thread does it, so other
    # requests are not held up meanwhile.
    return await run_in_threadpool(_save_data_upload, filename, content)


def _save_data_upload(filename: str, content: str) -> dict:
    try:
        safe_runner_data_filename(filename)
        dataset = load_data(filename, content)
    except (ValueError, RecursionError) as e:
        raise HTTPException(status_code=400, detail=f"invalid data file: {str(e)[:200]}") from e
    if too_many := row_limit_problem(dataset.row_count):
        raise HTTPException(413, too_many)
    stats = column_stats(dataset.fields, dataset.rows)

    with get_session() as s:
        row = DataFileRow(
            filename=filename,
            source_format=dataset.source_format,
            columns_csv=",".join(dataset.fields),
            row_count=dataset.row_count,
            content=content,
            stats_json=json.dumps(stats, separators=(",", ":")),
        )
        s.add(row)
        s.commit()
        data_id = row.id

    return {
        "data_file_id": data_id,
        "filename": filename,
        "fields": dataset.fields,
        "row_count": dataset.row_count,
        "source_format": dataset.source_format,
        "warnings": dataset.warnings,
        "sample_rows": [explorer_mask(r) for r in dataset.rows[:_SAMPLE_ROWS]],
        "column_repeats": {name: value["repeats"] for name, value in stats.items() if value["repeats"]},
    }


_SAMPLE_ROWS = 3  # rows shown back to the user so they can see what the file holds


def _data_rows(data_row) -> list[dict]:
    """The parsed rows of a stored data file ([] if it cannot be parsed)."""
    try:
        return load_data(data_row.filename, data_row.content).rows
    except Exception:  # noqa: BLE001
        return []


@app.get("/api/data/{data_file_id}", **doc("GET", "/api/data/{data_file_id}"))
def get_data_file(data_file_id: str) -> dict:
    """Columns, row count and first rows of a stored data file."""
    with get_session() as s:
        row = s.get(DataFileRow, data_file_id)
        if row is None:
            raise HTTPException(status_code=404, detail="This test data file was not found. Upload it again.")
        return {
            "data_file_id": row.id,
            "filename": row.filename,
            "fields": row.columns,
            "row_count": row.row_count,
            "source_format": row.source_format,
            "sample_rows": [explorer_mask(r) for r in _data_rows(row)[:_SAMPLE_ROWS]],
        }


@app.post("/api/import-endpoints", **doc("POST", "/api/import-endpoints"))
async def import_endpoints_api(file: UploadFile) -> dict:
    """Import endpoints from an OpenAPI/Swagger JSON, Postman collection, HAR file,
    JMeter test plan (.jmx) or pasted curl commands (sent as a .curl or .txt file)."""
    filename, content = await _read_text_upload(
        file, "import.json", {".json", ".har", ".yaml", ".yml", ".jmx", ".xml", ".curl", ".txt", ".sh"}
    )
    try:
        result = await run_in_threadpool(import_endpoints, filename, content)
    except ImportError_ as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return result.to_dict()


def _split_rate(total: int, weights: list[float]) -> list[int]:
    """Whole requests per second per journey, by weight, each at least 1, adding up to total."""
    weights = [max(w, 0.0) for w in weights]
    scale = sum(weights) or 1.0
    exact = [total * w / scale for w in weights]
    shares = [int(e) for e in exact]
    for i in sorted(range(len(weights)), key=lambda i: exact[i] - shares[i], reverse=True)[: total - sum(shares)]:
        shares[i] += 1
    # Every journey runs at least once a second; take the difference from the largest.
    for i, share in enumerate(shares):
        if share < 1:
            largest = max(range(len(shares)), key=lambda j: shares[j])
            shares[largest] -= 1 - share
            shares[i] = 1
    return shares


@app.post("/api/transactions", **doc("POST", "/api/transactions"))
def api_transactions(body: TransactionsRequest) -> dict:
    """Find the main transactions, the traffic mix and the busiest time (G3)."""
    try:
        return analyse(body)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def _plan_has_active_run(session, plan_id: str) -> bool:
    """True while a run of one of this plan's scripts holds a checkpoint (launched and not yet reported)."""
    return (
        session.query(RunCheckpointRow.run_id)
        .join(ScriptRow, ScriptRow.id == RunCheckpointRow.script_id)
        .filter(ScriptRow.plan_id == plan_id)
        .first()
        is not None
    )


def _redraft_target(session, project_id: str, request: PlanRequest) -> PlanRow:
    """Lock the saved test a re-draft updates, after the same checks the guided re-draft makes."""
    row = session.query(PlanRow).filter_by(id=request.draft_id).with_for_update().one_or_none()
    if row is None or row.project_id != project_id:
        raise HTTPException(404, "This test was not found in this project. It may have been deleted.")
    if is_imported_result_plan(row):
        raise HTTPException(409, "This test only holds an imported k6 result. Create a new test instead.")
    saved = LoadModel.model_validate_json(row.load_model_json)
    if saved.guided_post_bindings is not None:
        raise HTTPException(409, "This test was saved from the guided form. Change it there.")
    if request.base_revision and request.base_revision != saved.guided_post_revision:
        raise HTTPException(409, "This test changed in another tab. Reopen it before saving.")
    if _plan_has_active_run(session, row.id):
        raise HTTPException(
            409, "A run of this test is in progress. Stop it or wait for it to finish, then draft again."
        )
    return row


@app.post("/api/plan", **doc("POST", "/api/plan"))
def create_plan(request: PlanRequest) -> dict:
    """AI drafts a LoadModel from the endpoints, saved; returns it for review.

    With `draft_id` the saved test is updated in place as a new revision (a fresh
    `load_model.guided_post_revision`); its earlier scripts, snapshots and runs are untouched."""
    if request.draft_id or (request.project_id and request.test_name.strip()):
        # Refuse early, before spending AI tokens; repeated under the write lock below.
        with get_session() as s:
            early_project = require_project(s, request.project_id)
            if request.draft_id:
                _redraft_target(s, early_project, request)
            check_test_name(s, early_project, request.test_name, plan_id=request.draft_id)
    try:
        provider = build_provider()
    except ValueError:
        provider = None  # no AI configured: draft from the supplied requests only

    tracing.set_step("plan")
    used_fallback = False
    kept = request.explored_journeys or ([request.explored_journey] if request.explored_journey else None)
    if kept:
        # Journeys learned by exploring the API (and split into transactions): keep them exactly.
        provider = None
        plan = draft_plan_without_ai(request)
        explored = plan.load_model.model_dump()
        explored["scenarios"] = [journey.model_dump() for journey in kept]
        rate = explored["load_profile"].get("target_request_rate")
        if rate and len(kept) > 1:
            if rate < len(kept):
                raise HTTPException(
                    422,
                    f"A requests-per-second target needs at least {len(kept)} "
                    f"to give each of the {len(kept)} journeys one request per second.",
                )
            for journey, share in zip(explored["scenarios"], _split_rate(rate, [j.weight for j in kept]), strict=True):
                journey["target_request_rate"] = share
        try:
            plan.load_model = LoadModel.model_validate(explored)
        except ValidationError as exc:
            raise HTTPException(
                422, "The explored journey does not fit this workload: " + "; ".join(e["msg"] for e in exc.errors())
            ) from exc
    elif provider is None:
        plan = draft_plan_without_ai(request)
    else:
        try:
            plan = draft_plan(request, provider)
        except (DraftEndpointMismatch, InventedSecret) as exc:
            raise HTTPException(422, str(exc)) from exc
        except InstructorRetryException:
            plan = draft_plan_without_ai(request)
            provider = None
            used_fallback = True
    plan.load_model.test_name = request.test_name.strip() or plan.load_model.test_name
    review_sources = draft_review_sources(request, plan.load_model)
    redaction_counts = (getattr(provider, "last_redaction_counts", {}) or {}) if provider else {}

    with get_session() as s:
        begin_name_write(s)
        project_id = require_project(s, request.project_id)
        previous = _redraft_target(s, project_id, request) if request.draft_id else None
        if previous is not None:
            # A re-draft is a new revision of the same test: scripts and runs keep the snapshot they used.
            plan.id = previous.id
            old_model = LoadModel.model_validate_json(previous.load_model_json)
            if old_model.target_base_url == plan.load_model.target_base_url:
                # Headers and sign-in set in Review stay with the test on the same site, as in the guided re-draft.
                plan.load_model.headers = {**plan.load_model.headers, **old_model.headers}
                plan.load_model.auth = old_model.auth or plan.load_model.auth
            plan.load_model.script_filename = old_model.script_filename
            plan.load_model.guided_post_revision = uuid.uuid4().hex
        if request.project_id or previous is not None:
            check_test_name(s, project_id, plan.load_model.test_name or request.goal, plan_id=request.draft_id)
        if request.data_file_id:
            # The data file chosen while describing is part of the test, not only of the open page.
            data_row = s.get(DataFileRow, request.data_file_id)
            if data_row is None:
                raise HTTPException(404, "Data file not found. Attach it again.")
            plan.load_model.data_file = _attach_data_file(plan.load_model, data_row, request.data_row_mode)
        row = previous or PlanRow(project_id=project_id, id=plan.id)
        row.target_base_url = plan.load_model.target_base_url
        row.goal = request.goal
        row.load_model_json = plan.load_model.model_dump_json()
        row.review_sources_json = json.dumps(review_sources)
        # Kept unchanged so Review can show "Changes from the AI draft".
        row.ai_draft_json = plan.load_model.model_dump_json() if provider else None
        s.add(row)
        if previous is not None:
            # Review edits saved against the earlier revision no longer apply.
            review_draft = s.get(WorkspaceDraftRow, (project_id, f"review:{row.id}"))
            if review_draft is not None:
                s.delete(review_draft)
        s.commit()

    tracing.attribute(plan_id=plan.id)
    _u = _usage_summary(provider) if provider else {}
    audit.record(
        "plan.updated" if request.draft_id else "plan.created",
        entity="plan",
        entity_id=plan.id,
        target=plan.load_model.target_base_url,
        summary=("Re-drafted as a new revision: " if request.draft_id else "")
        + (
            f"Drafted a plan from {len(kept)} explored journey{'s' if len(kept) != 1 else ''}"
            if kept
            else f"AI drafted a plan with {len(plan.load_model.scenarios)} scenario{'s' if len(plan.load_model.scenarios) != 1 else ''}"
            if provider
            else "Drafted from supplied requests after AI drafting failed"
            if used_fallback
            else "Drafted a plan from the supplied requests (no AI provider configured)"
        ),
        tokens=_u.get("total_tokens", 0),
        cost_usd=_u.get("cost_usd", 0.0),
    )

    # Grade the drafted plan against the endpoints that were actually supplied.
    plan_eval = evaluate_plan(plan.load_model, request).summary()

    return {
        "plan_id": plan.id,
        "provider": "exploration" if kept else provider.name if provider else "rules",
        "drafted_by": "exploration" if kept else "ai" if provider else "rules",
        "load_model": hide_model_client_secret(plan.load_model).model_dump(),
        "revision": plan.load_model.guided_post_revision,
        "ai_draft": hide_model_client_secret(plan.load_model).model_dump(mode="json") if provider else None,
        "review_sources": review_sources,
        "guardrail": _guardrail_summary(provider) if provider else _summarize_redactions(redaction_counts),
        "evaluation": plan_eval,
        "rationale": (
            "AI drafting did not complete. PerfAgent used the requests and workload you supplied. "
            if used_fallback
            else ""
        )
        + _plan_rationale(plan.load_model),
        "assumptions": plan_assumptions(request, plan.load_model, "ai" if provider else "rules"),
        "findings": [finding.to_dict() for finding in review_plan(plan.load_model)],
        "usage": _usage_summary(provider) if provider else {},
    }


class DynamizeBody(BaseModel):
    body: dict
    data_file_id: str | None = None


@app.post("/api/dynamize", **doc("POST", "/api/dynamize"))
def dynamize(req: DynamizeBody) -> dict:
    """Ask the AI to assign generator tokens to the fields of a body that should vary."""
    import json as _json

    if not req.body:
        raise HTTPException(status_code=400, detail="body is empty")
    try:
        provider = build_provider()
    except ValueError as e:
        from perfagent.providers.factory import ai_off_message

        raise HTTPException(
            status_code=400, detail=ai_off_message("choose the values that change", "Pick them yourself")
        ) from e

    # look up the uploaded data file's columns, if one is attached
    columns: list[str] = []
    if req.data_file_id:
        with get_session() as s:
            dr = s.get(DataFileRow, req.data_file_id)
            if dr is not None:
                columns = dr.columns

    tracing.set_step("dynamize")
    result: DynamizedBody = provider.structured(
        response_model=DynamizedBody,
        system=DYNAMIZE_SYSTEM_PROMPT,
        user=build_dynamize_user_prompt(_json.dumps(req.body, indent=2), columns),
    )
    try:
        check_not_invented([req.body, columns], result.body)
    except InventedSecret as exc:
        raise HTTPException(422, str(exc)) from exc
    return {
        "body": result.body,
        "changed_fields": result.changed_fields,
        "notes": result.notes,
        "guardrail": _guardrail_summary(provider),
        "usage": _usage_summary(provider),
    }


class SuggestChecksBody(BaseModel):
    sample_response: str


@app.post("/api/suggest-checks", **doc("POST", "/api/suggest-checks"))
def suggest_checks(body: SuggestChecksBody) -> dict:
    """Propose validation assertions from a pasted sample response (Option B).

    The response goes through the guarded provider (redacted) before the AI sees it.
    """
    if not body.sample_response.strip():
        raise HTTPException(status_code=400, detail="paste a sample response first")
    try:
        provider = build_provider()
    except ValueError as e:
        from perfagent.providers.factory import ai_off_message

        raise HTTPException(status_code=400, detail=ai_off_message("suggest checks", "Add checks yourself")) from e

    tracing.set_step("suggest_checks")
    result: SuggestedChecks = provider.structured(
        response_model=SuggestedChecks,
        system=CHECK_SUGGEST_SYSTEM_PROMPT,
        user=build_check_suggest_prompt(body.sample_response),
    )
    return {
        "checks": [c.model_dump() for c in result.checks],
        "notes": result.notes,
        "guardrail": _guardrail_summary(provider),
        "usage": _usage_summary(provider),
    }


def _row_mode(value: str | None) -> str:
    if value not in ROW_MODES:
        raise HTTPException(status_code=400, detail=f"data_row_mode must be one of: {', '.join(ROW_MODES)}")
    return value


def _attach_data_file(model: LoadModel, data_row, row_mode: str | None) -> DataFile:
    """The plan's data-file record for a stored file (values stay in the database).

    Keeps the row mode the plan already had unless a new one is given.
    """
    previous = model.data_file.row_mode if model.data_file else "random"
    return DataFile(
        data_file_id=data_row.id,
        filename=data_row.filename,
        fields=data_row.columns,
        row_count=data_row.row_count,
        source_format=data_row.source_format,
        row_mode=_row_mode(row_mode) if row_mode else previous,
    )


class LoadProfileBody(BaseModel):
    type: LoadProfileType = LoadProfileType.RAMP
    max_users: int = Field(gt=0, le=1_000_000)
    duration_seconds: int = Field(gt=0, le=7 * 24 * 3600)


class PlanReviewBody(BaseModel):
    load_model: LoadModel
    # Columns of a data file attached in Review but not yet saved into the plan; their
    # ${column} values count as supplied, as they will once Approve attaches the file.
    data_columns: list[str] = Field(default_factory=list, max_length=200)


@app.post("/api/plan-review", **doc("POST", "/api/plan-review"))
def plan_review(body: PlanReviewBody) -> dict:
    """Findings for a plan being edited; the same checks run again on approve."""
    model = body.load_model
    if body.data_columns and model.data_file is None:
        from perfagent.contracts.load_model import DataFile

        model = model.model_copy(update={"data_file": DataFile(filename="attached", fields=body.data_columns)})
    findings = review_plan(model)
    return {
        "findings": [finding.to_dict() for finding in findings],
        "requirements": approved_requirements(body.load_model),
        "catalog": requirement_catalog(body.load_model),
        "errors": len(blocking(findings)),
    }


class CriterionSuggestBody(BaseModel):
    load_model: LoadModel
    text: str = Field(min_length=1, max_length=300)


@app.post("/api/plan-criteria/suggest", **doc("POST", "/api/plan-criteria/suggest"))
def suggest_criterion_links(body: CriterionSuggestBody) -> dict:
    """Links to existing plan items only; Review never adds checks or rules silently."""
    from perfagent.planner.criteria import link_success_criteria

    existing = {row["ref"] for row in approved_requirements(body.load_model)}
    trial = body.load_model.model_copy(deep=True)
    link_success_criteria(trial, [body.text], tighten_rules=False)
    links = [link for link in (trial.success_criteria[0].links if trial.success_criteria else []) if link in existing]
    return {"links": links}


@app.post("/api/load-profile", **doc("POST", "/api/load-profile"))
def load_profile(body: LoadProfileBody) -> dict:
    """Build the load stages for a test type, peak users and duration. No AI."""
    profile = build_profile(body.type, body.max_users, body.duration_seconds)
    return {
        "load_profile": profile.model_dump(mode="json"),
        "max_users": body.max_users,  # what was asked for
        "peak_users": profile.peak_users,  # the highest stage (stress goes past it)
        "total_seconds": profile.total_seconds,
    }


class RequestPreviewBody(BaseModel):
    load_model: LoadModel
    data_file_id: str | None = None
    data_row_mode: str | None = None
    samples: int = Field(default=3, ge=1, le=10)


@app.post("/api/request-preview", **doc("POST", "/api/request-preview"))
def request_preview(body: RequestPreviewBody) -> dict:
    """Show the first few requests of each step, filled with real rows and sample
    generated values. Sends nothing; no AI."""
    model = body.load_model
    rows: list[dict] = []
    if body.data_file_id:
        with get_session() as s:
            data_row = s.get(DataFileRow, body.data_file_id)
            if data_row is None:
                raise HTTPException(status_code=404, detail="This test data file was not found. Upload it again.")
            model.data_file = _attach_data_file(model, data_row, body.data_row_mode)
            rows = _data_rows(data_row)
    elif model.data_file is not None and model.data_file.generator is not None:
        rows = load_data(*rows_for_run(model, "", "", "preview")).rows  # F5: made from the spec
        if body.data_row_mode:
            model.data_file = model.data_file.model_copy(update={"row_mode": _row_mode(body.data_row_mode)})
    elif model.data_file is not None:
        # A plan reopened later: find its file by name, as the runner does.
        with get_session() as s:
            data_row = (
                s.get(DataFileRow, model.data_file.data_file_id)
                if model.data_file.data_file_id
                else (
                    s.query(DataFileRow)
                    .filter(DataFileRow.filename == model.data_file.filename)
                    .order_by(DataFileRow.created_at.desc())
                    .first()
                )
            )
            rows = _data_rows(data_row) if data_row is not None else []
        if body.data_row_mode:
            model.data_file = model.data_file.model_copy(update={"row_mode": _row_mode(body.data_row_mode)})
    if model.guided_post_bindings is not None:
        # Guided previews show representative values without returning uploaded cells.
        rows = [
            {
                key: False
                if type(value) is bool
                else index + 1
                if type(value) in (int, float)
                else f"<sample {index + 1}>"
                for key, value in row.items()
            }
            for index, row in enumerate(rows[: body.samples])
        ]
    else:
        # Secret-named columns (password, token) show as ••• here, as in the test data card.
        rows = [explorer_mask(row) for row in rows]
    result = preview_requests(model, rows, samples=body.samples)
    if model.guided_post_bindings is not None:
        return redact(result).text
    return result


@app.post("/api/plan/{plan_id}/generate", **doc("POST", "/api/plan/{plan_id}/generate"))
def generate(plan_id: str, body: GenerateBody) -> dict:
    """Render a plan to a script. Uses the edited LoadModel if provided, else stored.

    If a data_file_id is given, its schema is attached to the LoadModel so the
    generated script is parameterized from that data file.
    """
    with get_session() as s:
        begin_name_write(s)
        row = s.query(PlanRow).filter_by(id=plan_id).with_for_update().one_or_none()
        if row is None:
            raise HTTPException(status_code=404, detail="This test was not found. It may have been deleted.")
        if is_imported_result_plan(row):
            raise HTTPException(
                409,
                "This test only holds an imported k6 result and has no request plan. "
                "Create a test to plan and run load.",
            )

        saved_model = LoadModel.model_validate_json(row.load_model_json)
        model = body.load_model or saved_model
        if saved_model.guided_post_revision and model.guided_post_revision != saved_model.guided_post_revision:
            raise HTTPException(409, "This draft changed. Reopen Review before approving.")
        _keep_saved_client_secret(model, saved_model)
        if saved_model.guided_post_bindings is not None and body.tool != "k6":
            raise HTTPException(422, "Guided POST plans use k6.")
        model.guided_post_bindings = saved_model.guided_post_bindings
        model.test_name = model.test_name.strip()
        saved_name = saved_model.test_name
        if row.project_id not in (None, "legacy") and saved_name.strip() and not model.test_name.strip():
            raise HTTPException(400, "Enter a test name before approving the plan.")
        previous_name = saved_name or row.goal
        new_name = model.test_name or row.goal
        if row.project_id not in (None, "legacy") and previous_name.strip().casefold() != new_name.strip().casefold():
            check_test_name(s, row.project_id, new_name, plan_id=row.id)

        # Attach the uploaded data file's schema to the model (values stay in the DB).
        if body.data_file_id:
            data_row = s.get(DataFileRow, body.data_file_id)
            if data_row is None:
                raise HTTPException(status_code=404, detail="This test data file was not found. Upload it again.")
            model.data_file = _attach_data_file(model, data_row, body.data_row_mode)
        elif body.data_row_mode and model.data_file is not None:
            model.data_file = model.data_file.model_copy(update={"row_mode": _row_mode(body.data_row_mode)})

        # Attach custom headers (tokens/API keys) — go to the runner, not the LLM.
        if body.headers:
            model.headers = {k: v for k, v in body.headers.items() if k and v}

        # Refuse a script that would send empty values or use a capture before it exists.
        problems = blocking(review_plan(model))
        if problems:
            more = (
                f" ({len(problems) - 1} more problem{'s' if len(problems) > 2 else ''} in Review.)"
                if len(problems) > 1
                else ""
            )
            raise HTTPException(422, "Fix this before approving: " + problems[0].message + more)

        # Persist source labels independently of the frozen execution model.
        review_sources = None
        if row.review_sources_json:
            review_sources = update_review_sources(
                json.loads(row.review_sources_json),
                LoadModel.model_validate_json(row.load_model_json),
                model,
            )
            row.review_sources_json = json.dumps(review_sources)
        # Persist the (possibly edited / data-attached) model.
        row.load_model_json = model.model_dump_json()
        row.target_base_url = model.target_base_url

        plan = PlanArtifact(id=plan_id, load_model=model)
        try:
            script = generate_script(plan, tool=body.tool)
        except SecretsNeedK6 as e:
            raise HTTPException(status_code=422, detail=str(e)) from e
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e)) from e

        script_row = ScriptRow(
            id=script.id,
            plan_id=plan_id,
            tool=script.tool,
            filename=script.filename,
            content=script.content,
        )
        latest = next((entry for entry in reversed(_plan_script_versions(s, row)) if entry["mode"] != "smoke"), None)
        previous = s.get(ScriptSnapshotRow, latest["script_id"]) if latest else None
        previous_version = json.loads(previous.metadata_json).get("workload_version") if previous else None
        frozen = freeze_script(s, script_row, model, generated=True)
        current_version = json.loads(frozen.metadata_json)["workload_version"]
        reused = bool(
            latest
            and latest["source"] == "generated"
            and latest["tool"] == script.tool
            and previous_version == current_version
        )
        s.expunge(frozen)
        if not reused:
            s.add(script_row)
            s.flush()
            s.add(frozen)
        if model.guided_post_revision:
            review_draft = s.get(WorkspaceDraftRow, (row.project_id, f"review:{row.id}"))
            if review_draft is not None:
                s.delete(review_draft)
        s.commit()

        audit.record(
            "plan.approved",
            entity="plan",
            entity_id=plan_id,
            target=model.target_base_url,
            summary="Plan approved by user" + (" from a fix on Verify" if body.approved_from == "verify_fix" else ""),
        )
        if not reused:
            audit.record(
                "script.generated",
                entity="script",
                entity_id=script.id,
                target=model.target_base_url,
                summary=f"Generated {script.tool} script {script.filename}",
            )

        info = tool_info(script.tool)
        return {
            "script_id": latest["script_id"] if reused else script.id,
            "plan_id": plan_id,
            "tool": script.tool,
            "filename": script.filename,
            "content": script.content,
            "reused": reused,
            "review_sources": review_sources,
            "experimental": bool(info and info.experimental),
            "known_gaps": list(info.known_gaps) if info else [],
        }


@app.get("/api/plans", **doc("GET", "/api/plans"))
def list_plans(project_id: str | None = None) -> dict:
    with get_session() as s:
        latest_id = (
            select(RunResultRow.id)
            .where(RunResultRow.plan_id == PlanRow.id, RunResultRow.report_json != "")
            .order_by(RunResultRow.created_at.desc(), RunResultRow.id.desc())
            .limit(1)
            .correlate(PlanRow)
            .scalar_subquery()
        )
        query = s.query(PlanRow, RunResultRow.id, RunResultRow.verdict, RunResultRow.created_at).outerjoin(
            RunResultRow, RunResultRow.id == latest_id
        )
        if project_id:
            query = query.filter(PlanRow.project_id == project_id)
        rows = query.order_by(PlanRow.created_at.desc()).all()
        # One grouped count for every plan, not a lazy load of each plan's scripts.
        script_counts = s.query(ScriptRow.plan_id, func.count(ScriptRow.id)).group_by(ScriptRow.plan_id)
        if project_id:
            script_counts = script_counts.join(PlanRow, PlanRow.id == ScriptRow.plan_id).filter(
                PlanRow.project_id == project_id
            )
        script_counts = dict(script_counts.all())
        # Release status is the headline for tests with approved budgets; others keep the k6 verdict.
        policies = s.query(ReleasePolicyRow).all()
        governed = {policy.plan_id for policy in policies}
        latest = {r.id: run_id for r, run_id, _, _ in rows if run_id and r.id in governed}
        # The latest runs and their baselines in one query. Holding them keeps them in the
        # session, so release_readiness finds them (and the policies) without asking again.
        wanted = set(latest.values()) | {policy.baseline_id for policy in policies if policy.plan_id in latest}
        loaded = (
            {row.id: row for row in s.query(RunResultRow).filter(RunResultRow.id.in_(sorted(wanted)))} if wanted else {}
        )
        release = {}
        for run_id in latest.values():
            row = loaded.get(run_id)
            if row is not None:
                try:
                    release[run_id] = release_readiness(s, row, fastjson.loads(row.report_json))["status"]
                except Exception:  # noqa: BLE001 - a corrupt report must not hide the library
                    release[run_id] = None
        return {
            "plans": [
                {
                    "plan_id": r.id,
                    "project_id": r.project_id,
                    "test_name": _stored_test_name(r.load_model_json) or r.goal or "Test " + r.id[:8],
                    "target": r.target_base_url,
                    "goal": r.goal,
                    "created_at": r.created_at.isoformat(),
                    "script_count": script_counts.get(r.id, 0),
                    "origin": "imported_result" if is_imported_result_plan(r) else None,
                    "latest_report": {
                        "run_id": run_id,
                        "verdict": verdict,
                        "release_status": release.get(run_id),
                        "created_at": run_at.isoformat(),
                    }
                    if run_id
                    else None,
                }
                for r, run_id, verdict, run_at in rows
            ]
        }


def _stored_test_name(load_model_json: str) -> str:
    """A saved plan's test name, read without the full checks.

    The library must still list a plan that an older version saved in a shape the
    current checks refuse; opening that plan explains what is wrong.
    """
    try:
        name = json.loads(load_model_json).get("test_name")
    except (ValueError, AttributeError):
        return ""
    return name if isinstance(name, str) else ""


def _plan_script_versions(session, plan) -> list[dict]:
    rows = (
        session.query(
            ScriptRow.id, ScriptRow.tool, ScriptRow.filename, ScriptRow.created_at, ScriptSnapshotRow.metadata_json
        )
        .outerjoin(ScriptSnapshotRow, ScriptSnapshotRow.script_id == ScriptRow.id)
        .filter(ScriptRow.plan_id == plan.id)
        .order_by(ScriptRow.created_at, ScriptRow.id)
        .all()
    )
    versions = []
    for script_id, tool, filename, created_at, metadata_json in rows:
        metadata = json.loads(metadata_json) if metadata_json else {}
        source = (
            "edited"
            if metadata.get("script_edited")
            else "generated"
            if metadata.get("generated")
            else "imported"
            if plan.goal.startswith("Uploaded script")
            else "saved"
        )
        versions.append(
            {
                "script_id": script_id,
                "tool": tool,
                "filename": filename,
                "created_at": created_at.isoformat(),
                "mode": metadata.get("mode", "full"),
                "source": source,
            }
        )
    return versions


@app.get("/api/plans/{plan_id}/rule-suggestions", **doc("GET", "/api/plans/{plan_id}/rule-suggestions"))
def plan_rule_suggestions(plan_id: str) -> dict:
    """Whole-test pass rules suggested from this test's own earlier full runs. Nothing is saved."""
    from perfagent.analyzer.rule_history import history_rows, suggest_rules

    with get_session() as s:
        plan = s.get(PlanRow, plan_id)
        if plan is None:
            raise HTTPException(404, "This test was not found.")
        current = json.loads(plan.load_model_json).get("thresholds") or []
        return suggest_rules(history_rows(s, plan_id), current)


@app.post("/api/plans/{plan_id}/plan-from-result", **doc("POST", "/api/plans/{plan_id}/plan-from-result"))
def plan_from_imported_result(plan_id: str) -> dict:
    """Draft a new test from a report-only test's imported result (GAPS). No AI, no traffic."""
    from perfagent.importers.result_plan import plan_request_from_result

    with get_session() as s:
        row = s.get(PlanRow, plan_id)
        if row is None:
            raise HTTPException(404, "This test was not found.")
        if not is_imported_result_plan(row):
            raise HTTPException(409, "This test already has a request plan.")
        run = (
            s.query(RunResultRow)
            .filter(RunResultRow.plan_id == plan_id)
            .order_by(RunResultRow.created_at.desc(), RunResultRow.id.desc())
            .first()
        )
        if run is None:
            raise HTTPException(404, "This test has no imported result.")
        payload = fastjson.loads(run.report_json or "{}")
        name = (json.loads(row.load_model_json).get("test_name") or "Imported result").strip()
        project_id = row.project_id
        begin_name_write(s)
        candidate, number = f"{name} plan"[:120], 2
        while True:
            try:
                check_test_name(s, project_id, candidate)
                break
            except HTTPException:
                candidate, number = f"{name} plan {number}"[:120], number + 1
                if number > 50:
                    raise
        try:
            request, unmatched = plan_request_from_result(payload, candidate)
        except ValidationError as exc:
            raise HTTPException(422, "The imported result could not become a plan: " + exc.errors()[0]["msg"]) from exc
        if request is None:
            raise HTTPException(
                422,
                "None of the result's request names is a path (like GET /api/cart), so there are no requests "
                "to rebuild. Create the test in Describe instead.",
            )
        request.project_id = project_id
        plan = draft_plan_without_ai(request)
        plan.load_model.test_name = candidate
        review_sources = draft_review_sources(request, plan.load_model)
        s.add(
            PlanRow(
                id=plan.id,
                project_id=project_id,
                target_base_url=plan.load_model.target_base_url,
                goal=request.goal,
                load_model_json=plan.load_model.model_dump_json(),
                review_sources_json=json.dumps(review_sources),
            )
        )
        s.commit()
    audit.record(
        "plan.created",
        entity="plan",
        entity_id=plan.id,
        target=plan.load_model.target_base_url,
        summary=f"Drafted a plan from an imported result with {len(request.endpoints)} request(s)",
    )
    return {
        "plan_id": plan.id,
        "project_id": project_id,
        "test_name": candidate,
        "requests": len(request.endpoints),
        "unmatched": unmatched,
    }


@app.get("/api/plans/{plan_id}/capacity", **doc("GET", "/api/plans/{plan_id}/capacity"))
def plan_capacity(plan_id: str) -> dict:
    """Capacity planner (SCR-5): every judged load stage of this test's full runs. No AI."""
    from perfagent.analyzer.capacity_planner import test_capacity

    with get_session() as s:
        if s.get(PlanRow, plan_id) is None:
            raise HTTPException(404, "This test was not found.")
        return test_capacity(s, plan_id)


@app.get("/api/plans/{plan_id}", **doc("GET", "/api/plans/{plan_id}"))
def get_plan(plan_id: str) -> dict:
    with get_session() as s:
        row = s.get(PlanRow, plan_id)
        if row is None:
            raise HTTPException(status_code=404, detail="This test was not found. It may have been deleted.")
        model = LoadModel.model_validate_json(row.load_model_json)
        ai_draft = LoadModel.model_validate_json(row.ai_draft_json) if row.ai_draft_json else None
        # A plain OAuth client secret never leaves the server (B-4): the marker stands in for it.
        shown, shown_ai = hide_model_client_secret(model), hide_model_client_secret(ai_draft) if ai_draft else None
        scripts = _plan_script_versions(s, row)
        latest = next((item for item in reversed(scripts) if item["mode"] != "smoke"), None)
        snapshot = s.get(ScriptSnapshotRow, latest["script_id"]) if latest and model.guided_post_revision else None
        approval_pending = bool(
            snapshot and model.guided_post_revision != json.loads(snapshot.load_model_json).get("guided_post_revision")
        )
        source = _describe_source(s, row.project_id, row.id) if model.guided_post_revision else {}
        draft_row = s.get(WorkspaceDraftRow, (row.project_id, f"review:{row.id}")) if source else None
        review_draft = json.loads(draft_row.payload_json) if draft_row else None
        if review_draft and review_draft.get("model", {}).get("guided_post_revision") != model.guided_post_revision:
            review_draft = None
        describe = (
            {
                "design": source["design"],
                "files": {
                    key: {
                        "filename": item.filename,
                        "fields": load_data(item.filename, item.content).fields,
                        "row_count": item.row_count,
                    }
                    for key, item in _describe_files(s, source).items()
                },
            }
            if source
            else None
        )
        return {
            "plan_id": row.id,
            "project_id": row.project_id,
            "target": row.target_base_url,
            "goal": row.goal,
            "load_model": shown.model_dump(),
            "ai_draft": shown_ai.model_dump(mode="json") if shown_ai else None,
            "changes_from_ai_draft": diff_dicts(shown_ai, shown) if shown_ai else [],
            "review_sources": json.loads(row.review_sources_json) if row.review_sources_json else None,
            "scripts": scripts,
            "approval_pending": approval_pending,
            "describe": describe,
            "review_draft": hide_client_secrets(review_draft),
        }


@app.get(
    "/api/scripts/{script_id}/download",
    response_class=PlainTextResponse,
    **doc("GET", "/api/scripts/{script_id}/download"),
)
def download_script(
    script_id: str,
    view: bool = Query(
        default=False,
        description="True when the app reads the script to show it. Only real downloads are logged in Activity.",
    ),
) -> PlainTextResponse:
    with get_session() as s:
        row = s.get(ScriptRow, script_id)
        if row is None:
            raise HTTPException(status_code=404, detail="This script was not found. Generate or import it again.")
        if not view:
            audit.record(
                "script.downloaded", entity="script", entity_id=script_id, summary=f"Downloaded {row.filename}"
            )
        return PlainTextResponse(
            row.content,
            headers={"Content-Disposition": f'attachment; filename="{row.filename}"'},
        )


# ---------- pre-flight check ----------


class PreflightBody(BaseModel):
    load_model: LoadModel | None = None
    script_id: str | None = None
    data_file_id: str | None = None
    headers: dict[str, str] | None = None
    expected_plan_revision: str | None = Field(default=None, max_length=32)


def _resolve_secrets(session, script, model: LoadModel, metadata: dict, content: str, **kwargs):
    """The PERF_FILL_* values this script version may use (F8): the project's secret store for the
    plan's environment, then .env. Raises 400, or 409 for an unconfirmed production run."""
    from perfagent.secret_store.resolve import resolve

    plan = session.get(PlanRow, script.plan_id) if script is not None and script.plan_id else None
    return resolve(
        session,
        plan.project_id if plan is not None else None,
        model,
        script_content=content,
        generated_unedited=bool(metadata.get("generated")) and not metadata.get("script_edited"),
        **kwargs,
    )


def _keep_saved_client_secret(model: LoadModel, saved: LoadModel) -> None:
    """Swap the kept marker back to the saved plan's client secret, and refuse a newly typed
    plain one (B-4). The refusal never repeats the value."""
    auth = model.auth
    if auth is None or getattr(auth, "kind", "") != "client_credentials":
        return
    saved_secret = getattr(saved.auth, "client_secret", None) if saved.auth else None
    try:
        auth.client_secret = kept_client_secret(auth.client_secret, saved_secret)
    except PlainClientSecret as error:
        raise HTTPException(422, str(error)) from None


def _plain_client_secret(model: LoadModel) -> str:
    """A legacy plain OAuth client secret, sent as PERF_OAUTH_CLIENT_SECRET; "" for a reference,
    which the script reads from its PERF_FILL_ name (F8)."""
    from perfagent.contracts.secret_refs import is_reference

    secret = getattr(model.auth, "client_secret", "") if model.auth else ""
    return "" if is_reference(secret) else secret


def _hide_values(result, values):
    """A Verify or Try in browser answer with every value of 4+ characters, and its encoded forms, hidden."""
    from perfagent.runner.process_environment import MIN_ENCODED_CHARS, mask, secret_forms
    from perfagent.verify_reply import HIDDEN

    return mask(result, secret_forms(v for v in values if len(v) >= MIN_ENCODED_CHARS), HIDDEN)


def _check_execution_revision(session, script, saved, expected: str | None):
    if expected is None:
        return
    plan = session.get(PlanRow, script.plan_id) if script else None
    latest = (
        next((item for item in reversed(_plan_script_versions(session, plan)) if item["mode"] != "smoke"), None)
        if plan
        else None
    )
    draft = session.get(WorkspaceDraftRow, (plan.project_id, f"review:{plan.id}")) if plan else None
    pending_review = draft and json.loads(draft.payload_json).get("model", {}).get("guided_post_revision") == expected
    if (
        plan is None
        or saved is None
        or pending_review
        or latest is None
        or latest["script_id"] != script.id
        or json.loads(plan.load_model_json).get("guided_post_revision") != expected
        or json.loads(saved.load_model_json).get("guided_post_revision") != expected
    ):
        raise HTTPException(409, "This test has a newer plan or script. Open the current revision before running.")


_ACCOUNT_COLUMNS = ("email", "username", "login", "user", "password")


def _account_from_data_file(data_file_id: str) -> dict:
    """The first row's sign-in values from an uploaded data file, so Try works after a reload
    without the browser keeping the password. The journey still sends ${column} for them."""
    with get_session() as s:
        row = s.get(DataFileRow, data_file_id)
        if row is None:
            raise HTTPException(404, "The test data file was not found. Attach it again under Test data.")
        filename, content = row.filename, row.content
    rows = load_data(filename, content).rows
    first = rows[0] if rows else {}
    account = {k: str(v) for k, v in first.items() if k.lower() in _ACCOUNT_COLUMNS and v not in (None, "")}
    return {"account": account, "account_columns": list(account)}


@app.post("/api/explore", **doc("POST", "/api/explore"))
def api_explore(body: ExploreRequest) -> dict:
    """Try the endpoints one request at a time and build a working journey (G2)."""
    require_local_execution()
    if body.data_file_id and not body.account:
        body = body.model_copy(update=_account_from_data_file(body.data_file_id))
    result = explore(body)
    audit.record(
        "api.explored",
        target=body.target_base_url,
        summary=f"{result['requests_sent']} requests, {result['worked']} worked; "
        f"{body.site_kind} site, writes {'allowed' if result['writes_allowed'] else 'not sent'}",
    )
    return result


@app.post("/api/preflight", **doc("POST", "/api/preflight"))
def api_preflight(body: PreflightBody) -> dict:
    """Verify every k6 journey or check a plan’s endpoint reachability."""
    require_local_execution()
    model = body.load_model
    if body.script_id:
        with get_session() as s:
            saved = s.get(ScriptSnapshotRow, body.script_id)
            if saved is None:
                raise HTTPException(400, "No frozen plan for this script. Validate the imported script instead.")
            script = s.get(ScriptRow, body.script_id)
            _check_execution_revision(s, script, saved, body.expected_plan_revision)
            metadata = json.loads(saved.metadata_json)
            model = LoadModel.model_validate_json(saved.load_model_json)
            if not metadata.get("generated") and model.scenarios[0].name == "uploaded":
                raise HTTPException(
                    400, "Pre-flight requires a generated script. Validate the imported script instead."
                )
            data_filename, data_content = rows_for_run(saved.load_model_json, saved.data_filename, saved.data_content)
            script_content = script.content if script is not None and script.tool == "k6" else None
            if script_content is not None:
                secrets = _resolve_secrets(s, script, model, metadata, script_content)
        if script_content is not None:
            started_at = time.time()
            result = preflight_script(
                script_content,
                data_filename,
                data_content,
                oauth_client_secret=_plain_client_secret(model),
                fill_env=secrets.env,
                model=model,
            )
            completed_at = time.time()
            from perfagent.verify_help import suggest_fixes

            suggest_fixes(result["journeys"], model)
            with get_session() as s:
                s.add(
                    ScriptVerificationRow(
                        script_id=body.script_id,
                        started_at=started_at,
                        completed_at=completed_at,
                        all_ok=result["all_ok"],
                        journeys_checked=len(result["journeys"]),
                    )
                )
                s.commit()
            result = _hide_values(result, [_plain_client_secret(model), *secrets.env.values()])
            return {**result, "script_id": body.script_id, "verified_at": completed_at}
        rows = load_data(data_filename, data_content).rows if data_filename else []
        return preflight(model, sample_row=rows[0] if rows else None)
    if model is None:
        raise HTTPException(400, "A plan or script version is required.")
    if body.headers:
        model.headers = {k: v for k, v in body.headers.items() if k and v}

    sample_row = None
    if body.data_file_id:
        with get_session() as s:
            dr = s.get(DataFileRow, body.data_file_id)
            if dr is not None and dr.content:
                try:
                    from perfagent.data import load_data as _ld

                    ds = _ld(dr.filename, dr.content)
                    if ds.rows:
                        sample_row = ds.rows[0]
                except Exception:  # noqa: BLE001
                    sample_row = None

    try:
        return preflight(model, sample_row=sample_row)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"preflight failed: {e}") from e


@app.post("/api/scripts/{script_id}/validate", **doc("POST", "/api/scripts/{script_id}/validate"))
def api_validate_script(script_id: str) -> dict:
    """Parse a script's syntax and configuration with k6 inspect; sends no traffic."""
    managed = managed_execution_blocked()
    image = access.get_settings().perfagent_managed_k6_image if managed else ""
    if managed and not image:
        require_local_execution()
    with get_session() as s:
        row = s.get(ScriptRow, script_id)
        if row is None:
            raise HTTPException(status_code=404, detail="This script was not found. Generate or import it again.")
        data_filename, data_content = "", ""
        plan = s.get(PlanRow, row.plan_id)
        frozen = s.get(ScriptSnapshotRow, row.id)
        if frozen is not None:
            data_filename, data_content = rows_for_run(
                frozen.load_model_json, frozen.data_filename, frozen.data_content
            )
        elif plan is not None:
            data_filename, data_content = _data_for_plan(s, plan)
        content = row.content
    if managed:
        return validate_isolated(image, content, data_filename, data_content)
    return validate_script(content, data_filename=data_filename, data_content=data_content)


JOURNEY_BROWSER_MISSING = "Browser journeys need Chrome or Chromium. Install Chrome, or set PERFAGENT_BROWSER_PATH in .env to its program file."


@app.post("/api/scripts/{script_id}/browser-try", **doc("POST", "/api/scripts/{script_id}/browser-try"))
def api_browser_try(script_id: str) -> dict:
    """Walk each browser journey once in Chrome (one user, at most 120 s) and report every step."""
    from perfagent.runner.browser_try import try_journeys

    require_local_execution()
    with get_session() as s:
        script = s.get(ScriptRow, script_id)
        if script is None:
            raise HTTPException(404, "This script was not found. Generate or import it again.")
        saved = s.get(ScriptSnapshotRow, script_id)
        plan = s.get(PlanRow, script.plan_id)
        if saved is None and plan is None:
            raise HTTPException(400, "The script's plan is missing.")
        model = LoadModel.model_validate_json(saved.load_model_json if saved else plan.load_model_json)
        filename, data = (
            rows_for_run(saved.load_model_json, saved.data_filename, saved.data_content)
            if saved
            else _data_for_plan(s, plan)
        )
        content = script.content
        if script.tool != "k6":
            raise HTTPException(400, "Try in browser needs a k6 script.")
        if not (model.browser and model.browser.journeys):
            raise HTTPException(400, "This plan has no browser journeys. Add one in Review.")
        metadata = json.loads(saved.metadata_json) if saved else {}
        secrets = _resolve_secrets(s, script, model, metadata, content)
    browser_path = find_browser()
    if not browser_path:
        raise HTTPException(400, JOURNEY_BROWSER_MISSING)
    result = try_journeys(
        model, content, browser_path=browser_path, data_filename=filename, data_content=data, fill_env=secrets.env
    )
    result = _hide_values(result, secrets.env.values())
    audit.record(
        "script.browser_tried",
        entity="script",
        entity_id=script_id,
        target=model.target_base_url,
        summary=result["message"],
    )
    return {**result, "script_id": script_id}


# Room for a generated script with five embedded .proto files (about 1.7 MB).
MAX_SCRIPT_BODY_CHARS = 4_000_000


class EditScriptBody(BaseModel):
    content: str = Field(max_length=MAX_SCRIPT_BODY_CHARS)


@app.post("/api/scripts/{script_id}/edit", **doc("POST", "/api/scripts/{script_id}/edit"))
def edit_script(script_id: str, body: EditScriptBody) -> dict:
    """Save an edited version with the original plan and frozen test data."""
    if not body.content.strip():
        raise HTTPException(400, "Script content is empty.")
    with get_session() as s:
        source = s.get(ScriptRow, script_id)
        if source is None:
            raise HTTPException(404, "Script not found.")
        saved = s.get(ScriptSnapshotRow, script_id)
        if saved is None:
            plan = s.get(PlanRow, source.plan_id)
            if plan is None:
                raise HTTPException(400, "The script's plan is missing.")
            model = LoadModel.model_validate_json(plan.load_model_json)
            saved = freeze_script(s, source, model, generated=plan.goal != "Uploaded script (no AI plan)")
        if body.content == source.content:
            return {"script_id": source.id, "plan_id": source.plan_id}
        edited = ScriptRow(
            id=uuid.uuid4().hex,
            plan_id=source.plan_id,
            tool=source.tool,
            filename=source.filename,
            content=body.content,
        )
        metadata = json.loads(saved.metadata_json)
        metadata.update(
            script_edited=True,
            workload_version=script_workload_version(body.content, saved.load_model_json, saved.data_content),
        )
        s.add(edited)
        s.add(
            ScriptSnapshotRow(
                script_id=edited.id,
                load_model_json=saved.load_model_json,
                data_filename=saved.data_filename,
                data_content=saved.data_content,
                metadata_json=json.dumps(metadata),
            )
        )
        s.commit()
        return {"script_id": edited.id, "plan_id": edited.plan_id, "script_edited": True}


class UploadScriptBody(BaseModel):
    project_id: str | None = None
    test_name: str = Field(default="", max_length=120)
    filename: str = ""
    content: str = Field(max_length=MAX_SCRIPT_BODY_CHARS)
    target_base_url: str = ""
    tool: str = "k6"


def _uploaded_target(value: str) -> str:
    """The target of an uploaded script: blank means the local default, else an http(s) address."""
    value = value.strip()
    if not value:
        return "http://127.0.0.1:8000"
    try:
        url = urlsplit(value)
        valid = url.scheme in {"http", "https"} and bool(url.hostname) and not (url.username or url.password)
    except ValueError:
        valid = False
    if not valid or len(value) > 500 or any(ch.isspace() for ch in value):
        raise HTTPException(
            422,
            "Enter the target as an http:// or https:// address without a login, such as https://staging.example.com.",
        )
    return value


@app.post("/api/scripts/upload", **doc("POST", "/api/scripts/upload"))
def upload_script(body: UploadScriptBody) -> dict:
    """Store a hand-written / existing script and make it runnable, skipping planning.

    A minimal plan is saved alongside it (just the target URL) so the run, monitor and
    report path works exactly as for a generated script.
    """
    if not body.content.strip():
        raise HTTPException(status_code=400, detail="script content is empty")
    tool = body.tool or "k6"
    if tool not in supported_tools():
        raise HTTPException(status_code=400, detail=f"unsupported tool {tool!r}")
    extension = {"k6": ".js", "locust": ".py", "jmeter": ".jmx", "gatling": ".scala"}[tool]
    filename = body.filename.strip() or "loadtest" + extension
    try:
        LoadModel.safe_script_filename(filename)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if len(filename) > 120 or not filename.endswith(extension):
        raise HTTPException(400, f"Use a script filename of up to 120 characters ending in {extension}.")

    target = _uploaded_target(body.target_base_url)
    uploaded_model = {
        "target_base_url": target,
        "scenarios": [{"name": "uploaded", "steps": [{"name": "request", "path": "/"}]}],
        "load_profile": {"stages": [{"duration_seconds": 1, "target_users": 1}]},
        "thresholds": [],
    }
    uploaded_model["test_name"] = body.test_name.strip() or Path(filename).stem
    minimal = json.dumps(uploaded_model)
    with get_session() as s:
        begin_name_write(s)
        project_id = require_project(s, body.project_id)
        if body.project_id:
            check_test_name(s, project_id, uploaded_model["test_name"])
        plan_row = PlanRow(
            project_id=project_id,
            target_base_url=target,
            goal="Uploaded script (no AI plan)",
            load_model_json=minimal,
        )
        s.add(plan_row)
        s.commit()
        plan_id = plan_row.id

        script_row = ScriptRow(
            plan_id=plan_id,
            tool=tool,
            filename=filename,
            content=body.content,
        )
        s.add(script_row)
        s.commit()
        return {
            "script_id": script_row.id,
            "plan_id": plan_id,
            "tool": tool,
            "filename": script_row.filename,
            "content": body.content,
        }


# ---------- run + live monitor ----------


@app.get("/api/run/available", **doc("GET", "/api/run/available"))
def run_available() -> dict:
    """Tell the UI whether k6 is installed so it can show a helpful message."""
    if managed_execution_blocked():
        return {"k6": False, "reason": MANAGED_EXECUTION_DETAIL}
    return {"k6": k6_available()}


def _data_for_plan(session, plan_row) -> tuple[str, str]:
    """Return (filename, content) of the data file referenced by a plan, or ('','')."""
    try:
        model = LoadModel.model_validate_json(plan_row.load_model_json)
    except Exception:  # noqa: BLE001
        return "", ""
    if not model.data_file:
        return "", ""
    if model.data_file.generator is not None:
        return rows_for_run(model, "", "")
    if model.data_file.data_file_id:
        data = session.get(DataFileRow, model.data_file.data_file_id)
        if data is None:
            raise HTTPException(400, "The selected test data version is missing.")
        return data.filename, data.content
    fname = model.data_file.filename
    # find the most recent uploaded data file with this filename
    dr = (
        session.query(DataFileRow).filter(DataFileRow.filename == fname).order_by(DataFileRow.created_at.desc()).first()
    )
    if dr is None:
        return "", ""
    return dr.filename, dr.content


def _latest_verification(session, script_id: str) -> dict | None:
    verification = (
        session.query(ScriptVerificationRow)
        .filter_by(script_id=script_id)
        .order_by(ScriptVerificationRow.started_at.desc(), ScriptVerificationRow.id.desc())
        .first()
    )
    if verification is None:
        return None
    return {
        "script_id": script_id,
        "verified_at": verification.completed_at,
        "all_ok": verification.all_ok,
        "journeys_checked": verification.journeys_checked,
    }


@app.get("/api/scripts/{script_id}/readiness", **doc("GET", "/api/scripts/{script_id}/readiness"))
def execution_readiness(script_id: str) -> dict:
    with get_session() as s:
        script = s.get(ScriptRow, script_id)
        if script is None:
            raise HTTPException(404, "This script was not found. Generate or import it again.")
        saved = s.get(ScriptSnapshotRow, script_id)
        plan = s.get(PlanRow, script.plan_id)
        if saved is None and plan is None:
            raise HTTPException(400, "The script's plan is missing.")
        model = LoadModel.model_validate_json(saved.load_model_json if saved else plan.load_model_json)
        metadata = json.loads(saved.metadata_json) if saved else {}
        filename, content = (
            rows_for_run(saved.load_model_json, saved.data_filename, saved.data_content)
            if saved
            else _data_for_plan(s, plan)
        )
        blocked = managed_execution_blocked()
        checks = [
            {
                "key": "engine",
                "name": "Load engine",
                "ok": not blocked and script.tool == "k6" and k6_available(),
                "detail": MANAGED_EXECUTION_DETAIL if blocked else "k6 installed or available for first-run setup",
            },
            {"key": "target", "name": "Target", "ok": bool(model.target_base_url), "detail": model.target_base_url},
            {
                "key": "data",
                "name": "Test data",
                "ok": not model.data_file or bool(content),
                "detail": filename or "No data file required",
            },
            *([rows] if (rows := _rows_check(s, model, script.plan_id)) else []),
            {
                "key": "version",
                "name": "Execution version",
                "ok": bool(saved),
                "detail": "Frozen plan and data" if saved else "Legacy script: inputs freeze on its next run",
            },
        ]
        if model.browser and not blocked:
            browser_path = find_browser()
            journeys = model.browser.journeys
            checks.append(
                {
                    "key": "browser",
                    "name": "Browser for journeys"
                    if journeys and not model.browser.pages
                    else "Browser for page speed",
                    "ok": bool(browser_path),
                    "detail": browser_path or (JOURNEY_BROWSER_MISSING if journeys else BROWSER_MISSING),
                }
            )
        checks.extend(_access_checks(s, model, script.plan_id, metadata.get("workload_version")))
        if not blocked and script.tool == "k6":
            checks.append(
                load_machine_check(
                    model.load_profile.peak_users,
                    model.browser_vus,
                    open_files=raise_open_file_limit(),
                    memory_mb=total_memory_mb(),
                )
            )
        if blocked:
            settings = access.get_settings()
            checks.extend(
                {"key": "admission", **check}
                for check in admission_checks(
                    model,
                    metadata,
                    settings.perfagent_managed_target_origins.get(plan.project_id if plan else "", [])
                    + verified_origins(),
                    max_vus=settings.perfagent_managed_max_vus,
                    max_seconds=settings.perfagent_managed_max_seconds,
                    max_requests_per_second=settings.perfagent_managed_max_rps,
                )
            )
            try:
                check_run_limits(model, current_org_id())
                checks.append(
                    {
                        "key": "limits",
                        "name": "Organization limits",
                        "ok": True,
                        "detail": "Within your organization's limits",
                    }
                )
            except HTTPException as refused:
                checks.append({"key": "limits", "name": "Organization limits", "ok": False, "detail": refused.detail})
        return {
            "checks": checks,
            "target": model.target_base_url,
            "verification": _latest_verification(s, script_id) if saved is not None else None,
            "journeys": _readiness_journeys(model, plan),
            "smoke": _latest_smoke(s, script.plan_id, metadata.get("workload_version")),
            "execution": {
                **metadata,
                "duration_seconds": model.load_profile.total_seconds,
                "peak_users": model.load_profile.peak_users,
                "arrival_rate": model.planned_iteration_rate,
                # An imported or edited script sets its own load; read it from the script
                # instead of the placeholder plan it was stored with.
                **(
                    script_load(script.content)
                    if script.tool == "k6" and (not metadata.get("generated") or metadata.get("script_edited"))
                    else {}
                ),
            },
            "smoke_supported": not blocked
            and script.tool == "k6"
            and bool(metadata.get("generated"))
            and not metadata.get("script_edited"),
        }


def _rows_check(session, model: LoadModel, plan_id: str | None) -> dict | None:
    """Readiness row "Enough rows" (F5): None when the test reads no data."""
    from perfagent.api.test_data import _latest_full_iterations
    from perfagent.data.rows_needed import rows_needed
    from perfagent.generator.k6_data import referenced_fields

    if not model.data_file:
        return None
    repeats = {}
    if model.data_file.data_file_id and model.data_file.row_mode == "unique":
        stored = session.get(DataFileRow, model.data_file.data_file_id)
        stats = json.loads(stored.stats_json or "{}") if stored is not None else {}
        used = referenced_fields(model)
        repeats = {name: value["repeats"] for name, value in stats.items() if name in used and value.get("repeats")}
    last = _latest_full_iterations(session, [plan_id]).get(plan_id, {}) if plan_id else {}
    verdict = rows_needed(model, last_iterations=last.get("iterations"), repeats=repeats)
    if verdict is None:
        return None
    return {
        "key": "data_rows",
        "name": "Enough rows",
        "ok": verdict["status"] != "short",
        "warn": verdict["status"] == "warn",
        "detail": verdict["detail"],
    }


def _access_checks(session, model: LoadModel, plan_id: str | None, workload_version: str | None) -> list[dict]:
    """F6 rows: sign-in and access values, the sign-in plan and bot protection."""
    from perfagent.runner.access_readiness import access_values_check, bot_check, sign_in_check
    from perfagent.secret_store.resolve import store_sources

    rows = (model.data_file.row_count or None) if model.data_file else None
    plan = session.get(PlanRow, plan_id) if plan_id else None
    stored = store_sources(session, plan.project_id if plan is not None else None, model)
    found = [
        access_values_check(model, stored=stored),
        sign_in_check(model, rows=rows),
        bot_check(model, _latest_version_report(session, plan_id, workload_version)),
        _plain_secrets_check(session, plan),
    ]
    return [check for check in found if check]


def _plain_secrets_check(session, plan: PlanRow | None) -> dict | None:
    """Readiness row "plain_secrets" (B-4): the saved plan keeps a plain client secret. Counts the
    plan's saved versions (script snapshots) that hold one too; those are never changed."""
    from perfagent.contracts.secret_refs import plain_secret_fields
    from perfagent.runner.access_readiness import plain_secrets_check

    if plan is None:
        return None
    try:
        plan_model = LoadModel.model_validate_json(plan.load_model_json)
    except ValidationError:
        return None
    if not plain_secret_fields(plan_model):
        return None
    saved = session.scalars(
        select(ScriptSnapshotRow.load_model_json)
        .join(ScriptRow, ScriptRow.id == ScriptSnapshotRow.script_id)
        .where(ScriptRow.plan_id == plan.id)
    )
    count = 0
    for load_model_json in saved:
        try:
            count += bool(plain_secret_fields(LoadModel.model_validate_json(load_model_json)))
        except ValidationError:
            continue
    return plain_secrets_check(plan_model, count)


def _latest_version_report(session, plan_id: str | None, workload_version: str | None) -> dict | None:
    """The newest saved run report of this plan for exactly this script version (any mode)."""
    if not plan_id or not workload_version:
        return None
    rows = session.execute(
        select(RunResultRow).where(RunResultRow.plan_id == plan_id).order_by(RunResultRow.created_at.desc()).limit(20)
    ).scalars()
    for row in rows:
        try:
            report = fastjson.loads(row.report_json or "{}") or {}
        except ValueError:
            continue
        if (report.get("execution") or {}).get("workload_version") == workload_version:
            return report
    return None


def _readiness_journeys(model: LoadModel, plan: PlanRow | None) -> list[dict]:
    """Each journey, and whether its requests worked when tried in Describe (unchanged since)."""
    try:
        sources = json.loads(plan.review_sources_json) if plan and plan.review_sources_json else {}
    except ValueError:
        sources = {}
    tried = [item.get("source") == "explored" for item in (sources.get("journeys") or [])]
    return [
        {"key": f"journey:{index}", "name": scenario.name, "tried": index < len(tried) and tried[index]}
        for index, scenario in enumerate(model.scenarios)
    ]


def _latest_smoke(s, plan_id: str, workload_version: str | None) -> dict | None:
    """The newest finished smoke run of this plan for exactly this script version."""
    if not workload_version:
        return None
    rows = s.execute(
        select(RunResultRow).where(RunResultRow.plan_id == plan_id).order_by(RunResultRow.created_at.desc()).limit(50)
    ).scalars()
    for row in rows:
        try:
            report = fastjson.loads(row.report_json or "{}") or {}
            execution = report.get("execution") or {}
        except ValueError:
            continue
        if execution.get("mode") == "smoke" and execution.get("workload_version") == workload_version:
            return {
                "run_id": row.id,
                "passed": row.verdict == "pass",
                "verdict": row.verdict,
                "finished_at": row.created_at.isoformat(),
                "failed_rules": [
                    {key: rule.get(key) for key in ("metric", "op", "target", "step", "journey")}
                    for rule in (report.get("verdict") or {}).get("checks") or []
                    if isinstance(rule, dict) and rule.get("passed") is False
                ],
                "requests": row.requests,
                "error_rate": row.error_rate,
            }
    return None


class RunOptions(BaseModel):
    smoke: bool = False
    baseline_id: str | None = None
    release_label: str = Field(default="", max_length=100)
    expected_plan_revision: str | None = Field(default=None, max_length=32)
    # The production environment's name, typed by the tester, when the run uses its secrets (F8).
    confirm_environment: str | None = Field(default=None, max_length=40)


@app.post("/api/scripts/{script_id}/run", **doc("POST", "/api/scripts/{script_id}/run"))
def run_script(script_id: str, body: RunOptions | None = None) -> dict:
    """Execute a frozen script version; smoke runs create a separate bounded version."""
    require_local_execution()
    body = body or RunOptions()
    with get_session() as s:
        row = s.get(ScriptRow, script_id)
        if row is None:
            raise HTTPException(404, "This script was not found. Generate or import it again.")
        if row.tool != "k6":
            raise HTTPException(400, "Live execution currently supports k6 scripts only.")
        saved = s.get(ScriptSnapshotRow, row.id)
        _check_execution_revision(s, row, saved, body.expected_plan_revision)
        if saved is None:
            plan = s.get(PlanRow, row.plan_id)
            if plan is None:
                raise HTTPException(400, "The script's plan is missing.")
            saved = freeze_script(s, row, LoadModel.model_validate_json(plan.load_model_json))
        metadata = json.loads(saved.metadata_json)
        if not body.smoke:
            frozen_model = LoadModel.model_validate_json(saved.load_model_json)
            check_run_limits(frozen_model, current_org_id())
            enough = _rows_check(s, frozen_model, row.plan_id)
            if enough and not enough["ok"]:
                raise HTTPException(409, enough["detail"] + " Add rows in Review → Test data, or let rows repeat.")
        if body.smoke:
            if not metadata.get("generated") or metadata.get("script_edited"):
                raise HTTPException(
                    400, "Smoke mode requires an unedited generated k6 script. Use Validate for imported scripts."
                )
            model = LoadModel.model_validate_json(saved.load_model_json)
            smoke_filename = Path(row.filename).stem[:111] + ".smoke.js"
            model.script_filename = smoke_filename
            from perfagent.contracts.load_model import LoadProfile

            for scenario in model.scenarios:
                scenario.target_request_rate = None
            # A smoke run checks the requests only; page speed needs a full run.
            model.browser = None
            model.thresholds = [rule for rule in model.thresholds if not rule.page]
            smoke_users = len(model.scenarios)
            # Let the journey a user is in finish after the 10 seconds, so a smoke test always
            # reaches the last step (6 steps with 1-3 s think time take longer than 10 s).
            journey_seconds = max(
                len(scenario.steps) * (5 + (scenario.think_time.max_seconds if scenario.think_time else 0))
                for scenario in model.scenarios
            )
            model.load_profile = LoadProfile.model_validate(
                {
                    "type": "ramp",
                    "graceful_stop_seconds": min(120, max(10, round(journey_seconds))),
                    "start_users": smoke_users,
                    "stages": [{"duration_seconds": 10, "target_users": smoke_users}],
                }
            )
            model = LoadModel.model_validate(model.model_dump())
            smoke_script = generate_script(PlanArtifact(load_model=model), tool="k6")
            row = ScriptRow(
                id=smoke_script.id,
                plan_id=row.plan_id,
                tool="k6",
                filename=smoke_filename,
                content=smoke_script.content,
            )
            s.add(row)
            # Clone the exact data version from the source snapshot.
            saved = ScriptSnapshotRow(
                script_id=row.id,
                load_model_json=model.model_dump_json(),
                data_filename=saved.data_filename,
                data_content=saved.data_content,
                metadata_json=json.dumps(
                    {
                        **metadata,
                        "duration_seconds": 10,
                        "script_name": smoke_filename,
                        "peak_users": model.load_profile.peak_users,
                        "arrival_rate": None,
                        "mode": "smoke",
                        "target_request_rate": None,
                        "executor": model.load_profile.executor,
                        "planned_iterations": None,
                        "planned_iteration_rate": None,
                        "requests_per_iteration": None,
                    }
                ),
            )
            s.add(saved)
            metadata = json.loads(saved.metadata_json)
        if body.baseline_id:
            previous = s.get(RunResultRow, body.baseline_id)
            if previous is None:
                raise HTTPException(400, "Selected baseline no longer exists.")
            previous_report = fastjson.loads(previous.report_json or "{}")
            previous_meta = previous_report.get("execution", {})
            if (
                previous_report.get("status") != "finished"
                or previous.plan_id != row.plan_id
                or previous_meta.get("workload_version") != metadata.get("workload_version")
                or previous_meta.get("mode", "full") != metadata.get("mode", "full")
            ):
                raise HTTPException(400, "Baseline must use the same plan, workload version and run mode.")
        model = LoadModel.model_validate_json(saved.load_model_json)
        # Resolved before anything is saved, so a refused run leaves no smoke version behind.
        secrets = _resolve_secrets(
            s,
            row,
            model,
            metadata,
            row.content,
            run_mode="smoke" if body.smoke else "full",
            confirm_environment=body.confirm_environment,
        )
        s.commit()
        execution = {
            **metadata,
            "baseline_id": body.baseline_id,
            "release_label": body.release_label,
            "plan_id": row.plan_id,
            "verification": _latest_verification(s, row.id),
        }
        if row.tool == "k6" and metadata.get("generated") and not metadata.get("script_edited"):
            execution["planned_phases"] = planned_phases(model)
            execution.setdefault("planned_stages", planned_stages(model))
        run_id = uuid.uuid4().hex
        record_launch(run_id, row.id, model.target_base_url, execution)
        try:
            run = start_run(
                run_id=run_id,
                script_id=row.id,
                tool=row.tool,
                target=model.target_base_url,
                content=row.content,
                load_model_json=saved.load_model_json,
                data_filename=saved.data_filename,
                data_content=saved.data_content,
                metadata=execution,
                on_complete=_save_completed_run,
                on_checkpoint=checkpoint_run,
                secret_env=secrets.env,
                max_rps=secrets.max_rps,
            )
        except RunCapacityExceeded as exc:
            discard_launch(run_id)
            raise HTTPException(429, str(exc)) from exc
        except ValueError as exc:
            discard_launch(run_id)
            if str(exc) == BROWSER_MISSING:
                raise HTTPException(400, BROWSER_MISSING) from exc
            raise
        except Exception:
            discard_launch(run_id)
            raise
    audit.record(
        "run.started",
        entity="run",
        entity_id=run.run_id,
        target=run.target,
        summary="Load run started (" + execution.get("mode", "full") + ")",
    )
    return {"run_id": run.run_id, "status": run.status, "message": run.message}


def _live_capacity(run) -> dict | None:
    """Per-stage measurements so far, so the live run can draw the trace as stages complete."""
    try:
        return stage_findings(run.metadata, run.snapshot, run.samples, None, run.status)
    except Exception:  # noqa: BLE001 - the live view must never fail because of a partial sample
        return None


@app.get("/api/runs/{run_id}", **doc("GET", "/api/runs/{run_id}"))
def run_status(run_id: str) -> dict:
    """Live status + aggregated metrics snapshot for a run."""
    run = get_run(run_id)
    if run is None:
        checkpoint = saved_checkpoint(run_id)
        if checkpoint is None:
            raise HTTPException(status_code=404, detail="This run was not found. It may have been deleted.")
        run = checkpoint.run
    return run.scrub(_run_status(run))  # no secret value in the live view (F8)


def _run_status(run) -> dict:
    return {
        "run_id": run.run_id,
        "script_id": run.script_id,
        "tool": run.tool,
        "target": run.target,
        "status": run.status,
        "message": run.message,
        "elapsed_s": round((run.ended_at or time.time()) - run.started_at, 1),
        "mode": run.metadata.get("mode", "full"),
        "planned_load": {
            "duration_seconds": run.metadata.get("duration_seconds")
            if run.metadata.get("generated") and not run.metadata.get("script_edited")
            else None,
            "iterations": run.metadata.get("planned_iterations")
            if run.metadata.get("generated") and not run.metadata.get("script_edited")
            else None,
            "peak_users": planned_peak_users(run.metadata)
            if run.metadata.get("generated")
            and not run.metadata.get("script_edited")
            and not run.metadata.get("arrival_rate")
            else None,
            "iterations_per_second": run.metadata.get("planned_iteration_rate", run.metadata.get("arrival_rate"))
            if run.metadata.get("generated") and not run.metadata.get("script_edited")
            else None,
            "requests_per_second": run.metadata.get("target_request_rate")
            if run.metadata.get("generated") and not run.metadata.get("script_edited")
            else None,
        },
        "snapshot": run.snapshot,
        "traffic_delivery": traffic_delivery(run.metadata, run.snapshot, run.samples, run.status),
        "capacity": _live_capacity(run),
        "logs": list(getattr(run, "logs", []) or [])[-200:],  # recent k6 output lines
    }


@app.post("/api/projects/{project_id}/runs/recover", **doc("POST", "/api/projects/{project_id}/runs/recover"))
def recover_interrupted_runs(project_id: str) -> dict:
    """Finalize expired local checkpoints without launching or stopping traffic."""
    require_local_execution()
    with get_session() as session:
        require_project(session, project_id)
    batch_size = 25
    candidates = expired_project_runs(project_id, batch_size + 1)
    recovered = 0
    failed = 0
    for run_id in candidates[:batch_size]:
        try:
            with _report_lock:
                if get_run(run_id) is not None:
                    continue
                _finish_report(run_id)
            recovered += 1
        except HTTPException as error:
            if error.status_code not in {400, 404}:
                failed += 1
        except Exception as error:
            failed += 1
            _log.warning("run.recovery_failed", run_id=run_id, error_type=type(error).__name__)
    return {"recovered": recovered, "failed": failed, "more": len(candidates) > batch_size}


@app.post("/api/runs/{run_id}/stop", **doc("POST", "/api/runs/{run_id}/stop"))
def run_stop(run_id: str) -> dict:
    ok = stop_run(run_id)
    if not ok:
        raise HTTPException(status_code=400, detail="run not running")
    return {"run_id": run_id, "status": "stopping"}


# ---------- analyze + report ----------


def _build_report(run) -> tuple[dict, str]:
    """Compute verdict, narrate, and render HTML for a finished run. Returns (verdict, html)."""
    from perfagent.analyzer import evaluate, narrate, render_report_html

    if run.load_model_json:
        model = LoadModel.model_validate_json(run.load_model_json)
    else:
        model = LoadModel.model_validate_json(
            '{"target_base_url":"'
            + (run.target or "http://unknown")
            + '","scenarios":[{"name":"s","steps":[{"name":"x","path":"/"}]}],'
            '"load_profile":{"stages":[{"duration_seconds":1,"target_users":1}]},'
            '"thresholds":[]}'
        )

    verdict = withhold_unmeasured_latency(evaluate(model, run.snapshot), run.snapshot or {})

    provider = None
    if not run.metadata.get("script_edited") and not (model and model.scenarios[0].name == "uploaded"):
        try:
            provider = build_provider()
        except ValueError:
            pass
    tracing.set_subject(run_id=run.run_id)
    tracing.set_step("narrate")
    delivery = traffic_delivery(run.metadata, run.snapshot, run.samples, run.status) or {}
    narrated = {**run.snapshot, "traffic_objective": delivery.get("objective")}
    if no_http_responses(run.snapshot or {}):
        narrated["latency"] = {}  # k6 times refused requests as 0 ms; that is not a latency
    narrative = narrate(run.target, narrated, verdict, provider)

    report_html = render_report_html(
        target=run.target,
        tool=run.tool,
        snapshot=run.snapshot,
        verdict=verdict,
        narrative=narrative,
        plan_id="",
        run_id=run.run_id,
        samples=run.samples,
    )
    return verdict, report_html


_report_lock = threading.RLock()


def _saved_report(session, run_id):
    row = session.get(RunResultRow, run_id)
    if row is None:
        # Compatibility with older rows whose IDs differed from their live run IDs.
        for candidate in session.query(RunResultRow).filter(RunResultRow.report_json.contains(run_id)):
            if fastjson.loads(candidate.report_json).get("run_id") == run_id:
                row = candidate
                break
    return row


@app.post("/api/runs/{run_id}/server-metrics/refresh", **doc("POST", "/api/runs/{run_id}/server-metrics/refresh"))
def refresh_server_metrics(run_id: str) -> dict:
    """Fetch the run's server metrics again: monitoring data often arrives minutes late."""
    with get_session() as s:
        row = _saved_report(s, run_id)
        if row is None or not row.report_json:
            raise HTTPException(404, "This run has no saved report yet.")
        payload = fastjson.loads(row.report_json)
        plan = s.get(PlanRow, row.plan_id) if row.plan_id else None
        project_id = plan.project_id if plan is not None else None
        target, result_id = row.target_base_url, row.id
    execution = payload.get("execution") or {}
    telemetry = correlate(target, execution.get("run_start_ts"), execution.get("run_end_ts"), project_id=project_id)
    if telemetry is None:
        raise HTTPException(409, "No server metrics are set up for this test. Connect them in Integrations.")
    diagnostics = dict(payload.get("diagnostics") or {})
    _add_server_findings(diagnostics, telemetry, payload.get("snapshot") or {})
    with get_session() as s:
        row = s.get(RunResultRow, result_id, with_for_update=True)
        stored = fastjson.loads(row.report_json)
        stored["diagnostics"] = diagnostics
        row.report_json = json.dumps(stored)
        s.commit()
    audit.record("run.server_metrics_refreshed", entity="run", entity_id=result_id, summary=telemetry["source"])
    return {"server_metrics": telemetry, "findings": diagnostics["findings"]}


@app.get("/api/runs/{run_id}/report", **doc("GET", "/api/runs/{run_id}/report"))
def run_report(run_id: str) -> dict:
    with _report_lock:
        payload = _finish_report(run_id)
    with get_session() as s:
        row = _saved_report(s, run_id)
        readiness = release_readiness(s, row, payload, comparison_details=True) if row else None
    if payload.get("baseline"):
        payload = {**payload, "baseline": refresh_baseline_display(payload["baseline"])}
    payload = {**payload, "release_readiness": readiness}
    return {**payload, "evidence": report_evidence(payload)}


def _save_completed_run(run_id: str) -> None:
    """Persist the report even when no browser is polling the run."""
    try:
        with _report_lock:
            _finish_report(run_id)
    except Exception as error:
        # The report endpoint still retries finalization when opened, so the run keeps its secrets to mask with.
        get_logger(__name__).warning("run.report_save_failed", run_id=run_id, error_type=type(error).__name__)
        return
    run = get_run(run_id)
    if run is not None:
        run.clear_secrets()  # the report is saved; the values are no longer needed (F8)


def _add_server_findings(diagnostics: dict, telemetry: dict, snapshot: dict) -> None:
    """Replace earlier server-metrics findings with ones for this telemetry, most severe first."""
    titles = {"No server metrics for this run", "Server metrics are not conclusive", "Server metrics may be incomplete"}
    titles |= {"The server was the bottleneck", "The delay is outside the measured service"}
    titles |= {"The server's own error rate rose"}
    kept = [f for f in diagnostics.get("findings", []) if f.get("title") not in titles]
    found = [vars(f) for f in server_findings(telemetry, snapshot.get("timeline"), snapshot.get("load_machine"))]
    order = {"high": 0, "medium": 1, "low": 2, "info": 3}
    diagnostics["findings"] = sorted(kept + found, key=lambda f: order.get(f.get("severity"), 4))
    diagnostics["server_metrics"] = telemetry


def _run_project_id(script_id: str | None) -> str | None:
    """The project a run's test belongs to, for its server-metrics source."""
    if not script_id:
        return None
    with get_session() as s:
        script = s.get(ScriptRow, script_id)
        plan = s.get(PlanRow, script.plan_id) if script is not None and script.plan_id else None
        return plan.project_id if plan is not None else None


def _finish_report(run_id: str) -> dict:
    with get_session() as s:
        existing = _saved_report(s, run_id)
        if existing is not None and existing.report_json:
            return fastjson.loads(existing.report_json)
    run = get_run(run_id)
    recovered = run is None
    if recovered:
        checkpoint = saved_checkpoint(run_id)
        if checkpoint is None:
            raise HTTPException(status_code=404, detail="This run was not found. It may have been deleted.")
        if not checkpoint.owner_expired:
            raise HTTPException(status_code=400, detail="run has not finished yet")
        run = checkpoint.run
    if run.status not in ("finished", "stopped", "error"):
        raise HTTPException(status_code=400, detail="run has not finished yet")

    from perfagent.analyzer import evaluate, narrate

    if run.load_model_json:
        model = LoadModel.model_validate_json(run.load_model_json)
    else:
        model = None

    names = page_names(model)
    for row in (run.snapshot or {}).get("per_page") or []:
        row["name"] = names.get(row.get("page"), row.get("page"))
    flows = journey_names(model)
    for row in (run.snapshot or {}).get("per_flow") or []:
        row["name"], steps = flows.get(row.get("journey"), (row.get("journey"), {}))
        # Name each step as the plan does, and keep the plan's order (steps that never finished are left out).
        order = list(steps)
        row["steps"] = sorted(
            row.get("steps") or [], key=lambda item: order.index(item["step"]) if item["step"] in order else len(order)
        )
        for item in row["steps"]:
            item["name"] = steps.get(item["step"], item["step"])
    if run.summary_metrics is not None:
        verdict = evaluate_k6_summary(run.summary_metrics, names, journey_names(model))
    elif (
        run.run_start_ts is None
        and model
        and not run.metadata.get("script_edited")
        and model.scenarios[0].name != "uploaded"
    ):
        verdict = evaluate(model, run.snapshot)
    else:
        verdict = {"overall_passed": None, "checks": []}
    verdict = withhold_unmeasured_latency(verdict, run.snapshot or {})
    if run.status != "finished":
        verdict["overall_passed"] = None
    provider = None
    if (
        not recovered
        and not run.metadata.get("script_edited")
        and not (model and model.scenarios[0].name == "uploaded")
    ):
        try:
            provider = build_provider()
        except ValueError:
            pass
    tracing.set_subject(run_id=run.run_id)
    tracing.set_step("narrate")
    delivery = traffic_delivery(run.metadata, run.snapshot, run.samples, run.status) or {}
    # The AI never sees a secret value (F8): step names come from k6 tags.
    narrated = run.scrub({**run.snapshot, "traffic_objective": delivery.get("objective")})
    if no_http_responses(run.snapshot or {}):
        narrated["latency"] = {}  # k6 times refused requests as 0 ms; that is not a latency
    narrative = narrate(run.target, narrated, verdict, provider)

    # Check the AI narrative cites only real, computed numbers.
    narrative_text = " ".join(
        [
            narrative.headline,
            narrative.summary,
            " ".join(narrative.observations),
            " ".join(narrative.recommendations),
        ]
    )
    report_eval = evaluate_report(narrative_text, run.snapshot, verdict).summary()

    # Deterministic diagnostics — bottlenecks, tails, concurrency impact.
    peak = None
    if model is not None:
        try:
            peak = model.load_profile.peak_users
        except Exception:  # noqa: BLE001
            peak = None
    diag = diagnose(run.snapshot, peak_users=peak)
    execution = {**run.metadata, "run_start_ts": run.run_start_ts, "run_end_ts": run.run_end_ts}
    diagnostics = diag.to_dict()
    telemetry = (
        None
        if recovered
        else correlate(run.target, run.run_start_ts, run.run_end_ts, project_id=_run_project_id(run.script_id))
    )
    if telemetry:
        diagnostics["server_metrics"] = telemetry
        _add_server_findings(diagnostics, telemetry, run.snapshot)

    # ----- baseline / regression: compare to the previous run of this plan -----
    cur_metrics = metrics_from_snapshot(run.snapshot)
    plan_id = ""
    prev = None
    with get_session() as s:
        sc = s.get(ScriptRow, run.script_id)
        if sc is not None:
            plan_id = sc.plan_id
        baseline_summary = no_baseline()
        if plan_id:
            candidates = (
                s.query(RunResultRow)
                .filter(RunResultRow.plan_id == plan_id)
                .order_by(RunResultRow.created_at.desc())
                .all()
            )
            previous_id = run.metadata.get("baseline_id")
            prev = next(
                (
                    item
                    for item in candidates
                    if (not previous_id or item.id == previous_id)
                    and fastjson.loads(item.report_json or "{}").get("status") == "finished"
                    and fastjson.loads(item.report_json or "{}").get("execution", {}).get("workload_version")
                    == run.metadata.get("workload_version")
                    and fastjson.loads(item.report_json or "{}").get("execution", {}).get("mode", "full")
                    == run.metadata.get("mode", "full")
                ),
                None,
            )
            if prev is not None:
                baseline_summary = compare(
                    cur_metrics,
                    {
                        "error_rate": prev.error_rate,
                        "p95_ms": prev.p95_ms,
                        "p99_ms": prev.p99_ms,
                        "avg_ms": prev.avg_ms,
                        "rps": prev.rps,
                    },
                )
            # store THIS run as the new latest result for the plan
            vtxt = (
                "pass"
                if verdict.get("overall_passed") is True
                else "fail"
                if verdict.get("overall_passed") is False
                else "inconclusive"
            )
            audit.record(
                "run.finished",
                entity="run",
                entity_id=run.run_id,
                target=run.target,
                summary=f"Run {vtxt.upper()} — {cur_metrics['requests']} requests, "
                f"{cur_metrics['error_rate'] * 100:.2f}% errors",
            )
            # Full report payload — persisted so it can be reopened later.
            report_payload = {
                "plan_id": plan_id,
                "tool": run.tool,
                "status": run.status,
                "message": run.message,
                "samples": run.samples,
                "execution": execution,
                "baseline_id": prev.id if prev else None,
                "script_id": run.script_id,
                "run_id": run.run_id,
                "target": run.target,
                "verdict": verdict,
                "narrative": narrative.model_dump(),
                "evaluation": report_eval,
                "diagnostics": diagnostics,
                "baseline": baseline_summary,
                "snapshot": run.snapshot,
                "logs": list(getattr(run, "logs", []) or []),  # persisted run logs
            }
            goal = ""
            prow = s.get(PlanRow, plan_id)
            if prow is not None:
                goal = prow.goal or ""
            s.add(
                RunResultRow(
                    id=run.run_id,
                    plan_id=plan_id,
                    target_base_url=run.target,
                    verdict=vtxt,
                    requests=cur_metrics["requests"],
                    error_rate=cur_metrics["error_rate"],
                    rps=cur_metrics["rps"],
                    p95_ms=cur_metrics["p95_ms"],
                    p99_ms=cur_metrics["p99_ms"],
                    avg_ms=cur_metrics["avg_ms"],
                    goal=goal,
                    report_json=json.dumps(run.scrub(report_payload)),
                )
            )
            s.execute(delete(RunCheckpointRow).where(RunCheckpointRow.run_id == run_id))
            try:
                s.commit()
            except IntegrityError:
                s.rollback()
                existing = s.get(RunResultRow, run.run_id)
                if existing is None:
                    raise
                return fastjson.loads(existing.report_json)
            # A manual run that the release budgets block shows in the bell, as scheduled runs do.
            from perfagent.api.schedules import notify_release_breach

            notify_release_breach(run.run_id)
            return run.scrub(report_payload)

    return run.scrub(
        {
            "run_id": run.run_id,
            "plan_id": plan_id,
            "script_id": run.script_id,
            "target": run.target,
            "verdict": verdict,
            "narrative": narrative.model_dump(),
            "evaluation": report_eval,
            "diagnostics": diagnostics,
            "baseline": baseline_summary,
            "logs": list(getattr(run, "logs", []) or [])[-500:],
        }
    )


@app.get("/api/runs/{run_id}/logs/download", **doc("GET", "/api/runs/{run_id}/logs/download"))
def run_logs_download(run_id: str):
    """Download the run's logs as a .txt file (live run, or from the saved report)."""
    from fastapi.responses import PlainTextResponse

    run = get_run(run_id)
    lines: list[str] = []
    if run is not None and getattr(run, "logs", None):
        lines = list(run.logs)
    else:
        # fall back to the saved report's logs
        with get_session() as s:
            r = s.get(RunResultRow, run_id)
            if r is not None and r.report_json:
                try:
                    lines = fastjson.loads(r.report_json).get("logs", []) or []
                except Exception:  # noqa: BLE001
                    lines = []
    if not lines:
        raise HTTPException(status_code=404, detail="no logs for this run")
    body = "\n".join(lines)
    return PlainTextResponse(body, headers={"Content-Disposition": f'attachment; filename="run_{run_id}_logs.txt"'})


@app.get(
    "/api/runs/{run_id}/report/download",
    response_class=HTMLResponse,
    **doc("GET", "/api/runs/{run_id}/report/download"),
)
def run_report_download(run_id: str) -> HTMLResponse:
    """Render the persisted report; works after a restart without AI calls."""
    from perfagent.analyzer import render_report_html
    from perfagent.analyzer.narrator import Narrative

    with get_session() as s:
        row = _saved_report(s, run_id)
        payload = fastjson.loads(row.report_json) if row is not None else None
        if row is not None:
            payload["release_readiness"] = release_readiness(s, row, payload, comparison_details=True)
        _, branding = _project_branding(s, payload)
    if payload is None:
        payload = run_report(run_id)
    report_html = render_report_html(
        target=payload.get("target", ""),
        tool=payload.get("tool", "k6"),
        snapshot=payload.get("snapshot", {}),
        verdict=payload["verdict"],
        narrative=Narrative.model_validate(payload["narrative"]),
        plan_id=payload.get("plan_id", ""),
        run_id=payload.get("run_id", run_id),
        execution=payload.get("execution"),
        status=payload.get("status"),
        samples=payload.get("samples"),
        logs=payload.get("logs"),
        release_readiness=payload.get("release_readiness"),
        server_metrics=(payload.get("diagnostics") or {}).get("server_metrics"),
        branding=branding,
    )
    test_name = (payload.get("execution") or {}).get("test_name") or ""
    name = re.sub(r"[^a-z0-9]+", "-", test_name.lower())[:60].strip("-") or "report"
    reference = re.sub(r"[^a-zA-Z0-9_-]", "", row.id if row is not None else run_id)[:12]
    return HTMLResponse(
        report_html,
        headers={
            "Content-Disposition": f'attachment; filename="perfagent-{name}-{reference}.html"',
            "Cache-Control": "no-store",
        },
    )


def _project_branding(s, payload: dict | None):
    """The run's project and its report branding (None when the project has none)."""
    from perfagent.analyzer.branding import load_branding

    plan = s.get(PlanRow, payload.get("plan_id")) if payload and payload.get("plan_id") else None
    project = s.get(ProjectRow, plan.project_id) if plan is not None and plan.project_id else None
    branding = load_branding(json.loads(project.settings_json or "{}").get("report_branding")) if project else None
    return project, branding


def _client_report_inputs(run_id: str) -> tuple[dict, dict, object, str, dict | None, datetime | None]:
    """A run's payload, evidence, the project's report branding and name, release decision and run date."""
    with get_session() as s:
        row = _saved_report(s, run_id)
        payload = fastjson.loads(row.report_json) if row is not None else None
        project, branding = _project_branding(s, payload)
        project_name = project.name if project is not None else ""
        readiness = release_readiness(s, row, payload, comparison_details=True) if row is not None else None
        run_date = row.created_at if row is not None else None
    if payload is None:
        payload = run_report(run_id)
    # The headline must agree with the release decision shown beside it, so judge with it.
    judged = {**payload, "release_readiness": readiness} if readiness else payload
    return payload, report_evidence(judged), branding, project_name, readiness, run_date


def _client_report_html(
    run_id: str, client: str, *, print_button: bool = True, share: bool = False
) -> tuple[str, dict]:
    from perfagent.analyzer.client_summary import render_client_summary

    payload, evidence, branding, project_name, readiness, run_date = _client_report_inputs(run_id)
    prepared_for = (
        " ".join(client.split())[:80] or (branding.client_name if branding else "") or project_name or "Your team"
    )
    page = render_client_summary(
        payload,
        evidence,
        prepared_for=prepared_for,
        run_id=run_id,
        branding=branding,
        release_readiness=readiness,
        run_date=run_date,
        print_button=print_button,
        share=share,
    )
    return page, payload


@app.get("/api/runs/{run_id}/summary", response_class=HTMLResponse, **doc("GET", "/api/runs/{run_id}/summary"))
def run_client_summary(run_id: str, client: str = "") -> HTMLResponse:
    """The client report: an executive summary page and a details page; prints on A4 (G5, F4)."""
    from perfagent.analyzer.client_summary import SUMMARY_POLICY

    page, _ = _client_report_html(run_id, client)
    # The page's own policy allows only its print script, by hash; the default would block it.
    return HTMLResponse(page, headers={"Cache-Control": "no-store", "Content-Security-Policy": SUMMARY_POLICY})


@app.get("/api/runs/{run_id}/summary.pdf", **doc("GET", "/api/runs/{run_id}/summary.pdf"))
def run_client_summary_pdf(run_id: str, client: str = "") -> Response:
    """The client report as a PDF, printed by headless Chrome on this computer (F4, local mode only)."""
    from perfagent.analyzer.pdf import PdfError, print_pdf
    from perfagent.api.access import managed_execution_blocked

    if managed_execution_blocked():
        raise HTTPException(
            403, "PDFs are made in your browser here. Open the client report and use Print or save as PDF."
        )
    page, payload = _client_report_html(run_id, client, print_button=False)
    try:
        data = print_pdf(page)
    except PdfError as exc:
        raise HTTPException(exc.status, str(exc)) from None
    name = re.sub(r"[^a-z0-9]+", "-", ((payload.get("execution") or {}).get("test_name") or "").lower())[:60].strip("-")
    reference = re.sub(r"[^a-zA-Z0-9_-]", "", run_id)[:12]
    return Response(
        data,
        media_type="application/pdf",
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": f'attachment; filename="{name or "client-report"}-{reference}.pdf"',
        },
    )


@app.get("/api/runs/{run_id}/guardrails", **doc("GET", "/api/runs/{run_id}/guardrails"))
def run_guardrails(run_id: str) -> dict:
    """What was hidden from the AI and what was blocked, for a run and the test it ran."""
    from perfagent.guardrails.report import guardrail_report

    run_ids, plan_id = {run_id}, None
    with get_session() as s:
        row = _saved_report(s, run_id)
        if row is not None:
            plan_id = row.plan_id or None
            run_ids.add(row.id)
            try:
                run_ids.add(str(fastjson.loads(row.report_json or "{}").get("run_id") or run_id))
            except ValueError:
                pass
    return {**guardrail_report(run_ids=sorted(run_ids), plan_id=plan_id), "run_id": run_id}


@app.get("/api/metrics", **doc("GET", "/api/metrics"))
def metrics() -> Response:
    """Prometheus scrape endpoint (deterministic, no AI)."""
    from perfagent.observability.metrics import render_latest

    payload, content_type = render_latest()
    return Response(content=payload, media_type=content_type)


class _FrontendPath(Convertor[str]):
    # Leave API, static assets and the fallback to Starlette's own 404/405 routing.
    regex = r"(?!api(?:/|$)|assets(?:/|$)|legacy(?:/|$)).*"

    def convert(self, value: str) -> str:
        return value

    def to_string(self, value: str) -> str:
        return value


register_url_convertor("perfagent_frontend", _FrontendPath())


@app.get("/{spa_path:perfagent_frontend}", response_class=HTMLResponse, include_in_schema=False)
def spa_route(spa_path: str, request: Request):
    """History fallback for client-side routes; API and asset errors remain 404s."""
    if spa_path in ("api", "assets") or spa_path.startswith(("api/", "assets/", "legacy/")):
        raise HTTPException(404, "Not found")
    frontend = access.get_settings().perfagent_frontend_url.strip().rstrip("/")
    if frontend:
        # API-only backend: the screens live on the frontend server.
        query = ("?" + request.url.query) if request.url.query else ""
        return RedirectResponse(frontend + "/" + spa_path + query, status_code=307)
    if not (_SPA_DIR / "index.html").is_file():
        raise HTTPException(404, "Build the frontend first with npm run build in frontend/.")
    return _spa_html()
