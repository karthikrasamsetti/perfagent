"""API routes: export an approved k6 test as a Git-ready performance framework.

GET  /api/export/settings                -> allowed Git hosts, CI options
POST /api/scripts/{script_id}/export/git -> build framework, commit + push to Git
POST /api/scripts/{script_id}/export/zip -> same framework as a .zip download
"""

from __future__ import annotations

import io
import json
import re
import tempfile
import unicodedata
import zipfile
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy import select

from perfagent import audit, integrations
from perfagent.api import git_push_access
from perfagent.api.docs import doc
from perfagent.config import get_settings
from perfagent.contracts.load_model import LoadModel
from perfagent.db import DataFileRow, PlanRow, ScriptRow, get_session
from perfagent.db.models import ProjectRow, ScriptSnapshotRow
from perfagent.generator import render
from perfagent.gitexport import ALL_CI, ExportError, GitTarget, build_framework, publish, slugify
from perfagent.gitexport.publisher import GitAuthError, GitPublishError

router = APIRouter()


class ExportBody(BaseModel):
    # Defaults instead of required fields, and checked in code: FastAPI's 422 error
    # for a missing field echoes the whole request body, which would include the token.
    framework_name: str = Field("", description="Framework folder name, e.g. 'payments-perf'")
    test_name: str = Field("", description="Test folder name, e.g. 'checkout-peak'")
    repo_url: str = ""  # https://... or git@host:org/repo.git
    branch: str = "main"
    # One-time access token typed in the UI. SecretStr keeps it out of logs, reprs and
    # error messages; it is used for this one push and never stored. Without it, https
    # pushes use the project's saved push access (api/git_push_access.py): a saved token,
    # or this computer's own Git sign-in when PerfAgent runs locally.
    git_token: SecretStr | None = None
    ci: list[str] = Field(default_factory=lambda: list(ALL_CI))
    include_data: bool = False  # commit the test-data file (off by default)
    data_file_id: str | None = None
    commit_message: str | None = Field(None, max_length=2000)


def _inherit_project(script_id, body) -> tuple[str, dict] | None:
    """Fill unset fields from the script's project; returns (project_id, settings) or None."""
    with get_session() as s:
        script = s.get(ScriptRow, script_id)
        plan = s.get(PlanRow, script.plan_id) if script else None
        project = s.get(ProjectRow, plan.project_id) if plan and plan.project_id else None
        if project is None:
            return None
        settings = json.loads(project.settings_json)
        body.framework_name = body.framework_name or settings.get("framework_name", "")
        body.repo_url = body.repo_url or settings.get("repo_url", "")
        if "ci" not in body.model_fields_set and "ci" in settings:
            body.ci = settings["ci"]
        if "branch" not in body.model_fields_set:
            body.branch = settings.get("branch", "main")
        frozen = s.get(ScriptSnapshotRow, script_id)
        model = LoadModel.model_validate_json(frozen.load_model_json if frozen else plan.load_model_json)
        body.test_name = body.test_name or model.test_name or plan.id[:8]
        return project.id, settings


def _load(script_id: str, body: ExportBody) -> tuple[LoadModel, str, tuple[str, str] | None]:
    """Export the script's frozen inputs; legacy versions use their stored plan."""
    with get_session() as s:
        script = s.get(ScriptRow, script_id)
        if script is None:
            raise HTTPException(status_code=404, detail="This script was not found. Generate or import it again.")
        if script.tool != "k6":
            raise HTTPException(status_code=400, detail="pipeline export supports k6 scripts only")
        plan = s.get(PlanRow, script.plan_id)
        if plan is None:
            raise HTTPException(status_code=404, detail="plan for this script not found")
        frozen = s.get(ScriptSnapshotRow, script_id)
        # An uploaded test turned into a plan generates scripts of its own; those export.
        generated = frozen is not None and json.loads(frozen.metadata_json).get("generated")
        if (plan.goal or "").startswith("Uploaded script") and not generated:
            raise HTTPException(
                status_code=400,
                detail="uploaded scripts can't be saved to Git yet - only scripts generated from a "
                "plan, because PerfAgent can't reliably separate secrets from hand-written code. "
                "Turn the script into a plan first",
            )
        model = LoadModel.model_validate_json(frozen.load_model_json if frozen else plan.load_model_json)

        # Verify the frozen inputs still reproduce the approved script.
        if render(model, "k6")[1] != script.content:
            raise HTTPException(
                status_code=409,
                detail="the plan changed after this script was generated; generate again, then export",
            )

        data = None
        if model.data_file and model.data_file.generator is not None:
            data = None  # the spec goes with the plan; make_data.py makes the rows on the runner
        elif frozen is not None and frozen.data_filename:
            data = (frozen.data_filename, frozen.data_content)
        elif model.data_file:
            row = s.get(DataFileRow, body.data_file_id) if body.data_file_id else None
            if row is None or row.filename != model.data_file.filename:
                row = s.scalars(
                    select(DataFileRow)
                    .where(DataFileRow.filename == model.data_file.filename)
                    .order_by(DataFileRow.created_at.desc())
                ).first()
            if row is not None:
                data = (row.filename, row.content)
            elif body.include_data:
                raise HTTPException(status_code=400, detail="the plan's data file is no longer stored")
        return model, script.plan_id, data


def export_store_values(project, model) -> list[str]:
    """The decrypted secret store values of the plan's environment (F8), kept in memory only, so the
    export refuses to write any of them: the environment's own request secrets and the project-wide
    ones. Never returned to a caller or logged. A value the server cannot decrypt is skipped (it
    cannot be in what the server writes)."""
    from perfagent.db.models import ProjectSecretRow
    from perfagent.secret_store import crypto, keys, store

    if not project:
        return []
    project_id = project[0]
    with get_session() as s:
        environment = store.environment_by_name(s, project_id, getattr(model, "environment", "") or "")
        scopes = [store.ALL_ENVIRONMENTS] + ([environment.id] if environment is not None else [])
        rows = list(
            s.scalars(
                select(ProjectSecretRow).where(
                    ProjectSecretRow.project_id == project_id,
                    ProjectSecretRow.purpose == store.REQUEST,
                    ProjectSecretRow.environment_id.in_(scopes),
                )
            )
        )
        if not rows:
            return []
        try:
            key_list = keys.load_keys()
        except keys.KeysUnavailable:
            return []
        values = []
        for row in rows:
            try:
                values.append(store.reveal(row, key_list))
            except crypto.SecretUnreadable:
                continue
        return values


def _build(repo: Path, script_id: str, body: ExportBody, model, plan_id, data, project=None):
    return build_framework(
        repo,
        framework_name=body.framework_name,
        test_name=body.test_name,
        model=model,
        plan_id=plan_id,
        script_id=script_id,
        data_file=data,
        include_data=body.include_data,
        ci=body.ci,
        load_regions=project[1].get("load_regions") if project else None,
        store_values=export_store_values(project, model),
    )


def _commit_message(value: str | None, default: str) -> str:
    """The user's commit message, or the default when it is empty."""
    text = (value or "").replace("\r\n", "\n")
    if any(ch not in "\n\t" and unicodedata.category(ch) == "Cc" for ch in text):
        raise HTTPException(status_code=400, detail="The commit message can't contain control characters.")
    return text.strip() or default


def _display_repo(url: str) -> str:
    """Repository URL for logs: never includes credentials (they're rejected anyway)."""
    return url.split("@")[-1] if url.startswith("https://") else url


@router.get("/api/export/settings", **doc("GET", "/api/export/settings"))
def export_settings() -> dict:
    st = get_settings()
    hosts = [h.strip() for h in st.git_allowed_hosts.split(",") if h.strip()]
    return {"allowed_hosts": hosts, "ci_options": list(ALL_CI)}


@router.post("/api/scripts/{script_id}/export/git", **doc("POST", "/api/scripts/{script_id}/export/git"))
def export_git(script_id: str, body: ExportBody) -> dict:
    project = _inherit_project(script_id, body)
    st = get_settings()
    try:
        fw, test = slugify(body.framework_name, "framework name"), slugify(body.test_name, "test name")
    except ExportError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    custom_message = _commit_message(body.commit_message, "")
    repo_url = body.repo_url.strip()
    token = body.git_token.get_secret_value().strip() if body.git_token else ""
    if not repo_url:
        raise HTTPException(status_code=400, detail="enter the Git repository URL")
    # Credential order: the one-time token, then the project's saved push access (a token,
    # or this computer's Git sign-in in local mode), then its GitHub token connection (same
    # repository, push permission checked).
    source = "one_time" if token else None
    if not token and repo_url.startswith("https://") and project is not None:
        found = git_push_access.push_credential(project[0], project[1], repo_url)
        if found:
            token, source = found
    if repo_url.startswith("https://") and not token and source != git_push_access.MACHINE:
        raise HTTPException(
            status_code=400,
            detail="This project has no saved push access. Save it in Project settings or enter a one-time token.",
        )
    model, plan_id, data = _load(script_id, body)
    target = GitTarget(
        repo_url=repo_url,
        branch=body.branch.strip() or "main",
        token=token,
        author_name=st.git_author_name,
        author_email=st.git_author_email,
        allowed_hosts=st.git_allowed_hosts.split(","),
        allow_local=st.git_allow_local,
        # Token-less https uses the machine's sign-in only when chosen as saved access; SSH
        # uses the machine's keys. Both only when PerfAgent runs locally.
        use_machine_credentials=source == git_push_access.MACHINE
        or (not repo_url.startswith("https://") and git_push_access.machine_signin_allowed()),
    )
    built: dict = {}

    def build(repo: Path) -> list[str]:
        res = _build(repo, script_id, body, model, plan_id, data, project)
        built["result"] = res
        return res.files

    message = custom_message or f"perf({fw}): add/update test '{test}' (plan {plan_id[:8]})"
    try:
        pub = publish(target, build, message)
    except ExportError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except GitAuthError as e:
        if not source:  # SSH or local: no token of ours was refused
            raise HTTPException(status_code=502, detail=str(e)) from e
        credential = (
            "this computer's Git sign-in"
            if source == git_push_access.MACHINE
            else f"{source.replace('_', ' ')} credential"
        )
        audit.record(
            "git.push_auth_failed",
            entity="script",
            entity_id=script_id,
            summary=f"Push to {_display_repo(repo_url)} was refused ({credential})",
        )
        if source == git_push_access.MACHINE:
            detail = git_push_access.machine_no_longer_works(git_push_access.display_repo(repo_url))
        elif source == "one_time":
            detail = git_push_access.REFUSED
        else:
            detail = git_push_access.NO_LONGER_WORKS
        raise HTTPException(status_code=409, detail=detail) from e
    except GitPublishError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e

    res = built["result"]
    integrations.save(
        plan_id,
        git={
            "repo_url": pub.repo_url,
            "branch": pub.branch,
            "framework": res.framework,
            "test": res.test,
            "ci": body.ci,
        },
    )
    audit.record(
        "git.pushed" if pub.changed else "git.push_unchanged",
        entity="script",
        entity_id=script_id,
        target=model.target_base_url,
        summary=(
            f"{res.framework}/tests/{res.test} -> {_display_repo(pub.repo_url)}@{pub.branch}"
            + (f" ({pub.commit})" if pub.commit else " (no changes)")
        ),
    )
    return {
        "framework": res.framework,
        "test": res.test,
        "repo_url": pub.repo_url,
        "branch": pub.branch,
        "commit": pub.commit,
        "commit_url": _commit_url(pub.repo_url, pub.commit) if pub.changed else None,
        "changed": pub.changed,
        "files": res.files,
        "required_secrets": res.required_secrets,
        "warnings": res.warnings,
    }


def _commit_url(repo_url: str, commit: str | None) -> str | None:
    """Build links for known remote URLs without copying credentials into the response."""
    github = re.fullmatch(
        r"(?:https://github\.com/|ssh://git@github\.com/|git@github\.com:)"
        r"([\w.-]+/[\w.-]+?)(?:\.git)?/?",
        repo_url,
        re.ASCII | re.IGNORECASE,
    )
    if github and commit and re.fullmatch(r"[0-9a-f]{40}", commit):
        return f"https://github.com/{github[1]}/commit/{commit}"
    return None


@router.post("/api/scripts/{script_id}/export/zip", **doc("POST", "/api/scripts/{script_id}/export/zip"))
def export_zip(script_id: str, body: ExportBody) -> Response:
    project = _inherit_project(script_id, body)
    try:
        slugify(body.framework_name, "framework name"), slugify(body.test_name, "test name")
    except ExportError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    model, plan_id, data = _load(script_id, body)
    with tempfile.TemporaryDirectory(prefix="perfagent_zip_") as tmp:
        root = Path(tmp)
        try:
            res = _build(root, script_id, body, model, plan_id, data, project)
        except ExportError as e:
            raise HTTPException(status_code=400, detail=str(e)) from e
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for rel in res.files:
                if (root / rel).is_file():
                    zf.write(root / rel, rel)
    audit.record(
        "git.exported_zip",
        entity="script",
        entity_id=script_id,
        target=model.target_base_url,
        summary=f"Downloaded framework {res.framework}/tests/{res.test} as .zip",
    )
    return Response(
        buf.getvalue(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{res.framework}.zip"',
            "X-Required-Secrets": ",".join(res.required_secrets),
            # The same notes the Git push returns, as percent-encoded JSON (headers are ASCII).
            "X-Export-Warnings": quote(json.dumps(res.warnings), safe=""),
        },
    )
