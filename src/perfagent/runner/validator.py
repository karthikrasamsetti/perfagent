"""Validate a generated k6 script before a full run.

Uses `k6 inspect`, which parses the script and its options/scenarios and reports any
problems WITHOUT running load. This catches syntax errors, bad imports, and invalid
configuration in a fraction of a second.

Edited script pre-flight uses a wrapper with a default export so k6's one-iteration
CLI options can call a script whose scenario uses a named export.

Deterministic, no LLM. k6 is located or auto-provisioned by k6_binary (same as a
real run), so the customer doesn't install it.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from perfagent.contracts.script_files import write_side_files
from perfagent.data.filenames import safe_runner_data_filename
from perfagent.runner.k6_binary import K6Unavailable, ensure_k6, k6_ready_or_provisionable
from perfagent.runner.process_environment import MIN_ENCODED_CHARS, k6_process_environment, mask, secret_forms
from perfagent.verify_reply import HIDDEN, attach_replies, hidden_values


def k6_available() -> bool:
    """True if k6 is present, or can be fetched automatically on first use."""
    return k6_ready_or_provisionable()


def _k6_path() -> str:
    """Path to k6, downloading the pinned release on first use (raises K6Unavailable)."""
    return ensure_k6()


def validate_script(content: str, data_filename: str = "", data_content: str = "", timeout: float = 20.0) -> dict:
    """Validate a k6 script with `k6 inspect`. Returns a result dict.

    {
      "ok": bool,
      "status": "valid" | "failed" | "k6_missing" | "timeout" | "error",
      "message": str,
      "detail": str,
    }
    """
    if not k6_available():
        return {
            "ok": False,
            "status": "k6_missing",
            "message": "The k6 load engine is not available on this platform — cannot validate. "
            "Set PERFAGENT_K6_PATH to a k6 binary.",
            "detail": "",
        }
    try:
        k6_path = _k6_path()
    except K6Unavailable as e:
        return {"ok": False, "status": "k6_missing", "message": f"Cannot validate: {e}", "detail": ""}

    tmpdir = tempfile.mkdtemp(prefix="perfagent_validate_")
    try:
        script_path = Path(tmpdir) / "loadtest.js"
        script_path.write_text(content, encoding="utf-8")
        write_side_files(tmpdir, content)
        if data_filename and data_content:
            (Path(tmpdir) / safe_runner_data_filename(data_filename)).write_text(data_content, encoding="utf-8")

        # `k6 inspect` parses the script + options and exits non-zero on problems.
        cmd = [k6_path, "inspect", str(script_path)]
        try:
            proc = subprocess.run(
                cmd,
                cwd=tmpdir,
                env=k6_process_environment(tmpdir, short_sessions=True),
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return {
                "ok": False,
                "status": "timeout",
                "message": f"Validation timed out after {int(timeout)}s.",
                "detail": "",
            }

        if proc.returncode == 0:
            # inspect prints the parsed config as JSON on success; confirm it parsed.
            scenarios = _scenario_count(proc.stdout)
            extra = f" ({scenarios} scenario{'s' if scenarios != 1 else ''} detected)" if scenarios else ""
            return {
                "ok": True,
                "status": "valid",
                "message": f"Script is valid — it parsed and its configuration is sound{extra}.",
                "detail": "",
            }

        err = (proc.stderr or proc.stdout or "").strip()
        return {
            "ok": False,
            "status": "failed",
            "message": "Script failed validation — fix this before running.",
            "detail": _tail(err) or f"k6 inspect exited {proc.returncode}",
        }
    except Exception as e:  # noqa: BLE001
        return {
            "ok": False,
            "status": "error",
            "message": f"Could not validate the script: {e}",
            "detail": "",
        }
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def _scenario_count(stdout: str) -> int:
    try:
        data = json.loads(stdout)
        scen = data.get("scenarios", {})
        return len(scen) if isinstance(scen, dict) else 0
    except (json.JSONDecodeError, AttributeError):
        return 0


def _tail(text: str, max_chars: int = 600) -> str:
    text = text.strip()
    if len(text) <= max_chars:
        return text
    return "…" + text[-max_chars:]


_VERIFICATION_WRAPPER = """
import { check, group } from 'k6';
import exec from 'k6/execution';
import * as source from './loadtest.js';

const { scenarios, stages, duration, iterations, vus, thresholds, ...settings } = source.options || {};
// Page speed scenarios run only in Chrome during a load test; Verify checks the API journeys.
const journeys = Object.entries(scenarios || { default: { exec: 'default' } })
  .filter(([, scenario]) => !(scenario.options && scenario.options.browser));
if (journeys.length < 1 || journeys.length > 20) {
  throw new Error('Verification supports 1 to 20 journeys.');
}
if (journeys.some(([, scenario]) => Object.keys(scenario.env || {}).length)) {
  throw new Error('Verification cannot replay scenario-specific environment overrides.');
}
export const options = {
  ...settings, scenarios: {}, maxRedirects: 0,
  systemTags: ['group', 'status', 'method', 'name', 'check', 'error', 'error_code'],
};
export function setup() { return source.setup?.(); }
export function teardown(data) { source.teardown?.(data); }
export default async function (data) {
  for (const [name, scenario] of journeys) {
    const journey = source[scenario.exec || 'default'];
    if (journey && journey.constructor && journey.constructor.name === 'AsyncFunction') {
      // A journey with gRPC streams awaits them; group() cannot, so its samples carry a tag instead.
      exec.vu.metrics.tags.pa_verify = name;
      let completed = false;
      try {
        await journey(data);
        completed = true;
      } catch (_) {
        // Report this journey as incomplete and continue with the remaining ones.
      }
      check(completed, { 'Journey completed': result => result });
      delete exec.vu.metrics.tags.pa_verify;
      continue;
    }
    group('verify__' + name, () => {
      let completed = false;
      try {
        source[scenario.exec || 'default'](data);
        completed = true;
      } catch (_) {
        // Report this journey as incomplete and continue with the remaining ones.
      }
      check(completed, { 'Journey completed': result => result });
    });
  }
}
"""


def _shown_name(name: str) -> str:
    """A request's step name; an unnamed request's URL without credentials, query or fragment."""
    if name.lower().startswith(("http://", "https://")):
        parts = urlsplit(name)
        host = parts.hostname or ""
        port = f":{parts.port}" if parts.port else ""
        name = f"{parts.scheme}://{host}{port}{parts.path}"
    return name[:200]


def _journey_of(tags: dict) -> tuple[str | None, bool]:
    """The Verify journey a sample belongs to, and whether it was taken at the journey's top level.

    Journeys run in a `verify__<name>` group, or (with gRPC streams, which group() cannot await)
    with a `pa_verify` tag and no group."""
    if tags.get("pa_verify"):
        return str(tags["pa_verify"]), not tags.get("group")
    parts = tags.get("group", "").split("::")
    if len(parts) < 2 or not parts[1].startswith("verify__"):
        return None, False
    return parts[1].removeprefix("verify__"), tags["group"] == "::" + parts[1]


def _verification_results(metrics_path: Path) -> list[dict]:
    """Read each request's step name, status, time and connection error, and each check result,
    without retaining response bodies or request URLs."""
    journeys: dict[str, dict] = {}
    if not metrics_path.exists():
        return []
    durations: dict[tuple, list[float]] = {}
    # WebSocket connect time and gRPC call time, by (group, step name), in the order they happened.
    session_times: dict[tuple, list[float]] = {}
    with metrics_path.open(encoding="utf-8") as metrics:
        lines = [json.loads(line) for line in metrics]
    for sample in lines:
        if sample.get("type") != "Point":
            continue
        data = sample["data"]
        if sample.get("metric") == "http_req_duration":
            key = (data.get("time"), json.dumps(data.get("tags", {}), sort_keys=True))
            durations.setdefault(key, []).append(data.get("value"))
        elif sample.get("metric") in ("ws_connecting", "grpc_req_duration"):
            tags = data.get("tags", {})
            session_times.setdefault((_journey_of(tags)[0], tags.get("name")), []).append(data.get("value"))
    for sample in lines:
        metric = sample.get("metric")
        if sample.get("type") != "Point" or metric not in {"http_reqs", "checks", "ws_session_failed", "grpc_failed"}:
            continue
        data = sample["data"]
        tags = data.get("tags", {})
        name, top_level = _journey_of(tags)
        if name is None:
            continue
        journey = journeys.setdefault(
            name,
            {
                "name": name,
                "requests": [],
                "checks": [],
                "completed": False,
            },
        )
        if metric in ("ws_session_failed", "grpc_failed"):
            # One WebSocket session or gRPC call: a numbered row like a request, without a body.
            times = session_times.get((name, tags.get("name"))) or []
            took = times.pop(0) if times else None
            journey["requests"].append(
                {
                    "kind": "websocket" if metric == "ws_session_failed" else "grpc",
                    "method": "WS" if metric == "ws_session_failed" else "gRPC",
                    "status": 0,
                    "ok": not data.get("value"),
                    "name": _shown_name(str(tags.get("name") or "")),
                    "duration_ms": round(took, 2) if isinstance(took, int | float) else None,
                }
            )
        elif metric == "http_reqs":
            status = int(tags.get("status", "0"))
            key = (data.get("time"), json.dumps(tags, sort_keys=True))
            took = (durations.get(key) or [None]).pop(0) if durations.get(key) else None
            request = {
                "method": tags.get("method"),
                "status": status,
                "ok": 200 <= status < 400,
                "name": _shown_name(str(tags.get("name") or "")),
                "duration_ms": round(took, 2) if isinstance(took, int | float) else None,
            }
            if tags.get("error_code"):
                request["error_code"] = str(tags["error_code"])[:10]
                request["error"] = str(tags.get("error") or "")[:200]
            journey["requests"].append(request)
        else:
            check = tags.get("check", "Response check")
            if check == "Journey completed" and top_level:
                journey["completed"] = bool(data["value"])
            else:
                journey["checks"].append({"name": check, "ok": bool(data["value"])})
    for journey in journeys.values():
        journey["ok"] = (
            journey["completed"]
            and bool(journey["requests"])
            and all(item["ok"] for item in journey["requests"] + journey["checks"])
        )
    return list(journeys.values())


# The script's own failure line for a WebSocket session or gRPC call (it never contains a reply body):
#   [FAIL][VU 1] gRPC Get price status none GoError: can't list services: ...
_SESSION_FAIL = re.compile(r"\[FAIL\]\[VU \d+\] (gRPC|WebSocket) (.+?) status (\S+) ?(.*?)(?:\" source=|$)")


def _attach_session_errors(journeys: list[dict], stderr: str) -> None:
    """Give each failed WebSocket or gRPC row the error k6 reported, so Verify can say why it failed."""
    errors: dict[str, str] = {}
    for line in stderr.splitlines():
        match = _SESSION_FAIL.search(line)
        if match:
            detail = match.group(4).replace('\\"', '"').strip()
            if not detail and match.group(3) != "none":
                detail = f"status {match.group(3)}"  # gRPC ended with a status and no message
            errors.setdefault(match.group(2), detail[:300])
    for journey in journeys:
        for row in journey.get("requests", []):
            if row.get("kind") in ("websocket", "grpc") and not row.get("ok") and errors.get(row.get("name", "")):
                row["error"] = errors[row["name"]]


def _data_rows(data_filename: str, data_content: str) -> list[dict]:
    if data_filename and data_content:
        try:
            from perfagent.data import load_data

            return load_data(data_filename, data_content).rows
        except Exception:  # noqa: BLE001 - a data file k6 could read but we cannot parse: hide nothing extra
            return []
    return []


def _hidden(data_filename: str, data_content: str, secrets: list[str]) -> list[str]:
    """Data cells, the OAuth secret and every PERF_FILL_ value (F8), with the values' encoded forms."""
    return hidden_values(_data_rows(data_filename, data_content), list(secret_forms(secrets)))


def preflight_script(
    content: str,
    data_filename: str = "",
    data_content: str = "",
    timeout: float = 30.0,
    *,
    oauth_client_secret: str = "",
    fill_env: dict[str, str] | None = None,
    model=None,
) -> dict:
    """Exercise each configured journey once using one VU and a bounded runtime."""
    result = {"mode": "script", "all_ok": False, "journeys": []}
    try:
        k6 = _k6_path()
        with tempfile.TemporaryDirectory(prefix="perfagent_preflight_") as tmpdir:
            directory = Path(tmpdir)
            (directory / "loadtest.js").write_text(content, encoding="utf-8")
            write_side_files(directory, content)
            if data_filename and data_content:
                (directory / safe_runner_data_filename(data_filename)).write_text(data_content, encoding="utf-8")
            from perfagent.runner.browser_capture import CaptureFailed, capture_auth, capture_sessions

            if capture_auth(model):
                # Browser sign-in (F6): Verify signs one account in through Chrome first.
                from perfagent.runner.browser_binary import find_browser

                try:
                    capture_sessions(
                        model,
                        directory,
                        browser_path=find_browser() or "",
                        rows=_data_rows(data_filename, data_content),
                        fill_env=fill_env or {},
                        verify=True,
                    )
                except CaptureFailed as exc:
                    typed = [oauth_client_secret, *(fill_env or {}).values()]
                    hidden = secret_forms(v for v in typed if len(v) >= MIN_ENCODED_CHARS)
                    return {**result, "message": mask(str(exc), hidden, HIDDEN)}
            entry = directory / "perfagent-preflight.js"
            entry.write_text(_VERIFICATION_WRAPPER, encoding="utf-8")
            metrics = directory / "perfagent-verification.jsonl"
            proc = subprocess.run(
                [
                    k6,
                    "run",
                    "--address=",
                    "--quiet",
                    "--vus",
                    "1",
                    "--iterations",
                    "1",
                    "--rps",
                    "10",
                    "-e",
                    "PERFAGENT_VERIFY=1",
                    "--out",
                    f"json={metrics}",
                    str(entry),
                ],
                cwd=tmpdir,
                env=k6_process_environment(
                    tmpdir, oauth_client_secret=oauth_client_secret, short_sessions=True, fill_env=fill_env
                ),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                errors="replace",
                timeout=timeout,
            )
            journeys = _verification_results(metrics)
            _attach_session_errors(journeys, proc.stderr or "")
            secrets = [oauth_client_secret, *(fill_env or {}).values()]
            attach_replies(journeys, proc.stderr or "", _hidden(data_filename, data_content, secrets))
            # Check names, k6 errors and session errors never show a value either.
            journeys = mask(journeys, secret_forms(v for v in secrets if len(v) >= MIN_ENCODED_CHARS), HIDDEN)
    except subprocess.TimeoutExpired:
        return {**result, "message": f"Verification timed out after {int(timeout)} seconds."}
    except (K6Unavailable, OSError, ValueError):
        return {**result, "message": "Verification could not run. Check that k6 and the test inputs are available."}

    all_ok = bool(journeys) and not proc.returncode and all(journey["ok"] for journey in journeys)
    if all_ok:
        message = f"Verification passed for {len(journeys)} {'journey' if len(journeys) == 1 else 'journeys'}."
    elif journeys:
        message = "Verification failed. Review the request and response check results."
    else:
        message = (
            "Verification did not complete a journey. Validate the script and check "
            "that it uses supported HTTP journeys without scenario-specific environment overrides."
        )
    return {**result, "all_ok": all_ok, "journeys": journeys, "message": message}
