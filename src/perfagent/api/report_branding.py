"""Report branding for client reports (F4): the project's company name, colours and logo.

Stored in the project's settings under a reserved key, so the project form never overwrites it
and project lists never carry the logo. Every value is checked by analyzer/branding.py.
"""

from __future__ import annotations

import json

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from pydantic import ValidationError

from perfagent import audit
from perfagent.analyzer.branding import MAX_LOGO_BYTES, LogoError, ReportBranding, logo_from_upload
from perfagent.api.docs import doc
from perfagent.api.projects import begin_name_write
from perfagent.db import get_session
from perfagent.db.models import ProjectRow

router = APIRouter()
PATH = "/api/projects/{project_id}/report-branding"
KEY = "report_branding"


def _project(session, project_id: str, lock: bool = False) -> tuple[ProjectRow, dict]:
    query = session.query(ProjectRow).filter_by(id=project_id)
    row = (query.with_for_update() if lock else query).first()
    if row is None:
        raise HTTPException(404, "Project not found.")
    return row, json.loads(row.settings_json or "{}")


def _stored(settings: dict) -> ReportBranding:
    try:
        return ReportBranding.model_validate(settings.get(KEY) or {})
    except ValidationError:
        return ReportBranding()  # unreadable: start again rather than fail the page


def _public(branding: ReportBranding) -> dict:
    body = branding.model_dump(exclude={"logo"})
    logo = branding.logo
    body["logo"] = (
        {
            "type": logo.type,
            "width": logo.width,
            "height": logo.height,
            "data_url": f"data:{logo.type};base64,{logo.data}",
        }
        if logo
        else None
    )
    return body


def _save(project_id: str, change) -> ReportBranding:
    with get_session() as session:
        begin_name_write(session)
        row, settings = _project(session, project_id, lock=True)
        branding = change(_stored(settings))
        if branding.is_empty():
            settings.pop(KEY, None)
        else:
            settings[KEY] = branding.model_dump(exclude_defaults=True)
        row.settings_json = json.dumps(settings)
        session.commit()
    return branding


@router.get(PATH, **doc("GET", PATH))
def get_report_branding(project_id: str) -> dict:
    with get_session() as session:
        _, settings = _project(session, project_id)
    return _public(_stored(settings))


@router.put(PATH, **doc("PUT", PATH))
async def put_report_branding(project_id: str, request: Request) -> dict:
    try:
        body = await request.json()
    except ValueError as error:
        raise HTTPException(422, "Send the report branding as JSON.") from error
    if not isinstance(body, dict):
        raise HTTPException(422, "Send the report branding as JSON.")
    body = {key: value for key, value in body.items() if key != "logo"}  # the logo has its own route
    try:
        text = ReportBranding.model_validate(body)
    except ValidationError as error:
        first = error.errors()[0]
        field = ".".join(str(part) for part in first["loc"]) or "branding"
        raise HTTPException(422, f"{field}: {first['msg'].removeprefix('Value error, ')}") from None
    branding = _save(project_id, lambda saved: text.model_copy(update={"logo": saved.logo}))
    audit.record("project.report_branding_updated", entity="project", entity_id=project_id, summary="Report branding")
    return _public(branding)


@router.post(PATH + "/logo", **doc("POST", PATH + "/logo"))
async def upload_report_logo(project_id: str, file: UploadFile = File(...)) -> dict:
    raw = await file.read(MAX_LOGO_BYTES + 1)
    if len(raw) > MAX_LOGO_BYTES:
        raise HTTPException(413, f"The logo is over {MAX_LOGO_BYTES // 1000} KB. Save a smaller PNG or JPEG.")
    try:
        logo = logo_from_upload(raw)
    except LogoError as error:
        raise HTTPException(415, str(error)) from None
    branding = _save(project_id, lambda saved: saved.model_copy(update={"logo": logo}))
    audit.record("project.report_logo_changed", entity="project", entity_id=project_id, summary="Logo added")
    return _public(branding)


@router.delete(PATH + "/logo", **doc("DELETE", PATH + "/logo"))
def delete_report_logo(project_id: str) -> dict:
    branding = _save(project_id, lambda saved: saved.model_copy(update={"logo": None}))
    audit.record("project.report_logo_changed", entity="project", entity_id=project_id, summary="Logo removed")
    return _public(branding)
