"""Keep service credentials and configuration out of local k6 subprocesses."""

import os
from pathlib import Path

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
