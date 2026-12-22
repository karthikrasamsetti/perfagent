"""Dispatch an explicitly configured GitHub workflow for a saved test."""

import hashlib
import hmac
import io
import json
import re
import time
import zipfile
from urllib.parse import quote, urlsplit

import httpx
from fastapi import APIRouter, HTTPException, UploadFile
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from perfagent import audit
from perfagent.api.access import require_local_execution
from perfagent.api.docs import doc
from perfagent.api.external_runs import record_dispatch, update_run
from perfagent.api.github_connection import CONNECTION, _deployment, connection_token, receipt_key
from perfagent.api.github_prelaunch import inspect_workload
from perfagent.api.projects import REGION_PARTS_REFUSED, _import_ci_result, audit_saved_result, plan_load_regions
from perfagent.api.provider_errors import UpstreamError, rate_limited, retry_after
from perfagent.config import get_settings
from perfagent.db import PlanRow, get_session
from perfagent.db.models import ProjectRow

router = APIRouter()


class DispatchBody(BaseModel):
    release: str = Field(default="", max_length=100)


class LaunchBody(DispatchBody):
    parts: int = Field(default=1, ge=1, le=20, description="Machines to split the load over.")
    expected_mapping: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    expected_commit: str | None = Field(default=None, pattern=r"^[0-9a-f]{40}$")
    script_id: str | None = Field(default=None, max_length=64)


class WorkflowConnection(BaseModel):
    repository: str = Field(max_length=150)
    workflow: str = Field(max_length=150)
    ref: str = Field(max_length=255)
    test: str = Field(max_length=120)
    environment: str = Field(max_length=100)
    target: str = Field(max_length=500)
    runner: str = Field(max_length=120)
    workload: str = Field(max_length=500)
    artifact: str = Field(default="", max_length=255)
    script_path: str = Field(default="", max_length=500)
    environment_path: str = Field(default="", max_length=500)


def _configuration(plan_id: str) -> tuple[dict, dict | None] | None:
    require_local_execution()
    settings = get_settings()
    with get_session() as session:
        plan = session.get(PlanRow, plan_id)
        if plan is None:
            return None
        project = session.get(ProjectRow, plan.project_id) if plan.project_id else None
        saved = json.loads(project.settings_json) if project else {}
    configured = saved.get("github_workflows", {}).get(plan_id)
    connection = saved.get(CONNECTION)
    if connection:
        if not configured or configured["repository"].casefold() != connection["repository"].casefold():
            return None
        return _validate_configuration(configured), connection
    if _deployment() is not None or not settings.perfagent_github_token.get_secret_value():
        return None
    configured = configured or settings.perfagent_github_workflows.get(plan_id)
    return (_validate_configuration(configured), None) if configured else None


def _default_artifact(workflow: str) -> str:
    match = re.fullmatch(r"perf-(.+)\.ya?ml", workflow)
    return f"perf-results-{match[1]}" if match else ""


def _validate_configuration(configured: dict) -> dict:
    fields = ("repository", "workflow", "ref", "test", "environment", "target", "runner", "workload")
    if any(not configured.get(key, "").strip() for key in fields):
        raise HTTPException(503, "GitHub workflow configuration is incomplete.")
    if (
        not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", configured["repository"])
        or any(segment in {".", ".."} for segment in configured["repository"].split("/"))
        or not re.fullmatch(r"(?:[0-9]+|[A-Za-z0-9_.-]+\.ya?ml)", configured["workflow"])
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", configured["test"])
        or configured["test"].lower() == "all"
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", configured["environment"])
        or any(".." in configured[key] for key in ("test", "environment"))
    ):
        raise HTTPException(503, "Configure a valid GitHub repository, workflow, test folder, and environment.")
    result = {key: configured[key] for key in fields}
    for name in ("script_path", "environment_path"):
        path = configured.get(name)
        if path:
            if len(path) > 500 or any(
                segment in {"", ".", ".."} or not re.fullmatch(r"[A-Za-z0-9_.-]+", segment)
                for segment in path.split("/")
            ):
                raise HTTPException(422, "Use repository-relative script and environment paths with simple file names.")
            result[name] = path
    artifact = configured.get("artifact") or _default_artifact(configured["workflow"])
    if not artifact or len(artifact) > 255:
        raise HTTPException(503, "Configure the GitHub results artifact name for this workflow.")
    return {**result, "artifact": artifact}


def _github_request(method: str, path: str, *, allowed=(200, 204), token=None, **kwargs) -> httpx.Response:
    token = token or get_settings().perfagent_github_token.get_secret_value()
    try:
        response = httpx.request(
            method,
            "https://api.github.com/repos/" + path,
            timeout=10,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2026-03-10",
            },
            **kwargs,
        )
    except httpx.RequestError as error:
        raise UpstreamError(
            502, "GitHub could not be reached. Check Actions before retrying a dispatch.", upstream=None
        ) from error
    if response.status_code not in allowed:
        code = response.status_code
        if code == 404:
            raise UpstreamError(
                404,
                "GitHub could not find this repository, workflow, run, or artifact, or access is unavailable.",
                upstream=404,
            )
        if rate_limited(response):
            raise UpstreamError(
                502,
                "GitHub rate limited PerfAgent. Wait before retrying.",
                upstream=429,
                retry_after=retry_after(response),
            )
        raise UpstreamError(
            502, f"GitHub returned HTTP {code}. Check the workflow and token permissions.", upstream=code
        )
    return response


def _verify_workflow(config: dict, token=None) -> None:
    repo, workflow = config["repository"], quote(config["workflow"], safe="")
    try:
        response = _github_request("GET", f"{repo}/actions/workflows/{workflow}", allowed=(200,), token=token)
    except HTTPException as error:
        if error.status_code == 404:
            raise HTTPException(
                404,
                f'GitHub could not find workflow "{config["workflow"]}" in '
                f"{repo}. Select a listed workflow, check .github/workflows on the "
                "default branch, or verify that the connection can read Actions.",
            ) from error
        raise
    try:
        if response.json().get("state") != "active":
            raise HTTPException(409, "Enable the configured workflow in GitHub Actions.")
    except (ValueError, AttributeError) as error:
        raise HTTPException(502, "GitHub returned invalid workflow details.") from error


@router.put(
    "/api/projects/{project_id}/github-workflows/{plan_id}",
    **doc("PUT", "/api/projects/{project_id}/github-workflows/{plan_id}"),
)
def save_github_workflow(project_id: str, plan_id: str, body: WorkflowConnection):
    require_local_execution()
    config = _validate_configuration({key: value.strip() for key, value in body.model_dump().items()})
    from perfagent.api.projects import _report_url, begin_name_write

    config["target"] = _report_url(config["target"])
    with get_session() as session:
        plan = session.get(PlanRow, plan_id)
        if plan is None or plan.project_id != project_id:
            raise HTTPException(404, "Test not found in this project.")
        project = session.get(ProjectRow, project_id)
        connection = json.loads(project.settings_json).get(CONNECTION) if project else None
    if not connection and (_deployment() is not None or not get_settings().perfagent_github_token.get_secret_value()):
        raise HTTPException(409, "Connect GitHub in Integrations before saving a workflow.")
    _verify_workflow(config, _token(config, connection))
    with get_session() as session:
        begin_name_write(session)
        project = session.get(ProjectRow, project_id, with_for_update=True)
        plan = session.get(PlanRow, plan_id)
        if project is None or plan is None or plan.project_id != project_id:
            raise HTTPException(404, "Test not found in this project.")
        saved = json.loads(project.settings_json)
        if saved.get(CONNECTION) != connection:
            raise HTTPException(409, "The GitHub connection changed. Check access again.")
        saved.setdefault("github_workflows", {})[plan_id] = config
        project.settings_json = json.dumps(saved)
        session.commit()
    return {"configuration": config}


def _token(config, connection):
    return connection_token(connection, config["repository"]) if connection else None


@router.get("/api/plans/{plan_id}/github-actions", **doc("GET", "/api/plans/{plan_id}/github-actions"))
def github_execution_option(plan_id: str):
    configured = _configuration(plan_id)
    if configured is None:
        return {"configuration": None}
    config, connection = configured
    _verify_workflow(config, _token(config, connection))
    return {"configuration": config}


@router.get(
    "/api/plans/{plan_id}/github-actions/prelaunch", **doc("GET", "/api/plans/{plan_id}/github-actions/prelaunch")
)
def github_prelaunch(plan_id: str, script_id: str | None = None):
    configured = _configuration(plan_id)
    if not configured:
        raise HTTPException(409, "GitHub Actions is not configured for this test.")
    config, connection = configured
    result = inspect_workload(plan_id, config, _token(config, connection), _github_request, script_id=script_id)
    if result["script_identity"] in ("matched", "different"):
        audit.record_git_check(plan_id, "github", matches=result["script_identity"] == "matched")
    return result


@router.post("/api/plans/{plan_id}/github-actions", **doc("POST", "/api/plans/{plan_id}/github-actions"))
def dispatch_github_run(plan_id: str, body: LaunchBody):
    configured = _configuration(plan_id)
    if configured is None:
        raise HTTPException(409, "GitHub Actions is not configured for this test.")
    config, connection = configured
    if (
        body.expected_mapping
        and hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest() != body.expected_mapping
    ):
        raise HTTPException(409, "The reviewed workflow mapping changed.")
    checked = inspect_workload(plan_id, config, _token(config, connection), _github_request, script_id=body.script_id)
    if body.expected_commit and checked["commit"] != body.expected_commit:
        raise HTTPException(409, "The Git ref moved after review. Recheck the committed workload before starting.")
    if not checked["ready"]:
        raise HTTPException(409, " ".join(checked["problems"]))
    if body.parts > 1 and plan_load_regions(plan_id):
        raise HTTPException(409, REGION_PARTS_REFUSED)
    if body.parts > 1 and not checked.get("splits"):
        raise HTTPException(
            409,
            "This workflow cannot split the load over several machines. Export the framework again, then retry.",
        )
    repo = config["repository"]
    workflow = quote(config["workflow"], safe="")
    inputs = {"test": config["test"], "environment": config["environment"]}
    if body.release.strip():
        inputs["release"] = body.release.strip()
    if body.parts > 1:
        inputs["parts"] = str(body.parts)
    tracked = {**config, "reviewed_commit": checked["commit"], "uses_saved_connection": bool(connection)}
    if body.parts > 1:
        tracked["parts"] = body.parts
    if checked.get("pins_commit"):
        # The workflow checks out this exact commit, so a later push to the ref cannot change the workload.
        inputs["commit"] = tracked["pinned_commit"] = checked["commit"]
    tracking_id = record_dispatch(plan_id, tracked, body.release.strip())
    try:
        response = _github_request(
            "POST",
            f"{repo}/actions/workflows/{workflow}/dispatches",
            json={"ref": config["ref"], "inputs": inputs},
            token=_token(config, connection),
        )
    except HTTPException as exc:
        update_run(tracking_id, phase="dispatch_error", detail=str(exc.detail)[:500])
        raise
    if response.status_code == 204:
        update_run(
            tracking_id,
            phase="accepted",
            detail="GitHub accepted dispatch without returning a run ID. Open Actions to inspect it.",
        )
        return {
            "tracking_id": tracking_id,
            "run_id": None,
            "url": f"https://github.com/{repo}/actions",
            "status": "accepted",
        }
    try:
        run_id = response.json()["workflow_run_id"]
        if type(run_id) is not int or run_id <= 0:
            raise ValueError
    except (KeyError, TypeError, ValueError) as error:
        message = "GitHub accepted the request but the run ID was unavailable. Check Actions before retrying."
        update_run(tracking_id, phase="dispatch_error", detail=message)
        raise HTTPException(502, message) from error
    update_run(tracking_id, provider_run=str(run_id), phase="queued", detail="", next_check=time.time())
    return {
        "tracking_id": tracking_id,
        "run_id": run_id,
        "url": f"https://github.com/{repo}/actions/runs/{run_id}",
        "status": "queued",
        "receipt": _receipt(plan_id, run_id, config, body.release.strip(), connection),
    }


@router.get(
    "/api/plans/{plan_id}/github-actions/{run_id}", **doc("GET", "/api/plans/{plan_id}/github-actions/{run_id}")
)
def github_run_status(plan_id: str, run_id: int):
    configured = _configuration(plan_id)
    if configured is None or run_id <= 0:
        raise HTTPException(404, "GitHub workflow run not found.")
    config, connection = configured
    return _run_status(config, connection, run_id)


def _run_status(config, connection, run_id):
    repo = config["repository"]
    response = _github_request("GET", f"{repo}/actions/runs/{run_id}", token=_token(config, connection))
    try:
        payload = response.json()
        if payload.get("event") != "workflow_dispatch" or payload.get("head_branch") != config["ref"]:
            raise HTTPException(404, "GitHub workflow run not found.")
        workflow = config["workflow"]
        if (workflow.isdecimal() and str(payload.get("workflow_id")) != workflow) or (
            not workflow.isdecimal() and (payload.get("path", "").split("@", 1)[0] != f".github/workflows/{workflow}")
        ):
            raise HTTPException(404, "GitHub workflow run not found.")
        return {
            "run_id": run_id,
            "url": f"https://github.com/{repo}/actions/runs/{run_id}",
            "status": payload["status"],
            "conclusion": payload.get("conclusion"),
            "commit": payload.get("head_sha"),
        }
    except (KeyError, AttributeError, TypeError, ValueError) as error:
        raise HTTPException(502, "GitHub returned an unreadable run status.") from error


def _receipt(plan_id: str, run_id: int, config: dict, release: str, connection=None) -> str:
    key = receipt_key(connection)
    message = json.dumps(["perfagent-github-result", plan_id, run_id, config, release], sort_keys=True).encode()
    return hmac.new(key, message, hashlib.sha256).hexdigest()


class ImportBody(DispatchBody):
    receipt: str = Field(pattern=r"^[0-9a-f]{64}$")


def _download_summary(repo: str, artifact_id: int, filename: str, token=None) -> tuple[bytes, dict | None]:
    response = _github_request("GET", f"{repo}/actions/artifacts/{artifact_id}/zip", allowed=(302,), token=token)
    address = response.headers.get("location", "")
    try:
        parsed = urlsplit(address)
        port = parsed.port
    except ValueError as error:
        raise HTTPException(502, "GitHub returned an invalid artifact download address.") from error
    hostname = parsed.hostname or ""
    if (
        parsed.scheme != "https"
        or parsed.username
        or parsed.password
        or port not in (None, 443)
        or not hostname.endswith((".actions.githubusercontent.com", ".blob.core.windows.net"))
    ):
        raise HTTPException(502, "GitHub returned an unsupported artifact download address.")
    archive = io.BytesIO()
    try:
        with httpx.stream("GET", address, timeout=15, follow_redirects=False) as download:
            download.raise_for_status()
            for chunk in download.iter_bytes(chunk_size=65536):
                if archive.tell() + len(chunk) > 10 * 1024 * 1024:
                    raise HTTPException(413, "The GitHub artifact exceeds 10 MB.")
                archive.write(chunk)
        with zipfile.ZipFile(archive) as zipped:
            entries = [entry for entry in zipped.infolist() if not entry.is_dir() and entry.filename == filename]
            if len(entries) != 1:
                raise HTTPException(422, f"The artifact must contain {filename} at its root.")
            if entries[0].file_size > 2 * 1024 * 1024:
                raise HTTPException(413, "The k6 summary exceeds 2 MB.")
            manifest_name = filename.removesuffix("-summary.json") + "-workload.json"
            manifests = [entry for entry in zipped.infolist() if entry.filename == manifest_name]
            workload = None
            if len(manifests) == 1 and manifests[0].file_size <= 4096:
                try:
                    workload = json.loads(zipped.read(manifests[0]))
                except (ValueError, UnicodeError):
                    pass
            return zipped.read(entries[0]), workload
    except httpx.HTTPError as error:
        raise UpstreamError(
            502,
            "The GitHub artifact could not be downloaded or read.",
            upstream=getattr(getattr(error, "response", None), "status_code", None),
        ) from error
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError) as error:
        raise HTTPException(502, "The GitHub artifact could not be downloaded or read.") from error


@router.post(
    "/api/plans/{plan_id}/github-actions/{run_id}/import",
    **doc("POST", "/api/plans/{plan_id}/github-actions/{run_id}/import"),
)
async def import_github_run(plan_id: str, run_id: int, body: ImportBody):
    configured = _configuration(plan_id)
    if configured is None:
        raise HTTPException(404, "This GitHub run is not linked to the current PerfAgent configuration.")
    config, connection = configured
    release = body.release.strip()
    if not hmac.compare_digest(body.receipt.encode(), _receipt(plan_id, run_id, config, release, connection).encode()):
        raise HTTPException(404, "This GitHub run is not linked to the current PerfAgent configuration.")
    status = await run_in_threadpool(github_run_status, plan_id, run_id)
    if status["status"] != "completed":
        raise HTTPException(409, "Wait for the GitHub workflow to finish.")
    return await _import_run(plan_id, run_id, config, connection, release, status)


async def _import_run(plan_id, run_id, config, connection, release, status):
    repo = config["repository"]
    token = await run_in_threadpool(_token, config, connection)
    conclusion = status.get("conclusion")
    interrupted = conclusion if conclusion in {"cancelled", "timed_out", "stale"} else None
    artifact_path = f"{repo}/actions/runs/{run_id}/artifacts"
    configured_name = config["artifact"]
    default_name = _default_artifact(config["workflow"])

    def matching_artifacts(name: str):
        response = _github_request(
            "GET",
            artifact_path,
            allowed=(200,),
            token=token,
            params={"name": name, "per_page": 100},
        )
        return [
            artifact
            for artifact in response.json()["artifacts"]
            if artifact["name"] == name and not artifact["expired"]
        ]

    try:
        candidates = await run_in_threadpool(matching_artifacts, configured_name)
        if not candidates and default_name and default_name != configured_name:
            candidates = await run_in_threadpool(matching_artifacts, default_name)
        if len(candidates) != 1 or type(candidates[0]["id"]) is not int or candidates[0]["id"] <= 0:
            raise ValueError
        artifact_id = candidates[0]["id"]
    except (KeyError, TypeError, AttributeError, ValueError) as error:
        expected = f'"{configured_name}"'
        if default_name and default_name != configured_name:
            expected += f' or "{default_name}"'
        raise HTTPException(
            422,
            (f"GitHub reported {interrupted}. " if interrupted else "")
            + f"No unique, unexpired artifact named {expected} was found. Check the GitHub run.",
        ) from error
    with get_session() as session:
        plan = session.get(PlanRow, plan_id)
        if plan is None or not plan.project_id:
            raise HTTPException(404, "Assign this test to a project before importing its results.")
        project_id = plan.project_id
    filename = config["test"] + "-summary.json"
    raw, workload = await run_in_threadpool(_download_summary, repo, artifact_id, filename, token)
    tier = workload.get("tier") if isinstance(workload, dict) and isinstance(workload.get("tier"), str) else ""
    if not (
        isinstance(workload, dict)
        and workload.get("test") == config["test"]
        and workload.get("environment") == config["environment"]
        and re.fullmatch(r"[0-9a-f]{64}", str(workload.get("version", "")))
        and re.fullmatch(r"[0-9a-f]{40}", str(workload.get("commit", "")))
        # A pinned run checks out the reviewed commit, which can differ from the dispatch ref's head.
        and workload["commit"] in {status.get("commit"), config.get("pinned_commit")} - {None}
    ):
        workload = None
    result = await _import_ci_result(
        project_id,
        UploadFile(io.BytesIO(raw), filename=filename),
        plan_id,
        config["target"],
        config["environment"],
        release or f"GitHub run {run_id}",
        status["url"],
        workload=workload,
        interrupted=interrupted,
        k6_only=True,
        tier=tier.strip().lower()[:20],
    )
    summary = f"Imported GitHub Actions run {run_id} for {release or f'GitHub run {run_id}'} in {config['environment']}"
    audit_saved_result(result, "result.imported", summary, target=config["target"])
    return {**result, "project_id": project_id, "commit": workload["commit"] if workload else None}
