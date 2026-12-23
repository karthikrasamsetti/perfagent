"""The Runner: execute a k6 script as a subprocess and stream live metrics.

Design (matches the trust boundary):
  - k6 does the load and emits raw per-request metrics as JSON lines.
  - This module PARSES and AGGREGATES those deterministically in Python — every
    number the UI shows (RPS, error rate, p95) is computed here, in code, not by
    an LLM.
  - Runs are tracked in memory by run_id; the API polls get_run() for live status.
  - If the script is data-parameterized, the uploaded data file is written next to
    the script so k6's open('./file') finds it.
  - k6's human-readable output (console.log/error from the script, threshold
    crossings, the checks summary) goes to STDERR; we capture those lines into
    run.logs for the "Live run logs" panel.

k6 does NOT need to be installed by the customer: k6_binary.ensure_k6() finds a
bundled/cached copy or downloads the pinned, checksum-verified release on first run.
If that fails (e.g. offline), the run is marked 'error' with a clear message.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from time import perf_counter as _clock

from perfagent import fastjson
from perfagent.config import get_settings
from perfagent.contracts.load_model import LoadModel
from perfagent.contracts.script_files import write_side_files
from perfagent.contracts.secret_refs import is_reference, refs_in
from perfagent.data.filenames import safe_runner_data_filename
from perfagent.data.run_data import rows_for_run
from perfagent.generator import render
from perfagent.generator.k6_bot import abort_vendor
from perfagent.generator.k6_signin import CAPTURE_EXPIRED, CAPTURE_MISSING
from perfagent.guardrails.redaction import redact_text, restore
from perfagent.observability.hooks import on_aggregator_snapshot, on_k6_point
from perfagent.observability.metrics import MetricsSink
from perfagent.runner.admission import admission_checks, https_origin
from perfagent.runner.browser_binary import BROWSER_MISSING, find_browser
from perfagent.runner.browser_capture import CaptureFailed, capture_auth, capture_sessions
from perfagent.runner.docker_worker import docker_worker
from perfagent.runner.k6_binary import K6Unavailable, ensure_k6, find_k6, k6_ready_or_provisionable
from perfagent.runner.load_machine import LoadMachineMonitor, raise_open_file_limit
from perfagent.runner.managed_egress import ManagedEgress
from perfagent.runner.process_environment import (
    browser_fill_environment,
    k6_process_environment,
    mask,
    secret_forms,
    wanted_names,
)
from perfagent.runner.worker_protocol import WORKER_SUMMARY_TYPE
from perfagent.stats import Aggregator

HOSTED_SECRETS = "Hosted runs cannot use secrets yet."

# k6's exit code when the script itself calls exec.test.abort().
_K6_SCRIPT_ABORTED = 108

_MAX_LOG_LINES = 1000  # keep the log buffer bounded


@dataclass(frozen=True)
class ManagedWorkerOptions:
    """Trusted supervisor settings, supplied by the application and never a request body."""

    image: str
    pinned_address: str
    approved_origins: tuple[str, ...]
    max_rps: int
    max_vus: int
    max_seconds: int


@dataclass
class RunState:
    run_id: str
    script_id: str
    tool: str
    target: str
    status: str = "starting"  # starting | preparing | running | finished | error | stopped
    started_at: float = field(default_factory=time.time)
    ended_at: float | None = None
    message: str = ""
    # the plan's LoadModel JSON, kept so the report can evaluate thresholds
    load_model_json: str = ""
    # optional test-data file to write next to the script (filename, content)
    data_filename: str = ""
    data_content: str = ""
    # live aggregated snapshot (computed deterministically)
    snapshot: dict = field(default_factory=dict)
    summary_metrics: dict | None = None
    run_start_ts: float | None = None
    run_end_ts: float | None = None
    # human-readable k6 output lines (console.*, thresholds, checks) — for live logs
    logs: list[str] = field(default_factory=list)
    samples: list[dict] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)
    _proc: subprocess.Popen | None = None
    _monitor: LoadMachineMonitor | None = None
    _managed: ManagedWorkerOptions | None = None
    _stop_egress: Callable[[], None] | None = None
    _stop_requested: bool = False
    _deadline_reached: bool = False
    _log_secrets: tuple[str, ...] = field(default=(), repr=False)
    _oauth_client_secret: str = field(default="", repr=False)
    _browser_path: str = ""
    _capture_browser: str = ""
    _fill_env: dict[str, str] = field(default_factory=dict, repr=False)
    # A store environment's request-rate limit (F8): k6 runs with --rps.
    _max_rps: int | None = None
    _agg: Aggregator = field(default_factory=Aggregator)
    _tmpdir: str | None = None

    def scrub(self, value):
        """``value`` (text, or dictionaries and lists of them) with every secret this run holds hidden."""
        return mask(value, self._log_secrets)

    def clear_secrets(self) -> None:
        """Forget the values once the report is saved (F8). What the live view still shows is
        scrubbed first, since it can no longer be masked afterwards."""
        self.snapshot, self.samples = self.scrub(self.snapshot), self.scrub(self.samples)
        self.logs, self.message = self.scrub(self.logs), self.scrub(self.message)
        self._fill_env = {}
        self._oauth_client_secret = ""
        self._log_secrets = ()


# in-memory registry of runs
_RUNS: dict[str, RunState] = {}
_ACTIVE_RUNS: set[str] = set()
_RUNS_LOCK = threading.Lock()


class RunCapacityExceeded(RuntimeError):
    """Raised before a run is started when all execution slots are reserved."""


def get_run(run_id: str) -> RunState | None:
    return _RUNS.get(run_id)


def list_runs() -> list[RunState]:
    with _RUNS_LOCK:
        return sorted(_RUNS.values(), key=lambda r: r.started_at, reverse=True)


def k6_available() -> bool:
    """True if k6 is present, or can be fetched automatically on first run."""
    return k6_ready_or_provisionable()


def stop_run(run_id: str) -> bool:
    run = _RUNS.get(run_id)
    if run and run._proc and run.status == "running" and run._proc.poll() is None:
        run._stop_requested = True
        if run._stop_egress:
            run._stop_egress()
        _kill(run._proc, signal.SIGTERM)
        return True
    return False


def start_run(
    run_id: str,
    script_id: str,
    tool: str,
    target: str,
    content: str,
    load_model_json: str = "",
    data_filename: str = "",
    data_content: str = "",
    metadata: dict | None = None,
    *,
    managed: ManagedWorkerOptions | None = None,
    on_complete: Callable[[str], None] | None = None,
    on_checkpoint: Callable[[RunState], None] | None = None,
    secret_env: dict[str, str] | None = None,
    max_rps: int | None = None,
) -> RunState:
    """Launch k6 for the given script content. Returns the RunState immediately;
    a background thread keeps parsing output and updating the snapshot.

    ``secret_env`` holds the PERF_FILL_* values the caller resolved (F8: secret store, then .env);
    None reads them from PerfAgent's own environment as before. The runner never reads the store."""
    run = RunState(run_id=run_id, script_id=script_id, tool=tool, target=target)
    run.load_model_json = load_model_json
    run._log_secrets = _request_log_secrets(load_model_json)
    if managed and (secret_env or (load_model_json and _reads_secrets(load_model_json))):
        raise ValueError(HOSTED_SECRETS)
    if "PERF_OAUTH_CLIENT_SECRET" in content:
        model = LoadModel.model_validate_json(load_model_json) if load_model_json else None
        secret = getattr(model.auth, "client_secret", "") if model and model.auth else ""
        if secret and not is_reference(secret):
            # A reference is read from its PERF_FILL_ name instead (F8).
            run._oauth_client_secret = secret
    # Generated rows (F5) are made now, tagged with this run, so each run uses new values.
    data_filename, data_content = rows_for_run(load_model_json, data_filename, data_content, run_id[:8])
    run.data_filename = data_filename
    run.data_content = data_content
    run.metadata = dict(metadata or {})
    if not managed and tool == "k6" and load_model_json:
        browser_model = LoadModel.model_validate_json(load_model_json)
        if browser_model.browser:
            run._browser_path = find_browser() or ""
            if not run._browser_path:
                raise ValueError(BROWSER_MISSING)
        if capture_auth(browser_model):
            # Browser sign-in (F6) signs the accounts in through Chrome before k6 starts.
            run._capture_browser = find_browser() or ""
            if not run._capture_browser:
                raise ValueError("Browser sign-in needs Chrome or Edge on this machine.")
        if secret_env is None:
            run._fill_env = browser_fill_environment(browser_model)
        else:
            run._fill_env = {name: value for name, value in secret_env.items() if name.startswith("PERF_FILL_")}
        run._max_rps = max_rps or None
        # Typed secrets and env data columns never show in the run log, nor do their encoded forms.
        run._log_secrets = secret_forms((*run._log_secrets, *run._fill_env.values()))
    if managed:
        model = LoadModel.model_validate_json(load_model_json)
        checks = admission_checks(
            model,
            run.metadata,
            list(managed.approved_origins),
            max_vus=managed.max_vus,
            max_seconds=managed.max_seconds,
            max_requests_per_second=managed.max_rps,
        )
        if tool != "k6" or model.target_base_url != target or not all(check["ok"] for check in checks):
            raise ValueError("The frozen managed workload is outside the approved execution policy.")
        if render(model, "k6")[1] != content:
            raise ValueError("The managed script differs from the generated frozen workload.")
        run._managed = managed
        run.metadata["execution_transport"] = "managed_broker"
        fingerprint = run.metadata.get("workload_version") or load_model_json + content + data_content
        run.metadata["workload_version"] = hashlib.sha256(("managed-broker-v1:" + fingerprint).encode()).hexdigest()
    if tool != "k6":
        run.status = "error"
        run.message = f"live run is only implemented for k6 (got {tool!r})"
        run.ended_at = time.time()
        with _RUNS_LOCK:
            _RUNS[run_id] = run
        return run

    settings = get_settings()
    with _RUNS_LOCK:
        if len(_ACTIVE_RUNS) >= settings.perfagent_max_concurrent_runs:
            raise RunCapacityExceeded("All k6 run slots are busy. Wait for a run to finish and retry.")
        if run_id in _RUNS:
            raise ValueError("Run ID already exists.")
        _ACTIVE_RUNS.add(run_id)
        _RUNS[run_id] = run

    thread = threading.Thread(
        target=_run_with_limits,
        args=(run, content, settings.perfagent_max_run_seconds, on_complete, on_checkpoint),
        daemon=True,
    )
    try:
        thread.start()
    except RuntimeError:
        with _RUNS_LOCK:
            _ACTIVE_RUNS.remove(run_id)
            del _RUNS[run_id]
        raise
    return run


def _run_with_limits(
    run: RunState,
    content: str,
    max_seconds: int,
    on_complete: Callable[[str], None] | None,
    on_checkpoint: Callable[[RunState], None] | None,
) -> None:
    done = threading.Event()
    if on_checkpoint is not None:

        def checkpoint():
            while not done.wait(5):
                on_checkpoint(run)

        threading.Thread(target=checkpoint, name="perfagent-run-checkpoint", daemon=True).start()
    try:
        if run._managed is not None:
            _run_managed_worker(run, content, run._managed)
        else:
            _run_worker(run, content, max_seconds)
    except Exception:
        run.message = "The load runner could not complete this run."
        run.ended_at = time.time()
        run.status = "error"
    finally:
        done.set()
        try:
            if run._proc and run._proc.poll() is None:
                _kill(run._proc)
                run._proc.wait()
            elif run._proc and getattr(run._proc, "_perfagent_group", False):
                # k6 ended; stop any browser it left behind.
                _kill(run._proc)
        finally:
            if run._tmpdir:
                shutil.rmtree(run._tmpdir, ignore_errors=True)
            with _RUNS_LOCK:
                _ACTIVE_RUNS.remove(run.run_id)
            if on_complete is not None:
                on_complete(run.run_id)


def _kill(proc: subprocess.Popen, sig: int = signal.SIGKILL if os.name != "nt" else 0) -> None:
    """Stop k6 and, on macOS and Linux, the browsers it started (they share its process group)."""
    if os.name != "nt" and getattr(proc, "_perfagent_group", False):
        try:
            os.killpg(proc.pid, sig)
            return
        except (ProcessLookupError, PermissionError):
            pass
    if sig == getattr(signal, "SIGTERM", None):
        proc.terminate()
    else:
        proc.kill()


def _expire_run(run: RunState, proc: subprocess.Popen) -> None:
    if proc.poll() is None:
        run._deadline_reached = True
        if run._stop_egress:
            run._stop_egress()
        _kill(proc)


def _reads_secrets(load_model_json: str) -> bool:
    model = LoadModel.model_validate_json(load_model_json)
    return bool(wanted_names(model) or refs_in(model))


def _request_log_secrets(load_model_json: str) -> tuple[str, ...]:
    if not load_model_json:
        return ()
    try:
        model = json.loads(load_model_json)
    except (TypeError, ValueError):
        return ()
    headers = model.get("headers") if isinstance(model, dict) else None
    if not isinstance(headers, dict):
        return ()
    secrets = set()
    auth = model.get("auth")
    if (
        isinstance(auth, dict)
        and isinstance(auth.get("client_secret"), str)
        and not is_reference(auth["client_secret"])
    ):
        secrets.add(auth["client_secret"])  # the sign-in helper's client secret
    for header, value in headers.items():
        if not isinstance(value, str) or "${" in value:
            continue
        header = header.lower()
        if header in {"authorization", "proxy-authorization", "cookie", "x-api-key", "api-key", "x-auth-token"}:
            if value:
                secrets.add(value)
            if header in {"authorization", "proxy-authorization"} and " " in value:
                secrets.add(value.split(" ", 1)[1].strip())
            if header == "cookie":
                for cookie in value.split(";"):
                    if "=" in cookie:
                        secrets.add(cookie.split("=", 1)[1].strip())
    return tuple(sorted((value for value in secrets if value), key=len, reverse=True))


def _append_log(run: RunState, line: str) -> None:
    line = line.rstrip()
    if not line:
        return
    for secret in run._log_secrets:
        line = line.replace(secret, "<REDACTED>")
    identifiers: dict[str, str] = {}
    line = restore(redact_text(line, mapping=identifiers), identifiers)
    run.logs.append(line)
    if len(run.logs) > _MAX_LOG_LINES:
        del run.logs[: len(run.logs) - _MAX_LOG_LINES]


def _pump_stderr(run: RunState, proc: subprocess.Popen) -> None:
    """Read k6's stderr line by line into run.logs (console.*, thresholds, checks)."""
    if proc.stderr is None:
        return
    try:
        for line in proc.stderr:
            _append_log(run, line)
    except Exception:  # noqa: BLE001
        pass


def _run_worker(run: RunState, content: str, max_seconds: int) -> None:
    try:
        if find_k6() is None:
            run.status = "preparing"
            run.message = "Setting up the load engine (first run only)..."
        k6_path = ensure_k6()
    except K6Unavailable as e:
        run.status = "error"
        run.message = str(e)
        run.ended_at = time.time()
        return
    run.message = ""
    # Measure from when k6 actually starts, not from when the run was requested,
    # so a first-run download doesn't drag down the reported RPS.
    run._agg = Aggregator()

    tmpdir = tempfile.mkdtemp(prefix="perfagent_run_")
    run._tmpdir = tmpdir
    script_path = Path(tmpdir) / "loadtest.js"
    try:
        script_path.write_text(content, encoding="utf-8")
        side = write_side_files(tmpdir, content)
        if run.data_filename and run.data_content:
            filename = safe_runner_data_filename(run.data_filename)
            if filename in side:
                raise ValueError("The data file name conflicts with a .proto file of the test.")
            (Path(tmpdir) / filename).write_text(run.data_content, encoding="utf-8")
    except (ValueError, OSError) as exc:
        run.message = f"Could not prepare test inputs: {exc}"
        run.ended_at = time.time()
        run.status = "error"
        return

    if run._capture_browser:
        if not _capture_before_run(run, tmpdir):
            return

    # k6 --out json=- streams one JSON object per line to stdout.
    summary_path = Path(tmpdir) / "perfagent-summary.json"
    cmd = [
        k6_path,
        "run",
        "--address=",
        "--out",
        "json=-",
        "--quiet",
        "--summary-export",
        str(summary_path),
        *(["--rps", str(run._max_rps)] if run._max_rps else []),
        str(script_path),
    ]

    raise_open_file_limit()  # k6 needs about one open file per virtual user
    try:
        run.run_start_ts = time.time()
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",  # k6 prints Unicode (█ ✓ µ); decode as UTF-8, not the
            errors="replace",  # OS default (cp1252 on Windows) which garbles them
            bufsize=1,
            cwd=tmpdir,
            env=k6_process_environment(
                tmpdir,
                oauth_client_secret=run._oauth_client_secret,
                browser_path=run._browser_path,
                short_sessions=run.metadata.get("mode") == "smoke",
                fill_env=run._fill_env,
            ),
            # Own process group, so stopping the run also stops the browsers k6 started.
            start_new_session=bool(run._browser_path) and os.name != "nt",
        )
        proc._perfagent_group = bool(run._browser_path) and os.name != "nt"
    except Exception as e:  # noqa: BLE001
        run.message = f"failed to launch k6: {e}"
        run.status = "error"
        run.ended_at = time.time()
        return

    # Was this machine, and not the site, the limit? Sampled every few seconds.
    run._monitor = LoadMachineMonitor(proc.pid)
    run._monitor.start()
    try:
        run.status = _collect_run(run, proc, max_seconds, summary_path)
    finally:
        run._monitor.stop()


def _capture_before_run(run: RunState, tmpdir: str) -> bool:
    """Sign the accounts in through Chrome (F6). False, with the run marked failed, when nobody signed in."""
    from perfagent.data import load_data
    from perfagent.generator.k6_signin import CAPTURE_FILE

    run.status = "preparing"
    run.message = "Signing test accounts in through the browser..."
    try:
        rows = load_data(run.data_filename, run.data_content).rows if run.data_filename and run.data_content else []
    except Exception:  # noqa: BLE001 - the capture then signs in without rows
        rows = []
    try:
        info = capture_sessions(
            LoadModel.model_validate_json(run.load_model_json),
            tmpdir,
            browser_path=run._capture_browser,
            rows=rows,
            fill_env=run._fill_env,
        )
    except CaptureFailed as exc:
        run.status = "error"
        run.message = str(exc)
        run.ended_at = time.time()
        return False
    try:
        tokens = [entry["token"] for entry in json.loads((Path(tmpdir) / CAPTURE_FILE).read_text())["sessions"]]
    except (OSError, ValueError, KeyError, TypeError):
        tokens = []
    # Captured sessions never show in the run log.
    run._log_secrets = tuple(sorted({*run._log_secrets, *tokens}, key=len, reverse=True))
    _append_log(run, info["message"])
    run.message = ""
    return True


def _with_load_machine(run: RunState, snapshot: dict) -> dict:
    summary = run._monitor.summary() if run._monitor else None
    return {**snapshot, "load_machine": summary} if summary else snapshot


def _run_managed_worker(run: RunState, content: str, policy: ManagedWorkerOptions) -> None:
    from perfagent.runner.worker_bridge import worker_bridge

    model = LoadModel.model_validate_json(run.load_model_json)
    profile = model.load_profile
    origin = https_origin(run.target)
    if not origin:
        raise ValueError("The managed target must use HTTPS.")
    clients = min(policy.max_vus, profile.pre_allocated_vus)
    seconds = min(policy.max_seconds, profile.total_seconds + profile.graceful_stop_seconds)
    rate = profile.target_request_rate
    if rate is None:
        raise ValueError("Managed workloads require a request-rate target.")
    broker = ManagedEgress(
        origin,
        policy.pinned_address,
        max_rps=rate,
        max_active=clients,
        max_seconds=seconds,
    )
    run._stop_egress = broker.close
    try:
        with worker_bridge(broker, max_clients=clients) as bridge:
            with docker_worker(
                policy.image,
                bridge,
                content,
                max_seconds=seconds,
                max_clients=clients,
                data_filename=run.data_filename,
                data_content=run.data_content,
            ) as process:
                run.run_start_ts = time.time()
                status = _collect_run(run, process, seconds)
        run.status = status
    finally:
        broker.close()
        run._stop_egress = None


def _collect_run(
    run: RunState,
    proc: subprocess.Popen,
    max_seconds: int,
    summary_path: Path | None = None,
) -> str:
    run._proc = proc
    run.status = "running"

    # Read k6's human output (console.*, thresholds, checks summary) in a thread,
    # so we don't block the metrics loop below. These feed the "Live run logs" panel.
    _append_log(run, f"$ k6 run loadtest.js  (target {run.target})")
    stderr_thread = threading.Thread(target=_pump_stderr, args=(run, proc), daemon=True)
    stderr_thread.start()

    timeout = threading.Timer(max_seconds, _expire_run, args=(run, proc))
    timeout.daemon = True
    timeout.start()
    sink = None
    if not run._managed:
        sink = MetricsSink(
            scenario="all",
            environment=run.metadata.get("environment") or "unspecified",
            load_tool=run.tool,
            run_id=run.run_id,
        )
        sink.mark_active()
    try:
        _stream_metrics(run, proc, sink)
        proc.wait()
    finally:
        if sink:
            sink.finish()
        timeout.cancel()
        timeout.join()
    run.run_end_ts = time.time()
    stderr_thread.join(timeout=2)
    try:
        metrics = json.loads(summary_path.read_text(encoding="utf-8"))["metrics"] if summary_path else None
        if isinstance(metrics, dict):
            run.summary_metrics = metrics
    except (OSError, ValueError, KeyError, TypeError):
        pass
    if run._monitor:
        run._monitor.stop()
    run.snapshot = _with_load_machine(run, run._agg.snapshot())
    if run._deadline_reached or (run._managed and proc.returncode == 124):
        status = "stopped"
        run.message = f"The run stopped after reaching the {max_seconds}-second execution limit."
    elif run._stop_requested:
        status = "stopped"
    elif proc.returncode in (0, 99):
        # k6 exits 99 when an evaluated threshold fails.
        status = "finished"
    elif proc.returncode == _K6_SCRIPT_ABORTED:
        status = "stopped"
        reason = next((ln for ln in reversed(run.logs) if "Data file exhausted" in ln), "")
        blocked_by = abort_vendor(run.logs)
        session_stop = next((ln for ln in reversed(run.logs) if CAPTURE_EXPIRED in ln or CAPTURE_MISSING in ln), "")
        if session_stop:
            run.message = (
                "The test stopped early: the signed-in browser sessions expired. Shorten the test or raise "
                "the session lifetime in Review."
                if CAPTURE_EXPIRED in session_stop
                else "The test stopped early: no account was signed in through the browser. Run Verify to see "
                "which sign-in step fails."
            )
            run.metadata["stopped_reason"] = "session_expired" if CAPTURE_EXPIRED in session_stop else "no_session"
        elif blocked_by:
            run.message = (
                f"The test stopped early: blocked by bot protection ({blocked_by}). The results measure the "
                "block, not the site. Ask the client for a bypass header or to allow-list the load machines."
            )
            run.metadata["stopped_reason"] = "bot_protection"
        else:
            run.message = (
                "The test stopped early: the data file ran out of rows (each row is "
                "used once). Add rows, or let rows repeat."
                if reason
                else "The script stopped the test early. See the run logs for the reason."
            )
    else:
        status = "error"
        run.message = f"k6 exited {proc.returncode}. See the run logs for details."
    _append_log(run, f"— k6 exited {proc.returncode} —")
    run.ended_at = run.run_end_ts
    return status


def _stream_metrics(run: RunState, proc: subprocess.Popen, sink: MetricsSink | None = None) -> None:
    stream_start = time.monotonic()
    last_snapshot = stream_start - 1
    # Refresh at most 4 times a second, and never spend more than about 5% of the
    # reading time on refreshing, so a busy run cannot fall behind k6's output.
    refresh_every = 0.25
    first_throttle_recorded = False
    planned = (run.metadata or {}).get("duration_seconds")
    window_seconds = max(5.0, planned / 200) if type(planned) in (int, float) and planned > 0 else 5.0
    assert proc.stdout is not None
    for line in proc.stdout:
        line = line.strip()
        if not line:
            continue
        try:
            obj = fastjson.loads(line)
        except json.JSONDecodeError:
            # Not a JSON metric point — treat as a human log line (defensive).
            _append_log(run, line)
            continue
        if not isinstance(obj, dict):
            continue
        if run._managed and obj.get("type") == WORKER_SUMMARY_TYPE and isinstance(obj.get("metrics"), dict):
            run.summary_metrics = obj["metrics"]
            continue
        # k6 json output: {"type":"Point","metric":"http_req_duration","data":{...}}
        if obj.get("type") == "Point":
            run._agg.add_point(obj)
            if sink:
                on_k6_point(sink, obj)
        # refresh the public snapshot at most ~4x/sec
        now = time.monotonic()
        first_throttle = run._agg.throttled > 0 and not first_throttle_recorded
        if now - last_snapshot > refresh_every or first_throttle:
            first_throttle_recorded |= first_throttle
            cost_from = _clock()
            run.snapshot = _with_load_machine(run, run._agg.snapshot())
            refresh_every = max(0.25, 20 * (_clock() - cost_from))
            if sink:
                on_aggregator_snapshot(sink, run.snapshot)
            run.samples.append(
                {
                    "t": round(now - stream_start, 2),
                    "rps": run.snapshot.get("rps", 0),
                    "p95": run.snapshot.get("latency", {}).get("p95_ms"),
                    "active_vus": run.snapshot.get("active_vus"),
                    "err": run.snapshot.get("error_rate", 0) * 100,
                    "dropped_iterations": run.snapshot.get("dropped_iterations"),
                    # Running totals and a latency window let reports split the run by stage.
                    "requests": run.snapshot.get("requests"),
                    "failed": run.snapshot.get("failed"),
                    "throttled": run._agg.throttled,
                }
            )
            window = run._agg.latency_window(window_seconds)
            if window:
                run.samples[-1]["window"] = window
            if len(run.samples) > 1200:
                first_drop = next(
                    (index for index, sample in enumerate(run.samples) if sample.get("dropped_iterations")), None
                )
                first_limited = next(
                    (index for index, sample in enumerate(run.samples) if sample.get("throttled")), None
                )
                # Planned runs record about 200 latency windows; keep each one while that holds.
                keep_windows = sum("window" in sample for sample in run.samples) <= 400
                run.samples = [
                    sample
                    for index, sample in enumerate(run.samples)
                    if index % 2 == 0 or index in (first_drop, first_limited) or keep_windows and "window" in sample
                ]
            last_snapshot = now
