"""Project environments and the secret store (F8): routes.

- Reads need the viewer role on the project; every write needs the editor role on the
  project (``_PROJECT_ROUTES``) and the admin role in the organization (checked here). A
  local workspace's single user is the owner, so writes work there.
- Values are write-only: no response contains a value, a hint or the ciphertext.
- Secret bodies are read by hand, not by a pydantic model, because FastAPI's 422 answers
  repeat the input. Every refusal here is a fixed message that never contains the value.
- Every handler checks that the row named in the path belongs to the project in the path.
- Responses carry ``Cache-Control: no-store``.
- Audit rows name the secret and its environment, never the value.
- Hosted workspaces without ``PERFAGENT_SECRET_KEYS`` refuse secret writes with 503; they
  never fall back to the local key file.

``adopt`` ("Move to secret store", B4) moves a plain value a saved plan holds into the store and
saves the plan with ``${secret:NAME}`` in its place, so the value never passes through the browser.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, StrictBool, StrictInt, ValidationError
from sqlalchemy.exc import IntegrityError

from perfagent import audit
from perfagent.api.docs import doc
from perfagent.api.organizations import require_role
from perfagent.contracts.load_model import LoadModel
from perfagent.contracts.secret_refs import KEPT_CLIENT_SECRET
from perfagent.db import PlanRow, get_session
from perfagent.db.models import (
    DataFileRow,
    ProjectEnvironmentRow,
    ProjectRow,
    ProjectSecretRow,
    WorkspaceDraftRow,
)
from perfagent.planner.review_sources import update_review_sources
from perfagent.secret_store import keys, store
from perfagent.tenancy import current_org_id

router = APIRouter()

NO_STORE = {"Cache-Control": "no-store"}
MAX_BODY_BYTES = 64_000
MAX_IMPORT = 50
MAX_LIMIT = 100_000

BODY_DETAIL = "Send JSON with name, value and environment_id."
VALUE_DETAIL = f"The value must be text of 1 to {store.MAX_VALUE_CHARS} characters."
NAME_DETAIL = "Secret names are 1 to 40 characters: capital letters, digits and _, starting with a letter."
PURPOSE_DETAIL = "purpose is request or apm."


def _fail(status: int, detail: str) -> HTTPException:
    return HTTPException(status, detail, headers=NO_STORE)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _actor(request: Request) -> str:
    principal = getattr(request.state, "principal", None)
    return principal.subject if principal is not None else "local"


def _admin(request: Request) -> None:
    try:
        require_role(request, "admin")
    except HTTPException as error:
        raise _fail(error.status_code, str(error.detail)) from None


def _project(session, project_id: str) -> ProjectRow:
    row = session.get(ProjectRow, project_id) if project_id and len(project_id) <= 32 else None
    if row is None:
        raise _fail(404, "Project not found")
    return row


def _with_body(entry: dict, model: type[BaseModel]) -> dict:
    """Document a body that the handler reads by hand."""
    extra = dict(entry.get("openapi_extra") or {})
    extra["requestBody"] = {
        "required": True,
        "content": {"application/json": {"schema": model.model_json_schema()}},
    }
    return {**entry, "openapi_extra": extra}


# ---- environments ---------------------------------------------------------------------


class EnvironmentIn(BaseModel):
    name: str = Field(max_length=200)
    target_base_url: str = Field(max_length=2000)
    extra_origins: list[str] = Field(default_factory=list, max_length=20)
    data_file_id: str = Field(default="", max_length=64)
    max_users: StrictInt | None = None
    max_rps: StrictInt | None = None
    production: StrictBool = False


class ImportIn(BaseModel):
    presets: dict[str, Any] = Field(default_factory=dict)


def _environment_name(value: str) -> str:
    name = " ".join((value or "").split())
    if not 1 <= len(name) <= store.MAX_ENVIRONMENT_NAME:
        raise _fail(422, f"Environment names are 1 to {store.MAX_ENVIRONMENT_NAME} characters.")
    return name


def _target(value: str) -> str:
    text = (value or "").strip()
    try:
        parts = urlsplit(text)
        host = parts.hostname
        parts.port  # noqa: B018 - raises on a bad port
    except ValueError:
        host = None
    if (
        host is None
        or parts.scheme not in ("http", "https")
        or parts.username is not None
        or parts.password is not None
        or parts.fragment
        or len(text) > 500
    ):
        raise _fail(422, "The target must be a full http:// or https:// address without a login in it.")
    return text.rstrip("/") if parts.path not in ("", "/") else f"{parts.scheme}://{parts.netloc.lower()}"


def _origin(value: str) -> str:
    try:
        parts = urlsplit((value or "").strip())
        host = parts.hostname
        parts.port  # noqa: B018
    except ValueError:
        host = None
    if host is None or parts.scheme not in ("http", "https") or parts.username is not None or parts.password:
        raise _fail(
            422, "Each sign-in origin must be an http:// or https:// address such as https://login.example.com."
        )
    return f"{parts.scheme}://{parts.netloc.lower()}"


def _limit(value: int | None, what: str) -> int | None:
    if value is not None and not 1 <= value <= MAX_LIMIT:
        raise _fail(422, f"{what} must be between 1 and {MAX_LIMIT}, or empty for no limit.")
    return value


def _environment_fields(session, body: EnvironmentIn) -> dict:
    origins = list(dict.fromkeys(_origin(item) for item in body.extra_origins))
    if len(origins) > store.MAX_EXTRA_ORIGINS:
        raise _fail(422, f"An environment can have at most {store.MAX_EXTRA_ORIGINS} sign-in origins.")
    data_file_id = body.data_file_id.strip()
    if data_file_id and (len(data_file_id) > 32 or session.get(DataFileRow, data_file_id) is None):
        raise _fail(422, "That data file was not found.")
    name = _environment_name(body.name)
    return {
        "name": name,
        "name_lower": name.lower(),
        "target_base_url": _target(body.target_base_url),
        "extra_origins_json": json.dumps(origins),
        "data_file_id": data_file_id,
        "max_users": _limit(body.max_users, "Max users"),
        "max_rps": _limit(body.max_rps, "Max requests per second"),
        "production": body.production,
    }


def _name_taken(session, project_id: str, name_lower: str, except_id: str = "") -> bool:
    found = store.environment_by_name(session, project_id, name_lower)
    return found is not None and found.id != except_id


def _environment_or_404(session, project_id: str, environment_id: str) -> ProjectEnvironmentRow:
    row = store.environment_in_project(session, project_id, environment_id)
    if row is None:
        raise _fail(404, "Environment not found")
    return row


@router.get("/api/projects/{project_id}/environments", **doc("GET", "/api/projects/{project_id}/environments"))
def list_environments(project_id: str, response: Response) -> dict:
    """The project's environments, by name."""
    response.headers.update(NO_STORE)
    with get_session() as session:
        _project(session, project_id)
        return {"environments": [store.public_environment(row) for row in store.environments(session, project_id)]}


@router.post("/api/projects/{project_id}/environments", **doc("POST", "/api/projects/{project_id}/environments"))
def create_environment(project_id: str, body: EnvironmentIn, request: Request, response: Response) -> dict:
    """Add an environment. Admins only in hosted workspaces."""
    _admin(request)
    response.headers.update(NO_STORE)
    with get_session() as session:
        _project(session, project_id)
        fields = _environment_fields(session, body)
        if _name_taken(session, project_id, fields["name_lower"]):
            raise _fail(409, "This project already has an environment with that name.")
        if len(store.environments(session, project_id)) >= store.MAX_ENVIRONMENTS:
            raise _fail(409, f"A project can have at most {store.MAX_ENVIRONMENTS} environments.")
        row = ProjectEnvironmentRow(project_id=project_id, created_by=_actor(request), **fields)
        session.add(row)
        try:
            session.commit()
        except IntegrityError:
            raise _fail(409, "This project already has an environment with that name.") from None
        result = store.public_environment(row)
    audit.record(
        "environment.created",
        entity="project",
        entity_id=project_id,
        summary=f"Environment {result['name']}" + (" (production)" if result["production"] else ""),
        actor=_actor(request),
    )
    return result


@router.put(
    "/api/projects/{project_id}/environments/{environment_id}",
    **doc("PUT", "/api/projects/{project_id}/environments/{environment_id}"),
)
def update_environment(
    project_id: str, environment_id: str, body: EnvironmentIn, request: Request, response: Response
) -> dict:
    """Replace an environment's settings. Its secrets stay with it."""
    _admin(request)
    response.headers.update(NO_STORE)
    with get_session() as session:
        _project(session, project_id)
        row = _environment_or_404(session, project_id, environment_id)
        fields = _environment_fields(session, body)
        if _name_taken(session, project_id, fields["name_lower"], except_id=row.id):
            raise _fail(409, "This project already has an environment with that name.")
        for key, value in fields.items():
            setattr(row, key, value)
        try:
            session.commit()
        except IntegrityError:
            raise _fail(409, "This project already has an environment with that name.") from None
        result = store.public_environment(row)
    audit.record(
        "environment.updated",
        entity="project",
        entity_id=project_id,
        summary=f"Environment {result['name']}" + (" (production)" if result["production"] else ""),
        actor=_actor(request),
    )
    return result


@router.delete(
    "/api/projects/{project_id}/environments/{environment_id}",
    **doc("DELETE", "/api/projects/{project_id}/environments/{environment_id}"),
)
def delete_environment(
    project_id: str, environment_id: str, request: Request, response: Response, with_secrets: bool = False
) -> dict:
    """Delete an environment. Refused while it has secrets, unless ``with_secrets=true`` deletes them too."""
    _admin(request)
    response.headers.update(NO_STORE)
    with get_session() as session:
        _project(session, project_id)
        row = _environment_or_404(session, project_id, environment_id)
        held = store.count_secrets(session, project_id, row.id)
        if held and not with_secrets:
            raise _fail(409, f"This environment has {held} secret{'s' if held != 1 else ''}. Delete them first.")
        name = row.name
        for secret in store.secrets(session, project_id):
            if secret.environment_id == row.id:
                session.delete(secret)
        session.delete(row)
        session.commit()
    audit.record(
        "environment.deleted",
        entity="project",
        entity_id=project_id,
        summary=f"Environment {name}" + (f" and its {held} secret{'s' if held != 1 else ''}" if held else ""),
        actor=_actor(request),
    )
    return {"deleted": environment_id, "secrets_deleted": held}


@router.post(
    "/api/projects/{project_id}/environments/import",
    **doc("POST", "/api/projects/{project_id}/environments/import"),
)
def import_environments(project_id: str, body: ImportIn, request: Request, response: Response) -> dict:
    """Copy the browser's saved environment presets (``{presets: {name: {target}}}``) into the project."""
    _admin(request)
    response.headers.update(NO_STORE)
    if len(body.presets) > MAX_IMPORT:
        raise _fail(422, f"Import at most {MAX_IMPORT} environments at a time.")
    created: list[str] = []
    skipped: list[dict] = []
    with get_session() as session:
        _project(session, project_id)
        count = len(store.environments(session, project_id))
        seen: set[str] = set()
        for raw_name, entry in body.presets.items():
            label = " ".join(str(raw_name).split())[: store.MAX_ENVIRONMENT_NAME]
            target = entry.get("target") if isinstance(entry, dict) else None
            try:
                if not isinstance(target, str):
                    raise _fail(422, "No target address.")
                fields = _environment_fields(
                    session, EnvironmentIn(name=str(raw_name)[:200], target_base_url=target[:2000])
                )
            except HTTPException as error:
                skipped.append({"name": label, "reason": str(error.detail)})
                continue
            if fields["name_lower"] in seen or _name_taken(session, project_id, fields["name_lower"]):
                skipped.append({"name": label, "reason": "An environment with this name already exists."})
                continue
            if count >= store.MAX_ENVIRONMENTS:
                skipped.append({"name": label, "reason": f"A project can have at most {store.MAX_ENVIRONMENTS}."})
                continue
            session.add(ProjectEnvironmentRow(project_id=project_id, created_by=_actor(request), **fields))
            seen.add(fields["name_lower"])
            created.append(fields["name"])
            count += 1
        try:
            session.commit()
        except IntegrityError:
            raise _fail(409, "Another change added the same environments. Try the import again.") from None
    if created:
        audit.record(
            "environment.imported",
            entity="project",
            entity_id=project_id,
            summary="Imported environments " + ", ".join(created),
            actor=_actor(request),
        )
    return {"created": created, "skipped": skipped}


# ---- secrets --------------------------------------------------------------------------


class SecretIn(BaseModel):
    """Documentation only: the handler reads the body by hand (see the module notes)."""

    name: str = Field(description="Capital letters, digits and _, starting with a letter; at most 40.")
    value: str = Field(description=f"1 to {store.MAX_VALUE_CHARS} characters. Never returned.")
    environment_id: str = Field(default="", description='An environment of this project, or "" for every one.')
    purpose: str = Field(default="request", description="request (sent to tests) or apm.")


class SecretValueIn(BaseModel):
    """Documentation only: the handler reads the body by hand."""

    value: str = Field(description=f"1 to {store.MAX_VALUE_CHARS} characters. Never returned.")


async def _raw_json(request: Request) -> dict:
    """The request body as a JSON object, refused without repeating any of it."""
    raw = await request.body()
    if len(raw) > MAX_BODY_BYTES:
        raise _fail(422, VALUE_DETAIL)
    try:
        data = json.loads(raw)
    except ValueError:  # also invalid UTF-8
        raise _fail(422, BODY_DETAIL) from None
    if not isinstance(data, dict):
        raise _fail(422, BODY_DETAIL)
    return data


def _value(data: dict) -> str:
    value = data.get("value")
    if not isinstance(value, str) or not 1 <= len(value) <= store.MAX_VALUE_CHARS:
        raise _fail(422, VALUE_DETAIL)
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise _fail(422, VALUE_DETAIL) from None
    return value


def _keys() -> list[bytes]:
    try:
        return keys.load_keys()
    except keys.KeysUnavailable as error:
        raise _fail(503, str(error)) from None


def _scope_label(session, project_id: str, environment_id: str) -> str:
    if not environment_id:
        return "all environments"
    row = store.environment_in_project(session, project_id, environment_id)
    return row.name if row is not None else "a deleted environment"


@router.get("/api/projects/{project_id}/secrets", **doc("GET", "/api/projects/{project_id}/secrets"))
def list_secrets(project_id: str, response: Response) -> dict:
    """The project's secrets: names, environments, versions and dates. Values are never returned."""
    response.headers.update(NO_STORE)
    with get_session() as session:
        _project(session, project_id)
        items = [store.public_secret(row) for row in store.secrets(session, project_id)]
    return {"secrets": items, "store": {"ready": keys.ready(), "detail": keys.unavailable_reason()}}


@router.post(
    "/api/projects/{project_id}/secrets",
    **_with_body(doc("POST", "/api/projects/{project_id}/secrets"), SecretIn),
)
def create_secret(project_id: str, request: Request, response: Response, data: dict = Depends(_raw_json)) -> dict:
    """Store a new secret. Admins only in hosted workspaces."""
    _admin(request)
    response.headers.update(NO_STORE)
    name = data.get("name")
    if not isinstance(name, str) or not store.NAME.fullmatch(name):
        raise _fail(422, NAME_DETAIL)
    environment_id = data.get("environment_id") or ""
    if not isinstance(environment_id, str) or len(environment_id) > 32:
        raise _fail(404, "Environment not found")
    purpose = data.get("purpose") or store.REQUEST
    if purpose not in store.PURPOSES:
        raise _fail(422, PURPOSE_DETAIL)
    value = _value(data)
    actor = _actor(request)
    with get_session() as session:
        _project(session, project_id)
        if environment_id and store.environment_in_project(session, project_id, environment_id) is None:
            raise _fail(404, "Environment not found")
        if store.find_secret(session, project_id, environment_id, name, purpose) is not None:
            raise _fail(409, "A secret with this name already exists here. Replace its value instead.")
        if store.count_secrets(session, project_id) >= store.MAX_SECRETS:
            raise _fail(409, f"A project can have at most {store.MAX_SECRETS} secrets.")
        key_list = _keys()
        row = ProjectSecretRow(
            org_id=current_org_id(),
            project_id=project_id,
            environment_id=environment_id,
            name=name,
            purpose=purpose,
            version=1,
            created_by=actor,
            updated_by=actor,
        )
        store.seal(row, value, key_list)
        session.add(row)
        try:
            session.commit()
        except IntegrityError:
            raise _fail(409, "A secret with this name already exists here. Replace its value instead.") from None
        result = store.public_secret(row)
        where = _scope_label(session, project_id, environment_id)
    audit.record("secret.set", entity="project", entity_id=project_id, summary=f"{name} ({where})", actor=actor)
    return result


@router.put(
    "/api/projects/{project_id}/secrets/{secret_id}",
    **_with_body(doc("PUT", "/api/projects/{project_id}/secrets/{secret_id}"), SecretValueIn),
)
def replace_secret(
    project_id: str, secret_id: str, request: Request, response: Response, data: dict = Depends(_raw_json)
) -> dict:
    """Replace a secret's value; its version goes up by one."""
    _admin(request)
    response.headers.update(NO_STORE)
    value = _value(data)
    actor = _actor(request)
    with get_session() as session:
        _project(session, project_id)
        row = store.secret_in_project(session, project_id, secret_id)
        if row is None:
            raise _fail(404, "Secret not found")
        store.seal(row, value, _keys())
        row.version = (row.version or 0) + 1
        row.updated_by = actor
        row.updated_at = _now()
        session.commit()
        result = store.public_secret(row)
        where = _scope_label(session, project_id, row.environment_id)
    audit.record(
        "secret.replaced",
        entity="project",
        entity_id=project_id,
        summary=f"{result['name']} ({where}), version {result['version']}",
        actor=actor,
    )
    return result


@router.delete(
    "/api/projects/{project_id}/secrets/{secret_id}",
    **doc("DELETE", "/api/projects/{project_id}/secrets/{secret_id}"),
)
def delete_secret(project_id: str, secret_id: str, request: Request, response: Response) -> dict:
    """Delete a secret."""
    _admin(request)
    response.headers.update(NO_STORE)
    with get_session() as session:
        _project(session, project_id)
        row = store.secret_in_project(session, project_id, secret_id)
        if row is None:
            raise _fail(404, "Secret not found")
        name = row.name
        where = _scope_label(session, project_id, row.environment_id)
        session.delete(row)
        session.commit()
    audit.record(
        "secret.deleted", entity="project", entity_id=project_id, summary=f"{name} ({where})", actor=_actor(request)
    )
    return {"deleted": secret_id}


# ---- move to secret store (adopt) -----------------------------------------------------


class AdoptIn(BaseModel):
    """Documentation only: the handler reads the body by hand."""

    plan_id: str = Field(description="A saved test (plan) of this project.")
    field: str = Field(
        description="auth.client_secret, headers.<header name> or scenarios.<i>.steps.<j>.headers.<header name>."
    )
    name: str = Field(description="The new secret's name: capital letters, digits and _, starting with a letter.")
    environment_id: str = Field(default="", description='An environment of this project, or "" for every one.')


ADOPT_FIELD = re.compile(
    r"auth\.client_secret"
    r"|headers\.(?P<header>[^\r\n]{1,200})"
    r"|scenarios\.(?P<scenario>\d{1,4})\.steps\.(?P<step>\d{1,4})\.headers\.(?P<step_header>[^\r\n]{1,200})"
)
FIELD_DETAIL = "field is auth.client_secret, headers.<header name> or scenarios.<i>.steps.<j>.headers.<header name>."
NOTHING_TO_MOVE = (
    "That field holds no plain value to move: it is empty, missing or already uses a secret. "
    "Set the secret in the store and use ${secret:NAME} there instead."
)


def _field_path(field) -> tuple:
    """("auth", "client_secret"), ("headers", name) or ("scenarios", i, "steps", j, "headers", name)."""
    match = ADOPT_FIELD.fullmatch(field) if isinstance(field, str) else None
    if match is None:
        raise _fail(422, FIELD_DETAIL)
    if match["header"] is not None:
        return ("headers", match["header"])
    if match["step_header"] is not None:
        return ("scenarios", int(match["scenario"]), "steps", int(match["step"]), "headers", match["step_header"])
    return ("auth", "client_secret")


def _at(data, path: tuple):
    """The value at ``path`` in plan JSON, or None when any part is missing."""
    for part in path:
        if isinstance(part, int):
            data = data[part] if isinstance(data, list) and 0 <= part < len(data) else None
        else:
            data = data.get(part) if isinstance(data, dict) else None
        if data is None:
            return None
    return data


def _put(data, path: tuple, value) -> None:
    for part in path[:-1]:
        data = data[part]
    data[path[-1]] = value


def _movable(data: dict, path: tuple) -> str:
    """The plain value at ``path``: text without any ``${...}`` (a reference, a saved value or the
    kept marker). Refused with a fixed message otherwise."""
    if path[0] == "auth" and (_at(data, ("auth", "kind")) or "client_credentials") != "client_credentials":
        raise _fail(422, NOTHING_TO_MOVE)
    value = _at(data, path)
    if not isinstance(value, str) or not value or "${" in value or value == KEPT_CLIENT_SECRET:
        raise _fail(422, NOTHING_TO_MOVE)
    if len(value) > store.MAX_VALUE_CHARS:
        raise _fail(422, VALUE_DETAIL)
    return value


def _rewrite_drafts(session, project_id: str, plan_id: str, path: tuple, value: str, reference: str, revision):
    """Review and Quick start drafts of the plan get the reference where they still hold the value
    (or, for the client secret, the kept marker), and follow the plan's new revision."""
    old_revision, new_revision = revision
    for stage in ("review", "quick"):
        row = session.get(WorkspaceDraftRow, (project_id, f"{stage}:{plan_id}"))
        if row is None:
            continue
        try:
            payload = json.loads(row.payload_json)
        except ValueError:
            continue
        model = payload.get("model") if isinstance(payload, dict) else None
        if not isinstance(model, dict):
            continue
        if _at(model, path) in (value, KEPT_CLIENT_SECRET):
            _put(model, path, reference)
        if old_revision and model.get("guided_post_revision") == old_revision:
            model["guided_post_revision"] = new_revision
        row.payload_json = json.dumps(payload, separators=(",", ":"))


@router.post(
    "/api/projects/{project_id}/secrets/adopt",
    **_with_body(doc("POST", "/api/projects/{project_id}/secrets/adopt"), AdoptIn),
)
def adopt_secret(project_id: str, request: Request, response: Response, data: dict = Depends(_raw_json)) -> dict:
    """Move to secret store: store a plain value the saved plan holds and put ``${secret:NAME}`` in its place."""
    _admin(request)
    response.headers.update(NO_STORE)
    plan_id = data.get("plan_id")
    if not isinstance(plan_id, str) or not 1 <= len(plan_id) <= 32:
        raise _fail(404, "Test not found")
    path = _field_path(data.get("field"))
    field = data["field"]
    name = data.get("name")
    if not isinstance(name, str) or not store.NAME.fullmatch(name):
        raise _fail(422, NAME_DETAIL)
    environment_id = data.get("environment_id") or ""
    if not isinstance(environment_id, str) or len(environment_id) > 32:
        raise _fail(404, "Environment not found")
    reference = f"${{secret:{name}}}"
    actor = _actor(request)
    with get_session() as session:
        _project(session, project_id)
        plan = session.query(PlanRow).filter_by(id=plan_id).with_for_update().one_or_none()
        if plan is None or plan.project_id != project_id:
            raise _fail(404, "Test not found")
        if environment_id and store.environment_in_project(session, project_id, environment_id) is None:
            raise _fail(404, "Environment not found")
        try:
            before = LoadModel.model_validate_json(plan.load_model_json)
        except ValidationError:
            raise _fail(422, "This test no longer passes PerfAgent's checks. Open it in Review first.") from None
        plan_json = json.loads(plan.load_model_json)
        value = _movable(plan_json, path)
        if store.find_secret(session, project_id, environment_id, name) is not None:
            raise _fail(409, "A secret with this name already exists here. Pick another name.")
        if store.count_secrets(session, project_id) >= store.MAX_SECRETS:
            raise _fail(409, f"A project can have at most {store.MAX_SECRETS} secrets.")
        key_list = _keys()

        _put(plan_json, path, reference)
        old_revision = before.guided_post_revision
        new_revision = uuid.uuid4().hex if old_revision else None
        if old_revision:
            # A new revision, as any saved change: open Review pages reload, and the plan needs approving again.
            plan_json["guided_post_revision"] = new_revision
        try:
            after = LoadModel.model_validate(plan_json)
        except ValidationError:
            raise _fail(422, "The test does not pass PerfAgent's checks with this secret.") from None

        row = ProjectSecretRow(
            org_id=current_org_id(),
            project_id=project_id,
            environment_id=environment_id,
            name=name,
            purpose=store.REQUEST,
            version=1,
            created_by=actor,
            updated_by=actor,
        )
        store.seal(row, value, key_list)
        session.add(row)
        if plan.review_sources_json:
            plan.review_sources_json = json.dumps(
                update_review_sources(json.loads(plan.review_sources_json), before, after)
            )
        plan.load_model_json = after.model_dump_json()
        _rewrite_drafts(session, project_id, plan.id, path, value, reference, (old_revision, new_revision))
        try:
            session.commit()
        except IntegrityError:
            raise _fail(409, "A secret with this name already exists here. Pick another name.") from None
        result = {"plan_id": plan.id, "field": field, "reference": reference, "secret": store.public_secret(row)}
        where = _scope_label(session, project_id, environment_id)
    audit.record(
        "secret.adopted", entity="project", entity_id=project_id, summary=f"{name} ({where}) from {field}", actor=actor
    )
    return result
