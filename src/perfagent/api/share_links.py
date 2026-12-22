"""Read-only client links (F7): a page a client opens without a PerfAgent account.

A tester makes a link to a run's client report or to a release comparison. The page is
rendered once, when the link is made, and stored with the link, so the client sees exactly
what the tester reviewed. Only the token's sha256 is stored; the link itself is shown once.

The public page ``GET /share/{token}`` is the first customer data served without sign-in in
hosted mode, so it is kept narrow:

* ``WorkspaceAccess`` lets through only GET and HEAD on exactly ``/share/<43 characters>``.
* Every refusal (unknown, expired, revoked, source deleted, organization being deleted,
  sharing turned off, local mode, malformed) is the same small page, byte for byte.
* Anonymous requests belong to no organization, and the request default would be ``local``:
  every read and write here names the link's organization explicitly.
* Requests are limited per client address and per link, and the token is hidden in logs.

Links work in hosted PerfAgent only. A local workspace answers only on this computer, so a
link could never reach a client; there the client report is sent as a file instead.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, Field, StrictInt
from sqlalchemy import func, select

from perfagent import audit
from perfagent.api.docs import doc
from perfagent.api.organizations import membership, require_role
from perfagent.api.rate_limits import RateLimiter
from perfagent.config import get_settings
from perfagent.db import RunResultRow, get_session
from perfagent.db.models import OrganizationRow, PlanRow, ProjectRow, ShareLinkRow
from perfagent.logging_config import get_logger
from perfagent.tenancy import organization, unscoped

router = APIRouter()
_log = get_logger("perfagent.share")

TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
PUBLIC_PATH = re.compile(r"/share/[A-Za-z0-9_-]{43}")
EXPIRY_DAYS = (1, 7, 30, 90)
DEFAULT_EXPIRY_DAYS = 30
MAX_ACTIVE_LINKS = 50
MAX_PAGE_BYTES = 1_500_000
# Raise when a privacy fix changes what pages show; older snapshots then stop opening.
RENDER_VERSION = 1
KEEP_ENDED_DAYS = 90
OPENS_PER_MINUTE_PER_ADDRESS = 30
OPENS_PER_MINUTE_PER_LINK = 120
COUNT_EVERY = timedelta(minutes=1)
AUDIT_EVERY = timedelta(hours=1)
KINDS = ("run", "releases")

LOCAL_DETAIL = "Share links work in hosted PerfAgent. Here, send the Client report (HTML or PDF) file."
OFF_DETAIL = "Share links are turned off for this organization. An admin can turn them on in Usage and limits."

NOT_FOUND_PAGE = (
    '<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
    '<meta name="viewport" content="width=device-width,initial-scale=1">'
    '<meta name="robots" content="noindex, nofollow, noarchive"><title>Link not available</title>'
    "<style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:#eef1f6;color:#172330;"
    'font:16px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}main{max-width:30rem;margin:24px;padding:28px 32px;'
    "background:#fff;border-radius:12px;box-shadow:0 10px 40px rgb(17 25 43/.12)}h1{margin:0 0 8px;font-size:20px}"
    "p{margin:0;color:#54606e}</style></head><body><main><h1>This link is not available</h1>"
    "<p>This link has expired or was turned off. Ask the person who sent it for a new one.</p></main></body></html>"
)
PAGE_HEADERS = {
    "Cache-Control": "no-store, private",
    "X-Robots-Tag": "noindex, nofollow, noarchive",
    "Referrer-Policy": "no-referrer",
}
NOT_FOUND_POLICY = (
    "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)

opens = RateLimiter()


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _naive(moment: datetime | None) -> datetime | None:
    return moment.replace(tzinfo=None) if moment is not None and moment.tzinfo else moment


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(32)


def _hosted() -> bool:
    return get_settings().perfagent_access_mode == "managed"


def sharing_allowed(org_id: str) -> bool:
    """The organization exists, is not being deleted, and has not turned sharing off."""
    with unscoped(), get_session() as session:
        org = session.get(OrganizationRow, org_id)
        if org is None or org.deletion_after is not None:
            return False
        try:
            limits = json.loads(org.limits_json or "{}")
        except ValueError:
            limits = {}
    return limits.get("share_links", True) is not False


def _active(link: ShareLinkRow, now: datetime) -> bool:
    return link.revoked_at is None and _naive(link.expires_at) > now and bool(link.html)


def _clear_ended(session, now: datetime) -> None:
    """Drop the stored page of ended links and forget links that ended long ago (current organization)."""
    ended = session.scalars(select(ShareLinkRow).where(ShareLinkRow.html != "", ShareLinkRow.expires_at <= now)).all()
    for link in ended:
        link.html = ""
    cutoff = now - timedelta(days=KEEP_ENDED_DAYS)
    for link in session.scalars(select(ShareLinkRow).where(ShareLinkRow.expires_at <= cutoff)).all():
        session.delete(link)


def _public(link: ShareLinkRow, now: datetime) -> dict:
    if link.revoked_at is not None:
        state = "revoked"
    elif _naive(link.expires_at) <= now:
        state = "expired"
    else:
        state = "active"
    return {
        "id": link.id,
        "kind": link.kind,
        "run_id": link.run_id or None,
        "environment": link.environment or None,
        "client_name": link.client_name,
        "created_by": link.created_by,
        "created_at": _naive(link.created_at).isoformat() + "Z",
        "expires_at": _naive(link.expires_at).isoformat() + "Z",
        "revoked_at": _naive(link.revoked_at).isoformat() + "Z" if link.revoked_at else None,
        "state": state,
        "view_count": link.view_count,
        "last_opened_at": _naive(link.last_opened_at).isoformat() + "Z" if link.last_opened_at else None,
    }


# ---- rendering --------------------------------------------------------------------------


def _prepared_for(client_name: str, branding, project_name: str) -> str:
    return (
        " ".join(client_name.split())[:80] or (branding.client_name if branding else "") or project_name or "Your team"
    )


def render_run_page(run_id: str, client_name: str) -> str:
    import perfagent.api.app as app_module

    page, _ = app_module._client_report_html(run_id, client_name, share=True)
    return page


def render_releases_page(project_id: str, environment: str, client_name: str) -> str:
    from perfagent.analyzer.branding import load_branding
    from perfagent.analyzer.release_comparison import render_release_comparison
    from perfagent.analyzer.release_timeline import build_timeline
    from perfagent.api.release_policies import release_readiness

    with get_session() as session:
        project = session.get(ProjectRow, project_id)
        timeline = build_timeline(session, project_id, release_readiness)
        branding = load_branding(json.loads(project.settings_json or "{}").get("report_branding"))
        name = project.name
    return render_release_comparison(
        timeline,
        environment=environment,
        prepared_for=_prepared_for(client_name, branding, name),
        branding=branding,
    )


# ---- management API ---------------------------------------------------------------------


class ShareLinkIn(BaseModel):
    kind: str = Field(pattern="^(run|releases)$")
    run_id: str | None = Field(default=None, max_length=64)
    environment: str | None = Field(default=None, max_length=100)
    client_name: str = Field(default="", max_length=80)
    expires_days: StrictInt = DEFAULT_EXPIRY_DAYS  # true or "7" are refused, not read as 1 or 7


def _creator(request: Request) -> str:
    principal = getattr(request.state, "principal", None)
    return principal.subject if principal is not None else "local"


def _run_in_project(session, project_id: str, run_id: str) -> RunResultRow:
    row = session.get(RunResultRow, run_id)
    plan = session.get(PlanRow, row.plan_id) if row is not None else None
    if row is None or plan is None or plan.project_id != project_id:
        raise HTTPException(404, "Run not found in this project.")
    return row


@router.post("/api/projects/{project_id}/share-links", **doc("POST", "/api/projects/{project_id}/share-links"))
def create_share_link(project_id: str, body: ShareLinkIn, request: Request) -> dict:
    """Make a read-only client link. The link is in the answer once and never again."""
    if not _hosted():
        raise HTTPException(403, LOCAL_DETAIL)
    current = membership(request)
    if not sharing_allowed(current["org_id"]):
        raise HTTPException(403, OFF_DETAIL)
    if body.expires_days not in EXPIRY_DAYS:
        raise HTTPException(422, "Choose 1, 7, 30 or 90 days.")
    client_name = " ".join(body.client_name.split())
    environment = ""
    run_id = ""
    with get_session() as session:
        project = session.get(ProjectRow, project_id)
        if project is None:
            raise HTTPException(404, "Project not found")
        now = _now()
        _clear_ended(session, now)
        session.commit()
        active = session.scalar(
            select(func.count())
            .select_from(ShareLinkRow)
            .where(
                ShareLinkRow.project_id == project_id, ShareLinkRow.revoked_at.is_(None), ShareLinkRow.expires_at > now
            )
        )
        if (active or 0) >= MAX_ACTIVE_LINKS:
            raise HTTPException(409, f"This project already has {MAX_ACTIVE_LINKS} active links. Revoke some first.")
        if body.kind == "run":
            if not body.run_id:
                raise HTTPException(422, "Name the run to share.")
            row = _run_in_project(session, project_id, body.run_id)
            if row.run_status != "finished":
                raise HTTPException(409, "Share a run once it has finished.")
            run_id = row.id
        else:
            environment = (body.environment or "").strip()
            if not environment:
                raise HTTPException(422, "Name the environment to compare releases in.")
    if body.kind == "run":
        page = render_run_page(run_id, client_name)
        label = f"Client report{f' for {client_name}' if client_name else ''}"
    else:
        page = render_releases_page(project_id, environment, client_name)
        label = f"Release comparison ({environment}){f' for {client_name}' if client_name else ''}"
    if len(page.encode()) > MAX_PAGE_BYTES:
        raise HTTPException(413, "This page is too large to share. Use a smaller logo, or download the report instead.")
    token = new_token()
    with get_session() as session:
        link = ShareLinkRow(
            project_id=project_id,
            kind=body.kind,
            run_id=run_id,
            environment=environment,
            client_name=client_name,
            token_hash=hash_token(token),
            html=page,
            render_version=RENDER_VERSION,
            created_by=_creator(request),
            created_at=now,
            expires_at=now + timedelta(days=body.expires_days),
        )
        session.add(link)
        session.commit()
        result = _public(link, now)
    audit.record(
        "share.created",
        entity="project",
        entity_id=project_id,
        summary=f"{label}, expires in {body.expires_days} days",
        actor=_creator(request),
    )
    return {**result, "path": f"/share/{token}"}


@router.get("/api/projects/{project_id}/share-links", **doc("GET", "/api/projects/{project_id}/share-links"))
def list_share_links(project_id: str, request: Request, run_id: str = "") -> dict:
    """This project's client links, newest first: who made them, when they end, how often they were opened."""
    current = membership(request)
    with get_session() as session:
        if session.get(ProjectRow, project_id) is None:
            raise HTTPException(404, "Project not found")
        now = _now()
        _clear_ended(session, now)
        session.commit()
        query = select(ShareLinkRow).where(ShareLinkRow.project_id == project_id)
        if run_id:
            query = query.where(ShareLinkRow.run_id == run_id)
        links = session.scalars(query.order_by(ShareLinkRow.created_at.desc())).all()
        items = [_public(link, now) for link in links]
    return {
        "links": items,
        "hosted": _hosted(),
        "enabled": _hosted() and sharing_allowed(current["org_id"]),
        "expiry_days": list(EXPIRY_DAYS),
        "default_expiry_days": DEFAULT_EXPIRY_DAYS,
    }


@router.delete(
    "/api/projects/{project_id}/share-links/{link_id}",
    **doc("DELETE", "/api/projects/{project_id}/share-links/{link_id}"),
)
def revoke_share_link(project_id: str, link_id: str, request: Request) -> dict:
    """Turn a client link off at once. Its page is deleted; the row stays a while for the list."""
    with get_session() as session:
        link = session.get(ShareLinkRow, link_id)
        if link is None or link.project_id != project_id:
            raise HTTPException(404, "Link not found")
        now = _now()
        if link.revoked_at is None:
            link.revoked_at = now
        link.html = ""
        session.commit()
        result = _public(link, now)
        kind = "Release comparison" if link.kind == "releases" else "Client report"
    audit.record(
        "share.revoked", entity="project", entity_id=project_id, summary=f"{kind} link", actor=_creator(request)
    )
    return result


class SharingIn(BaseModel):
    enabled: bool


@router.put("/api/organization/sharing", **doc("PUT", "/api/organization/sharing"))
def set_sharing(body: SharingIn, request: Request) -> dict:
    """Turn client links on or off for the whole organization. Off stops every link at once."""
    current = require_role(request, "admin")
    with unscoped(), get_session() as session:
        org = session.get(OrganizationRow, current["org_id"])
        if org is None:
            raise HTTPException(404, "Organization not found.")
        try:
            limits = json.loads(org.limits_json or "{}")
        except ValueError:
            limits = {}
        if body.enabled:
            limits.pop("share_links", None)
        else:
            limits["share_links"] = False
        org.limits_json = json.dumps(limits)
        session.commit()
    audit.record(
        "share.settings",
        entity="organization",
        entity_id=current["org_id"],
        summary="Client links turned " + ("on" if body.enabled else "off"),
        actor=_creator(request),
    )
    return {"enabled": body.enabled}


# ---- the public page --------------------------------------------------------------------


def not_found() -> HTMLResponse:
    """One answer for every link that does not open, so a guess learns nothing."""
    return HTMLResponse(
        NOT_FOUND_PAGE,
        status_code=404,
        headers={**PAGE_HEADERS, "Content-Security-Policy": NOT_FOUND_POLICY},
    )


def _client_address(request: Request) -> str:
    return request.client.host if request.client else ""


def _source_exists(link: ShareLinkRow) -> bool:
    with organization(link.org_id), get_session() as session:
        if session.get(ProjectRow, link.project_id) is None:
            return False
        if link.kind == "run":
            row = session.get(RunResultRow, link.run_id)
            plan = session.get(PlanRow, row.plan_id) if row is not None else None
            return plan is not None and plan.project_id == link.project_id
    return True


def _note_open(link_id: str, org_id: str, now: datetime) -> None:
    """Count the open (at most once a minute) and log it (at most once an hour), in the link's organization."""
    audit_now = False
    with organization(org_id), get_session() as session:
        link = session.get(ShareLinkRow, link_id)
        if link is None:
            return
        last = _naive(link.last_opened_at)
        if last is None or now - last >= COUNT_EVERY:
            link.view_count = (link.view_count or 0) + 1
            link.last_opened_at = now
        audited = _naive(link.last_audited_at)
        if audited is None or now - audited >= AUDIT_EVERY:
            link.last_audited_at = now
            audit_now = True
        kind = "Release comparison" if link.kind == "releases" else "Client report"
        project_id = link.project_id
        session.commit()
    if audit_now:
        with organization(org_id):
            audit.record(
                "share.opened", entity="project", entity_id=project_id, summary=f"{kind} link", actor="client link"
            )


def open_share_link(token: str, request: Request) -> Response:
    if not _hosted() or not TOKEN.fullmatch(token or ""):
        return not_found()
    refused = opens.take(
        [
            ("share", _client_address(request), OPENS_PER_MINUTE_PER_ADDRESS),
            ("share-link", hash_token(token)[:16], OPENS_PER_MINUTE_PER_LINK),
        ]
    )
    if refused:
        seconds = max(1, int(refused[1]) + 1)
        return HTMLResponse(
            "<!doctype html><title>Too many requests</title><p>Too many requests. Try again in a minute.</p>",
            status_code=429,
            headers={**PAGE_HEADERS, "Retry-After": str(seconds), "Content-Security-Policy": NOT_FOUND_POLICY},
        )
    now = _now()
    wanted = hash_token(token)
    with unscoped(), get_session() as session:
        link = session.scalar(select(ShareLinkRow).where(ShareLinkRow.token_hash == wanted))
        if link is None or not secrets.compare_digest(link.token_hash, wanted):
            return not_found()
        session.expunge(link)
    if not _active(link, now) or link.render_version != RENDER_VERSION:
        return not_found()
    if not sharing_allowed(link.org_id) or not _source_exists(link):
        return not_found()
    try:
        _note_open(link.id, link.org_id, now)
    except Exception as exc:  # noqa: BLE001 - counting must never stop the page
        _log.warning("share.count_failed", error=type(exc).__name__)
    from perfagent.analyzer.client_summary import SUMMARY_POLICY

    return HTMLResponse(
        link.html,
        headers={**PAGE_HEADERS, "Content-Security-Policy": SUMMARY_POLICY + "; frame-ancestors 'none'"},
    )


@router.get("/share/{token}", include_in_schema=False, response_class=HTMLResponse)
def share_page(token: str, request: Request) -> Response:
    """The client's read-only page. No sign-in; see the module notes."""
    return open_share_link(token, request)


@router.head("/share/{token}", include_in_schema=False)
def share_page_head(token: str, request: Request) -> Response:
    response = open_share_link(token, request)
    return Response(status_code=response.status_code, headers=dict(response.headers))


# ---- logs -------------------------------------------------------------------------------

_TOKEN_IN_PATH = re.compile(r"/share/[^/?\s\"]+")


class HideShareTokens(logging.Filter):
    """Server access logs show /share/… instead of the token."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple) and record.args:
            record.args = tuple(_TOKEN_IN_PATH.sub("/share/…", a) if isinstance(a, str) else a for a in record.args)
        if isinstance(record.msg, str) and "/share/" in record.msg:
            record.msg = _TOKEN_IN_PATH.sub("/share/…", record.msg)
        return True


def hide_tokens_in_access_log() -> None:
    access = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, HideShareTokens) for f in access.filters):
        access.addFilter(HideShareTokens())


hide_tokens_in_access_log()
