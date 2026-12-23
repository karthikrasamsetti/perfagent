"""Keep service credentials and configuration out of local k6 subprocesses."""

import base64
import json
import os
from pathlib import Path
from urllib.parse import quote, quote_plus

_SYSTEM_KEYS = {"LANG", "LC_ALL", "LC_CTYPE", "TZ", "SYSTEMROOT", "WINDIR", "SSL_CERT_FILE", "SSL_CERT_DIR"}


def wanted_names(model) -> list[str]:
    """Every PERF_FILL_* name a plan reads: headers and the bot protection bypass header,
    sign-in fields and TOTP seeds, browser sign-in steps, journeys and generated data's env
    columns (F5, F6)."""
    from perfagent.contracts.load_model import BrowserCaptureAuth, header_env_names, value_env_names

    if not model:
        return []
    names = set(header_env_names(model))
    steps = [step for journey in (model.browser.journeys if model.browser else []) for step in journey.steps]
    if isinstance(model.auth, BrowserCaptureAuth):
        steps += model.auth.steps
    names |= {name for step in steps if step.kind == "fill" for name in value_env_names(step.value)}
    spec = model.data_file.generator if model.data_file else None
    names |= {column["env"] for column in (spec or {}).get("columns", []) if column["kind"] == "env"}
    return sorted(names)


def browser_fill_environment(model) -> dict[str, str]:
    """The PERF_FILL_* values a plan uses, read from PerfAgent's own environment. Only names the
    plan references are passed; a missing one is left out, so a step fails with "is not set"
    instead of typing an empty value."""
    return {name: os.environ[name] for name in wanted_names(model) if os.environ.get(name)}


# A value shorter than this is hidden only as typed: its encoded forms would match ordinary text.
MIN_ENCODED_CHARS = 4


def secret_forms(values) -> tuple[str, ...]:
    """Every way a value may show in output: as typed, and for 4+ characters also base64,
    URL-encoded and JSON-escaped. Longest first, so a value that contains another is hidden whole."""
    forms: set[str] = set()
    for value in values:
        if not isinstance(value, str) or not value:
            continue
        forms.add(value)
        if len(value) >= MIN_ENCODED_CHARS:
            raw = value.encode("utf-8")
            forms |= {
                base64.b64encode(raw).decode("ascii"),
                base64.b64encode(raw).decode("ascii").rstrip("="),
                base64.urlsafe_b64encode(raw).decode("ascii").rstrip("="),
                quote(value, safe=""),
                quote(value),
                quote_plus(value),
                json.dumps(value)[1:-1],
                json.dumps(value, ensure_ascii=False)[1:-1],
            }
    return tuple(sorted((form for form in forms if form), key=len, reverse=True))


def mask(value, forms: tuple[str, ...], replacement: str = "<REDACTED>"):
    """``value`` (text, or dictionaries and lists of them) with every form replaced."""
    if not forms:
        return value
    if isinstance(value, str):
        for form in forms:
            if form in value:
                value = value.replace(form, replacement)
        return value
    if isinstance(value, dict):
        return {mask(key, forms, replacement): mask(item, forms, replacement) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [mask(item, forms, replacement) for item in value]
    return value


def k6_process_environment(
    directory: str | Path,
    *,
    oauth_client_secret: str = "",
    browser_path: str = "",
    short_sessions: bool = False,
    fill_env: dict[str, str] | None = None,
) -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if key.upper() in _SYSTEM_KEYS}
    # Use the existing per-run directory for k6's home, config and temporary files.
    workspace = str(directory)
    env.update(
        dict.fromkeys(
            ("HOME", "USERPROFILE", "XDG_CONFIG_HOME", "APPDATA", "LOCALAPPDATA", "TMPDIR", "TMP", "TEMP"),
            workspace,
        )
    )
    if oauth_client_secret:
        env["PERF_OAUTH_CLIENT_SECRET"] = oauth_client_secret
    if short_sessions:
        # Verify and smoke runs close WebSocket connections and stop listening to gRPC streams after one second.
        env["PERFAGENT_WS_HOLD_MAX_MS"] = "1000"
        env["PERFAGENT_GRPC_LISTEN_MAX_MS"] = "1000"
    if browser_path:
        # Page speed checks: k6 starts this Chrome without a window.
        env["K6_BROWSER_EXECUTABLE_PATH"] = browser_path
        env["K6_BROWSER_HEADLESS"] = "true"
    for name, value in (fill_env or {}).items():
        if name.startswith("PERF_FILL_"):
            env[name] = value
    return env
