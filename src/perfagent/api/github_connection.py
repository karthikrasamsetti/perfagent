"""Project-scoped GitHub App authorization for the local workspace."""

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import stat
import tempfile
import time
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit

import httpx
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, RedirectResponse

from perfagent.api.access import require_local_execution
from perfagent.api.docs import doc
from perfagent.api.projects import begin_name_write
from perfagent.config import get_settings
from perfagent.db import get_session
from perfagent.db.models import ProjectRow

router = APIRouter()
COOKIE = "perfagent_github_state"
CALLBACK = "/api/github-app/callback"
CONNECTION = "github_connection"
API = "https://api.github.com"
REPO = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*/[A-Za-z0-9_-][A-Za-z0-9_.-]*")


class ConnectBody(BaseModel):
    repository: str = Field(max_length=150)


def _b64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode().rstrip("=")


def _deployment():
    settings = get_settings()
    callback = urlsplit(settings.perfagent_github_app_callback)
    if (
        settings.perfagent_github_app_id > 0
        and re.fullmatch(r"[a-z0-9-]+", settings.perfagent_github_app_slug)
        and settings.perfagent_github_app_client_id
        and settings.perfagent_github_app_client_secret.get_secret_value()
        and settings.perfagent_github_app_private_key.get_secret_value()
        and callback.hostname
        and not (callback.query or callback.fragment or callback.username)
        and callback.path == CALLBACK
        and (
            callback.scheme == "https"
            or (callback.scheme == "http" and callback.hostname in {"localhost", "127.0.0.1"})
        )
    ):
        return settings
    return None


def _api(method, url, token=None, **kwargs):
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
        headers["X-GitHub-Api-Version"] = "2026-03-10"
    try:
        response = httpx.request(method, url, headers=headers, timeout=10, **kwargs)
        if response.status_code in {401, 403, 404}:
            raise HTTPException(403, "GitHub did not grant access to this installation or repository.")
        response.raise_for_status()
        result = response.json()
        if not isinstance(result, dict):
            raise ValueError
        return result
    except (httpx.HTTPError, ValueError) as error:
        raise HTTPException(502, "GitHub could not complete the connection.") from error


def _app_jwt(settings):
    now = int(time.time())
    header = _b64(b'{"alg":"RS256","typ":"JWT"}')
    payload = _b64(
        json.dumps({"iat": now - 60, "exp": now + 300, "iss": str(settings.perfagent_github_app_id)}).encode()
    )
    message = f"{header}.{payload}"
    try:
        pem = settings.perfagent_github_app_private_key.get_secret_value().replace("\\n", "\n")
        key = serialization.load_pem_private_key(pem.encode(), password=None)
        if not isinstance(key, rsa.RSAPrivateKey):
            raise ValueError
        signature = key.sign(message.encode(), padding.PKCS1v15(), hashes.SHA256())
    except (TypeError, ValueError) as error:
        raise HTTPException(503, "The GitHub App signing key is invalid.") from error
    return f"{message}.{_b64(signature)}"


def _project(project_id):
    with get_session() as session:
        row = session.get(ProjectRow, project_id)
        if row is None:
            raise HTTPException(404, "Project not found.")
        return json.loads(row.settings_json)


def _key_path():
    return Path.home() / ".perfagent" / "github-credential.key"


def _credential_key():
    path = _key_path()
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        parent = path.parent.lstat()
        if not stat.S_ISDIR(parent.st_mode) or parent.st_mode & 0o022:
            raise ValueError
        if not path.exists():
            try:
                with tempfile.NamedTemporaryFile(dir=path.parent) as candidate:
                    candidate.write(Fernet.generate_key())
                    candidate.flush()
                    os.fsync(candidate.fileno())
                    os.link(candidate.name, path)
            except FileExistsError:
                pass
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077 or info.st_uid != os.getuid():
                raise ValueError
            key = stream.read(45)
        Fernet(key)
        return key
    except (OSError, ValueError) as error:
        raise HTTPException(503, "PerfAgent could not open its private credential store.") from error


def _repository_name(value):
    try:
        parsed = urlsplit(value.strip())
        repo = parsed.path.strip("/").removesuffix(".git")
        if (
            parsed.scheme != "https"
            or parsed.netloc.lower() != "github.com"
            or parsed.query
            or parsed.fragment
            or not REPO.fullmatch(repo)
        ):
            raise ValueError
        return repo
    except ValueError as error:
        raise HTTPException(422, "Enter a GitHub repository URL such as https://github.com/owner/repo.") from error


def _check_token(project_id, repo, token, save):
    _project(project_id)
    _api("GET", f"{API}/user", token)
    details = _api("GET", f"{API}/repos/{repo}", token)
    name = details.get("full_name")
    if not isinstance(name, str) or name.casefold() != repo.casefold():
        raise HTTPException(409, "Use the current URL of the repository you want to connect.")
    _api("GET", f"{API}/repos/{repo}/actions/workflows", token, params={"per_page": 1})
    if save:
        sealed = Fernet(_credential_key()).encrypt(token.encode()).decode()
        connection = {"repository": name, "sealed_token": sealed}
        if (details.get("permissions") or {}).get("push") is True:
            # Lets Git export push with this credential (api/git_push_access.py).
            connection["push"] = True
        _save_connection(project_id, connection)
    return {"repository": name, "saved": save, "actions_read": True}


@router.post(
    "/api/projects/{project_id}/github-connection/token",
    **doc("POST", "/api/projects/{project_id}/github-connection/token"),
)
async def check_token_connection(project_id: str, request: Request):
    require_local_execution()
    # Manual parsing keeps credentials out of request-validation error payloads.
    try:
        body = await request.json()
        url, token, save = body["repository_url"], body["token"], body["save"]
        if (
            not isinstance(url, str)
            or len(url) > 500
            or not isinstance(token, str)
            or not re.fullmatch(r"[A-Za-z0-9_]{10,512}", token)
            or type(save) is not bool
        ):
            raise ValueError
    except (KeyError, ValueError, TypeError) as error:
        raise HTTPException(422, "Enter a repository URL and valid GitHub token.") from error
    result = await run_in_threadpool(_check_token, project_id, _repository_name(url), token, save)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


def connection_token(connection, repository):
    if repository.casefold() != connection["repository"].casefold():
        raise HTTPException(409, "Connect this repository to the project in Integrations.")
    if "sealed_token" in connection:
        try:
            return Fernet(_credential_key()).decrypt(connection["sealed_token"].encode()).decode()
        except InvalidToken as error:
            raise HTTPException(503, "Reconnect GitHub to replace the unreadable credential.") from error
    settings = _deployment()
    if settings is None:
        raise HTTPException(409, "The GitHub App is unavailable. Reconnect GitHub in Integrations.")
    installation = connection["installation_id"]
    data = _api(
        "POST",
        f"{API}/app/installations/{installation}/access_tokens",
        _app_jwt(settings),
        json={"repository_ids": [connection["repository_id"]], "permissions": {"actions": "write"}},
    )
    if not isinstance(data.get("token"), str) or not data["token"]:
        raise HTTPException(502, "GitHub did not issue an installation credential.")
    return data["token"]


def receipt_key(connection=None):
    if connection and "sealed_token" in connection:
        return _credential_key()
    settings = get_settings()
    return (
        settings.perfagent_github_app_client_secret.get_secret_value()
        or settings.perfagent_github_token.get_secret_value()
    ).encode()


def _state_signature(value):
    return hmac.new(receipt_key(), b"perfagent-github-connect:" + value.encode(), hashlib.sha256).hexdigest()


@router.get(
    "/api/projects/{project_id}/github-connection", **doc("GET", "/api/projects/{project_id}/github-connection")
)
def connection_status(project_id: str):
    require_local_execution()
    saved = _project(project_id).get(CONNECTION)
    settings = _deployment()
    return {
        "available": settings is not None,
        "legacy": settings is None and bool(get_settings().perfagent_github_token.get_secret_value()),
        "repository": saved["repository"] if saved else None,
        "method": ("token" if "sealed_token" in saved else "app") if saved else None,
        "install_url": f"https://github.com/apps/{settings.perfagent_github_app_slug}/installations/new"
        if settings
        else None,
    }


@router.get(
    "/api/projects/{project_id}/github-connection/workflows",
    **doc("GET", "/api/projects/{project_id}/github-connection/workflows"),
)
def connection_workflows(project_id: str):
    require_local_execution()
    connection = _project(project_id).get(CONNECTION)
    if not connection:
        raise HTTPException(409, "Connect GitHub first.")
    repo = connection["repository"]
    token = connection_token(connection, repo)
    result = _api("GET", f"{API}/repos/{repo}/actions/workflows", token, params={"per_page": 100})
    return {
        "workflows": [
            {"name": row["name"], "file": row["path"].rsplit("/", 1)[-1]}
            for row in result.get("workflows", [])
            if row.get("state") == "active"
        ]
    }


@router.post(
    "/api/projects/{project_id}/github-connection", **doc("POST", "/api/projects/{project_id}/github-connection")
)
def start_connection(project_id: str, body: ConnectBody):
    require_local_execution()
    _project(project_id)
    settings = _deployment()
    if settings is None:
        raise HTTPException(503, "GitHub sign-in is awaiting setup by your PerfAgent administrator.")
    repository = body.repository.strip()
    if not REPO.fullmatch(repository):
        raise HTTPException(422, "Enter a GitHub repository as owner/name.")
    nonce = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(48)
    payload = _b64(json.dumps([project_id, repository, nonce, verifier, int(time.time()) + 600]).encode())
    query = urlencode(
        {
            "client_id": settings.perfagent_github_app_client_id,
            "redirect_uri": settings.perfagent_github_app_callback,
            "state": nonce,
            "code_challenge": _b64(hashlib.sha256(verifier.encode()).digest()),
            "code_challenge_method": "S256",
        }
    )
    response = JSONResponse({"authorization_url": "https://github.com/login/oauth/authorize?" + query})
    response.headers["Cache-Control"] = "no-store"
    response.set_cookie(
        COOKIE,
        payload + "." + _state_signature(payload),
        httponly=True,
        samesite="lax",
        secure=settings.perfagent_github_app_callback.startswith("https:"),
        path=CALLBACK,
        max_age=600,
    )
    return response


@router.get(CALLBACK, **doc("GET", CALLBACK))
def finish_connection(request: Request, state: str = "", code: str = ""):
    require_local_execution()
    settings = _deployment()
    payload, _, signature = request.cookies.get(COOKIE, "").partition(".")
    try:
        if (
            not settings
            or not payload
            or not hmac.compare_digest(signature.encode(), _state_signature(payload).encode())
        ):
            raise ValueError
        project_id, repository, nonce, verifier, expiry = json.loads(
            base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))
        )
        if expiry < time.time() or not state.isascii() or not hmac.compare_digest(state.encode(), str(nonce).encode()):
            raise ValueError
    except (ValueError, TypeError) as error:
        raise HTTPException(
            400, "This connection request expired or is invalid. Start again in Integrations."
        ) from error
    outcome = "connected"
    try:
        if not code:
            raise HTTPException(403, "GitHub authorization was cancelled.")
        user = _api(
            "POST",
            "https://github.com/login/oauth/access_token",
            data={
                "client_id": settings.perfagent_github_app_client_id,
                "client_secret": settings.perfagent_github_app_client_secret.get_secret_value(),
                "code": code,
                "redirect_uri": settings.perfagent_github_app_callback,
                "code_verifier": verifier,
            },
        )
        token = user.get("access_token")
        if not isinstance(token, str) or not token:
            raise HTTPException(403, "GitHub authorization was unavailable.")
        repo = _api("GET", f"{API}/repos/{repository}", token)
        if not (repo.get("permissions") or {}).get("admin"):
            raise HTTPException(403, "A repository administrator must connect it.")
        installation = _api("GET", f"{API}/repos/{repository}/installation", _app_jwt(settings))
        if type(repo.get("id")) is not int or type(installation.get("id")) is not int:
            raise HTTPException(502, "GitHub did not return valid repository and installation IDs.")
        connection = {"repository": repository, "repository_id": repo["id"], "installation_id": installation["id"]}
        connection_token(connection, repository)
        _save_connection(project_id, connection)
    except HTTPException:
        outcome = "unavailable"
    callback = urlsplit(settings.perfagent_github_app_callback)
    response = RedirectResponse(
        f"{callback.scheme}://{callback.netloc}/projects/{quote(project_id, safe='')}"
        f"/integrations?setup=github&connection={outcome}",
        status_code=303,
    )
    response.delete_cookie(COOKIE, path=CALLBACK)
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


def _save_connection(project_id, connection):
    with get_session() as session:
        begin_name_write(session)
        row = session.get(ProjectRow, project_id, with_for_update=True)
        if row is None:
            raise HTTPException(404, "Project not found.")
        saved = json.loads(row.settings_json)
        previous = saved.get(CONNECTION)
        if previous and previous["repository"].casefold() != connection["repository"].casefold():
            saved.pop("github_workflows", None)
        saved[CONNECTION] = connection
        row.settings_json = json.dumps(saved)
        session.commit()


@router.delete(
    "/api/projects/{project_id}/github-connection", **doc("DELETE", "/api/projects/{project_id}/github-connection")
)
def disconnect(project_id: str):
    require_local_execution()
    with get_session() as session:
        begin_name_write(session)
        row = session.get(ProjectRow, project_id, with_for_update=True)
        if row is None:
            raise HTTPException(404, "Project not found.")
        saved = json.loads(row.settings_json)
        saved.pop(CONNECTION, None)
        saved.pop("github_workflows", None)
        row.settings_json = json.dumps(saved)
        session.commit()
    return {"disconnected": True}
