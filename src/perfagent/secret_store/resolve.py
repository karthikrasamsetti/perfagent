"""Run-time resolution of the values a plan reads (F8 batch B3).

For each ``PERF_FILL_`` name a plan reads (``${secret:NAME}`` or ``${env:PERF_FILL_NAME}``):

1. A hosted (managed) workspace refuses: "Hosted runs cannot use secrets yet."
2. The project environment whose name matches ``model.environment`` (ignoring case).
3. That environment's row, then the project-wide row (``purpose=request`` only).
4. Local mode only: ``os.environ`` (the ``.env`` behaviour from before F8).
5. Missing names are listed with where to set each; a name the store holds while the plan has
   no environment gets "Pick an environment for this test so the secret store can send NAME."

When any value comes from the store the run must also: send only to the environment's target
origin and its extra origins, keep within its user and request-rate limits, use the unedited
generated script, and, for full and smoke runs on a production environment, carry the typed
environment name (else 409 ``{needs_confirmation, environment, message}``).

Values are held in memory only and handed to the runner; nothing here logs or stores them.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from fastapi import HTTPException
from sqlalchemy import select

from perfagent.contracts.secret_refs import FILL_PREFIX, SECRET_NAME, refs_in
from perfagent.db.models import ProjectSecretRow
from perfagent.secret_store import crypto, keys, store

HOSTED = "Hosted runs cannot use secrets yet."
RUN_MODES = ("full", "smoke")
_DEFAULT_PORTS = {"http": 80, "https": 443}


@dataclass
class Resolved:
    """``env`` maps PERF_FILL_ names to values; ``sources`` maps them to "store" or ".env"."""

    env: dict[str, str] = field(default_factory=dict, repr=False)
    store_used: bool = False
    environment: str = ""
    max_rps: int | None = None
    sources: dict[str, str] = field(default_factory=dict)


def wanted(model) -> list[str]:
    from perfagent.runner.process_environment import wanted_names

    return sorted(set(wanted_names(model)) | refs_in(model)) if model is not None else []


def _managed() -> bool:
    from perfagent import config

    return config.get_settings().perfagent_access_mode == "managed"


def _short(name: str) -> str:
    return name.removeprefix(FILL_PREFIX)


def origin(url: str) -> str:
    """scheme://host[:port], lower case, default port dropped; "" for a relative URL."""
    parts = urlsplit((url or "").strip())
    if parts.scheme not in _DEFAULT_PORTS or not parts.hostname:
        return ""
    try:
        port = parts.port
    except ValueError:
        return f"{parts.scheme}://{parts.netloc}".lower()
    shown = f":{port}" if port and port != _DEFAULT_PORTS[parts.scheme] else ""
    return f"{parts.scheme}://{parts.hostname}{shown}".lower()


def plan_origins(model) -> list[tuple[str, str]]:
    """(origin, what) for every site the plan sends to or signs in at. Relative URLs are on the target."""
    found = [(origin(model.target_base_url), "the target")]
    auth = getattr(model, "auth", None)
    kind = getattr(auth, "kind", "") if auth is not None else ""
    if kind == "client_credentials":
        found.append((origin(auth.token_url), "the token URL"))
    elif kind == "sign_in":
        found.append((origin(auth.url), "the sign-in URL"))
        found.append((origin(auth.refresh_url), "the refresh URL"))
        if auth.mfa:
            found.append((origin(auth.mfa.url), "the MFA URL"))
    elif kind == "browser_capture":
        found += [(origin(site), "a browser sign-in site") for site in auth.idp_origins]
    return [(site, what) for site, what in found if site]


def declared_rate(model) -> int | None:
    """The plan's request-rate target, when it has one."""
    profile = model.load_profile
    if profile.target_request_rate:
        return profile.target_request_rate
    per_journey = [scenario.target_request_rate for scenario in model.scenarios]
    if per_journey and all(per_journey):
        return sum(per_journey)
    return None


def store_names(session, project_id: str) -> set[str]:
    """Every request secret name the project's store holds, in any environment."""
    return set(
        session.scalars(
            select(ProjectSecretRow.name).where(
                ProjectSecretRow.project_id == project_id, ProjectSecretRow.purpose == store.REQUEST
            )
        )
    )


def _row(session, project_id: str, environment_id: str, name: str):
    short = _short(name)
    if not SECRET_NAME.fullmatch(short):
        return None
    return store.find_secret(session, project_id, environment_id, short) or store.find_secret(
        session, project_id, store.ALL_ENVIRONMENTS, short
    )


def store_sources(session, project_id: str | None, model) -> dict[str, str]:
    """The names the secret store would send, each with its environment's name, without decrypting.
    For readiness rows; the rest come from .env or are missing."""
    names = wanted(model)
    environment = store.environment_by_name(session, project_id, model.environment) if project_id and names else None
    if environment is None:
        return {}
    return {name: environment.name for name in names if _row(session, project_id, environment.id, name) is not None}


def _missing_message(missing: list[str], environment, model, held: set[str]) -> str:
    unplaced = [name for name in missing if environment is None and _short(name) in held]
    if unplaced:
        names = ", ".join(_short(name) for name in unplaced)
        if (model.environment or "").strip():
            return (
                f"This test's environment {model.environment.strip()!r} is not one of the project's environments. "
                f"Pick an environment for this test so the secret store can send {names}."
            )
        return f"Pick an environment for this test so the secret store can send {names}."
    shorts = ", ".join(_short(name) for name in missing)
    if environment is not None:
        return (
            f"Missing secrets: {shorts}. Add them in Project settings → Secrets for {environment.name} "
            f"(or every environment), or set {', '.join(missing)} in .env and restart PerfAgent."
        )
    return (
        f"Missing values: {', '.join(missing)}. Set them in .env (or the environment) and restart PerfAgent, "
        "or pick an environment for this test and add them to the secret store."
    )


def resolve(
    session,
    project_id: str | None,
    model,
    *,
    script_content: str,
    generated_unedited: bool,
    run_mode: str | None = None,
    confirm_environment: str | None = None,
) -> Resolved:
    """The values the plan reads, or HTTPException 400/409. ``run_mode`` is "full" or "smoke" for
    a run (missing values refused, limits and production confirmation apply); None for Verify and
    Try in browser, which go ahead without a missing value unless the store holds it but the plan
    has no environment."""
    names = wanted(model)
    if not names:
        return Resolved()
    if _managed():
        raise HTTPException(400, HOSTED)
    environment = store.environment_by_name(session, project_id, model.environment) if project_id else None
    result = Resolved(environment=environment.name if environment is not None else "")
    missing: list[str] = []
    key_list: list[bytes] | None = None
    for name in names:
        row = _row(session, project_id, environment.id, name) if environment is not None else None
        if row is not None:
            try:
                key_list = key_list or keys.load_keys()
                result.env[name] = store.reveal(row, key_list)
            except keys.KeysUnavailable as error:
                raise HTTPException(400, str(error)) from None
            except crypto.SecretUnreadable:
                raise HTTPException(
                    400, f"The secret store could not read {row.name}. Set it again in Project settings → Secrets."
                ) from None
            result.sources[name] = "store"
        elif os.environ.get(name):
            result.env[name] = os.environ[name]
            result.sources[name] = ".env"
        else:
            missing.append(name)
    if missing:
        held = store_names(session, project_id) if project_id else set()
        if run_mode not in RUN_MODES and (environment is not None or not {_short(n) for n in missing} & held):
            # Verify and Try in browser go ahead without a missing value, as before F8: the step that
            # needs it fails with "is not set". Only a store name the plan cannot reach is refused.
            missing = []
        if missing:
            raise HTTPException(400, _missing_message(missing, environment, model, held))
    result.store_used = "store" in result.sources.values()
    if result.store_used:
        _check_store_use(model, environment, script_content, generated_unedited, run_mode, confirm_environment)
        result.max_rps = environment.max_rps or None
    return result


def _check_store_use(model, environment, script_content, generated_unedited, run_mode, confirm_environment) -> None:
    allowed = {origin(environment.target_base_url)} | {origin(site) for site in store.extra_origins(environment)}
    allowed.discard("")
    for site, what in plan_origins(model):
        if site not in allowed:
            raise HTTPException(
                400,
                f"The secret store sends values only to {environment.name}'s addresses "
                f"({', '.join(sorted(allowed))}). This test sends to {site} ({what}). Change the test, "
                f"or add that address to the {environment.name} environment.",
            )
    if run_mode in RUN_MODES:
        users = model.load_profile.peak_users
        if environment.max_users and users > environment.max_users:
            raise HTTPException(
                400,
                f"{environment.name} allows at most {environment.max_users} users; this test reaches {users}. "
                "Lower the users in Review, or raise the limit on the environment.",
            )
        rate = declared_rate(model)
        if environment.max_rps and rate and rate > environment.max_rps:
            raise HTTPException(
                400,
                f"{environment.name} allows at most {environment.max_rps} requests per second; this test aims "
                f"for {rate}. Lower the rate in Review, or raise the limit on the environment.",
            )
    try:
        from perfagent.generator import render

        unedited = generated_unedited and render(model, "k6")[1] == script_content
    except Exception:  # noqa: BLE001 - a plan that no longer renders is not the generated script
        unedited = False
    if not unedited:
        raise HTTPException(
            400,
            "This script was edited or imported, so the secret store does not send it values. Generate the "
            "script again from the plan, or set the values in .env.",
        )
    if run_mode in RUN_MODES and environment.production and (confirm_environment or "") != environment.name:
        raise HTTPException(
            409,
            {
                "needs_confirmation": True,
                "environment": environment.name,
                "message": f"{environment.name} is a production environment. Type its name to start the run.",
            },
        )


__all__ = ["HOSTED", "Resolved", "declared_rate", "origin", "plan_origins", "resolve", "store_sources", "wanted"]
