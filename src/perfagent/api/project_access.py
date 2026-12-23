"""Enforce explicit project grants for authenticated managed workspace requests."""

from fastapi import HTTPException, Request

from perfagent.api import access
from perfagent.api.rate_limits import kinds_for
from perfagent.db import PlanRow, RunResultRow, ScriptRow, get_session
from perfagent.db.models import ProjectRow

# Endpoints with no project data, including execution routes with their own managed denial.
_WORKSPACE_ROUTES = {
    ("GET", "/api/tools"),
    ("GET", "/api/workspace/session"),
    ("GET", "/api/health"),
    # Activity, AI traces and usage read organization-scoped tables only.
    ("GET", "/api/audit"),
    # These handlers apply feed-wide project filters and membership scope themselves.
    ("GET", "/api/notifications"),
    ("POST", "/api/notifications/seen"),
    ("GET", "/api/home/queue"),
    ("GET", "/api/traces"),
    ("GET", "/api/usage/total"),
    # Evaluation scores hold no project data; AI cost reads the organization-scoped audit table.
    ("GET", "/api/ai-quality"),
    # AI spend reads the organization-scoped traces; prices hold no customer data and
    # can only be changed in local workspaces.
    ("GET", "/api/ai-costs"),
    ("GET", "/api/ai-prices"),
    # AI settings show no keys; both routes need the admin role (api/ai_settings.py).
    ("GET", "/api/ai-settings"),
    ("POST", "/api/ai-settings/test"),
    ("DELETE", "/api/ai-cache"),
    ("GET", "/api/timings"),
    ("GET", "/api/run/available"),
    ("GET", "/api/projects"),
    # The sample project's status reads the organization's own plans; the shop probe reads nothing.
    ("GET", "/api/sample-project"),
    ("GET", "/api/sample-project/practice-shop"),
    ("POST", "/api/transactions"),
    ("POST", "/api/plan-review"),
    ("POST", "/api/plan-diff"),
    ("POST", "/api/scripts/explain"),
    ("POST", "/api/scripts/extract-plan"),
    ("POST", "/api/validation/explain"),
    # Organization routes check membership and role themselves (api/organizations.py).
    ("GET", "/api/me"),
    ("POST", "/api/organizations"),
    ("GET", "/api/organization/members"),
    ("POST", "/api/organization/invitations"),
    ("DELETE", "/api/organization/invitations/{invitation_id}"),
    ("POST", "/api/invitations/accept"),
    ("PATCH", "/api/organization/members/{user_id}"),
    ("DELETE", "/api/organization/members/{user_id}"),
    ("GET", "/api/organization/export"),
    ("DELETE", "/api/organization"),
    ("POST", "/api/organization/deletion/cancel"),
    ("GET", "/api/organization/usage"),
    ("PUT", "/api/organization/limits"),
    ("PUT", "/api/organization/sharing"),
    ("GET", "/api/organization/targets"),
    ("POST", "/api/organization/targets"),
    ("POST", "/api/organization/targets/{target_id}/verify"),
    ("DELETE", "/api/organization/targets/{target_id}"),
}
# Execution routes that name a script, plan or data file in the request body. They stay
# closed in hosted mode until each one checks the project role of what it names; the
# allowlist above must never let them through on a workspace-wide grant.
_EXECUTION_ROUTES = {
    ("POST", "/api/preflight"),
    ("POST", "/api/explore"),
    ("POST", "/api/jenkins/trigger"),
    ("POST", "/api/jenkins/status"),
    ("POST", "/api/jenkins/stop"),
    ("POST", "/api/jenkins/setup-job"),
    ("POST", "/api/projects/{project_id}/azure-pipelines/{plan_id}/recheck"),
}
# Workspace routes whose answers cover every project in the organization. People limited
# to some projects by PERFAGENT_PROJECT_GRANTS may not read them.
_ORGANIZATION_WIDE = {
    ("GET", "/api/audit"),
    ("GET", "/api/traces"),
    ("GET", "/api/usage/total"),
    ("GET", "/api/ai-quality"),
    ("GET", "/api/ai-costs"),
    ("GET", "/api/organization/members"),
    ("GET", "/api/organization/usage"),
    ("GET", "/api/organization/export"),
}
_QUERY_SCOPED = {
    ("GET", "/api/plans"),
    ("GET", "/api/runs"),
    ("GET", "/api/reporting/runs"),
}
_PROJECT_ROUTES = {
    ("GET", "/api/projects/{project_id}/external-runs/{job_id}"): ("project_id", "viewer"),
    ("GET", "/api/projects/{project_id}/dashboard"): ("project_id", "viewer"),
    ("GET", "/api/projects/{project_id}/release-timeline"): ("project_id", "viewer"),
    # Names, columns and row counts only; replacing rows is a data upload, unavailable when managed.
    ("GET", "/api/projects/{project_id}/data-files"): ("project_id", "viewer"),
    ("PUT", "/api/projects/{project_id}"): ("project_id", "editor"),
    ("GET", "/api/projects/{project_id}/report-branding"): ("project_id", "viewer"),
    ("PUT", "/api/projects/{project_id}/report-branding"): ("project_id", "editor"),
    ("POST", "/api/projects/{project_id}/report-branding/logo"): ("project_id", "editor"),
    ("DELETE", "/api/projects/{project_id}/report-branding/logo"): ("project_id", "editor"),
    ("DELETE", "/api/projects/{project_id}"): ("project_id", "editor"),
    ("GET", "/api/projects/{project_id}/share-links"): ("project_id", "viewer"),
    ("POST", "/api/projects/{project_id}/share-links"): ("project_id", "editor"),
    ("DELETE", "/api/projects/{project_id}/share-links/{link_id}"): ("project_id", "editor"),
    # F8: writes also need the admin role in the organization (api/secret_store.py).
    ("GET", "/api/projects/{project_id}/environments"): ("project_id", "viewer"),
    ("POST", "/api/projects/{project_id}/environments"): ("project_id", "editor"),
    ("PUT", "/api/projects/{project_id}/environments/{environment_id}"): ("project_id", "editor"),
    ("DELETE", "/api/projects/{project_id}/environments/{environment_id}"): ("project_id", "editor"),
    ("POST", "/api/projects/{project_id}/environments/import"): ("project_id", "editor"),
    ("GET", "/api/projects/{project_id}/secrets"): ("project_id", "viewer"),
    ("POST", "/api/projects/{project_id}/secrets"): ("project_id", "editor"),
    ("PUT", "/api/projects/{project_id}/secrets/{secret_id}"): ("project_id", "editor"),
    ("DELETE", "/api/projects/{project_id}/secrets/{secret_id}"): ("project_id", "editor"),
    ("POST", "/api/projects/{project_id}/secrets/adopt"): ("project_id", "editor"),
    ("GET", "/api/plans/{plan_id}"): ("plan_id", "editor"),
    ("GET", "/api/plans/{plan_id}/workloads"): ("plan_id", "viewer"),
    ("GET", "/api/plans/{plan_id}/rule-suggestions"): ("plan_id", "viewer"),
    ("GET", "/api/plans/{plan_id}/capacity"): ("plan_id", "viewer"),
    ("POST", "/api/plans/{plan_id}/plan-from-result"): ("plan_id", "editor"),
    ("POST", "/api/plans/{plan_id}/workloads"): ("plan_id", "editor"),
    ("GET", "/api/reporting/trend"): ("plan_id", "viewer"),
    ("GET", "/api/scripts/{script_id}/readiness"): ("script_id", "viewer"),
    ("GET", "/api/scripts/{script_id}/download"): ("script_id", "editor"),
    ("POST", "/api/scripts/{script_id}/validate"): ("script_id", "editor"),
    ("POST", "/api/scripts/{script_id}/browser-try"): ("script_id", "editor"),
    # Execution is also refused by the handler until an isolated runner exists.
    ("POST", "/api/scripts/{script_id}/run"): ("script_id", "editor"),
    ("POST", "/api/scripts/{script_id}/edit"): ("script_id", "editor"),
    ("POST", "/api/scripts/{script_id}/diagnose"): ("script_id", "editor"),
    ("POST", "/api/scripts/{script_id}/diagnose-run"): ("script_id", "editor"),
    ("POST", "/api/scripts/{script_id}/extract-plan"): ("script_id", "editor"),
    ("POST", "/api/plan/{plan_id}/refine"): ("plan_id", "editor"),
    ("POST", "/api/plans/{plan_id}/improvements"): ("plan_id", "editor"),
    ("POST", "/api/plans/{plan_id}/improvements/ai"): ("plan_id", "editor"),
    ("GET", "/api/runs/{result_id}/saved-report"): ("result_id", "viewer"),
    ("POST", "/api/runs/{result_id}/next-experiment"): ("result_id", "editor"),
    ("POST", "/api/runs/{result_id}/ask"): ("result_id", "viewer"),
    ("GET", "/api/runs/{run_id}/report/download"): ("run_id", "viewer"),
    ("GET", "/api/runs/{run_id}/summary"): ("run_id", "viewer"),
    ("GET", "/api/runs/{run_id}/summary.pdf"): ("run_id", "viewer"),
    ("GET", "/api/runs/{run_id}/guardrails"): ("run_id", "viewer"),
    ("POST", "/api/runs/{run_id}/server-metrics/refresh"): ("run_id", "editor"),
    ("POST", "/api/runs/{run_id}/ci-analysis"): ("run_id", "editor"),
    ("PUT", "/api/runs/{run_id}/release-policy"): ("run_id", "editor"),
    ("GET", "/api/plans/{plan_id}/release-policies"): ("plan_id", "viewer"),
}


class _OrganizationGrants(dict):
    """Project grants that follow the person's role in the current organization.

    A viewer reads; a member, admin or owner edits. Only projects that exist in the current
    organization are granted: the data layer never finds another organization's project.
    """

    whole_organization = True  # every project the data layer returns is granted

    def __init__(self, role: str) -> None:
        super().__init__()
        self.level = "viewer" if role == "viewer" else "editor"

    def get(self, project_id, default=None):
        if not project_id:
            return default
        with get_session() as session:
            return self.level if session.get(ProjectRow, project_id) is not None else default


def project_grants(request: Request) -> dict | None:
    """Return grants keyed by project ID, or None for local mode.

    Explicit PERFAGENT_PROJECT_GRANTS entries still apply to the people they name; everyone
    else gets the access their organization role allows.
    """
    settings = access.get_settings()
    if settings.perfagent_access_mode == "local":
        return None
    principal = getattr(request.state, "principal", None)
    if principal is None:
        return {}
    if principal.subject in settings.perfagent_project_grants:
        return settings.perfagent_project_grants[principal.subject]
    found = getattr(request.state, "organization", None)
    return _OrganizationGrants(found["role"]) if found else {}


AI_VIEWER_DETAIL = (
    "Viewers cannot use AI features, because each call spends the organization's AI budget. "
    "Ask an administrator for the member role."
)


def _may_use_ai(request: Request, grants: dict) -> bool:
    """AI routes (rate-limit kind "ai") spend the organization's budget: members and above only.

    People named in PERFAGENT_PROJECT_GRANTS need an editor grant on at least one project.
    """
    found = getattr(request.state, "organization", None)
    if found and found.get("role") == "viewer":
        return False
    if isinstance(grants, _OrganizationGrants):
        return grants.level == "editor"
    return "editor" in grants.values()


def enforce_project_access(request: Request) -> None:
    route = request.scope["route"].path
    if not route.startswith("/api/"):
        return
    grants = project_grants(request)
    key = (request.method, route)
    if grants is None:
        return
    if key in _ORGANIZATION_WIDE and not getattr(grants, "whole_organization", False):
        raise HTTPException(
            403, "This view covers every project in the organization; your access is limited to some projects."
        )
    if "ai" in kinds_for(request.method, request.url.path) and not _may_use_ai(request, grants):
        raise HTTPException(403, AI_VIEWER_DETAIL)
    if key in _WORKSPACE_ROUTES:
        return
    if key in _EXECUTION_ROUTES:
        access.require_local_execution()
        raise HTTPException(403, access.MANAGED_EXECUTION_DETAIL)
    if key == ("POST", "/api/scripts/{script_id}/validate") and not access.get_settings().perfagent_managed_k6_image:
        access.require_local_execution()
    if key == ("POST", "/api/scripts/{script_id}/browser-try"):
        access.require_local_execution()
    if key == ("POST", "/api/scripts/{script_id}/run"):
        access.require_local_execution()  # then, once runs are hosted, the editor check below
    if key in _QUERY_SCOPED:
        field, role = "project_id", "viewer"
    elif key in _PROJECT_ROUTES:
        field, role = _PROJECT_ROUTES[key]
    else:
        raise HTTPException(403, "This operation is unavailable in managed workspaces.")

    identifier = request.path_params.get(field) or request.query_params.get(field)
    if not identifier or len(identifier) > 32:
        raise HTTPException(403, "A permitted project scope is required.")
    project_id = identifier if field == "project_id" else _resource_project(field, identifier)
    granted = grants.get(project_id)
    if granted != "editor" and (granted != "viewer" or role == "editor"):
        raise HTTPException(404, "Project resource not found.")


def _resource_project(field: str, identifier: str) -> str | None:
    with get_session() as session:
        if field == "plan_id":
            plan_id = identifier
        else:
            model = ScriptRow if field == "script_id" else RunResultRow
            resource = session.get(model, identifier)
            if resource is None:
                return None
            plan_id = resource.plan_id
        plan = session.get(PlanRow, plan_id)
        return plan.project_id if plan else None
