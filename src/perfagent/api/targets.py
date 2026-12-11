"""Sites an organization may send hosted load to (phase O4).

An admin adds a site and receives a one-time token. The organization proves it controls
the site by publishing the token at https://<site>/.well-known/perfagent-verification.txt;
PerfAgent fetches that file once to verify. Hosted admission only accepts load against
verified sites of the current organization.

The proof fetch is the only request PerfAgent makes to an unverified site: HTTPS only, a
fixed path, no redirects, a small size limit, and never to private, loopback or other
internal addresses, so it cannot be used to probe internal networks.
"""

from __future__ import annotations

import ipaddress
import secrets
import socket
import time
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from perfagent.api.docs import doc
from perfagent.api.organizations import _naive_utc, membership, require_role
from perfagent.db import get_session
from perfagent.db.models import ApprovedTargetRow
from perfagent.runner.admission import https_origin

router = APIRouter()
PROOF_PATH = "/.well-known/perfagent-verification.txt"
MAX_PROOF_BYTES = 4096
PROOF_DEADLINE_SECONDS = 10  # the whole read, not each chunk


def _view(row: ApprovedTargetRow, with_token: bool) -> dict:
    view = {
        "id": row.id,
        "origin": row.origin,
        "verified": row.verified_at is not None,
        "verified_at": row.verified_at.isoformat() if row.verified_at else None,
        "proof_url": row.origin + PROOF_PATH,
    }
    if with_token and row.verified_at is None:
        view["token"] = row.token
        view["proof_content"] = "perfagent-verification=" + row.token
    return view


def verified_origins() -> list[str]:
    """Verified sites of the current organization (organization-scoped query)."""
    with get_session() as session:
        return [
            row.origin
            for row in session.scalars(select(ApprovedTargetRow).where(ApprovedTargetRow.verified_at.is_not(None)))
        ]


def _public_addresses(host: str) -> list[ipaddress.IPv4Address | ipaddress.IPv6Address]:
    """Every address the host resolves to, or none when any of them is not public."""
    try:
        infos = socket.getaddrinfo(host.strip("[]"), 443, proto=socket.IPPROTO_TCP)
    except (socket.gaierror, UnicodeError) as error:
        raise HTTPException(422, f"{host} could not be found. Check the site address.") from error
    addresses = list(dict.fromkeys(ipaddress.ip_address(info[4][0].split("%")[0]) for info in infos))
    return addresses if addresses and all(address.is_global for address in addresses) else []


def fetch_proof(origin: str) -> str:
    """Read the site's verification file. Replaced in tests.

    The connection goes to the address that was checked, so the name cannot be
    re-pointed at an internal address between the check and the request. TLS still
    verifies the certificate for the site's name.
    """
    parts = urlsplit(origin)
    host = parts.hostname or ""
    addresses = _public_addresses(host)
    if not addresses:
        raise HTTPException(
            422,
            "This site resolves to a private or internal address, which cannot receive hosted load.",
        )
    pinned = addresses[0]
    literal = f"[{pinned}]" if pinned.version == 6 else str(pinned)
    url = f"https://{literal}:{parts.port or 443}{PROOF_PATH}"
    try:
        with (
            httpx.Client(timeout=5, follow_redirects=False, trust_env=False) as client,
            client.stream(
                "GET",
                url,
                # No compression: a small compressed reply could expand far past the cap.
                headers={"Host": parts.netloc, "Accept-Encoding": "identity"},
                extensions={"sni_hostname": host},
            ) as response,
        ):
            if response.status_code != 200:
                raise HTTPException(
                    409,
                    f"{origin}{PROOF_PATH} answered HTTP {response.status_code}. Publish the file and try again.",
                )
            body = b""
            deadline = time.monotonic() + PROOF_DEADLINE_SECONDS
            for chunk in response.iter_raw():
                body += chunk
                if len(body) >= MAX_PROOF_BYTES:
                    break
                if time.monotonic() > deadline:
                    raise HTTPException(502, f"{origin} answered too slowly.")
    except httpx.HTTPError as error:
        raise HTTPException(502, f"{origin} could not be reached.") from error
    return body[:MAX_PROOF_BYTES].decode("utf-8", "replace")


class TargetIn(BaseModel):
    url: str = Field(min_length=8, max_length=300)


@router.get("/api/organization/targets", **doc("GET", "/api/organization/targets"))
def list_targets(request: Request) -> dict:
    """Sites the current organization may test in hosted mode, verified or waiting for proof."""
    current = membership(request)
    admin = current["role"] in ("admin", "owner")
    with get_session() as session:
        rows = session.scalars(select(ApprovedTargetRow).order_by(ApprovedTargetRow.created_at)).all()
        return {"targets": [_view(row, admin) for row in rows]}


@router.post("/api/organization/targets", **doc("POST", "/api/organization/targets"))
def add_target(body: TargetIn, request: Request) -> dict:
    """Add a site to verify. Returns the one-time token to publish. Admins and owners."""
    current = require_role(request, "admin")
    origin = https_origin(body.url.strip())
    path = urlsplit(body.url.strip()).path
    if origin is None or path not in ("", "/"):
        raise HTTPException(422, "Enter the site's HTTPS address only, such as https://staging.example.com.")
    with get_session() as session:
        existing = session.scalar(select(ApprovedTargetRow).where(ApprovedTargetRow.origin == origin))
        if existing:
            return _view(existing, True)
        row = ApprovedTargetRow(origin=origin, token=secrets.token_urlsafe(24), created_by=current["user_id"] or "")
        session.add(row)
        session.commit()
        return _view(row, True)


@router.post(
    "/api/organization/targets/{target_id}/verify",
    **doc("POST", "/api/organization/targets/{target_id}/verify"),
)
def verify_target(target_id: str, request: Request) -> dict:
    """Check the site's verification file and mark the site verified. Admins and owners."""
    require_role(request, "admin")
    with get_session() as session:
        row = session.get(ApprovedTargetRow, target_id)
        if row is None:
            raise HTTPException(404, "Site not found.")
        if row.verified_at is None:
            if ("perfagent-verification=" + row.token) not in fetch_proof(row.origin):
                raise HTTPException(
                    409,
                    f"The file at {row.origin}{PROOF_PATH} does not contain this site's token yet.",
                )
            row.verified_at = _naive_utc()
            session.commit()
        return _view(row, True)


@router.delete(
    "/api/organization/targets/{target_id}",
    **doc("DELETE", "/api/organization/targets/{target_id}"),
)
def remove_target(target_id: str, request: Request) -> dict:
    """Stop allowing hosted load to a site. Admins and owners."""
    require_role(request, "admin")
    with get_session() as session:
        row = session.get(ApprovedTargetRow, target_id)
        if row is None:
            raise HTTPException(404, "Site not found.")
        session.delete(row)
        session.commit()
        return {"removed": target_id}
