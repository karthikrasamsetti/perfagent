"""Project organization; admin aggregates require a server-configured token."""

import hashlib
import json
import re
import secrets
import time
from typing import Literal
from urllib.parse import parse_qsl, urlsplit

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, Field, JsonValue, ValidationError, field_validator, model_validator
from sqlalchemy import case, func, or_, select, text
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from perfagent import fastjson
from perfagent.analyzer.ci_evidence import CiEvidence, Sample
from perfagent.analyzer.ci_summary import ci_report_narrative, parse_ci_summary
from perfagent.analyzer.diagnostics import region_findings
from perfagent.api import azure_urls
from perfagent.api.docs import doc
from perfagent.api.project_access import project_grants
from perfagent.config import get_settings
from perfagent.contracts.load_model import BypassHeader, LoadModel, LoadProfile, Threshold
from perfagent.contracts.secret_refs import (
    KEPT_CLIENT_SECRET,
    PlainClientSecret,
    hide_client_secrets,
    is_plain_client_secret,
)
from perfagent.db import PlanRow, RunResultRow, get_session
from perfagent.db.models import CiPublisherRow, ExternalRunRow, ProjectRow, WorkloadRow, WorkspaceDraftRow
from perfagent.gitexport import ALL_CI, slugify
from perfagent.gitexport.publisher import normalise_repo_url
from perfagent.gitexport.regions import parse_regions, require_runners
from perfagent.importers.results import TOOL_NAMES, ResultFileError, convert_result_file
from perfagent.providers import build_provider

router = APIRouter()


class ProjectBody(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)
    target_url: str = ""
    environment: str = "staging"
    default_runner: Literal["local", "github"] = "local"
    repo_url: str = ""
    branch: str = "main"
    framework_name: str = ""
    ci: list[str] = Field(default_factory=lambda: ["jenkins"])
    # F3: load from several regions in CI. Checked strictly: the values are written into CI files.
    load_regions: list[dict] = Field(default_factory=list, max_length=5)
    # F6: the bypass header new tests start with. Names only; the value stays in .env.
    bot_bypass: BypassHeader | None = None

    @model_validator(mode="after")
    def valid_regions(self):
        regions = parse_regions(self.load_regions)
        require_runners(regions, self.ci)
        self.load_regions = [region.model_dump(exclude_defaults=False) for region in regions]
        return self

    @field_validator("ci")
    @classmethod
    def known_ci(cls, values):
        if set(values) - set(ALL_CI):
            raise ValueError("Unknown CI option")
        return list(dict.fromkeys(values))

    @field_validator("name")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("Project name is required")
        return value.strip()

    @field_validator("target_url")
    @classmethod
    def valid_target(cls, value):
        if value and (urlsplit(value).scheme not in ("http", "https") or not urlsplit(value).hostname):
            raise ValueError("Use a full HTTP or HTTPS target URL")
        if value and (urlsplit(value).username or urlsplit(value).password):
            raise ValueError("Keep credentials out of project target URLs")
        return value

    @field_validator("repo_url")
    @classmethod
    def credential_free_repo(cls, value):
        if "://" in value and (urlsplit(value).username or urlsplit(value).password):
            raise ValueError("Keep credentials out of repository URLs")
        return value


def _settings(body: ProjectBody) -> dict:
    """Saved project settings. No regions means no key, so older projects read back unchanged."""
    settings = body.model_dump(exclude={"name", "description"})
    if not settings["load_regions"]:
        del settings["load_regions"]
    if settings["bot_bypass"] is None:
        del settings["bot_bypass"]
    return settings


class WorkspaceDraft(BaseModel):
    payload: dict[str, JsonValue]


def _draft_key(session, project_id: str, stage: str, plan_id: str | None, *, lock: bool = False) -> str:
    if session.get(ProjectRow, project_id, with_for_update=lock) is None:
        raise HTTPException(404, "Project not found")
    if stage == "describe" and plan_id is None:
        return stage
    plan = session.get(PlanRow, plan_id) if plan_id and len(plan_id) <= 32 else None
    if stage not in ("review", "quick") or plan is None or plan.project_id != project_id:
        raise HTTPException(404, "Draft test not found")
    return f"{stage}:{plan_id}"


@router.get("/api/projects/{project_id}/drafts/{stage}", **doc("GET", "/api/projects/{project_id}/drafts/{stage}"))
def get_workspace_draft(
    project_id: str, stage: Literal["describe", "review", "quick"], response: Response, plan_id: str | None = None
):
    response.headers["Cache-Control"] = "no-store"
    with get_session() as session:
        key = _draft_key(session, project_id, stage, plan_id)
        row = session.get(WorkspaceDraftRow, (project_id, key))
        # A plain OAuth client secret never leaves the server (B-4): the marker stands in for it.
        return {"draft": hide_client_secrets(json.loads(row.payload_json)) if row else None}


def saved_client_secret(session, plan_id: str | None):
    """The OAuth client secret the saved plan holds now, or None."""
    plan = session.get(PlanRow, plan_id) if plan_id and len(plan_id) <= 32 else None
    if plan is None:
        return None
    try:
        auth = json.loads(plan.load_model_json).get("auth")
    except (ValueError, AttributeError):
        return None
    secret = auth.get("client_secret") if isinstance(auth, dict) else None
    return secret if isinstance(secret, str) else None


def keep_client_secrets(value, saved):
    """Draft JSON with the saved plan's plain client secret replaced by the marker (B-4).

    Raises ``PlainClientSecret`` for any other plain value: a new secret goes in the secret store."""
    if isinstance(value, dict):
        out = {key: keep_client_secrets(item, saved) for key, item in value.items()}
        auth = out.get("auth")
        secret = auth.get("client_secret") if isinstance(auth, dict) else None
        if is_plain_client_secret(secret):
            if secret != saved:
                raise PlainClientSecret()
            out["auth"] = {**auth, "client_secret": KEPT_CLIENT_SECRET}
        return out
    if isinstance(value, list):
        return [keep_client_secrets(item, saved) for item in value]
    return value


@router.put("/api/projects/{project_id}/drafts/{stage}", **doc("PUT", "/api/projects/{project_id}/drafts/{stage}"))
def save_workspace_draft(
    project_id: str, stage: Literal["describe", "review", "quick"], body: WorkspaceDraft, plan_id: str | None = None
):
    payload = json.dumps(body.payload, separators=(",", ":"))
    if len(payload.encode()) > 256_000:
        raise HTTPException(413, "Draft exceeds the 256 KB size limit.")
    still_to_fix = ""
    if stage == "review":
        try:
            LoadModel.model_validate(body.payload.get("model"))
        except ValidationError as error:
            first = error.errors(include_input=False)[0]
            message = review_field_message(first)
            # A draft keeps unfinished work, but never a secret typed where a hidden value belongs.
            if _SECRET_PROBLEM.search(str(first.get("msg", ""))):
                raise HTTPException(422, message) from None
            still_to_fix = message
    with get_session() as session:
        begin_name_write(session)
        key = _draft_key(session, project_id, stage, plan_id, lock=True)
        try:
            kept = keep_client_secrets(body.payload, saved_client_secret(session, plan_id))
        except PlainClientSecret as error:
            raise HTTPException(422, str(error)) from None
        payload = json.dumps(kept, separators=(",", ":"))
        row = session.get(WorkspaceDraftRow, (project_id, key))
        if row is None:
            session.add(WorkspaceDraftRow(project_id=project_id, draft_key=key, payload_json=payload))
        else:
            row.payload_json = payload
        session.commit()
    return {"saved": True, **({"still_to_fix": still_to_fix} if still_to_fix else {})}


_SECRET_PROBLEM = re.compile(r"PERF_FILL|plain text|never|secret|password|so it is not stored", re.I)


def _where(loc: tuple) -> str:
    """("browser", "journeys", 0, "steps", 1, ...) -> "Browser journey 1, step 2"."""
    parts = list(loc)
    words: list[str] = []
    for index, part in enumerate(parts):
        nxt = parts[index + 1] if index + 1 < len(parts) else None
        if not isinstance(nxt, int):
            continue
        if part == "journeys":
            words.append(f"Browser journey {nxt + 1}")
        elif part == "scenarios":
            words.append(f"Journey {nxt + 1}")
        elif part == "steps":
            words.append(f"step {nxt + 1}")
        elif part == "thresholds":
            words.append(f"Pass rule {nxt + 1}")
        elif part == "pages":
            words.append(f"Page {nxt + 1}")
    if not words:
        field = next((p for p in reversed(parts) if isinstance(p, str) and not p.startswith(("function-", "<"))), "")
        return field.replace("_", " ").capitalize() if field else "The plan"
    return ", ".join(words)


def review_field_message(error: dict) -> str:
    """One validation error as "Where: what to do." in plain words."""
    message = str(error.get("msg", "")).removeprefix("Value error, ").strip()
    if message and not message.endswith((".", "?", "!")):
        message += "."
    return f"{_where(tuple(error.get('loc') or ()))}: {message}"


def _report_url(value: str) -> str:
    value = value.strip()
    try:
        url = urlsplit(value)
        if (
            url.scheme not in {"http", "https"}
            or not url.hostname
            or url.username
            or url.password
            or url.fragment
            or any(
                key.lower() not in {"buildid", "runid", "jobid", "pipelineid"}
                for key, _ in parse_qsl(url.query, keep_blank_values=True)
            )
        ):
            raise ValueError
    except ValueError as error:
        raise HTTPException(
            422, "Use an HTTP or HTTPS URL without credentials. Only CI run identifiers are allowed in the query."
        ) from error
    return value


def actor(request: Request) -> str:
    """Who to name in Activity: the signed-in person when hosted, else "local"."""
    principal = getattr(request.state, "principal", None)
    return principal.subject if principal is not None else "local"


def audit_saved_result(result: dict, action: str, summary: str, *, target: str = "", who: str = "local") -> None:
    """Log a newly saved imported or published result; a reused one was logged the first time."""
    from perfagent import audit

    if not result.get("reused"):
        audit.record(action, entity="run", entity_id=result["run_id"], target=target, summary=summary, actor=who)


@router.post("/api/projects/{project_id}/ci-results", **doc("POST", "/api/projects/{project_id}/ci-results"))
async def import_ci_result(
    project_id: str,
    request: Request,
    file: UploadFile = File(...),
    plan_id: str = Form(max_length=32),
    target: str = Form(max_length=500),
    environment: str = Form(max_length=100),
    release: str = Form(max_length=100),
    pipeline_url: str = Form(default="", max_length=2048),
):
    result = await _import_ci_result(project_id, file, plan_id, target, environment, release, pipeline_url)
    summary = f"Imported a result for {release.strip()} in {environment.strip()}"
    audit_saved_result(result, "result.imported", summary, target=target.strip(), who=actor(request))
    return result


def mark_ci_interrupted(report, conclusion):
    """Keep observed checks while withholding a full-workload verdict."""
    report["status"] = "stopped"
    report["execution"]["provider_conclusion"] = conclusion
    report["verdict"]["overall_passed"] = None
    report.pop("ci_analysis", None)
    report["narrative"] = ci_report_narrative(
        report["snapshot"], report["verdict"], status=report.get("status", "finished")
    )


def correct_interrupted_ci_row(row, conclusion):
    payload = fastjson.loads(row.report_json)
    if payload.get("status") == "stopped" and row.verdict == "inconclusive":
        return
    mark_ci_interrupted(payload, conclusion)
    row.report_json = json.dumps(payload, allow_nan=False)
    row.verdict = "inconclusive"


def _invalid_summary(error):
    detail = (
        str(error)
        if type(error) is ValueError and str(error).startswith(("Expected", "Missing", "Unexpected"))
        else "Invalid k6 JSON summary."
    )
    return HTTPException(422, detail)


async def _read_ci_artifact(file) -> bytes:
    limit = 2 * 1024 * 1024
    try:
        raw = await file.read(limit + 1)
    finally:
        await file.close()
    if len(raw) > limit:
        raise HTTPException(413, "The k6 summary exceeds 2 MB.")
    return raw


RESULT_FILE_LIMIT = 50 * 1024 * 1024


async def _read_result_file(file, thresholds=None) -> tuple[bytes, str]:
    """A k6 summary as it is, or a JMeter, Gatling or Locust result converted to one."""
    try:
        raw = await file.read(RESULT_FILE_LIMIT + 1)
        name = file.filename or ""
    finally:
        await file.close()
    if len(raw) > RESULT_FILE_LIMIT:
        raise HTTPException(413, "The result file exceeds 50 MB.")
    try:
        converted, tool = await run_in_threadpool(convert_result_file, raw, name, thresholds)
    except ResultFileError as error:
        raise HTTPException(422, str(error)) from error
    if tool == "k6" and len(converted) > 2 * 1024 * 1024:
        raise HTTPException(413, "The k6 summary exceeds 2 MB.")
    return converted, tool


def _tool_details(tool: str) -> dict:
    """Execution fields that say which tool produced an imported result."""
    if tool == "k6":
        return {}
    return {"imported_tool": TOOL_NAMES[tool]}


REGION_PARTS_REFUSED = "This project loads from regions; set machines per region in Project settings."


def plan_load_regions(plan_id: str | None = None, project_id: str | None = None) -> list[dict]:
    """The load regions saved on a test's project (F3), or an empty list."""
    with get_session() as session:
        if project_id is None and plan_id:
            plan = session.get(PlanRow, plan_id)
            project_id = plan.project_id if plan is not None else None
        project = session.get(ProjectRow, project_id) if project_id else None
        return json.loads(project.settings_json).get("load_regions") or [] if project is not None else []


def _evidence_details(evidence: dict) -> dict:
    """Execution fields taken from the collector's evidence, including a split run's parts."""
    details = {
        "ci_evidence_version": 1,
        "sampled_percentiles": evidence["sampled_percentiles"],
        "omitted_labels": evidence["omitted_labels"],
    }
    if evidence.get("parts"):
        details["parts"] = evidence["parts"]
    if evidence.get("missing_parts"):
        details["missing_parts"] = evidence["missing_parts"]
    if evidence.get("stopped_reason"):
        details["stopped_reason"] = evidence["stopped_reason"]
    if evidence.get("regions"):
        details["regions"] = [region["name"] for region in evidence["regions"]]
    elif evidence.get("region"):
        details["regions"] = [evidence["region"]]
    return details


def _region_diagnostics(snapshot: dict) -> dict | None:
    """Findings about the load regions of an imported run, or None when there is nothing to say."""
    findings = region_findings(snapshot)
    return {"findings": [vars(finding) for finding in findings]} if findings else None


def _parse_ci_artifact(raw: bytes):
    """Parse a k6 summary and its optional bounded PerfAgent evidence."""
    try:
        snapshot, verdict, metrics = parse_ci_summary(raw)
        supplied = json.loads(raw).get("perfagent_evidence")
        if isinstance(supplied, dict) and "histograms" in supplied:
            # collect_k6 keeps histograms only in one machine's part of a split run (S3).
            raise ValueError(
                "Unexpected file: this is one machine's part of a test split over several machines. "
                "Import the merged perf-results-<framework> artifact (made by scripts/merge_k6.py) instead."
            )
        evidence = CiEvidence.model_validate(supplied).model_dump() if supplied is not None else None
        if evidence:
            if sum(item["requests"] for item in evidence["per_endpoint"]) > snapshot["requests"]:
                raise ValueError("Unexpected CI evidence request total.")
            snapshot.update(
                per_endpoint=evidence["per_endpoint"],
                checks=evidence["checks"],
                journey_buckets=evidence["journey_buckets"],
                failed_checks_by_scope=evidence["failed_checks_by_scope"],
                checks_by_scope=evidence["checks_by_scope"],
            )
            if evidence.get("regions"):
                snapshot["per_region"] = evidence["regions"]
            elif evidence.get("region"):
                snapshot["load_region"] = evidence["region"]
            if evidence.get("start_spread_s") is not None:
                snapshot["start_spread_s"] = evidence["start_spread_s"]
    except (ValueError, TypeError, OverflowError, RecursionError) as error:
        raise _invalid_summary(error) from error
    return snapshot, verdict, metrics, evidence


def _ci_run_id(scope: list, pipeline_url: str, metrics) -> str:
    """Stable run ID: the same pipeline run (or identical metrics) in the same scope is one run."""
    try:
        fingerprint = json.dumps(
            [
                *scope,
                {"pipeline_url": azure_urls.run_key(pipeline_url) or pipeline_url}
                if pipeline_url
                else {"metrics": metrics},
            ],
            sort_keys=True,
            allow_nan=False,
        )
    except (ValueError, TypeError, OverflowError, RecursionError) as error:
        raise _invalid_summary(error) from error
    return hashlib.sha256(fingerprint.encode()).hexdigest()[:32]


async def _import_ci_result(
    project_id,
    file,
    plan_id,
    target,
    environment,
    release,
    pipeline_url,
    *,
    workload=None,
    interrupted=None,
    k6_only=False,
    tier="",
):
    target = _report_url(target)
    pipeline_url = _report_url(pipeline_url) if pipeline_url.strip() else ""
    environment, release = environment.strip(), release.strip()
    if not environment or not release:
        raise HTTPException(422, "Enter the environment and release for this run.")
    if not k6_only:
        with get_session() as session:
            plan = session.get(PlanRow, plan_id)
            if plan is None or plan.project_id != project_id:
                raise HTTPException(404, "Test not found in this project.")
            rules = json.loads(plan.load_model_json).get("thresholds") or []
        raw, tool = await _read_result_file(file, rules)
    else:
        raw, tool = await _read_ci_artifact(file), "k6"
    snapshot, verdict, metrics, evidence = _parse_ci_artifact(raw)
    run_id = _ci_run_id([project_id, plan_id], pipeline_url, metrics)
    with get_session() as session:
        plan = session.get(PlanRow, plan_id)
        if plan is None or plan.project_id != project_id:
            raise HTTPException(404, "Test not found in this project.")
        existing = session.get(RunResultRow, run_id)
        if existing is not None:
            if interrupted:
                correct_interrupted_ci_row(existing, interrupted)
                session.commit()
            return {"run_id": run_id, "reused": True}
        model = LoadModel.model_validate_json(plan.load_model_json)
        execution = {
            "test_name": model.test_name,
            "mode": "external",
            "environment": environment,
            "release_label": release,
            "source": "ci_summary",
            "pipeline_url": pipeline_url,
            **_tool_details(tool),
        }
        if tier and tier != "load":
            execution["tier"] = tier  # a smoke tier is never a release's full-load evidence
        if tool != "k6":
            execution["script_name"] = f"Not recorded ({TOOL_NAMES[tool]} result)"
        if evidence:
            execution.update(_evidence_details(evidence))
        if workload:
            execution.update(
                workload_version="github:" + workload["version"], commit=workload["commit"], script_name="loadtest.js"
            )
            # The verified generated workload ran, so its planned stages describe the timeline.
            from perfagent.api.run_inputs import planned_stages

            execution.update(test_intent=model.test_intent, planned_stages=planned_stages(model))
        payload = {
            "run_id": run_id,
            "plan_id": plan_id,
            "target": target,
            "tool": tool,
            "status": "finished",
            "execution": execution,
            "snapshot": snapshot,
            "samples": evidence["samples"] if evidence else [],
            "verdict": verdict,
            "narrative": ci_report_narrative(snapshot, verdict),
        }
        if diagnostics := _region_diagnostics(snapshot):
            payload["diagnostics"] = diagnostics
        if interrupted:
            mark_ci_interrupted(payload, interrupted)
        outcome = {True: "pass", False: "fail", None: "inconclusive"}[verdict["overall_passed"]]
        latency = snapshot["latency"]
        session.add(
            RunResultRow(
                id=run_id,
                plan_id=plan_id,
                target_base_url=target,
                goal=plan.goal,
                verdict=outcome,
                requests=snapshot["requests"],
                rps=snapshot["rps"],
                error_rate=snapshot["error_rate"],
                p95_ms=latency["p95_ms"],
                p99_ms=latency["p99_ms"] or 0,
                avg_ms=latency["avg_ms"] or 0,
                report_json=json.dumps(payload, allow_nan=False),
            )
        )
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            existing = session.get(RunResultRow, run_id)
            if existing is None:
                raise
            if interrupted:
                correct_interrupted_ci_row(existing, interrupted)
                session.commit()
            return {"run_id": run_id, "reused": True}
    from perfagent.api.schedules import notify_release_breach

    await run_in_threadpool(notify_release_breach, run_id)
    return {"run_id": run_id, "reused": False}


IMPORTED_RESULT_KEY = "ci-result:"
IMPORTED_RESULT_GOAL = "Imported k6 result (no PerfAgent plan)"
DEFAULT_IMPORTED_NAME = "Imported k6 result"


def is_imported_result_plan(plan) -> bool:
    """A test created only to hold an imported k6 artifact; it has no approved request plan."""
    return bool(plan.source_key and plan.source_key.startswith(IMPORTED_RESULT_KEY))


def _imported_test_name(session, project_id, requested, tool_name="k6"):
    if requested:
        check_test_name(session, project_id, requested)
        return requested
    session.query(ProjectRow).filter_by(id=project_id).with_for_update().one()
    taken = {
        (json.loads(row.load_model_json).get("test_name") or row.goal or "").strip().casefold()
        for row in session.query(PlanRow).filter_by(project_id=project_id)
    }
    base = DEFAULT_IMPORTED_NAME if tool_name == "k6" else f"Imported {tool_name} result"
    name, number = base, 2
    while name.casefold() in taken:
        name, number = f"{base} {number}", number + 1
    return name


@router.post(
    "/api/projects/{project_id}/imported-results", **doc("POST", "/api/projects/{project_id}/imported-results")
)
async def import_k6_result_artifact(
    project_id: str,
    request: Request,
    file: UploadFile = File(...),
    test_name: str = Form(default="", max_length=120),
    target: str = Form(max_length=500),
    environment: str = Form(max_length=100),
    release: str = Form(max_length=100),
    pipeline_url: str = Form(default="", max_length=2048),
):
    """Report on a k6 result artifact alone: no plan is reconstructed and no traffic is sent.

    A saved test is created to hold the result. It records no request plan, workload or approved
    requirements, so the report shows only what k6 measured and the script's own thresholds.
    """
    target = _report_url(target)
    pipeline_url = _report_url(pipeline_url) if pipeline_url.strip() else ""
    environment, release, test_name = environment.strip(), release.strip(), test_name.strip()
    if not environment or not release:
        raise HTTPException(422, "Enter the environment and release for this run.")
    raw, tool = await _read_result_file(file)
    snapshot, verdict, metrics, evidence = _parse_ci_artifact(raw)
    run_id = _ci_run_id([project_id, "artifact"], pipeline_url, metrics)
    tool_name = TOOL_NAMES[tool]

    def reused(session):
        row = session.get(RunResultRow, run_id)
        return {"run_id": run_id, "plan_id": row.plan_id, "reused": True} if row is not None else None

    with get_session() as session:
        begin_name_write(session)
        if session.get(ProjectRow, project_id) is None:
            raise HTTPException(404, "Project not found")
        if existing := reused(session):
            return existing
        name = _imported_test_name(session, project_id, test_name, tool_name)
        labels = [item["name"] for item in evidence["per_endpoint"]] if evidence else []
        model = LoadModel.model_validate(
            {
                "target_base_url": target,
                "test_name": name,
                # Placeholder only: the artifact does not describe the requests, so none are claimed.
                "scenarios": [
                    {"name": "imported result", "steps": [{"name": "Imported result (no request plan)", "path": "/"}]}
                ],
                "load_profile": {"stages": [{"duration_seconds": 1, "target_users": 1}]},
                "thresholds": [],
            }
        )
        plan = PlanRow(
            project_id=project_id,
            source_key=IMPORTED_RESULT_KEY + run_id,
            target_base_url=target,
            goal=IMPORTED_RESULT_GOAL if tool == "k6" else f"Imported {tool_name} result (no PerfAgent plan)",
            load_model_json=model.model_dump_json(),
        )
        session.add(plan)
        session.flush()
        execution = {
            "test_name": name,
            "mode": "external",
            "environment": environment,
            "release_label": release,
            "source": "ci_summary",
            "pipeline_url": pipeline_url,
            "artifact_only": True,
            "generated": False,
            "script_name": f"Not recorded ({tool_name} result imported without its script)",
            "endpoint_summary": (
                f"{len(labels)} request label{'s' if len(labels) != 1 else ''} reported by {tool_name}"
                if labels
                else f"Not recorded in the {tool_name} result"
            ),
            **_tool_details(tool),
        }
        if evidence:
            execution.update(_evidence_details(evidence))
        payload = {
            "run_id": run_id,
            "plan_id": plan.id,
            "target": target,
            "tool": tool,
            "status": "finished",
            "execution": execution,
            "snapshot": snapshot,
            "samples": evidence["samples"] if evidence else [],
            "verdict": verdict,
            "narrative": ci_report_narrative(snapshot, verdict),
        }
        if diagnostics := _region_diagnostics(snapshot):
            payload["diagnostics"] = diagnostics
        latency = snapshot["latency"]
        session.add(
            RunResultRow(
                id=run_id,
                plan_id=plan.id,
                target_base_url=target,
                goal=plan.goal,
                verdict={True: "pass", False: "fail", None: "inconclusive"}[verdict["overall_passed"]],
                requests=snapshot["requests"],
                rps=snapshot["rps"],
                error_rate=snapshot["error_rate"],
                p95_ms=latency["p95_ms"],
                p99_ms=latency["p99_ms"] or 0,
                avg_ms=latency["avg_ms"] or 0,
                report_json=json.dumps(payload, allow_nan=False),
            )
        )
        plan_id = plan.id
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            if existing := reused(session):
                return existing
            raise
    result = {"run_id": run_id, "plan_id": plan_id, "reused": False}
    summary = f"Imported a {tool_name} result for {release} in {environment}"
    audit_saved_result(result, "result.imported", summary, target=target, who=actor(request))
    return result


@router.post("/api/runs/{run_id}/ci-analysis", **doc("POST", "/api/runs/{run_id}/ci-analysis"))
def analyze_ci_report(run_id: str):
    with get_session() as session:
        row = session.get(RunResultRow, run_id)
        report = fastjson.loads(row.report_json) if row and row.report_json else {}
        if report.get("execution", {}).get("source") != "ci_summary":
            raise HTTPException(404, "Imported CI report not found.")
        from perfagent.api.release_policies import release_readiness

        decision = release_readiness(session, row, report)
        if report.get("ci_analysis"):
            return {"narrative": report["narrative"]}
    try:
        provider = build_provider()
    except ValueError as error:
        raise HTTPException(409, "Configure an AI provider to generate report analysis.") from error
    try:
        narrative = ci_report_narrative(
            report["snapshot"], report["verdict"], provider, decision=decision, status=report.get("status", "finished")
        )
    except Exception as error:
        raise HTTPException(502, "The AI provider could not generate an analysis. Try again.") from error
    with get_session() as session:
        row = session.get(RunResultRow, run_id, with_for_update=True)
        if row is None:
            raise HTTPException(404, "Imported CI report not found.")
        saved = fastjson.loads(row.report_json)
        if saved.get("status") != report.get("status"):
            raise HTTPException(409, "Run status changed. Generate analysis for the updated report.")
        saved.update(narrative=narrative, ci_analysis=True)
        row.report_json = json.dumps(saved, allow_nan=False)
        session.commit()
    return {"narrative": narrative}


class CiPublisherBody(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    provider: Literal["azure", "github", "gitlab", "jenkins", "custom"]
    plan_id: str = Field(min_length=1, max_length=32)
    target: str = Field(min_length=1, max_length=500)
    environment: str = Field(min_length=1, max_length=100)


def _publisher(row):
    return {"id": row.id, **json.loads(row.configuration_json), "last_run_id": row.last_run_id}


@router.get("/api/projects/{project_id}/ci-publishers", **doc("GET", "/api/projects/{project_id}/ci-publishers"))
def list_ci_publishers(project_id: str):
    with get_session() as session:
        require_project(session, project_id)
        return {
            "publishers": [
                _publisher(row)
                for row in session.query(CiPublisherRow).filter_by(project_id=project_id).order_by(CiPublisherRow.id)
            ]
        }


@router.get("/api/projects/{project_id}/load-addresses", **doc("GET", "/api/projects/{project_id}/load-addresses"))
def project_load_addresses(project_id: str, lookup: bool = False):
    """Addresses the client can allow-list (F6). lookup=true makes one request to the echo service."""
    from perfagent.api import access
    from perfagent.config import get_settings
    from perfagent.runner.load_addresses import load_addresses

    with get_session() as session:
        require_project(session, project_id)
    return load_addresses(
        hosted=access.managed_execution_blocked(),
        configured=get_settings().perfagent_egress_addresses,
        lookup=lookup,
    )


@router.post("/api/projects/{project_id}/ci-publishers", **doc("POST", "/api/projects/{project_id}/ci-publishers"))
def create_ci_publisher(project_id: str, body: CiPublisherBody, response: Response, request: Request):
    configuration = body.model_dump()
    configuration.update(name=body.name.strip(), environment=body.environment.strip(), target=_report_url(body.target))
    if not configuration["name"] or not configuration["environment"]:
        raise HTTPException(422, "Enter a connection name and environment.")
    token = secrets.token_urlsafe(32)
    with get_session() as session:
        plan = session.get(PlanRow, body.plan_id)
        if plan is None or plan.project_id != project_id:
            raise HTTPException(404, "Test not found in this project.")
        row = CiPublisherRow(
            project_id=project_id,
            token_hash=hashlib.sha256(token.encode()).hexdigest(),
            configuration_json=json.dumps(configuration),
        )
        session.add(row)
        session.flush()
        result = _publisher(row)
        session.commit()
    _audit_publisher("ci_publisher.created", project_id, result["id"], configuration, request)
    response.headers["Cache-Control"] = "no-store"
    return {**result, "token": token}


def _audit_publisher(action: str, project_id: str, publisher_id: str, configuration: dict, request: Request) -> None:
    """Who issued or revoked a CI write credential. Names only, never the token.

    Filed under the project, so people limited to other projects never see it.
    """
    from perfagent import audit

    verb = "Created" if action.endswith("created") else "Revoked"
    audit.record(
        action,
        entity="project",
        entity_id=project_id,
        target=publisher_id,
        summary=f"{verb} CI connection {configuration.get('name', '')} ({configuration.get('environment', '')})",
        actor=actor(request),
    )


@router.delete(
    "/api/projects/{project_id}/ci-publishers/{publisher_id}",
    **doc("DELETE", "/api/projects/{project_id}/ci-publishers/{publisher_id}"),
)
def revoke_ci_publisher(project_id: str, publisher_id: str, request: Request):
    with get_session() as session:
        row = session.get(CiPublisherRow, publisher_id)
        if row is None or row.project_id != project_id:
            raise HTTPException(404, "Publisher not found.")
        configuration = json.loads(row.configuration_json)
        session.delete(row)
        session.commit()
    _audit_publisher("ci_publisher.revoked", project_id, publisher_id, configuration, request)
    return {"revoked": True}


@router.post("/api/ci-publishers/{publisher_id}/results", **doc("POST", "/api/ci-publishers/{publisher_id}/results"))
async def publish_ci_result(
    publisher_id: str,
    file: UploadFile = File(...),
    release: str = Form(max_length=100),
    pipeline_url: str = Form(default="", max_length=2048),
    workload: str = Form(default="", max_length=4096),
    authorization: str = Header(default="", max_length=128),
):
    """Save a pipeline's k6 summary and answer with the release decision, so the pipeline can gate on it.

    ``workload`` is the ``<test>-workload.json`` the generated workflow writes. It names the
    workload that ran, so the run can be compared with an approved baseline. It is trusted as
    far as the results themselves are: both come from the holder of this publisher's token.
    """
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "A publisher token is required.")
    with get_session() as session:
        row = session.get(CiPublisherRow, publisher_id)
        digest = hashlib.sha256(token.encode()).hexdigest()
        if row is None or not secrets.compare_digest(row.token_hash, digest):
            raise HTTPException(401, "Invalid publisher token.")
        project_id, configuration = row.project_id, json.loads(row.configuration_json)
    result = await _import_ci_result(
        project_id,
        file,
        configuration["plan_id"],
        configuration["target"],
        configuration["environment"],
        release,
        pipeline_url,
        workload=_published_workload(workload),
        tier=_published_tier(workload),
    )
    with get_session() as session:
        row = session.get(CiPublisherRow, publisher_id)
        if row is not None:
            row.last_run_id = result["run_id"]
            session.commit()
    name = configuration.get("name", "")
    summary = f"CI connection {name} published {release.strip()} in {configuration['environment']}"
    audit_saved_result(result, "result.published", summary, target=configuration["target"], who=f"CI connection {name}")
    return {**result, "release": _release_gate(result["run_id"], configuration["environment"], release)}


def _published_tier(text: str) -> str:
    """The load tier (smoke or load) a pipeline's workload file names, or "" when it names none."""
    try:
        workload = json.loads(text) if text.strip() else None
    except ValueError:
        return ""
    tier = workload.get("tier") if isinstance(workload, dict) else None
    return tier.strip().lower()[:20] if isinstance(tier, str) else ""


def _published_workload(text: str) -> dict | None:
    """The workload identity a pipeline sent, when it has the shape the generated workflow writes."""
    try:
        workload = json.loads(text) if text.strip() else None
    except ValueError:
        return None
    if (
        isinstance(workload, dict)
        and workload.get("tier", "load") == "load"
        and re.fullmatch(r"[0-9a-f]{64}", str(workload.get("version", "")))
        and re.fullmatch(r"[0-9a-f]{40}", str(workload.get("commit", "")))
    ):
        return workload
    return None


def _release_gate(run_id: str, environment: str, release: str) -> dict:
    """The release decision for a saved run, with the exit code a pipeline should use."""
    from perfagent.api.release_policies import release_readiness
    from perfagent.ci.release_gate import gate_report

    with get_session() as session:
        row = session.get(RunResultRow, run_id)
        report = fastjson.loads(row.report_json)
        decision = release_readiness(session, row, report)
    exit_code = gate_report({**report, "release_readiness": decision}, environment=environment, release=release.strip())
    return {
        "status": decision["status"],
        "reason": decision["reason"],
        "rules": decision.get("rules") or [],
        "exit_code": exit_code,
    }


class TelemetryBody(BaseModel):
    pipeline_url: str = Field(max_length=512)
    test: str = Field(min_length=1, max_length=120)
    environment: str = Field(min_length=1, max_length=100)
    sample: Sample


@router.post(
    "/api/ci-publishers/{publisher_id}/telemetry", **doc("POST", "/api/ci-publishers/{publisher_id}/telemetry")
)
def publish_telemetry(publisher_id: str, body: TelemetryBody, authorization: str = Header(default="", max_length=128)):
    scheme, _, token = authorization.partition(" ")
    github = re.fullmatch(r"https://github\.com/([\w.-]+/[\w.-]+)/actions/runs/([1-9]\d{0,19})", body.pipeline_url)
    digest = hashlib.sha256(token.encode()).hexdigest()

    def authenticated(publisher):
        return (
            scheme.lower() == "bearer"
            and bool(token)
            and publisher is not None
            and secrets.compare_digest(publisher.token_hash, digest)
        )

    # Authenticate before taking the SQLite write lock so unauthenticated callers cannot hold it.
    with get_session() as session:
        if not authenticated(session.get(CiPublisherRow, publisher_id)):
            raise HTTPException(401, "Invalid publisher token.")
    with get_session() as session:
        begin_name_write(session)
        publisher = session.get(CiPublisherRow, publisher_id)
        if not authenticated(publisher):  # revoked or rotated while waiting for the lock
            raise HTTPException(401, "Invalid publisher token.")
        config = json.loads(publisher.configuration_json)
        azure = azure_urls.run_key(body.pipeline_url)
        run_number = (
            github[2]
            if github and config["provider"] == "github"
            else azure.rsplit("=", 1)[1]
            if azure and config["provider"] == "azure"
            else None
        )
        if not run_number or config["environment"] != body.environment:
            raise HTTPException(404, "No matching pipeline run for this publisher.")
        jobs = (
            session.query(ExternalRunRow)
            .filter_by(project_id=publisher.project_id, plan_id=config["plan_id"], provider_run=run_number)
            .with_for_update()
        )
        job = next(
            (
                row
                for row in jobs
                if (
                    azure_urls.run_key(row.configuration.get("pipeline_url", "")) == azure
                    if azure
                    else row.configuration.get("repository", "").casefold() == github[1].casefold()
                )
                and row.configuration.get("test") == body.test
                and row.configuration.get("target") == config["target"]
                and row.configuration.get("environment") == body.environment
            ),
            None,
        )
        if job is None:
            raise HTTPException(404, "No matching pipeline run for this publisher.")
        if job.phase not in {"queued", "in_progress", "waiting", "requested", "pending"}:
            raise HTTPException(409, "The tracked run is unavailable or already complete.")
        previous = job.latest_telemetry or {}
        now = time.time()
        if previous and (previous["t"] >= body.sample.t or now - previous["received_at"] < 1):
            return {"accepted": False}
        job.latest_telemetry = {**body.sample.model_dump(), "received_at": now}
        session.commit()
    return {"accepted": True}


# Settings the server keeps for itself: never returned by the project API, and kept when the
# project form is saved (the form never sends them). Some hold sealed credentials.
RESERVED_KEYS = frozenset(
    {
        "github_workflows",
        "github_connection",
        "azure_pipeline_connection",
        "regression_schedules",
        "git_push",
        "sample",
        "apm",  # server-metrics source; holds a sealed key (observability/project_settings.py)
        "report_branding",  # client report logo and names (api/report_branding.py); the logo is large
    }
)
# Plans of the built-in sample project (perfagent/sample_project). Their recorded runs are
# not the organization's own activity, so usage and the admin overview leave them out.
SAMPLE_KEY_PREFIX = "sample:"


def sample_plan_ids():
    return select(PlanRow.id).where(PlanRow.source_key.like(SAMPLE_KEY_PREFIX + "%"))


def project_dict(project):
    settings = json.loads(project.settings_json)
    return {
        "project_id": project.id,
        "name": project.name,
        "description": project.description,
        "created_at": project.created_at.isoformat(),
        **{key: value for key, value in settings.items() if key not in RESERVED_KEYS},
        "is_sample": "sample" in settings,
    }


def require_project(session, project_id):
    if project_id:
        project = session.get(ProjectRow, project_id)
        if project is None:
            raise HTTPException(404, "Project not found")
        return project.id
    project = session.get(ProjectRow, "legacy")
    if project is None:
        project = ProjectRow(
            id="legacy",
            name="Imported workspace",
            description="Existing and unassigned tests",
            settings_json='{"framework_name":"perfagent-tests","branch":"main"}',
        )
        session.add(project)
        session.flush()
    return project.id


def begin_name_write(session):
    if session.get_bind().dialect.name == "sqlite":
        session.execute(text("BEGIN IMMEDIATE"))


def check_test_name(session, project_id, name, *, plan_id=None):
    """Reserve a project-scoped name until the caller commits the plan."""
    key = name.strip().casefold()
    if not project_id or not key:
        return
    session.query(ProjectRow).filter_by(id=project_id).with_for_update().one()
    for row in session.query(PlanRow).filter_by(project_id=project_id):
        if row.id == plan_id:
            continue
        existing = json.loads(row.load_model_json).get("test_name") or row.goal
        if existing and existing.strip().casefold() == key:
            raise HTTPException(
                409, "A test with that name already exists in this project. Choose a different test name."
            )


def check_project_name(session, name, *, project_id=None):
    if session.get_bind().dialect.name == "postgresql":
        session.execute(text("LOCK TABLE projects IN SHARE ROW EXCLUSIVE MODE"))
    if any(
        row.id != project_id and row.name.strip().casefold() == name.casefold() for row in session.query(ProjectRow)
    ):
        raise HTTPException(409, "A project with that name already exists. Choose a different project name.")


def summary(session, project_id=None):
    query = session.query(
        func.count(RunResultRow.id),
        func.coalesce(func.sum(RunResultRow.requests), 0),
        func.coalesce(func.sum(case((RunResultRow.verdict == "pass", 1), else_=0)), 0),
    )
    query = query.join(PlanRow, RunResultRow.plan_id == PlanRow.id)
    tests = session.query(PlanRow)
    if project_id:
        query = query.filter(PlanRow.project_id == project_id)
        tests = tests.filter(PlanRow.project_id == project_id)
    else:  # the organization-wide totals count only its own work, not the sample project
        own = or_(PlanRow.source_key.is_(None), PlanRow.source_key.not_like(SAMPLE_KEY_PREFIX + "%"))
        query = query.filter(own)
        tests = tests.filter(own)
    runs, requests, passes = query.one()
    return {
        "tests": tests.count(),
        "runs": runs,
        "requests": requests,
        "pass_rate": round(passes / runs * 100, 1) if runs else None,
    }


def require_admin(x_perfagent_admin: str | None = Header(default=None)):
    configured = get_settings().admin_api_token.get_secret_value()
    if not configured or not secrets.compare_digest(configured.encode(), (x_perfagent_admin or "").encode()):
        raise HTTPException(403, "Administrator access requires the configured admin token")


@router.get("/api/projects/{project_id}/release-timeline", **doc("GET", "/api/projects/{project_id}/release-timeline"))
def release_timeline(project_id: str):
    """Each release's decision and key numbers for this project, newest first."""
    from perfagent.analyzer.release_timeline import build_timeline
    from perfagent.api.release_policies import release_readiness

    with get_session() as s:
        if s.get(ProjectRow, project_id) is None:
            raise HTTPException(404, "Project not found")
        return build_timeline(s, project_id, release_readiness)


@router.get("/api/projects", **doc("GET", "/api/projects"))
def list_projects(request: Request):
    grants = project_grants(request)
    with get_session() as s:
        projects = s.query(ProjectRow)
        if grants is not None and not getattr(grants, "whole_organization", False):
            projects = projects.filter(ProjectRow.id.in_(grants))
        rows = projects.order_by(ProjectRow.created_at.desc()).all()
        # Two grouped queries for every project at once, not two per project.
        tests = dict(s.query(PlanRow.project_id, func.count(PlanRow.id)).group_by(PlanRow.project_id).all())
        last_runs = _last_runs(s)
        return {
            "projects": [
                {**project_dict(p), "tests": tests.get(p.id, 0), "last_run": last_runs.get(p.id)} for p in rows
            ]
        }


def _last_runs(session) -> dict[str, dict]:
    """Each project's most recent saved run, for the project list: its verdict and when."""
    ranked = (
        select(
            PlanRow.project_id.label("project_id"),
            RunResultRow.verdict.label("verdict"),
            RunResultRow.created_at.label("created_at"),
            func.row_number()
            .over(
                partition_by=PlanRow.project_id,
                order_by=(RunResultRow.created_at.desc(), RunResultRow.id.desc()),
            )
            .label("rank"),
        )
        .select_from(RunResultRow)
        .join(PlanRow, PlanRow.id == RunResultRow.plan_id)
        .where(PlanRow.project_id.is_not(None))
        .subquery()
    )
    rows = session.execute(select(ranked.c.project_id, ranked.c.verdict, ranked.c.created_at).where(ranked.c.rank == 1))
    return {row.project_id: {"verdict": row.verdict or "none", "at": row.created_at.isoformat()} for row in rows}


@router.post("/api/projects", **doc("POST", "/api/projects"))
def create_project(body: ProjectBody):
    settings = _settings(body)
    try:
        settings["framework_name"] = slugify(body.framework_name or body.name, "framework name")
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    with get_session() as s:
        begin_name_write(s)
        check_project_name(s, body.name)
        row = ProjectRow(name=body.name, description=body.description, settings_json=json.dumps(settings))
        s.add(row)
        s.commit()
        return project_dict(row)


@router.put("/api/projects/{project_id}", **doc("PUT", "/api/projects/{project_id}"))
def update_project(project_id: str, body: ProjectBody):
    with get_session() as s:
        begin_name_write(s)
        require_project(s, project_id)
        row = s.get(ProjectRow, project_id, with_for_update=True, populate_existing=True)
        if row.name.casefold() != body.name.casefold():
            check_project_name(s, body.name, project_id=project_id)
        settings = _settings(body)
        existing = json.loads(row.settings_json)
        for key in RESERVED_KEYS & existing.keys():
            settings[key] = existing[key]
        # Saved push access belongs to one repository: a new repository URL forgets it.
        push = settings.get("git_push")
        if push and normalise_repo_url(push.get("repo_url")) != normalise_repo_url(body.repo_url):
            del settings["git_push"]
        try:
            settings["framework_name"] = slugify(body.framework_name or body.name, "framework name")
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
        row.name, row.description, row.settings_json = body.name, body.description, json.dumps(settings)
        s.commit()
        return project_dict(row)


@router.delete("/api/projects/{project_id}", **doc("DELETE", "/api/projects/{project_id}"))
def delete_project(project_id: str):
    """Delete a project with its tests, scripts, runs and reports. The activity log keeps its history.

    Every query is scoped to the current organization, so another organization's project is
    never found (404) and never touched."""
    from sqlalchemy import delete

    from perfagent import audit
    from perfagent.db.models import (
        ChatSessionRow,
        DataFileRow,
        IntegrationSettingsRow,
        ReleasePolicyRow,
        RunCheckpointRow,
        ScriptRow,
        ScriptSnapshotRow,
        ScriptVerificationRow,
        ShareLinkRow,
    )
    from perfagent.secret_store import store as secret_store

    with get_session() as s:
        project = s.get(ProjectRow, project_id) if project_id else None
        if project is None:
            raise HTTPException(404, "Project not found")
        name = project.name
        plan_ids = [row.id for row in s.query(PlanRow.id).filter(PlanRow.project_id == project_id)]
        script_ids = (
            [row.id for row in s.query(ScriptRow.id).filter(ScriptRow.plan_id.in_(plan_ids))] if plan_ids else []
        )
        if script_ids and s.query(RunCheckpointRow.run_id).filter(RunCheckpointRow.script_id.in_(script_ids)).first():
            raise HTTPException(
                409,
                "A run is still in progress in this project. Stop it or wait for it to finish, "
                "then delete the project.",
            )
        if script_ids:
            s.execute(delete(ScriptVerificationRow).where(ScriptVerificationRow.script_id.in_(script_ids)))
            s.execute(delete(ScriptSnapshotRow).where(ScriptSnapshotRow.script_id.in_(script_ids)))
        if plan_ids:
            s.execute(delete(ReleasePolicyRow).where(ReleasePolicyRow.plan_id.in_(plan_ids)))
            s.execute(delete(RunResultRow).where(RunResultRow.plan_id.in_(plan_ids)))
            s.execute(delete(WorkloadRow).where(WorkloadRow.plan_id.in_(plan_ids)))
            s.execute(delete(IntegrationSettingsRow).where(IntegrationSettingsRow.plan_id.in_(plan_ids)))
            s.execute(delete(ScriptRow).where(ScriptRow.plan_id.in_(plan_ids)))
            s.execute(delete(PlanRow).where(PlanRow.id.in_(plan_ids)))
        for model in (ExternalRunRow, CiPublisherRow, WorkspaceDraftRow, ChatSessionRow, ShareLinkRow):
            s.execute(delete(model).where(model.project_id == project_id))
        # Environments and secrets have no foreign key to projects (F8).
        secret_store.delete_project_rows(s, project_id)
        # Data files are shared uploads, kept on delete; the sample project's own copy goes with it.
        sample_data = (json.loads(project.settings_json).get("sample") or {}).get("data_file_id")
        if sample_data:
            s.execute(delete(DataFileRow).where(DataFileRow.id == sample_data))
        s.execute(delete(ProjectRow).where(ProjectRow.id == project_id))
        s.commit()
    tests = len(plan_ids)
    audit.record(
        "project.deleted",
        entity="project",
        entity_id=project_id,
        summary=f"Deleted project {name} with {tests} test{'s' if tests != 1 else ''}",
    )
    return {"deleted": project_id, "name": name, "tests": tests}


@router.get("/api/projects/{project_id}/dashboard", **doc("GET", "/api/projects/{project_id}/dashboard"))
def project_dashboard(project_id: str):
    with get_session() as s:
        require_project(s, project_id)
        return {"project": project_dict(s.get(ProjectRow, project_id)), "summary": summary(s, project_id)}


@router.get("/api/admin/dashboard", dependencies=[Depends(require_admin)], **doc("GET", "/api/admin/dashboard"))
def admin_dashboard():
    with get_session() as s:
        projects = s.query(ProjectRow).order_by(ProjectRow.name).all()
        return {"summary": summary(s), "projects": [{**project_dict(p), **summary(s, p.id)} for p in projects]}


class AttachBody(BaseModel):
    project_id: str
    test_name: str = Field(default="", max_length=120)


@router.put("/api/plans/{plan_id}/project", **doc("PUT", "/api/plans/{plan_id}/project"))
def attach_test(plan_id: str, body: AttachBody):
    with get_session() as s:
        begin_name_write(s)
        project_id = require_project(s, body.project_id)
        plan = s.get(PlanRow, plan_id)
        if plan is None:
            raise HTTPException(404, "Test not found")
        if plan.project_id not in (None, "legacy", project_id):
            raise HTTPException(409, "This test already belongs to another project. Open it there.")
        model = json.loads(plan.load_model_json)
        name = body.test_name.strip() or model.get("test_name") or plan.goal
        old_name = model.get("test_name") or plan.goal
        if plan.project_id != project_id or old_name.strip().casefold() != name.strip().casefold():
            check_test_name(s, project_id, name, plan_id=plan_id)
        plan.project_id = project_id
        if body.test_name.strip():
            model["test_name"] = name
            plan.load_model_json = json.dumps(model)
        s.commit()
        return {"plan_id": plan_id, "project_id": project_id}


class WorkloadBody(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    load_profile: LoadProfile
    thresholds: list[Threshold] = Field(default_factory=list)


@router.get("/api/plans/{plan_id}/workloads", **doc("GET", "/api/plans/{plan_id}/workloads"))
def list_workloads(plan_id: str):
    with get_session() as s:
        if s.get(PlanRow, plan_id) is None:
            raise HTTPException(404, "Test not found")
        return {
            "workloads": [
                {
                    "workload_id": w.id,
                    "name": w.name,
                    "load_profile": json.loads(w.profile_json),
                    "thresholds": json.loads(w.thresholds_json),
                }
                for w in s.query(WorkloadRow).filter(WorkloadRow.plan_id == plan_id).all()
            ]
        }


@router.post("/api/plans/{plan_id}/workloads", **doc("POST", "/api/plans/{plan_id}/workloads"))
def save_workload(plan_id: str, body: WorkloadBody):
    if not body.name.strip():
        raise HTTPException(400, "Workload name is required")
    with get_session() as s:
        if s.get(PlanRow, plan_id) is None:
            raise HTTPException(404, "Test not found")
        row = s.query(WorkloadRow).filter_by(plan_id=plan_id, name=body.name.strip()).first()
        if row is None:
            row = WorkloadRow(plan_id=plan_id, name=body.name.strip())
            s.add(row)
        row.profile_json = body.load_profile.model_dump_json()
        row.thresholds_json = json.dumps([t.model_dump() for t in body.thresholds])
        s.commit()
        return {"workload_id": row.id, "name": row.name}
