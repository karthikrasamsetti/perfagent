"""Keep service credentials and configuration out of local k6 subprocesses."""

import os
from pathlib import Path

_SYSTEM_KEYS = {"LANG", "LC_ALL", "LC_CTYPE", "TZ", "SYSTEMROOT", "WINDIR", "SSL_CERT_FILE", "SSL_CERT_DIR"}


def k6_process_environment(
    directory: str | Path, *, oauth_client_secret: str = "", browser_path: str = "", short_sessions: bool = False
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
    return env
