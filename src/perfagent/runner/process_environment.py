"""Keep service credentials and configuration out of local k6 subprocesses."""

import os
from pathlib import Path

_SYSTEM_KEYS = {"LANG", "LC_ALL", "LC_CTYPE", "TZ", "SYSTEMROOT", "WINDIR", "SSL_CERT_FILE", "SSL_CERT_DIR"}


def browser_fill_environment(model) -> dict[str, str]:
    """The PERF_FILL_* values a plan uses, read from PerfAgent's own environment: what its
    browser journeys type, its generated data's env columns (F5) and its headers, including
    the bot protection bypass header (F6). Only names the plan
    references are passed; a missing one is left out, so a journey step fails with
    "is not set" instead of typing an empty value."""
    from perfagent.contracts.load_model import fill_source, header_env_names

    names = header_env_names(model) if model else set()
    names |= {
        fill_source(step.value)[1]
        for journey in (model.browser.journeys if model and model.browser else [])
        for step in journey.steps
        if step.kind == "fill" and fill_source(step.value)[0] == "env"
    }
    spec = model.data_file.generator if model and model.data_file else None
    names |= {column["env"] for column in (spec or {}).get("columns", []) if column["kind"] == "env"}
    return {name: os.environ[name] for name in sorted(names) if os.environ.get(name)}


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
