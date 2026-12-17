"""Inspect the workload at one immutable repository revision before dispatch."""

import base64
import hashlib
import json
import re
from urllib.parse import quote

import yaml
from fastapi import HTTPException
from sqlalchemy import select

from perfagent.contracts.load_model import LoadModel
from perfagent.db import PlanRow, ScriptRow, get_session
from perfagent.db.models import ScriptSnapshotRow
from perfagent.generator import render
from perfagent.gitexport.framework import export_script_variants

_SHA = re.compile(r"[0-9a-f]{40}")


def _blob_sha(text: str) -> str:
    data = text.encode()
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data, usedforsecurity=False).hexdigest()


def _expected_scripts(plan_id: str, script_id: str | None) -> tuple[str | None, set[str]]:
    with get_session() as session:
        query = select(ScriptRow).where(ScriptRow.plan_id == plan_id, ScriptRow.tool == "k6")
        if script_id:
            query = query.where(ScriptRow.id == script_id)
        script = session.scalars(query.order_by(ScriptRow.created_at.desc(), ScriptRow.id.desc())).first()
        if not script:
            if script_id:
                raise HTTPException(404, "The selected k6 script does not belong to this test.")
            return None, set()
        hashes = {_blob_sha(script.content)}
        frozen = session.get(ScriptSnapshotRow, script.id)
        plan = session.get(PlanRow, plan_id)
        model_data = frozen.load_model_json if frozen else plan.load_model_json
        generated = frozen is not None and json.loads(frozen.metadata_json).get("generated")
        if model_data and (generated or not (plan.goal or "").startswith("Uploaded script")):
            model = LoadModel.model_validate_json(model_data)
            if render(model, "k6")[1] == script.content:
                # Current framework exports and older self-contained ones both match.
                hashes.update(_blob_sha(exported) for exported in export_script_variants(model))
        return script.id, hashes


def inspect_workload(plan_id, config, token, request, *, script_id=None):
    repo, ref = config["repository"], config["ref"]
    resolved = request("GET", f"{repo}/commits/{quote(ref, safe='')}", token=token, allowed=(200, 404))
    if resolved.status_code == 404:
        raise HTTPException(
            409, f'Git ref "{ref}" could not be read. Check the branch or tag and repository Contents access.'
        )
    commit = resolved.json().get("sha")
    if not isinstance(commit, str) or not _SHA.fullmatch(commit):
        raise HTTPException(502, "GitHub did not return a valid commit for the configured ref.")
    selected, expected = _expected_scripts(plan_id, script_id)
    framework = re.fullmatch(r"perf-([a-z0-9][a-z0-9_-]*)\.ya?ml", config["workflow"])
    script_path, env_path = config.get("script_path"), config.get("environment_path")
    if framework:
        prefix = framework[1]
        script_path = script_path or f"{prefix}/tests/{config['test']}/loadtest.js"
        env_path = env_path or f"{prefix}/environments/{config['environment']}.env"
    problems = []
    files = []
    entries = {}

    def inspect_file(label, path):
        response = request(
            "GET", f"{repo}/contents/{quote(path, safe='/')}", params={"ref": commit}, token=token, allowed=(200, 404)
        )
        entry = response.json() if response.status_code == 200 else {}
        blob = entry.get("sha") if isinstance(entry, dict) and entry.get("type") == "file" else None
        present = isinstance(blob, str) and bool(_SHA.fullmatch(blob))
        files.append({"label": label, "path": path, "present": present})
        if not present:
            problems.append(f"{path} is missing or unreadable at {commit[:12]}. Commit the file or update the mapping.")
        entries[label] = entry if present else None
        return blob if present else None

    workflow_file = config["workflow"]
    if workflow_file.isdecimal():
        response = request("GET", f"{repo}/actions/workflows/{workflow_file}", allowed=(200,), token=token)
        workflow_path = response.json().get("path", "")
        if not re.fullmatch(r"\.github/workflows/[A-Za-z0-9_.-]+\.ya?ml", workflow_path):
            raise HTTPException(502, "GitHub returned an invalid workflow file path.")
    else:
        workflow_path = ".github/workflows/" + workflow_file
    inspect_file("Workflow", workflow_path)
    blob = inspect_file("Script", script_path) if script_path else None
    if not script_path:
        problems.append("Set the repository-relative k6 script path under Edit workflow → Advanced workflow details.")
    if env_path:
        inspect_file("Environment", env_path)
    identity = "unavailable"
    if blob and expected:
        identity = "matched" if blob in expected else "different"
        if identity == "different":
            problems.append(
                "The script in the repository is not this test's current script, and GitHub runs the "
                "repository's copy. Select Save to Git to commit this version, then Recheck files. If the test "
                "lives at another path, update it under Edit workflow → Advanced workflow details."
            )
    return {
        "repository": repo,
        "ref": ref,
        "commit": commit,
        "files": files,
        "script_id": selected,
        "script_identity": identity,
        "ready": not problems,
        "problems": problems,
        "pins_commit": declares_commit_input(entries.get("Workflow")),
        "splits": declares_input(entries.get("Workflow"), "parts"),
    }


def declares_commit_input(entry) -> bool:
    """True when a workflow file (a GitHub contents entry) accepts a ``commit`` dispatch input."""
    return declares_input(entry, "commit")


def declares_input(entry, name: str) -> bool:
    """True when a workflow file (a GitHub contents entry) accepts the dispatch input ``name``."""
    if not isinstance(entry, dict) or entry.get("encoding") != "base64" or not isinstance(entry.get("content"), str):
        return False
    try:
        workflow = yaml.safe_load(base64.b64decode(entry["content"], validate=False).decode())
    except (ValueError, UnicodeError, yaml.YAMLError):
        return False
    if not isinstance(workflow, dict):
        return False
    # YAML 1.1 reads the bare key ``on`` as boolean true.
    triggers = workflow.get("on", workflow.get(True))
    if not isinstance(triggers, dict):
        return False
    dispatch = triggers.get("workflow_dispatch")
    inputs = dispatch.get("inputs") if isinstance(dispatch, dict) else None
    return isinstance(inputs, dict) and name in inputs
