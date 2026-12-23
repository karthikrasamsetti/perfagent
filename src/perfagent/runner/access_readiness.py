"""Readiness rows for sign-in and the client's front door (F6).

- access_values "Sign-in and access values": every PERF_FILL_* name the plan sends or types is
  set where PerfAgent runs, and every TOTP seed read from the environment is base32.
- sign_in "Sign-in plan": the pool can sign in before setup gives up, a shared session lasts
  the test, one-time codes are not replayed, and the identity provider is not the load target.
- bot "Bot protection": the last run of this version was blocked, or the bypass header is sent.
- plain_secrets "Plain-text secrets" (F8, B-4): the plan keeps its OAuth client secret as plain
  text, and so do N saved versions (snapshots are never changed, so old versions still run).

Details name values, never show them.
"""

from __future__ import annotations

import base64
import binascii
import math
import os
from urllib.parse import urlsplit

from perfagent.contracts.load_model import BrowserCaptureAuth, LoadModel, SignInAuth, fill_source
from perfagent.contracts.secret_refs import plain_secret_fields
from perfagent.generator.k6_bot import VENDOR_LABELS
from perfagent.generator.k6_signin import setup_timeout_seconds
from perfagent.runner.process_environment import wanted_names

# k6 gives setup() this long by default; a slower pool sign-in is fine, but readiness says how long.
SLOW_SETUP_SECONDS = 300


def _seed_names(model: LoadModel) -> set[str]:
    """PERF_FILL_* names that hold a TOTP seed."""
    auth = model.auth
    names = set()
    if isinstance(auth, SignInAuth) and auth.mfa and fill_source(auth.mfa.seed)[0] == "env":
        names.add(fill_source(auth.mfa.seed)[1])
    steps = list(auth.steps) if isinstance(auth, BrowserCaptureAuth) else []
    steps += [step for journey in (model.browser.journeys if model.browser else []) for step in journey.steps]
    for step in steps:
        source, name = fill_source(step.value) if step.kind == "fill" else ("", "")
        if source == "totp" and name.startswith("PERF_FILL_"):
            names.add(name)
    return names


def is_base32(seed: str) -> bool:
    clean = "".join(seed.split()).upper().rstrip("=")
    if not clean:
        return False
    try:
        base64.b32decode(clean + "=" * (-len(clean) % 8))
    except (binascii.Error, ValueError):
        return False
    return True


def access_values_check(
    model: LoadModel, environ: dict[str, str] | None = None, stored: dict[str, str] | None = None
) -> dict | None:
    """None when the plan reads no hidden values. ``stored`` maps the names the secret store sends
    (F8) to their environment's name; the store comes before ``.env``. Store values are not read
    here, so their TOTP seeds are not checked."""
    env = os.environ if environ is None else environ
    stored = stored or {}
    wanted = wanted_names(model)
    if not wanted:
        return None
    missing = [name for name in wanted if name not in stored and not env.get(name)]
    bad_seeds = sorted(
        name for name in _seed_names(model) if name not in stored and env.get(name) and not is_base32(env[name])
    )
    if missing:
        detail = (
            f"Set {', '.join(missing)} in .env (or the environment) and restart PerfAgent, "
            "or add them to the secret store for this test's environment."
        )
    elif bad_seeds:
        detail = f"{', '.join(bad_seeds)} is not a base32 TOTP seed. Copy the seed the authenticator setup shows."
    else:
        detail = "; ".join(
            f"{name} set in secret store ({stored[name]})" if name in stored else f"{name} set in .env"
            for name in wanted
        )
    return {
        "key": "access_values",
        "name": "Sign-in and access values",
        "ok": not missing and not bad_seeds,
        "detail": detail,
    }


def _origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}".lower() if parts.scheme and parts.netloc else ""


def sign_in_check(model: LoadModel, *, rows: int | None = None) -> dict | None:
    """None when the plan signs nobody in (or uses client credentials)."""
    auth = model.auth
    if not isinstance(auth, SignInAuth | BrowserCaptureAuth):
        return None
    problems: list[str] = []
    warnings: list[str] = []
    seconds = model.load_profile.total_seconds
    users = model.load_profile.peak_users
    target = _origin(model.target_base_url)

    # The identity provider is never the load target: the helper signs in, repeating steps do not.
    if isinstance(auth, SignInAuth):
        base = urlsplit(model.target_base_url).path.rstrip("/")
        sign_in_paths = {
            urlsplit(url).path if "://" in url else base + url
            for url in (auth.url, auth.mfa.url if auth.mfa else "")
            if url and (_origin(url) == target if "://" in url else True)
        }
        repeated = sorted(
            {
                step.path.split("?", 1)[0]
                for scenario in model.scenarios
                for step in scenario.iteration_steps
                if step.kind == "http" and base + step.path.split("?", 1)[0] in sign_in_paths
            }
        )
        if repeated:
            problems.append(
                f"The step {repeated[0]} signs in on every pass. The sign-in helper signs in already; remove that step."
            )

    if isinstance(auth, SignInAuth):
        if auth.session == "shared" and auth.default_lifetime_seconds < seconds and not auth.refresh_url:
            problems.append(
                f"One shared session lasts {auth.default_lifetime_seconds} s but the test runs {seconds} s. "
                "Use a session per user or a refresh URL."
            )
        timeout = setup_timeout_seconds(auth)
        if timeout and timeout > SLOW_SETUP_SECONDS:
            warnings.append(
                f"Signing the pool in takes about {math.ceil(timeout / 60)} minutes before the load starts."
            )
        accounts = rows if rows else None
        if auth.mfa and auth.session == "per_user" and accounts and users > accounts:
            warnings.append(
                f"{users} users share {accounts} MFA accounts, so an account signs in more than once and a one-time "
                "code can be refused as already used. Add accounts or use a session pool."
            )
        first_seconds = users / auth.rate_per_second if auth.session == "per_user" else 0
        if first_seconds > seconds:
            warnings.append(
                f"At {auth.rate_per_second:g} sign-ins a second, the last of {users} users signs in after the test ends."
            )
    else:
        accounts = min(auth.pool_size, rows) if rows and auth.columns() else auth.pool_size
        if auth.session == "shared":
            accounts = 1
        if auth.lifetime_seconds < seconds:
            problems.append(
                f"Browser sessions last {auth.lifetime_seconds // 60} minutes but the test runs "
                f"{math.ceil(seconds / 60)}. Shorten the test or raise the session lifetime."
            )
        if auth.columns() and rows and rows < auth.pool_size and auth.session == "pool":
            warnings.append(f"The data file has {rows} accounts, so {rows} of {auth.pool_size} sessions sign in.")
        minutes = math.ceil(accounts / auth.rate_per_second / 60)
        if minutes >= 5:
            warnings.append(f"Signing {accounts} accounts in through the browser takes about {minutes} minutes.")
    if problems:
        return {"key": "sign_in", "name": "Sign-in plan", "ok": False, "detail": problems[0]}
    if warnings:
        return {"key": "sign_in", "name": "Sign-in plan", "ok": True, "warn": True, "detail": warnings[0]}
    how = {
        "per_user": "each user signs in once and reuses the session",
        "pool": "a pool of accounts signs in before the load",
        "shared": "one account signs in for everyone",
    }[auth.session]
    via = "Browser sign-in" if isinstance(auth, BrowserCaptureAuth) else "Sign-in"
    return {"key": "sign_in", "name": "Sign-in plan", "ok": True, "detail": f"{via}: {how}."}


def bot_check(model: LoadModel, last_report: dict | None) -> dict | None:
    """From the newest run of this exact version: blocked and stopped (fail), blocked (warn).
    None when no block was seen and no bypass header is set."""
    bypass = model.access.bypass_header if model.access else None
    execution = (last_report or {}).get("execution") or {}
    snapshot = (last_report or {}).get("snapshot") or {}
    blocked = [row for row in snapshot.get("bot_blocked") or [] if isinstance(row, dict) and row.get("requests")]
    vendor = VENDOR_LABELS.get(blocked[0].get("vendor"), VENDOR_LABELS["unknown"]) if blocked else ""
    if execution.get("stopped_reason") == "bot_protection":
        return {
            "key": "bot",
            "name": "Bot protection",
            "ok": False,
            "detail": f"The last run of this version was stopped by bot protection{f' ({vendor})' if vendor else ''}. "
            + (
                "Check the bypass value with the client, or ask them to allow-list the load machines."
                if bypass
                else "Add the client's bypass header in Review, or ask them to allow-list the load machines."
            ),
        }
    if blocked:
        return {
            "key": "bot",
            "name": "Bot protection",
            "ok": True,
            "warn": True,
            "detail": f"{vendor} blocked {sum(row['requests'] for row in blocked):,} requests in the last run of "
            "this version. Its results measure the block.",
        }
    if bypass:
        return {"key": "bot", "name": "Bot protection", "ok": True, "detail": f"Sends the bypass header {bypass.name}"}
    return None


def plain_secrets_check(plan_model: LoadModel | None, saved_versions: int) -> dict | None:
    """A warning while the saved plan keeps its client secret as plain text; None otherwise.
    ``saved_versions`` counts the plan's script snapshots that hold a plain client secret."""
    if plan_model is None or not plain_secret_fields(plan_model):
        return None
    versions = f"{saved_versions} saved version{'' if saved_versions == 1 else 's'}"
    return {
        "key": "plain_secrets",
        "name": "Plain-text secrets",
        "ok": True,
        "warn": True,
        "detail": f"The client secret is plain text in this plan and in {versions}. Use Move to secret store.",
    }
