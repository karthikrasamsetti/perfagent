"""Organizations: which organization the current work belongs to.

Every customer row in the database carries an ``org_id`` (see ``db.models.TenantMixin``).
Reads, updates and deletes are filtered to the current organization and new rows are
stamped with it automatically, so application code cannot see or change another
organization's data by forgetting a filter.

The current organization lives in a context variable:

* Each HTTP request sets it (``OrganizationContext`` middleware). Sync endpoints run in a
  thread pool that copies the context, so they see the same value.
* In local mode, work outside a request uses the built-in ``local`` organization, so the
  single-user workspace, the CLI and the tests need no setup.
* In managed (hosted) mode, work outside a request has no organization and any query on a
  customer table raises ``OrganizationRequired`` instead of reading everything.

``unscoped()`` lifts the filter for platform tasks that must see every organization, such
as listing organizations. Use it only where that is the intent.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

LOCAL_ORG_ID = "local"
LOCAL_ORG_NAME = "Local workspace"
_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,31}")

_current: ContextVar[str | None] = ContextVar("perfagent_org_id", default=None)
_bypass: ContextVar[bool] = ContextVar("perfagent_org_bypass", default=False)


class OrganizationRequired(RuntimeError):
    """Raised when customer data is touched with no organization in context."""


def _managed() -> bool:
    from perfagent.config import get_settings

    return get_settings().perfagent_access_mode == "managed"


def valid_org_id(value: str) -> bool:
    return bool(_ID.fullmatch(value or ""))


def current_org_id() -> str:
    """The organization the current work belongs to."""
    org = _current.get()
    if org:
        return org
    if _managed():
        raise OrganizationRequired("No organization is selected for this request.")
    return LOCAL_ORG_ID


def scoping_disabled() -> bool:
    return _bypass.get()


@contextmanager
def organization(org_id: str) -> Iterator[str]:
    """Run a block as one organization, for background work and tests."""
    if not valid_org_id(org_id):
        raise ValueError("Organization ids are 1-32 lowercase letters, digits, '-' or '_'.")
    token = _current.set(org_id)
    try:
        yield org_id
    finally:
        _current.reset(token)


@contextmanager
def unscoped() -> Iterator[None]:
    """Lift organization filtering for a platform task that must see every organization."""
    token = _bypass.set(True)
    try:
        yield
    finally:
        _bypass.reset(token)


class OrganizationContext:
    """ASGI middleware: every request runs as exactly one organization.

    Until sign-in with organizations exists (phase O2), every request belongs to the
    built-in local organization. The value is reset after each request, so it can never
    leak into the next one.
    """

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] not in {"http", "websocket"}:
            await self.app(scope, receive, send)
            return
        token = _current.set(_request_org(scope))  # None: no organization, see current_org_id()
        try:
            await self.app(scope, receive, send)
        finally:
            _current.reset(token)


def _request_org(scope) -> str | None:
    """The organization chosen for this request by the access gateway, or local.

    In managed mode WorkspaceAccess (the outer middleware) records the signed-in person's
    organization on the request; a person who belongs to none gets no organization, so
    customer data stays out of reach. Local mode always uses the local organization.
    """
    state = scope.get("state") or {}
    found = state.get("organization")
    if found:
        return found["org_id"]
    return None if state.get("principal") is not None else LOCAL_ORG_ID
