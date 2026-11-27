"""Project-scoped Azure pipeline connections, dispatch and published-report lookup."""

import asyncio
import hashlib
import json
import re
import time
from urllib.parse import quote

import httpx
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, SecretStr, model_validator

from perfagent.api import azure_urls
from perfagent.api.access import require_local_execution
from perfagent.api.docs import doc
from perfagent.api.github_connection import _credential_key
from perfagent.api.projects import begin_name_write
from perfagent.api.provider_errors import UpstreamError, rate_limited, retry_after
from perfagent.db import PlanRow, RunResultRow, get_session
from perfagent.db.models import CiPublisherRow, ProjectRow

router = APIRouter()
PATH = "/api/projects/{project_id}/azure-pipelines"
KEY = "azure_pipeline_connection"


class AzureConnection(BaseModel):
    url: str | None = Field(default=None, max_length=2048)
    organization: str | None = Field(default=None, pattern=r"^[A-Za-z0-9][A-Za-z0-9-]{0,49}$")
    project: str | None = Field(default=None, pattern=r"^[\w][\w .-]{0,99}$")
    token: SecretStr = Field(min_length=10, max_length=512)

    @model_validator(mode="after")
    def _locate(self):
        if self.url:
            located = azure_urls.parse_project_url(self.url)
            if not located:
                raise ValueError("Paste a URL from your Azure DevOps project, such as https://dev.azure.com/org/project.")
            self.organization, self.project = located
        if not self.organization or not self.project:
            raise ValueError("Enter the Azure DevOps project URL.")
        return self


class AzureLaunch(BaseModel):
    pipeline: int = Field(gt=0, le=2147483647)
    ref: str = Field(pattern=r"^[\w-][\w./-]{0,199}$")
    test: str = Field(pattern=r"^[\w-][\w.-]{0,119}$")
    pool: str = Field(min_length=1, max_length=120)
    publisher: str = Field(pattern=r"^[a-f0-9]{32}$")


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


def _call(connection, token, method, path, body=None):
    try:
        response = httpx.request(method, _base(connection) + "/_apis/pipelines" + path,
                                 params={"api-version": "7.1"}, auth=("", token), json=body,
                                 timeout=12, follow_redirects=False)
        response.raise_for_status()
        result = response.json()
        if not isinstance(result, dict):
            raise ValueError
        return result
    except httpx.HTTPStatusError as error:
        code = error.response.status_code
        raise UpstreamError(502, f"Azure returned HTTP {code}. Check the project, pipeline and Build permissions.",
                            upstream=429 if rate_limited(error.response) else code,
                            retry_after=retry_after(error.response)) from error
    except httpx.HTTPError as error:
        raise UpstreamError(502, "Azure Pipelines could not be reached or returned invalid data.", upstream=None) from error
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
    return [{"id": item["id"], "name": item["name"]} for item in data.get("value", [])
            if isinstance(item, dict) and type(item.get("id")) is int and isinstance(item.get("name"), str)]


@router.get(PATH, **doc("GET", PATH))
def azure_connection(project_id: str):
    connection = _saved(project_id)
    return {k: connection[k] for k in ("organization", "project", "pipelines")} if connection else {}


@router.put(PATH, **doc("PUT", PATH))
def save_connection(project_id: str, body: AzureConnection):
    _saved(project_id)
    connection = body.model_dump(exclude={"token", "url"})
    token = body.token.get_secret_value()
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


@router.post(PATH + "/{plan_id}/dispatch", **doc("POST", PATH + "/{plan_id}/dispatch"))
def launch_azure(project_id: str, plan_id: str, body: AzureLaunch):
    from perfagent.api.external_runs import record_dispatch, update_run
    if body.test.casefold() == "all" or ".." in body.test or ".." in body.ref or body.ref.endswith("/"):
        raise HTTPException(422, "Select one committed test folder and a valid branch.")
    connection = _saved(project_id)
    token = _token(connection)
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
    pipeline = _call(connection, token, "GET", f"/{body.pipeline}")
    if pipeline.get("id") != body.pipeline:
        raise HTTPException(409, "Verify the selected pipeline in Azure.")
    config = {"provider": "Azure Pipelines", "repository": _base(connection), "workflow": str(body.pipeline),
              "runner": body.pool, "environment": mapping["environment"], "target": mapping["target"],
              "ref": body.ref, "test": body.test, "pipeline_url": _base(connection) + "/_build"}
    tracking_id = record_dispatch(plan_id, config, "")
    try:
        run = _call(connection, token, "POST", f"/{body.pipeline}/runs", {
            "resources": {"repositories": {"self": {"refName": "refs/heads/" + body.ref}}},
            "templateParameters": {"test": body.test, "environment": mapping["environment"], "agentPool": body.pool},
        })
        if type(run.get("id")) is not int or run["id"] <= 0:
            raise HTTPException(502, "Azure accepted the request without a run ID. Check the pipeline.")
    except HTTPException:
        update_run(tracking_id, phase="dispatch_error", detail="Check Azure Pipelines before starting this workload again.")
        raise
    config["pipeline_url"] = _base(connection) + "/_build/results?buildId=" + str(run["id"])
    update_run(tracking_id, provider_run=str(run["id"]), configuration=config, phase="queued", next_check=time.time())
    return {"tracking_id": tracking_id, "url": config["pipeline_url"]}


async def reconcile_azure(job):
    connection = await asyncio.to_thread(_saved, job["project_id"])
    if not connection or _base(connection).casefold() != job["configuration"]["repository"].casefold():
        raise HTTPException(409, "Restore the Azure project connection to follow this job.")
    config = job["configuration"]
    data = await asyncio.to_thread(_call, connection, _token(connection), "GET",
                                   f"/{config['workflow']}/runs/{job['run_id']}")
    if data.get("state") != "completed":
        return {"phase": "in_progress", "next_check": time.time() + 8, "failures": 0}
    pipeline_url = azure_urls.run_key(config["pipeline_url"]) or config["pipeline_url"]
    run_key = json.dumps([job["project_id"], job["plan_id"], {"pipeline_url": pipeline_url}], sort_keys=True)
    report_id = hashlib.sha256(run_key.encode()).hexdigest()[:32]
    with get_session() as session:
        report = session.get(RunResultRow, report_id)
        if report and report.plan_id == job["plan_id"]:
            return {"phase": "report_ready", "next_check": None, "failures": 0, "report_id": report_id, "conclusion": data.get("result"), "detail": ""}
    failures = job["failures"] + 1
    return {"phase": "import_failed" if failures >= 12 else "importing", "failures": failures,
            "conclusion": data.get("result"), "next_check": None if failures >= 12 else time.time() + 10,
            "detail": "Waiting for the Azure result publisher to send this run's k6 summary."}
