"""Organizations, members, roles and invitations (phase O2).

Hosted (managed) workspaces: the sign-in gateway asserts who the person is; this module
decides which organization each request belongs to and with which role. Local mode is a
single built-in organization where the local user is its owner.

Roles, lowest to highest:
  viewer  read projects, tests and reports
  member  also create, change and run tests
  admin   also invite people and manage members
  owner   also change owners; every organization keeps at least one owner
"""

from __future__ import annotations

import hashlib
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from perfagent.api import access
from perfagent.api.docs import doc
from perfagent.db import get_session
from perfagent.db.models import InvitationRow, MembershipRow, OrganizationRow, UserRow
from perfagent.guardrails.redaction import is_secret_key, remove_secrets
from perfagent.tenancy import LOCAL_ORG_ID, unscoped

ROLES = ("viewer", "member", "admin", "owner")
RANK = {role: index for index, role in enumerate(ROLES)}
INVITATION_DAYS = 7
_SLUG = re.compile(r"[a-z0-9](?:[a-z0-9-]{1,38}[a-z0-9])")
_EMAIL = re.compile(r"[^@\s]{1,128}@[^@\s]{1,128}\.[^@\s]{1,64}")

router = APIRouter()


def _naive_utc(value: datetime | None = None) -> datetime:
    value = value or datetime.now(timezone.utc)
    return value.astimezone(timezone.utc).replace(tzinfo=None) if value.tzinfo else value


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# ---- Resolving a request to an organization ------------------------------------------


def ensure_local_organization(session) -> OrganizationRow:
    """The built-in local organization. Migrations create it; databases built straight from
    the models (tests, tools) may not have it, so it is created when first needed."""
    local = session.get(OrganizationRow, LOCAL_ORG_ID)
    if local is None:
        local = OrganizationRow(id=LOCAL_ORG_ID, slug=LOCAL_ORG_ID, name="Local workspace")
        session.add(local)
        session.flush()
    return local


def resolve_membership(subject: str, requested_org: str | None, bootstrap_members: set[str]) -> dict:
    """Which organization and role a signed-in person acts as.

    Returns {"org_id", "role", "user_id"}; {"onboarding": True, "user_id"} when the
    person belongs to no organization yet; {"denied": True} when they asked for an
    organization they are not a member of. People listed in PERFAGENT_WORKSPACE_MEMBERS
    become owners of the local organization the first time they sign in.
    """
    with unscoped(), get_session() as session:
        user = session.scalar(select(UserRow).where(UserRow.subject == subject))
        if user is None:
            user = UserRow(subject=subject)
            session.add(user)
            session.flush()
        memberships = session.scalars(
            select(MembershipRow).where(MembershipRow.user_id == user.id).order_by(MembershipRow.created_at)
        ).all()
        if not memberships and subject in bootstrap_members:
            ensure_local_organization(session)
            memberships = [MembershipRow(org_id=LOCAL_ORG_ID, user_id=user.id, role="owner")]
            session.add(memberships[0])
        session.commit()
        if requested_org:
            chosen = next((m for m in memberships if m.org_id == requested_org), None)
            if chosen is None:
                return {"denied": True, "user_id": user.id}
        elif memberships:
            chosen = memberships[0]
        else:
            return {"onboarding": True, "user_id": user.id}
        return {"org_id": chosen.org_id, "role": chosen.role, "user_id": user.id}


def membership(request: Request) -> dict:
    """The current request's organization, role and user. Local mode: the local owner."""
    found = getattr(request.state, "organization", None)
    if found:
        return found
    if getattr(request.state, "principal", None) is not None:
        raise HTTPException(403, "Join or create an organization first.")
    return {"org_id": LOCAL_ORG_ID, "role": "owner", "user_id": None}


def require_role(request: Request, minimum: str) -> dict:
    current = membership(request)
    if RANK[current["role"]] < RANK[minimum]:
        raise HTTPException(403, f"This needs the {minimum} role or higher in this organization.")
    return current


def _hosted(request: Request) -> str:
    principal = getattr(request.state, "principal", None)
    if principal is None:
        raise HTTPException(403, "Organizations and invitations are available in hosted workspaces.")
    return principal.subject


# ---- API ----------------------------------------------------------------------------


class OrganizationIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    slug: str = Field(min_length=3, max_length=40)


class InvitationIn(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    role: str = "member"


class AcceptIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)


class RoleIn(BaseModel):
    role: str


def _org_view(org: OrganizationRow, role: str) -> dict:
    return {"id": org.id, "slug": org.slug, "name": org.name, "role": role}


@router.get("/api/me", **doc("GET", "/api/me"))
def me(request: Request) -> dict:
    """Who is signed in, the organization this request acts in, and every organization they belong to."""
    principal = getattr(request.state, "principal", None)
    current = getattr(request.state, "organization", None)
    with unscoped(), get_session() as session:
        if principal is None:
            local = ensure_local_organization(session)
            session.commit()
            view = _org_view(local, "owner")
            return {"mode": "local", "user": None, "organization": view, "organizations": [view]}
        user = session.scalar(select(UserRow).where(UserRow.subject == principal.subject))
        rows = session.execute(
            select(MembershipRow, OrganizationRow)
            .join(OrganizationRow, OrganizationRow.id == MembershipRow.org_id)
            .where(MembershipRow.user_id == (user.id if user else ""))
            .order_by(MembershipRow.created_at)
        ).all()
        organizations = [_org_view(org, m.role) for m, org in rows]
        active = next((o for o in organizations if current and o["id"] == current["org_id"]), None)
        return {
            "mode": "managed",
            "user": {"id": user.id, "email": user.email, "name": user.name} if user else None,
            "organization": active,
            "organizations": organizations,
        }


@router.post("/api/organizations", **doc("POST", "/api/organizations"))
def create_organization(body: OrganizationIn, request: Request) -> dict:
    """Create an organization; the person creating it becomes its owner."""
    subject = _hosted(request)
    slug = body.slug.strip().lower()
    if not _SLUG.fullmatch(slug):
        raise HTTPException(422, "Use 3-40 lowercase letters, digits or hyphens for the address name.")
    with unscoped(), get_session() as session:
        if session.scalar(select(OrganizationRow).where(OrganizationRow.slug == slug)):
            raise HTTPException(409, "That address name is taken. Choose another.")
        user = session.scalar(select(UserRow).where(UserRow.subject == subject))
        org = OrganizationRow(id=uuid.uuid4().hex, slug=slug, name=body.name.strip())
        session.add(org)
        session.flush()
        session.add(MembershipRow(org_id=org.id, user_id=user.id, role="owner"))
        session.commit()
        return _org_view(org, "owner")


@router.get("/api/organization/members", **doc("GET", "/api/organization/members"))
def list_members(request: Request) -> dict:
    """Members of the current organization; admins also see open invitations."""
    current = require_role(request, "viewer")
    with unscoped(), get_session() as session:
        rows = session.execute(
            select(MembershipRow, UserRow)
            .join(UserRow, UserRow.id == MembershipRow.user_id)
            .where(MembershipRow.org_id == current["org_id"])
            .order_by(MembershipRow.created_at)
        ).all()
        members = [
            {"user_id": u.id, "email": u.email, "name": u.name, "role": m.role, "you": u.id == current["user_id"]}
            for m, u in rows
        ]
        invitations = []
        if RANK[current["role"]] >= RANK["admin"]:
            now = _naive_utc()
            invitations = [
                {"id": i.id, "email": i.email, "role": i.role, "expires_at": i.expires_at.isoformat()}
                for i in session.scalars(
                    select(InvitationRow).where(
                        InvitationRow.org_id == current["org_id"], InvitationRow.accepted_at.is_(None)
                    )
                )
                if _naive_utc(i.expires_at) > now
            ]
        return {"members": members, "invitations": invitations}


@router.post("/api/organization/invitations", **doc("POST", "/api/organization/invitations"))
def invite(body: InvitationIn, request: Request) -> dict:
    """Invite someone by email. The one-time token is returned once and only its hash is kept."""
    current = require_role(request, "admin")
    email = body.email.strip().lower()
    if not _EMAIL.fullmatch(email):
        raise HTTPException(422, "Enter a valid email address.")
    if body.role not in ROLES:
        raise HTTPException(422, "Role must be viewer, member, admin or owner.")
    if body.role == "owner" and current["role"] != "owner":
        raise HTTPException(403, "Only an owner can invite another owner.")
    token = secrets.token_urlsafe(32)
    with unscoped(), get_session() as session:
        # Lock the organization row (PostgreSQL; SQLite serialises writers) so two invites
        # to the same address cannot both pass the checks below. A partial unique index
        # cannot express "not yet expired", so the rule lives here.
        session.get(OrganizationRow, current["org_id"], with_for_update=True)
        member = session.scalar(
            select(MembershipRow.id)
            .join(UserRow, UserRow.id == MembershipRow.user_id)
            .where(MembershipRow.org_id == current["org_id"], func.lower(func.trim(UserRow.email)) == email)
        )
        if member is not None:
            raise HTTPException(409, f"{email} is already a member of this organization.")
        waiting = session.scalar(
            select(InvitationRow.id).where(
                InvitationRow.org_id == current["org_id"],
                func.lower(func.trim(InvitationRow.email)) == email,
                InvitationRow.accepted_at.is_(None),
                InvitationRow.expires_at > _naive_utc(),
            )
        )
        if waiting is not None:
            raise HTTPException(409, f"An invitation to {email} is already waiting. Revoke it to send a new link.")
        row = InvitationRow(
            org_id=current["org_id"],
            email=email,
            role=body.role,
            token_hash=_token_hash(token),
            created_by=current["user_id"] or "",
            expires_at=_naive_utc() + timedelta(days=INVITATION_DAYS),
        )
        session.add(row)
        session.commit()
        return {
            "id": row.id,
            "email": email,
            "role": body.role,
            "expires_at": row.expires_at.isoformat(),
            "token": token,
            # After "#", so the token never reaches server or proxy logs.
            "accept_path": "/sign-in#invitation=" + token,
        }


@router.delete(
    "/api/organization/invitations/{invitation_id}", **doc("DELETE", "/api/organization/invitations/{invitation_id}")
)
def revoke_invitation(invitation_id: str, request: Request) -> dict:
    """Revoke an open invitation in the current organization."""
    current = require_role(request, "admin")
    with unscoped(), get_session() as session:
        row = session.get(InvitationRow, invitation_id)
        if row is None or row.org_id != current["org_id"] or row.accepted_at is not None:
            raise HTTPException(404, "Invitation not found.")
        session.delete(row)
        session.commit()
        return {"revoked": invitation_id}


@router.post("/api/invitations/accept", **doc("POST", "/api/invitations/accept"))
def accept_invitation(body: AcceptIn, request: Request) -> dict:
    """Join the organization an invitation is for. Each token works once, before it expires."""
    subject = _hosted(request)
    signed_in_email = getattr(request.state.principal, "email", None)
    if signed_in_email is None and access.get_settings().perfagent_invitations_require_email:
        raise HTTPException(403, "Invitations need a verified email address from the sign-in gateway.")
    with unscoped(), get_session() as session:
        row = session.scalar(select(InvitationRow).where(InvitationRow.token_hash == _token_hash(body.token)))
        if row is None or row.accepted_at is not None or _naive_utc(row.expires_at) <= _naive_utc():
            raise HTTPException(404, "This invitation is not valid. Ask your administrator for a new one.")
        if signed_in_email is not None and signed_in_email.casefold() != row.email.casefold():
            # A forwarded or leaked link only works for the person it was sent to.
            raise HTTPException(403, "This invitation was sent to a different email address.")
        user = session.scalar(select(UserRow).where(UserRow.subject == subject))
        if user is None:
            user = UserRow(subject=subject, email=row.email)
            session.add(user)
            session.flush()
        if not user.email:
            user.email = row.email
        existing = session.scalar(
            select(MembershipRow).where(MembershipRow.org_id == row.org_id, MembershipRow.user_id == user.id)
        )
        if existing is None:
            session.add(MembershipRow(org_id=row.org_id, user_id=user.id, role=row.role))
        row.accepted_at = _naive_utc()
        org = session.get(OrganizationRow, row.org_id)
        session.commit()
        return _org_view(org, existing.role if existing else row.role)


def _owners(session, org_id: str) -> int:
    return len(
        session.scalars(
            select(MembershipRow).where(MembershipRow.org_id == org_id, MembershipRow.role == "owner")
        ).all()
    )


@router.patch("/api/organization/members/{user_id}", **doc("PATCH", "/api/organization/members/{user_id}"))
def change_role(user_id: str, body: RoleIn, request: Request) -> dict:
    """Change a member's role. Only owners grant or remove the owner role; one owner always remains."""
    current = require_role(request, "admin")
    if body.role not in ROLES:
        raise HTTPException(422, "Role must be viewer, member, admin or owner.")
    with unscoped(), get_session() as session:
        row = session.scalar(
            select(MembershipRow).where(MembershipRow.org_id == current["org_id"], MembershipRow.user_id == user_id)
        )
        if row is None:
            raise HTTPException(404, "Member not found.")
        if "owner" in (row.role, body.role) and current["role"] != "owner":
            raise HTTPException(403, "Only an owner can grant or remove the owner role.")
        if row.role == "owner" and body.role != "owner" and _owners(session, current["org_id"]) <= 1:
            raise HTTPException(409, "An organization needs at least one owner.")
        row.role = body.role
        session.commit()
        return {"user_id": user_id, "role": body.role}


@router.delete("/api/organization/members/{user_id}", **doc("DELETE", "/api/organization/members/{user_id}"))
def remove_member(user_id: str, request: Request) -> dict:
    """Remove someone from the current organization. The last owner cannot be removed."""
    current = require_role(request, "admin")
    with unscoped(), get_session() as session:
        row = session.scalar(
            select(MembershipRow).where(MembershipRow.org_id == current["org_id"], MembershipRow.user_id == user_id)
        )
        if row is None:
            raise HTTPException(404, "Member not found.")
        if row.role == "owner" and current["role"] != "owner":
            raise HTTPException(403, "Only an owner can remove an owner.")
        if row.role == "owner" and _owners(session, current["org_id"]) <= 1:
            raise HTTPException(409, "An organization needs at least one owner.")
        session.delete(row)
        session.commit()
        return {"removed": user_id}


# ---- Export and deletion (phase O5) ---------------------------------------------------

_SECRET_KEY = re.compile(r"token|secret|password|credential|private_key", re.IGNORECASE)
# F8: secret values stay out of exports, even sealed.
_DROPPED_COLUMNS = {"token_hash", "ciphertext", "key_id"}


def _redact(value):
    """Remove anything that looks like a secret from exported values.

    Keys are checked twice: by the substrings above (the first rule, which also catches
    "accesstoken") and by the guardrails' is_secret_key (api_key, Authorization, Cookie,
    session and the like, through remove_secrets). Text loses Authorization, Cookie and
    Bearer values, secret query parameters, URL logins and known key formats.
    """
    if isinstance(value, dict):
        value = {
            k: ("[removed]" if _SECRET_KEY.search(k) and not k.endswith(("_count", "tokens")) else _redact(v))
            for k, v in value.items()
        }
    elif isinstance(value, list):
        value = [_redact(item) for item in value]
    return remove_secrets(value)


def _export_value(column: str, value):
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, str) and column.endswith("_json") and value[:1] in "[{":
        try:
            import json

            return _redact(json.loads(value))
        except ValueError:
            pass
    if isinstance(value, str) and is_secret_key(column):
        return "[removed]"
    return _redact(value) if isinstance(value, (dict, list, str)) else value


def _tenant_tables():
    from perfagent.db.models import Base, TenantMixin

    by_table = {
        mapper.class_.__tablename__: mapper.class_
        for mapper in Base.registry.mappers
        if issubclass(mapper.class_, TenantMixin)
    }
    # Parents before children; deletion walks this in reverse.
    return [by_table[table.name] for table in Base.metadata.sorted_tables if table.name in by_table]


@router.get("/api/organization/export", **doc("GET", "/api/organization/export"))
def export_organization(request: Request):
    """Download everything the current organization owns as JSON. Secrets are left out."""
    from fastapi.responses import JSONResponse

    current = require_role(request, "owner")
    tables: dict[str, list] = {}
    with get_session() as session:  # organization-scoped: only this organization's rows
        for cls in _tenant_tables():
            columns = [c for c in cls.__mapper__.columns if c.name not in _DROPPED_COLUMNS]
            tables[cls.__tablename__] = [
                {c.name: _export_value(c.name, getattr(row, c.key)) for c in columns}
                for row in session.scalars(select(cls))
            ]
    with unscoped(), get_session() as session:
        org = session.get(OrganizationRow, current["org_id"])
        members = [
            {"email": u.email, "name": u.name, "role": mem.role}
            for mem, u in session.execute(
                select(MembershipRow, UserRow)
                .join(UserRow, UserRow.id == MembershipRow.user_id)
                .where(MembershipRow.org_id == current["org_id"])
            )
        ]
    body = {
        "organization": {"id": org.id, "slug": org.slug, "name": org.name},
        "exported_at": _naive_utc().isoformat() + "Z",
        "members": members,
        "tables": tables,
        "note": "Tokens, secrets, passwords and credentials are removed from this export.",
    }
    return JSONResponse(
        body, headers={"Content-Disposition": f'attachment; filename="perfagent-{org.slug}-export.json"'}
    )
