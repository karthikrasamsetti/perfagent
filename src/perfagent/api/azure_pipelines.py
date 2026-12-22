"""Project-scoped Azure pipeline connections, dispatch and published-report lookup."""

import asyncio
import hashlib
import json
import re
import time
from typing import Annotated, Any
from urllib.parse import quote

import httpx
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field, WithJsonSchema

from perfagent import audit
from perfagent.api import azure_urls
from perfagent.api.access import require_local_execution
from perfagent.api.docs import doc
from perfagent.api.github_connection import _credential_key
from perfagent.api.github_prelaunch import _expected_scripts
from perfagent.api.projects import REGION_PARTS_REFUSED, begin_name_write, correct_interrupted_ci_row, plan_load_regions
from perfagent.api.provider_errors import UpstreamError, rate_limited, retry_after
from perfagent.db import PlanRow, RunResultRow, get_session
from perfagent.db.models import CiPublisherRow, ProjectRow

router = APIRouter()
PATH = "/api/projects/{project_id}/azure-pipelines"
KEY = "azure_pipeline_connection"


_ORGANIZATION = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,49}")
_PROJECT = re.compile(r"[\w][\w .-]{0,99}")
_TOKEN_SCHEMA = WithJsonSchema({"type": "string", "format": "password", "writeOnly": True, "minLength": 10})


class AzureConnection(BaseModel):
    # Every field is checked in code (connection_details), so a 422 can never echo the
    # access token back: FastAPI's validation errors repeat the input they refused.
    url: str | None = None
    organization: str | None = None
    project: str | None = None
    token: Annotated[Any, _TOKEN_SCHEMA] = None


def connection_details(body: AzureConnection) -> tuple[dict, str]:
    """(organization and project, token), or a 422 that names the problem and repeats nothing."""
    token = body.token
    if not isinstance(token, str) or not 10 <= len(token.strip()) <= 512:
        raise HTTPException(422, "Paste an Azure DevOps personal access token (10 to 512 characters).")
    organization, project = body.organization, body.project
    if body.url:
        located = azure_urls.parse_project_url(body.url) if len(body.url) <= 2048 else None
        if not located:
            raise HTTPException(
                422, "Paste a URL from your Azure DevOps project, such as https://dev.azure.com/org/project."
            )
        organization, project = located
    elif organization is not None or project is not None:
        if not (isinstance(organization, str) and _ORGANIZATION.fullmatch(organization)):
            raise HTTPException(422, "Use the Azure DevOps organization name: letters, digits and hyphens.")
        if not (isinstance(project, str) and _PROJECT.fullmatch(project)):
            raise HTTPException(422, "Use the Azure DevOps project name as it appears in its URL.")
    if not organization or not project:
        raise HTTPException(422, "Enter the Azure DevOps project URL.")
    return {"organization": organization, "project": project}, token.strip()


class AzureWorkload(BaseModel):
    pipeline: int = Field(gt=0, le=2147483647)
    ref: str = Field(pattern=r"^[\w-][\w./-]{0,199}$")
    test: str = Field(pattern=r"^[\w-][\w.-]{0,119}$")
    publisher: str = Field(pattern=r"^[a-f0-9]{32}$")


class AzureLaunch(AzureWorkload):
    pool: str = Field(min_length=1, max_length=120)
    parts: int = Field(default=1, ge=1, le=20, description="Machines to split the load over.")


class AzureFileCheck(AzureWorkload):
    script_id: str | None = Field(default=None, max_length=128)


def _project(session, project_id, lock=False):
    query = session.query(ProjectRow).filter_by(id=project_id)
    row = (query.with_for_update() if lock else query).first()
    if not row:
        raise HTTPException(404, "Project not found.")
    return row


def _saved(project_id):
    require_local_execution()
    with get_session() as session:
        return json.loads(_project(session, project_id).settings_json).get(KEY)


def _base(connection):
    return f"https://dev.azure.com/{connection['organization']}/{quote(connection['project'], safe='')}"


def _call(connection, token, method, path, body=None, *, area="/_apis/pipelines", params=None):
    try:
        response = httpx.request(
            method,
            _base(connection) + area + path,
            params={"api-version": "7.1", **(params or {})},
            auth=("", token),
            json=body,
            timeout=12,
            follow_redirects=False,
        )
        response.raise_for_status()
        result = response.json()
        if not isinstance(result, dict):
            raise ValueError
        return result
    except httpx.HTTPStatusError as error:
        code = error.response.status_code
        access = "Code read access" if area.startswith("/_apis/git/") else "Build permissions"
        raise UpstreamError(
            502,
            f"Azure returned HTTP {code}. Check the project, pipeline and token {access}.",
            upstream=429 if rate_limited(error.response) else code,
            retry_after=retry_after(error.response),
        ) from error
    except httpx.HTTPError as error:
        raise UpstreamError(
            502, "Azure Pipelines could not be reached or returned invalid data.", upstream=None
        ) from error
    except ValueError as error:
        # An expired or invalid PAT can produce a non-JSON sign-in page instead of an error status.
        raise HTTPException(502, "Azure Pipelines returned invalid data. Check the project URL and PAT.") from error


def _token(connection):
    if not connection:
        raise HTTPException(409, "Connect Azure Pipelines for this project.")
    try:
        return Fernet(_credential_key()).decrypt(connection["sealed_token"].encode()).decode()
    except InvalidToken as error:
        raise HTTPException(409, "Replace the Azure credential in Integrations.") from error


def _choices(data):
    return [
        {"id": item["id"], "name": item["name"]}
        for item in data.get("value", [])
        if isinstance(item, dict) and type(item.get("id")) is int and isinstance(item.get("name"), str)
    ]


@router.get(PATH, **doc("GET", PATH))
def azure_connection(project_id: str):
    connection = _saved(project_id)
    return {k: connection[k] for k in ("organization", "project", "pipelines")} if connection else {}


@router.put(PATH, **doc("PUT", PATH))
def save_connection(project_id: str, body: AzureConnection):
    _saved(project_id)
    connection, token = connection_details(body)
    connection["pipelines"] = _choices(_call(connection, token, "GET", ""))
    with get_session() as session:
        begin_name_write(session)
        row = _project(session, project_id, True)
        settings = json.loads(row.settings_json)
        settings[KEY] = {**connection, "sealed_token": Fernet(_credential_key()).encrypt(token.encode()).decode()}
        row.settings_json = json.dumps(settings)
        session.commit()
    return connection


@router.delete(PATH, **doc("DELETE", PATH))
def disconnect(project_id: str):
    require_local_execution()
    with get_session() as session:
        begin_name_write(session)
        row = _project(session, project_id, True)
        settings = json.loads(row.settings_json)
        settings.pop(KEY, None)
        row.settings_json = json.dumps(settings)
        session.commit()
    return {"disconnected": True}


DISCOVERY_LIMIT = 200


@router.get(PATH + "/branches", **doc("GET", PATH + "/branches"))
def azure_branches(project_id: str, pipeline: int = Query(gt=0, le=2147483647)):
    """Branches of the Azure Repos repository a pipeline builds, for the launch picker."""
    connection = _saved(project_id)
    token = _token(connection)
    definition = _call(connection, token, "GET", f"/{pipeline}")
    if definition.get("id") != pipeline:
        raise HTTPException(409, "Verify the selected pipeline in Azure.")
    repository = (definition.get("configuration") or {}).get("repository") or {}
    repository_id = repository.get("id")
    if (
        repository.get("type") != "azureReposGit"
        or not isinstance(repository_id, str)
        or not re.fullmatch(r"[\w-]{1,64}", repository_id)
    ):
        return {
            "items": [],
            "hint": "This pipeline does not build an Azure Repos Git repository. Enter the branch name.",
        }
    area = f"/_apis/git/repositories/{repository_id}"
    refs = _call(
        connection, token, "GET", "/refs", area=area, params={"filter": "heads/", "$top": str(DISCOVERY_LIMIT)}
    )
    default = ""
    try:
        default = str(_call(connection, token, "GET", "", area=area).get("defaultBranch", ""))
    except HTTPException:
        pass  # The default branch is only a convenience for preselection.
    items = []
    for ref in refs.get("value", []):
        name = ref.get("name") if isinstance(ref, dict) else None
        if isinstance(name, str) and name.startswith("refs/heads/") and len(name) > 11:
            items.append({"name": name[11:], "commit": ref.get("objectId"), "default": name == default})
    items.sort(key=lambda item: (not item["default"], item["name"].casefold()))
    return {"items": items[:DISCOVERY_LIMIT]}


@router.get(PATH + "/pools", **doc("GET", PATH + "/pools"))
def azure_pools(project_id: str):
    """Agent pools this Azure project can use (its agent queues), for the launch picker."""
    connection = _saved(project_id)
    token = _token(connection)
    hint = "PerfAgent could not list agent pools. Add Agent Pools (Read) to the PAT, or type the pool name."
    try:
        queues = _call(
            connection, token, "GET", "", area="/_apis/distributedtask/queues", params={"$top": str(DISCOVERY_LIMIT)}
        )
    except UpstreamError as error:
        if error.upstream in (401, 403):
            return {"items": [], "hint": hint}
        raise
    except HTTPException:  # A PAT without the scope can yield a non-JSON sign-in page.
        return {"items": [], "hint": hint}
    items = []
    for queue in queues.get("value", []):
        pool = queue.get("pool") if isinstance(queue, dict) else None
        if isinstance(queue, dict) and isinstance(queue.get("name"), str) and type(queue.get("id")) is int:
            items.append(
                {
                    "name": queue["name"],
                    "id": queue["id"],
                    "hosted": bool(pool.get("isHosted")) if isinstance(pool, dict) else False,
                }
            )
    items.sort(key=lambda item: item["name"].casefold())
    return {"items": items[:DISCOVERY_LIMIT]}


def _validate_workload(body: AzureWorkload) -> None:
    if body.test.casefold() == "all" or ".." in body.test or ".." in body.ref or body.ref.endswith("/"):
        raise HTTPException(422, "Select one committed test folder and a valid branch.")


def _workload_mapping(project_id: str, plan_id: str, body: AzureWorkload) -> dict:
    with get_session() as session:
        plan = session.get(PlanRow, plan_id)
        publisher = session.get(CiPublisherRow, body.publisher)
        if not plan or plan.project_id != project_id or not publisher or publisher.project_id != project_id:
            raise HTTPException(404, "Test or publisher not found.")
        mapping = json.loads(publisher.configuration_json)
        if mapping["plan_id"] != plan_id or mapping["provider"] != "azure":
            raise HTTPException(409, "Choose an Azure result publisher for this test.")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", mapping["environment"]) or ".." in mapping["environment"]:
        raise HTTPException(422, "The publisher environment must match a committed environment filename.")
    return mapping


@router.post(PATH + "/{plan_id}/recheck", **doc("POST", PATH + "/{plan_id}/recheck"))
def recheck_azure_files(project_id: str, plan_id: str, body: AzureFileCheck):
    _validate_workload(body)
    connection = _saved(project_id)
    token = _token(connection)
    mapping = _workload_mapping(project_id, plan_id, body)
    definition = _call(connection, token, "GET", f"/{body.pipeline}", area="/_apis/build/definitions")
    if definition.get("id") != body.pipeline:
        raise HTTPException(409, "Verify the selected pipeline in Azure.")
    repository = definition.get("repository") or {}
    repo_id = repository.get("id")
    if repository.get("type") != "TfsGit" or not isinstance(repo_id, str) or not re.fullmatch(r"[\w-]{1,64}", repo_id):
        raise HTTPException(
            409, "This pipeline uses a repository outside Azure Repos. Check its files in the Git host."
        )
    pipeline_file = str((definition.get("process") or {}).get("yamlFilename") or "").lstrip("/")
    framework = re.fullmatch(r"([a-zA-Z0-9_-]+)/ci/azure-pipelines\.ya?ml", pipeline_file)
    if not framework:
        raise HTTPException(409, "Choose a pipeline that uses the Azure pipeline file exported by Save to Git.")
    area = f"/_apis/git/repositories/{repo_id}"
    ref = body.ref.removeprefix("refs/heads/")
    refs = _call(connection, token, "GET", "/refs", area=area, params={"filter": "heads/" + ref})
    commit = next(
        (entry.get("objectId") for entry in refs.get("value", []) if entry.get("name") == "refs/heads/" + ref), None
    )
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise HTTPException(
            409, "The selected branch could not be read. Check the branch and grant the Azure token Code read access."
        )
    _, expected = _expected_scripts(plan_id, body.script_id)
    if not expected:
        raise HTTPException(409, "Approve the plan to generate a script, then save it to Git.")
    script_path = f"{framework[1]}/tests/{body.test}/loadtest.js"
    paths = (pipeline_file, script_path, f"{framework[1]}/environments/{mapping['environment']}.env")
    for path in paths:
        try:
            item = _call(
                connection,
                token,
                "GET",
                "/items",
                area=area,
                params={
                    "path": "/" + path,
                    "versionDescriptor.version": commit,
                    "versionDescriptor.versionType": "commit",
                },
            )
        except UpstreamError as error:
            if error.upstream == 404:
                return {"matches": False, "detail": f"{path} is missing. Commit it, then recheck files."}
            raise
        if item.get("gitObjectType") != "blob":
            return {"matches": False, "detail": f"{path} is not a file. Check the pipeline and test folder."}
        if path == script_path and item.get("objectId") not in expected:
            audit.record_git_check(plan_id, "azure", matches=False)
            return {
                "matches": False,
                "detail": f"{path} differs from the saved script. Save to Git, then recheck files.",
            }
    audit.record_git_check(plan_id, "azure", matches=True)
    return {"matches": True, "detail": "Files match. Ready to run"}


@router.post(PATH + "/{plan_id}/dispatch", **doc("POST", PATH + "/{plan_id}/dispatch"))
def launch_azure(project_id: str, plan_id: str, body: AzureLaunch):
    from perfagent.api.external_runs import record_dispatch, update_run

    _validate_workload(body)
    if body.parts > 1 and plan_load_regions(project_id=project_id):
        raise HTTPException(409, REGION_PARTS_REFUSED)
    connection = _saved(project_id)
    token = _token(connection)
    mapping = _workload_mapping(project_id, plan_id, body)
    pipeline = _call(connection, token, "GET", f"/{body.pipeline}")
    if pipeline.get("id") != body.pipeline:
        raise HTTPException(409, "Verify the selected pipeline in Azure.")
    config = {
        "provider": "Azure Pipelines",
        "repository": _base(connection),
        "workflow": str(body.pipeline),
        "runner": body.pool,
        "environment": mapping["environment"],
        "target": mapping["target"],
        "ref": body.ref,
        "test": body.test,
        "pipeline_url": _base(connection) + "/_build",
        **({"parts": body.parts} if body.parts > 1 else {}),
    }
    tracking_id = record_dispatch(plan_id, config, "")
    try:
        run = _call(
            connection,
            token,
            "POST",
            f"/{body.pipeline}/runs",
            {
                "resources": {"repositories": {"self": {"refName": "refs/heads/" + body.ref}}},
                "templateParameters": {
                    "test": body.test,
                    "environment": mapping["environment"],
                    "agentPool": body.pool,
                    # Sent only when split, so pipelines exported before splitting still start.
                    **({"parts": str(body.parts)} if body.parts > 1 else {}),
                },
            },
        )
        if type(run.get("id")) is not int or run["id"] <= 0:
            raise HTTPException(502, "Azure accepted the request without a run ID. Check the pipeline.")
    except HTTPException:
        update_run(
            tracking_id, phase="dispatch_error", detail="Check Azure Pipelines before starting this workload again."
        )
        raise
    config["pipeline_url"] = _base(connection) + "/_build/results?buildId=" + str(run["id"])
    update_run(tracking_id, provider_run=str(run["id"]), configuration=config, phase="queued", next_check=time.time())
    return {"tracking_id": tracking_id, "url": config["pipeline_url"]}


async def reconcile_azure(job):
    connection = await asyncio.to_thread(_saved, job["project_id"])
    if not connection or _base(connection).casefold() != job["configuration"]["repository"].casefold():
        raise HTTPException(409, "Restore the Azure project connection to follow this job.")
    config = job["configuration"]
    data = await asyncio.to_thread(
        _call, connection, _token(connection), "GET", f"/{config['workflow']}/runs/{job['run_id']}"
    )
    if data.get("state") != "completed":
        return {"phase": "in_progress", "next_check": time.time() + 8, "failures": 0}
    pipeline_url = azure_urls.run_key(config["pipeline_url"]) or config["pipeline_url"]
    run_key = json.dumps([job["project_id"], job["plan_id"], {"pipeline_url": pipeline_url}], sort_keys=True)
    report_id = hashlib.sha256(run_key.encode()).hexdigest()[:32]
    with get_session() as session:
        report = session.get(RunResultRow, report_id)
        if report and report.plan_id == job["plan_id"]:
            if data.get("result") in {"canceled", "cancelled"}:
                correct_interrupted_ci_row(report, data["result"])
                session.commit()
            return {
                "phase": "report_ready",
                "next_check": None,
                "failures": 0,
                "report_id": report_id,
                "conclusion": data.get("result"),
                "detail": "",
            }
    failures = job["failures"] + 1
    return {
        "phase": "import_failed" if failures >= 12 else "importing",
        "failures": failures,
        "conclusion": data.get("result"),
        "next_check": None if failures >= 12 else time.time() + 10,
        "detail": "Waiting for the Azure result publisher to send this run's k6 summary.",
    }
