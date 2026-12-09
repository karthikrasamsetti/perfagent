"""Saved Git push access: a project remembers one way to push to its own repository.

GET    /api/projects/{project_id}/git-push -> what push access the project has (never the token)
PUT    /api/projects/{project_id}/git-push -> {"token": ...}: check a token can push, then seal it
                                              {"method": "machine"}: check this computer's own Git
                                              sign-in can push, then remember to use it
DELETE /api/projects/{project_id}/git-push -> forget it

"machine" stores no credential: pushes run git with no token and let it use the computer's
credential helper (Git Credential Manager, osxkeychain) or SSH keys. It works only while
PerfAgent runs locally; a managed workspace treats it as absent, so a hosted server never
lends its own Git sign-in.

The token is sealed with the same local key as the GitHub token connection
(github_connection._credential_key) and stored under ``git_push`` in the project
settings, which the project API never returns (projects.RESERVED_KEYS). It is only
used for the project's saved repository: changing the repository URL forgets it.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from urllib.parse import urlsplit

import httpx
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse

from perfagent import audit
from perfagent.api.access import managed_execution_blocked, require_local_execution
from perfagent.api.docs import doc
from perfagent.api.github_connection import API, CONNECTION, _credential_key, _repository_name
from perfagent.api.projects import begin_name_write
from perfagent.config import get_settings
from perfagent.db import get_session
from perfagent.db.models import ProjectRow
from perfagent.gitexport import ExportError, GitTarget
from perfagent.gitexport.publisher import (
    GitAuthError,
    GitPublishError,
    check_push_access,
    normalise_repo_url,
    repo_host,
    validate_target,
)

router = APIRouter()
KEY = "git_push"
PATH = "/api/projects/{project_id}/git-push"
# Printable token characters only: GitHub (ghp_, github_pat_), GitLab (glpat-), Azure DevOps,
# Bitbucket and Gitea tokens all fit. No whitespace or control characters.
TOKEN = re.compile(r"[A-Za-z0-9_.~+/=-]{10,512}")

INVALID_BODY = "Enter a valid access token."
INVALID_METHOD = "Choose an access token or this computer's Git sign-in."
MACHINE = "machine"
NO_REPO = "Save the project's repository URL in Project settings first."
NOT_HTTPS = "Push access is saved for https:// repositories only. SSH pushes use the server's SSH key."
REFUSED = "The token was refused. Check it can push to this repository."
READ_ONLY = "This token can read the repository but cannot push to it."
UNREACHABLE = "PerfAgent could not reach the repository to check the token."
CHANGED = "The project's repository changed while the token was checked. Try again."
UNREADABLE = "PerfAgent could not read the saved push access. Replace it in Project settings or enter a one-time token."
NO_LONGER_WORKS = "Saved push access no longer works. Replace it in Project settings or enter a one-time token."


def machine_read_only(repo: str) -> str:
    return f"This computer can read {repo} but its Git sign-in cannot push to it."


def machine_refused(host: str, repo: str) -> str:
    return (
        f"This computer is not signed in to {host} with access to {repo}. Sign in with Git once (for example "
        "run git push in a terminal, or sign in with Git Credential Manager), then check again."
    )


def machine_unreachable(repo: str) -> str:
    return f"PerfAgent could not reach {repo} to check this computer's Git sign-in."


def machine_no_longer_works(repo: str) -> str:
    return (
        f"This computer's Git sign-in was refused for {repo}. Sign in again, choose a token in Project "
        "settings, or enter a one-time token."
    )


def machine_signin_allowed() -> bool:
    """Whether git may use this computer's own sign-in: only when PerfAgent runs locally."""
    return not managed_execution_blocked()


def display_repo(url: str) -> str:
    """host/path of a repository URL, for messages and the activity log."""
    value = (url or "").strip()
    if "://" in value:
        parts = urlsplit(value)
        return f"{(parts.hostname or '').lower()}{parts.path}".rstrip("/")
    return value.split("@")[-1]


def mismatch(url: str) -> HTTPException:
    return HTTPException(
        409, f"Saved push access is for {display_repo(url)}. Enter a one-time token to push elsewhere."
    )


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _github_repo(url: str) -> str | None:
    """owner/name when url is an https://github.com repository, else None."""
    try:
        return _repository_name(url or "")
    except HTTPException:
        return None


def _seal(token: str) -> str:
    return Fernet(_credential_key()).encrypt(token.encode()).decode()


def unseal(sealed: str) -> str:
    try:
        return Fernet(_credential_key()).decrypt(sealed.encode()).decode()
    except (InvalidToken, HTTPException, AttributeError, ValueError) as error:
        raise HTTPException(503, UNREADABLE) from error


def github_permissions(repo: str, token: str) -> dict:
    """The token's permissions on a github.com repository (raises 403 when refused)."""
    try:
        response = httpx.request(
            "GET",
            f"{API}/repos/{repo}",
            headers={
                "Accept": "application/json",
                "Authorization": f"Bearer {token}",
                "X-GitHub-Api-Version": "2026-03-10",
            },
            timeout=10,
        )
        if response.status_code in {401, 403, 404}:
            raise HTTPException(403, REFUSED)
        response.raise_for_status()
        permissions = response.json().get("permissions")
        return permissions if isinstance(permissions, dict) else {}
    except (httpx.HTTPError, ValueError, AttributeError) as error:
        raise HTTPException(502, "GitHub could not be reached to check the token.") from error


def _method(saved) -> str | None:
    """ "token" or "machine" for a usable saved access record, else None."""
    if not isinstance(saved, dict):
        return None
    if saved.get("sealed_token"):
        return "token"
    return MACHINE if saved.get("method") == MACHINE else None


def _saved(settings: dict) -> dict | None:
    """The saved push access, if it is for the project's current repository."""
    saved = settings.get(KEY)
    if (
        _method(saved)
        and normalise_repo_url(saved.get("repo_url")) == normalise_repo_url(settings.get("repo_url"))
        and settings.get("repo_url")
    ):
        return saved
    return None


def _connection(settings: dict) -> dict | None:
    """The token-method GitHub connection, if it is for the project's github.com repository."""
    connection = settings.get(CONNECTION)
    repo = _github_repo(settings.get("repo_url", ""))
    if (
        isinstance(connection, dict)
        and connection.get("sealed_token")
        and repo
        and repo.casefold() == str(connection.get("repository", "")).casefold()
    ):
        return connection
    return None


def status(settings: dict) -> dict:
    saved = _saved(settings)
    connection = None if saved else _connection(settings)
    method = _method(saved)
    if saved:
        via = "machine" if method == MACHINE else "saved"
        checked_at, push_checked = saved.get("checked_at"), bool(saved.get("push_checked"))
    elif connection and connection.get("push") is True:
        via, checked_at, push_checked = "github_connection", connection.get("push_checked_at"), True
    else:
        via, checked_at, push_checked = None, None, False
    return {
        "repo_url": settings.get("repo_url") or None,
        "saved": saved is not None,
        "checked_at": checked_at,
        "via": via,
        "push_checked": push_checked,
        "method": method,
    }


def _settings(project_id: str) -> dict:
    with get_session() as session:
        row = session.get(ProjectRow, project_id)
        if row is None:
            raise HTTPException(404, "Project not found.")
        return json.loads(row.settings_json)


def _update(project_id: str, change) -> dict:
    """Apply change(settings) under the project write lock; returns the new settings."""
    with get_session() as session:
        begin_name_write(session)
        row = session.get(ProjectRow, project_id, with_for_update=True, populate_existing=True)
        if row is None:
            raise HTTPException(404, "Project not found.")
        settings = json.loads(row.settings_json)
        change(settings)
        row.settings_json = json.dumps(settings)
        session.commit()
        return settings


def _no_store(payload: dict) -> JSONResponse:
    return JSONResponse(payload, headers={"Cache-Control": "no-store"})


def _check(repo_url: str, token: str) -> bool:
    """Prove the token can push to repo_url. Returns push_checked; raises HTTPException."""
    st = get_settings()
    allowed = [h.strip().lower() for h in st.git_allowed_hosts.split(",") if h.strip()]
    target = GitTarget(
        repo_url=repo_url,
        token=token,
        author_name=st.git_author_name,
        author_email=st.git_author_email,
        allowed_hosts=allowed,
    )
    try:
        validate_target(target)
    except ExportError as error:
        raise HTTPException(400, str(error)) from error
    host = repo_host(repo_url)
    if host == "github.com":
        repo = _github_repo(repo_url)
        if repo is None:
            raise HTTPException(400, "Use a GitHub repository URL such as https://github.com/owner/repo.")
        if github_permissions(repo, token).get("push") is not True:
            raise HTTPException(403, READ_ONLY)
        return True
    if not allowed or host not in allowed:
        raise HTTPException(400, f"Add {host} to GIT_ALLOWED_HOSTS before saving push access for it.")
    try:
        return check_push_access(target)
    except GitAuthError as error:
        raise HTTPException(403, REFUSED) from error
    except (GitPublishError, ExportError) as error:
        raise HTTPException(502, UNREACHABLE) from error


def _check_machine(repo_url: str) -> None:
    """Prove this computer's own Git sign-in can push to repo_url; raises HTTPException."""
    st = get_settings()
    target = GitTarget(
        repo_url=repo_url,
        author_name=st.git_author_name,
        author_email=st.git_author_email,
        allowed_hosts=[h.strip() for h in st.git_allowed_hosts.split(",") if h.strip()],
        use_machine_credentials=True,
    )
    try:
        validate_target(target)
    except ExportError as error:
        raise HTTPException(400, str(error)) from error
    repo = display_repo(repo_url)
    try:
        can_push = check_push_access(target)
    except GitAuthError as error:
        raise HTTPException(400, machine_refused(repo_host(repo_url), repo)) from error
    except (GitPublishError, ExportError) as error:
        raise HTTPException(502, machine_unreachable(repo)) from error
    if not can_push:
        raise HTTPException(400, machine_read_only(repo))


def _save(project_id: str, token: str | None) -> dict:
    """Check and store push access: a sealed token, or (token None) this computer's sign-in."""
    repo_url = (_settings(project_id).get("repo_url") or "").strip()
    if not repo_url:
        raise HTTPException(400, NO_REPO)
    now = _now()
    if token is None:
        if not machine_signin_allowed():  # the route already refuses; never store it hosted
            raise HTTPException(403, "This computer's Git sign-in can only be used when PerfAgent runs locally.")
        _check_machine(repo_url)
        access = {
            "method": MACHINE,
            "repo_url": repo_url,
            "host": repo_host(repo_url),
            "checked_at": now,
            "push_checked": True,
        }
        summary = f"Set pushes to use this computer's Git sign-in for {display_repo(repo_url)}"
    else:
        if not repo_url.startswith("https://"):
            raise HTTPException(400, NOT_HTTPS)
        push_checked = _check(repo_url, token)
        access = {
            "repo_url": repo_url,
            "host": repo_host(repo_url),
            "sealed_token": _seal(token),
            "saved_at": now,
            "checked_at": now,
            "push_checked": push_checked,
        }
        summary = f"Saved push access for {display_repo(repo_url)}"

    def store(settings):
        if normalise_repo_url(settings.get("repo_url")) != normalise_repo_url(repo_url):
            raise HTTPException(409, CHANGED)
        settings[KEY] = access

    settings = _update(project_id, store)
    audit.record(
        "git.push_access_saved",
        entity="project",
        entity_id=project_id,
        summary=summary,
    )
    return status(settings)


@router.get(PATH, **doc("GET", PATH))
def get_push_access(project_id: str):
    require_local_execution()
    return _no_store(status(_settings(project_id)))


@router.put(PATH, **doc("PUT", PATH))
async def save_push_access(project_id: str, request: Request):
    require_local_execution()
    # Manual parsing keeps the token out of request-validation error payloads.
    try:
        body = await request.json()
        method = body.get("method", "token")
    except (ValueError, TypeError, AttributeError) as error:
        raise HTTPException(422, INVALID_BODY) from error
    if method == MACHINE:
        token = None
    elif method == "token":
        try:
            token = body["token"]
            if not isinstance(token, str) or not TOKEN.fullmatch(token):
                raise ValueError
        except (KeyError, ValueError, TypeError) as error:
            raise HTTPException(422, INVALID_BODY) from error
    else:
        raise HTTPException(422, INVALID_METHOD)
    return _no_store(await run_in_threadpool(_save, project_id, token))


@router.delete(PATH, **doc("DELETE", PATH))
def remove_push_access(project_id: str):
    require_local_execution()
    removed = {}

    def drop(settings):
        removed["access"] = settings.pop(KEY, None)

    settings = _update(project_id, drop)
    if removed["access"]:
        audit.record(
            "git.push_access_removed",
            entity="project",
            entity_id=project_id,
            summary=f"Removed push access for {display_repo(removed['access'].get('repo_url', ''))}",
        )
    return _no_store(status(settings))


# ------------------------------------------------------------------ export


def push_credential(project_id: str, settings: dict, repo_url: str) -> tuple[str, str] | None:
    """The saved credential for an https push to repo_url with no one-time token.

    Returns (token, source) where source is "saved", "machine" (token "", push with this
    computer's own Git sign-in) or "github_connection", None when the project has no saved
    credential, and raises 409 when the saved credential is for a different repository
    (never falls back to another one silently). Machine access counts only while
    PerfAgent runs locally; in a managed workspace it is treated as absent.
    """
    wanted = normalise_repo_url(repo_url)
    project_repo = normalise_repo_url(settings.get("repo_url"))
    saved = settings.get(KEY)
    method = _method(saved)
    if method == MACHINE and not machine_signin_allowed():
        method = None
    if method:
        if not wanted == project_repo == normalise_repo_url(saved.get("repo_url")):
            raise mismatch(saved.get("repo_url", ""))
        if method == MACHINE:
            return "", MACHINE
        return unseal(saved["sealed_token"]), "saved"

    connection = settings.get(CONNECTION)
    if not (isinstance(connection, dict) and connection.get("sealed_token")):
        return None
    if wanted != project_repo or _connection(settings) is None:
        if connection.get("push") is True:
            raise mismatch(f"https://github.com/{connection.get('repository', '')}")
        return None
    token = unseal(connection["sealed_token"])
    if connection.get("push") is not True:
        try:
            permissions = github_permissions(connection["repository"], token)
        except HTTPException as error:
            if error.status_code == 403:
                raise HTTPException(409, NO_LONGER_WORKS) from error
            raise
        if permissions.get("push") is not True:
            return None
        _mark_connection_push(project_id, connection["sealed_token"])
    return token, "github_connection"


def _mark_connection_push(project_id: str, sealed: str) -> None:
    def mark(settings):
        connection = settings.get(CONNECTION)
        if isinstance(connection, dict) and connection.get("sealed_token") == sealed:
            connection["push"] = True
            connection["push_checked_at"] = _now()

    _update(project_id, mark)
