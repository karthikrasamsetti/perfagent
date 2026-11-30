"""Azure DevOps URL parsing shared by the connection, report import and telemetry.

Azure accepts the same organization and project under several spellings:
``https://dev.azure.com/MyOrg/My%20Project``, the legacy
``https://myorg.visualstudio.com/My Project`` and
``https://myorg.visualstudio.com/DefaultCollection/My Project``. Organization and
project names are case-insensitive. The runner builds its run URL from
``SYSTEM_COLLECTIONURI`` while PerfAgent builds it from the saved connection, so the
two must be compared in one canonical form rather than as raw strings.
"""

from __future__ import annotations

import re
from urllib.parse import parse_qsl, quote, unquote, urlsplit

_ORGANIZATION = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,49}")
_PROJECT = re.compile(r"[\w][\w .-]{0,99}")
_BUILD_ID = re.compile(r"[1-9]\d{0,19}")


def parse_project_url(value: str) -> tuple[str, str] | None:
    """Return (organization, project) for any Azure DevOps URL inside a project."""
    try:
        url = urlsplit(value.strip())
    except ValueError:
        return None
    if url.scheme != "https" or url.username or url.password or not url.hostname:
        return None
    host = url.hostname.lower()
    parts = [unquote(part) for part in url.path.split("/") if part]
    if host == "dev.azure.com":
        if len(parts) < 2:
            return None
        organization, project = parts[0], parts[1]
    elif host.endswith(".visualstudio.com") and host.count(".") == 2:
        organization = host.split(".", 1)[0]
        if parts and parts[0].casefold() == "defaultcollection":
            parts = parts[1:]
        if not parts:
            return None
        project = parts[0]
    else:
        return None
    if project.startswith("_") or not _ORGANIZATION.fullmatch(organization) or not _PROJECT.fullmatch(project):
        return None
    return organization, project


def run_key(value: str) -> str | None:
    """Canonical identity of an Azure pipeline run URL, or None if it is not one."""
    located = parse_project_url(value)
    if not located:
        return None
    url = urlsplit(value.strip())
    if not url.path.rstrip("/").endswith("/_build/results"):
        return None
    build = [item for key, item in parse_qsl(url.query) if key.lower() == "buildid"]
    if len(build) != 1 or not _BUILD_ID.fullmatch(build[0]):
        return None
    organization, project = located
    return f"https://dev.azure.com/{organization.lower()}/{quote(project.casefold(), safe='')}/_build/results?buildId={build[0]}"


def build_id(value: str) -> str | None:
    key = run_key(value)
    return key.rsplit("=", 1)[1] if key else None
