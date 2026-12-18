"""Project server-metrics settings: connect a monitoring source, test it, disconnect.

Local mode only until the secret store exists. Bodies are parsed by hand and errors name
the field and the reason only, so a key never comes back in a 422.
"""

from __future__ import annotations

import json
import threading
import time

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import SecretStr, ValidationError

from perfagent import audit
from perfagent.api.access import require_local_execution
from perfagent.api.docs import doc
from perfagent.api.projects import begin_name_write
from perfagent.db import get_session
from perfagent.db.models import ProjectRow
from perfagent.observability import project_settings as apm
from perfagent.observability.sources import SourceError, Window

router = APIRouter()
PATH = "/api/projects/{project_id}/apm"
TEST_WINDOW_SECONDS = 15 * 60
TEST_EVERY_SECONDS = 10
MAX_KEY_LENGTH = 4096
_last_test: dict[str, float] = {}
_test_lock = threading.Lock()


def _no_store(body: dict, status: int = 200) -> JSONResponse:
    return JSONResponse(body, status_code=status, headers={"Cache-Control": "no-store"})


def _project_settings(session, project_id: str, lock: bool = False) -> tuple[ProjectRow, dict]:
    query = session.query(ProjectRow).filter_by(id=project_id)
    row = (query.with_for_update() if lock else query).first()
    if row is None:
        raise HTTPException(404, "Project not found.")
    return row, json.loads(row.settings_json or "{}")


async def _parse(request: Request, saved: dict | None) -> tuple[str, dict, dict[str, str]]:
    """vendor, checked settings, and keys (new ones, or the saved ones for the same vendor)."""
    try:
        body = await request.json()
    except ValueError as error:
        raise HTTPException(422, "Send the monitoring settings as JSON.") from error
    if not isinstance(body, dict):
        raise HTTPException(422, "Send the monitoring settings as JSON.")
    vendor = body.get("vendor")
    if vendor not in apm.VENDORS:
        raise HTTPException(422, "Choose a monitoring source: " + ", ".join(sorted(apm.VENDORS)) + ".")
    spec = apm.VENDORS[vendor]
    try:
        config = spec.config.model_validate(body.get("config") or {}).model_dump()
    except ValidationError as error:
        first = error.errors()[0]
        field = ".".join(str(part) for part in first["loc"]) or "settings"
        raise HTTPException(422, f"{field}: {first['msg'].removeprefix('Value error, ')}") from None
    given = body.get("keys") or {}
    if not isinstance(given, dict):
        raise HTTPException(422, "Send the keys as name and value pairs.")
    keys: dict[str, str] = {}
    if saved and saved.get("vendor") == vendor:
        try:
            keys = {name: value.get_secret_value() for name, value in apm.credentials(saved).items()}
        except ValueError:
            keys = {}  # unreadable: the tester must enter it again
    for name, value in given.items():
        if name not in spec.secrets:
            raise HTTPException(422, f"{spec.label} does not use a key called {str(name)[:40]}.")
        if not isinstance(value, str) or len(value) > MAX_KEY_LENGTH or any(c.isspace() for c in value.strip()):
            raise HTTPException(422, f"{spec.key_label(name)}: enter the key as one line of text.")
        if value.strip():
            keys[name] = value.strip()
    missing = [name for name in spec.required if not keys.get(name)]
    if missing:
        raise HTTPException(
            422, f"Enter the {' and '.join(spec.key_label(name) for name in missing)} for {spec.label}."
        )
    return vendor, config, keys


@router.get(PATH, **doc("GET", PATH))
def apm_settings(project_id: str):
    require_local_execution()
    with get_session() as session:
        _, settings = _project_settings(session, project_id)
    return _no_store(apm.public_view(settings.get(apm.KEY)))


@router.put(PATH, **doc("PUT", PATH))
async def save_apm_settings(project_id: str, request: Request):
    require_local_execution()
    with get_session() as session:
        _, settings = _project_settings(session, project_id)
    vendor, config, keys = await _parse(request, settings.get(apm.KEY))
    saved = {
        "vendor": vendor,
        "config": config,
        "key_names": sorted(keys),
        **({"sealed_credential": apm.seal(keys)} if keys else {}),
    }
    with get_session() as session:
        begin_name_write(session)
        row, settings = _project_settings(session, project_id, lock=True)
        settings[apm.KEY] = saved
        row.settings_json = json.dumps(settings)
        session.commit()
    audit.record("apm.connected", entity="project", entity_id=project_id, summary=apm.VENDORS[vendor].label)
    return _no_store(apm.public_view(saved))


@router.delete(PATH, **doc("DELETE", PATH))
def delete_apm_settings(project_id: str):
    require_local_execution()
    with get_session() as session:
        begin_name_write(session)
        row, settings = _project_settings(session, project_id, lock=True)
        removed = settings.pop(apm.KEY, None)
        row.settings_json = json.dumps(settings)
        session.commit()
    if removed:
        audit.record("apm.disconnected", entity="project", entity_id=project_id, summary=removed.get("vendor", ""))
    return _no_store({"connected": False})


def _dry_run(vendor: str, config: dict, keys: dict[str, str]) -> dict:
    source = apm.build_source(vendor, config, {name: SecretStr(value) for name, value in keys.items()})
    now = time.time()
    window = Window(baseline_start=now - TEST_WINDOW_SECONDS, start=now - TEST_WINDOW_SECONDS, end=now)
    try:
        series = source.fetch(window)
    except SourceError as error:
        return {"ok": False, "errors": [error.safe_message], "metrics": []}
    metrics = [
        {
            "key": item.key,
            "name": item.label,
            "unit": item.unit,
            "points": len(item.points),
            "last_value": item.points[-1][1] if item.points else None,
            **({"error": item.error} if item.error else {}),
        }
        for item in series
    ]
    return {"ok": any(m["points"] for m in metrics), "errors": [], "metrics": metrics}


@router.post(PATH + "/test", **doc("POST", PATH + "/test"))
async def test_apm_settings(project_id: str, request: Request):
    """Query the last 15 minutes with the given settings (or the saved ones), saving nothing."""
    require_local_execution()
    with get_session() as session:
        _, settings = _project_settings(session, project_id)
    saved = settings.get(apm.KEY)
    raw = await request.body()
    if raw.strip():
        vendor, config, keys = await _parse(request, saved)
    elif saved and saved.get("vendor") in apm.VENDORS:
        vendor, config = saved["vendor"], saved.get("config", {})
        try:
            keys = {name: value.get_secret_value() for name, value in apm.credentials(saved).items()}
        except ValueError as error:
            raise HTTPException(409, str(error)) from None
    else:
        raise HTTPException(409, "Connect a monitoring source for this project first.")
    with _test_lock:
        waited = time.monotonic() - _last_test.get(project_id, -TEST_EVERY_SECONDS)
        if waited < TEST_EVERY_SECONDS:
            wait = int(TEST_EVERY_SECONDS - waited) + 1
            return JSONResponse(
                {"detail": f"Wait {wait} s before testing again."}, status_code=429, headers={"Retry-After": str(wait)}
            )
        _last_test[project_id] = time.monotonic()
    result = await run_in_threadpool(_dry_run, vendor, config, keys)
    return _no_store(result)
