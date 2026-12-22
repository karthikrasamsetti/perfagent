"""Authenticate managed workspace requests at the trusted gateway boundary."""

from __future__ import annotations

import re
import secrets
from dataclasses import dataclass

from fastapi import HTTPException
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from perfagent.config import get_settings

PUBLIC_PAGES = frozenset({"/", "/demo", "/sign-in", "/sign-up"})
PUBLIC_ASSET = re.compile(r"/assets/[a-zA-Z0-9_.-]+\.(?:js|css|png|jpg|svg|woff2?)")
# A client's read-only link (F7): exactly one token, nothing after it. See api/share_links.py.
PUBLIC_SHARE = re.compile(r"/share/[A-Za-z0-9_-]{43}")
# Signed-in people who belong to no organization yet may only see who they are, accept an
# invitation or create an organization.
ONBOARDING = frozenset(
    {
        ("GET", "/api/me"),
        ("POST", "/api/invitations/accept"),
        ("POST", "/api/organizations"),
        ("GET", "/api/workspace/session"),
        ("GET", "/api/health"),
    }
)

MANAGED_EXECUTION_DETAIL = "Execution is unavailable in managed workspaces until an isolated runner is configured."


def managed_execution_blocked() -> bool:
    return get_settings().perfagent_access_mode == "managed"


def require_local_execution() -> None:
    if managed_execution_blocked():
        raise HTTPException(status_code=403, detail=MANAGED_EXECUTION_DETAIL)


@dataclass(frozen=True)
class Principal:
    subject: str
    # Verified email, when the gateway sends X-PerfAgent-Email; used to tie invitations
    # to the address they were sent to.
    email: str | None = None


def _single_header(headers: Headers, name: str) -> str | None:
    values = headers.getlist(name)
    return values[0] if len(values) == 1 else None


class WorkspaceAccess:
    """Accept identity assertions only from the configured authentication gateway."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in {"http", "websocket"}:
            await self.app(scope, receive, send)
            return

        config = get_settings()
        if config.perfagent_access_mode == "local":
            await self.app(scope, receive, send)
            return

        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return

        path = scope["path"]
        if scope["method"] in {"GET", "HEAD"} and (
            path in PUBLIC_PAGES or PUBLIC_ASSET.fullmatch(path) or PUBLIC_SHARE.fullmatch(path)
        ):
            await self.app(scope, receive, send)
            return
        if scope["method"] in {"GET", "HEAD"} and path.startswith("/share/"):
            # Any other /share/ address is a link that does not open: the same page as an
            # unknown token, answered here without reading the database or the app.
            from perfagent.api.share_links import not_found

            await not_found()(scope, receive, send)
            return

        expected = config.perfagent_gateway_secret.get_secret_value()
        allowed = config.perfagent_workspace_members
        headers = Headers(scope=scope)
        supplied = _single_header(headers, "x-perfagent-gateway-secret") or ""
        subject = _single_header(headers, "x-perfagent-subject")
        assurance = _single_header(headers, "x-perfagent-assurance")

        if len(expected) < 32:
            status, detail = 503, "Managed access is not configured."
        elif len(headers.getlist("x-perfagent-email")) > 1:
            # Two emails mean a client-supplied one got past the gateway: trust neither.
            status, detail = 401, "Sign in through the PerfAgent gateway."
        elif not secrets.compare_digest(supplied.encode(), expected.encode()) or not subject:
            status, detail = 401, "Sign in through the PerfAgent gateway."
        elif assurance != "mfa":
            status, detail = 403, "Workspace membership and multi-factor sign-in are required."
        else:
            status, detail, found = await self._membership(scope, headers, subject, allowed)
        if status is None:
            state = scope.setdefault("state", {})
            email = (_single_header(headers, "x-perfagent-email") or "").strip() or None
            state["principal"] = Principal(subject, email)
            if found.get("org_id"):
                state["organization"] = found
            # Gateway credentials terminate here and never reach API handlers.
            gateway_headers = {
                b"x-perfagent-gateway-secret",
                b"x-perfagent-subject",
                b"x-perfagent-assurance",
                b"x-perfagent-email",
            }
            scope = {
                **scope,
                "headers": [(key, value) for key, value in scope["headers"] if key.lower() not in gateway_headers],
            }
            await self.app(scope, receive, send)
            return

        await JSONResponse({"detail": detail}, status_code=status)(scope, receive, send)

    @staticmethod
    async def _membership(scope: Scope, headers: Headers, subject: str, bootstrap: set[str]):
        """(status, detail, membership): status None lets the request through."""
        from perfagent.api.organizations import resolve_membership

        requested = _single_header(headers, "x-perfagent-org")
        found = await run_in_threadpool(resolve_membership, subject, requested, set(bootstrap))
        if found.get("denied"):
            return 404, "Organization not found.", found
        # Pages and assets carry no customer data; the app must load to accept an invitation.
        page = scope["method"] in {"GET", "HEAD"} and not scope["path"].startswith("/api/")
        if found.get("onboarding") and not page and (scope["method"], scope["path"]) not in ONBOARDING:
            return 403, "Workspace membership and multi-factor sign-in are required.", found
        return None, None, found
