"""Row helpers for project environments and secrets, shared by the routes and run-time resolution.

Nothing here returns a value to a caller outside the server: ``reveal`` is for the run path
(B3) and ``adopt`` (B4) only. ``public_secret`` and ``public_environment`` are what routes send.
"""

from __future__ import annotations

import json
import re
from datetime import datetime

from sqlalchemy import delete, func, select

from perfagent.db.models import ProjectEnvironmentRow, ProjectSecretRow
from perfagent.secret_store import crypto, keys

NAME = re.compile(r"[A-Z][A-Z0-9_]{0,39}")
PURPOSES = ("request", "apm")
REQUEST = "request"
MAX_VALUE_CHARS = 8000
MAX_ENVIRONMENT_NAME = 40
MAX_EXTRA_ORIGINS = 5
MAX_ENVIRONMENTS = 50
MAX_SECRETS = 200
ALL_ENVIRONMENTS = ""


def _iso(moment: datetime | None) -> str | None:
    if moment is None:
        return None
    return moment.replace(tzinfo=None).isoformat() + "Z"


def extra_origins(row: ProjectEnvironmentRow) -> list[str]:
    try:
        found = json.loads(row.extra_origins_json or "[]")
    except ValueError:
        return []
    return [item for item in found if isinstance(item, str)] if isinstance(found, list) else []


def public_environment(row: ProjectEnvironmentRow) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "target_base_url": row.target_base_url,
        "extra_origins": extra_origins(row),
        "data_file_id": row.data_file_id or None,
        "max_users": row.max_users,
        "max_rps": row.max_rps,
        "production": bool(row.production),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def public_secret(row: ProjectSecretRow) -> dict:
    """Name, scope, version and dates. Never the value, a hint or the ciphertext."""
    return {
        "id": row.id,
        "name": row.name,
        "environment_id": row.environment_id,
        "purpose": row.purpose,
        "version": row.version,
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def _scope(row: ProjectSecretRow) -> dict:
    return {
        "org_id": row.org_id,
        "project_id": row.project_id,
        "environment_id": row.environment_id,
        "purpose": row.purpose,
        "name": row.name,
    }


def seal(row: ProjectSecretRow, value: str, key_list: list[bytes] | None = None) -> None:
    """Encrypt ``value`` into the row with the first key. The row's scope fields must be set first."""
    row.ciphertext, row.key_id = crypto.encrypt(value, key_list or keys.load_keys(), **_scope(row))


def reveal(row: ProjectSecretRow, key_list: list[bytes] | None = None) -> str:
    """The plain value, for handing to a run in memory. Raises ``SecretUnreadable`` or ``KeysUnavailable``."""
    return crypto.decrypt(row.ciphertext, row.key_id, key_list or keys.load_keys(), **_scope(row))


def environments(session, project_id: str) -> list[ProjectEnvironmentRow]:
    return list(
        session.scalars(
            select(ProjectEnvironmentRow)
            .where(ProjectEnvironmentRow.project_id == project_id)
            .order_by(ProjectEnvironmentRow.name_lower)
        )
    )


def environment_by_name(session, project_id: str, name: str) -> ProjectEnvironmentRow | None:
    """The project's environment whose name matches ignoring case, or None."""
    wanted = (name or "").strip().lower()
    if not wanted:
        return None
    return session.scalar(
        select(ProjectEnvironmentRow).where(
            ProjectEnvironmentRow.project_id == project_id, ProjectEnvironmentRow.name_lower == wanted
        )
    )


def environment_in_project(session, project_id: str, environment_id: str) -> ProjectEnvironmentRow | None:
    row = session.get(ProjectEnvironmentRow, environment_id) if environment_id else None
    return row if row is not None and row.project_id == project_id else None


def secret_in_project(session, project_id: str, secret_id: str) -> ProjectSecretRow | None:
    row = session.get(ProjectSecretRow, secret_id) if secret_id else None
    return row if row is not None and row.project_id == project_id else None


def secrets(session, project_id: str) -> list[ProjectSecretRow]:
    return list(
        session.scalars(
            select(ProjectSecretRow)
            .where(ProjectSecretRow.project_id == project_id)
            .order_by(ProjectSecretRow.environment_id, ProjectSecretRow.name)
        )
    )


def find_secret(
    session, project_id: str, environment_id: str, name: str, purpose: str = REQUEST
) -> ProjectSecretRow | None:
    """The one row for this scope and name (``environment_id`` "" = every environment)."""
    return session.scalar(
        select(ProjectSecretRow).where(
            ProjectSecretRow.project_id == project_id,
            ProjectSecretRow.environment_id == environment_id,
            ProjectSecretRow.purpose == purpose,
            ProjectSecretRow.name == name,
        )
    )


def count_secrets(session, project_id: str, environment_id: str | None = None) -> int:
    query = select(func.count()).select_from(ProjectSecretRow).where(ProjectSecretRow.project_id == project_id)
    if environment_id is not None:
        query = query.where(ProjectSecretRow.environment_id == environment_id)
    return session.scalar(query) or 0


def delete_project_rows(session, project_id: str) -> None:
    """Remove a project's environments and secrets (no foreign key cascades them)."""
    session.execute(delete(ProjectSecretRow).where(ProjectSecretRow.project_id == project_id))
    session.execute(delete(ProjectEnvironmentRow).where(ProjectEnvironmentRow.project_id == project_id))
