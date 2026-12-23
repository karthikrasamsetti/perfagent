"""Try in browser (F2): walk each browser journey once in Chrome before a load test.

One user, one pass per journey, at most 120 seconds. The generated script's journey
functions run unchanged through a small wrapper that keeps only the journey scenarios.
In this mode (PERFAGENT_VERIFY=1) every step prints a PERFAGENT_STEP line, and a failed
step saves a screenshot. Nothing is stored: the screenshot comes back in the answer
and the temporary folder is removed. Values from the data file and PERF_FILL_*
variables are hidden in every message.
"""

from __future__ import annotations

import base64
import json
import subprocess
import tempfile
from pathlib import Path

from perfagent.contracts.load_model import LoadModel
from perfagent.contracts.script_files import write_side_files
from perfagent.data.filenames import safe_runner_data_filename
from perfagent.runner.k6_binary import K6Unavailable, ensure_k6
from perfagent.runner.process_environment import (
    MIN_ENCODED_CHARS,
    browser_fill_environment,
    k6_process_environment,
    mask,
    secret_forms,
)
from perfagent.verify_reply import HIDDEN, hidden_values

TRY_SECONDS = 120
STEP_LINE = "PERFAGENT_STEP "
MAX_SCREENSHOT_BYTES = 3_000_000

# Keeps the journey scenarios only, one user and one pass each. The local `options` and
# `handleSummary` take precedence over the ones `export *` brings in.
_WRAPPER = """
export * from './loadtest.js';
import * as source from './loadtest.js';

const { scenarios, stages, duration, iterations, vus, thresholds, ...settings } = source.options || {};
const flows = Object.entries(scenarios || {}).filter(([, scenario]) => scenario.tags && scenario.tags.pa_flow);
export const options = {
  ...settings,
  thresholds: {},
  scenarios: Object.fromEntries(flows.map(([name, scenario]) => [name, {
    executor: 'per-vu-iterations', vus: 1, iterations: 1, maxDuration: '%(max)ds',
    exec: scenario.exec, tags: scenario.tags, options: scenario.options,
  }])),
};
export function handleSummary() { return {}; }
"""


def _hide(text: str, hidden: list[str]) -> str:
    for value in hidden:
        text = text.replace(value, HIDDEN)
    return text


def step_lines(output: str) -> list[dict]:
    """The PERFAGENT_STEP lines k6 printed, in order. Lines that do not parse are skipped."""
    found = []
    for line in output.splitlines():
        if STEP_LINE not in line:
            continue
        try:
            entry = json.loads(line.split(STEP_LINE, 1)[1])
        except ValueError:
            continue
        if isinstance(entry, dict) and isinstance(entry.get("j"), int) and isinstance(entry.get("s"), int):
            found.append(entry)
    return found


def journey_results(model: LoadModel, lines: list[dict], directory: Path, hidden: list[str]) -> list[dict]:
    """Each journey's steps with time or error; steps after a failure are 'not run'."""
    results = []
    for index, journey in enumerate(model.browser.journeys if model.browser else []):
        seen = {entry["s"]: entry for entry in lines if entry["j"] == index}
        steps = []
        for number, (name, step) in enumerate(zip(journey.step_names(), journey.steps, strict=True)):
            entry = seen.get(number)
            if entry is None:
                steps.append({"step": name, "kind": step.kind, "status": "not_run", "ms": None, "error": ""})
                continue
            ok = bool(entry.get("ok"))
            steps.append(
                {
                    "step": name,
                    "kind": step.kind,
                    "status": "ok" if ok else "failed",
                    "ms": int(entry.get("ms") or 0),
                    "error": "" if ok else _hide(str(entry.get("error") or "The step failed.")[:300], hidden),
                }
            )
        ok = bool(steps) and all(step["status"] == "ok" for step in steps)
        failed = next((step for step in steps if step["status"] == "failed"), None)
        if not ok and failed is None and not seen:
            error = "The journey did not start. Check that k6 can open Chrome."
        elif not ok and failed is None:
            error = f"The journey stopped before step {len(seen) + 1} (time limit or browser closed)."
        else:
            error = ""
        results.append(
            {
                "journey": journey.name,
                "ok": ok,
                "ms": sum(step["ms"] or 0 for step in steps) if ok else None,
                "error": error,
                "steps": steps,
                "screenshot": _screenshot(directory / f"perfagent-try-{index}.png") if not ok else None,
            }
        )
    return results


def _screenshot(path: Path) -> str | None:
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if not data.startswith(b"\x89PNG") or len(data) > MAX_SCREENSHOT_BYTES:
        return None
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


def try_journeys(
    model: LoadModel,
    content: str,
    *,
    browser_path: str,
    data_filename: str = "",
    data_content: str = "",
    timeout: float = TRY_SECONDS,
    fill_env: dict[str, str] | None = None,
) -> dict:
    """Walk every journey once. Returns all_ok, a message and one result per journey.

    ``fill_env`` holds the resolved PERF_FILL_* values (F8); None reads PerfAgent's own environment."""
    result: dict = {"all_ok": False, "journeys": []}
    journeys = model.browser.journeys if model.browser else []
    if not journeys:
        return {**result, "message": "This plan has no browser journeys. Add one in Review."}
    fills = browser_fill_environment(model) if fill_env is None else dict(fill_env)
    forms = secret_forms(value for value in fills.values() if len(value) >= MIN_ENCODED_CHARS)
    rows: list[dict] = []
    if data_filename and data_content:
        try:
            from perfagent.data import load_data

            rows = load_data(data_filename, data_content).rows
        except Exception:  # noqa: BLE001 - k6 may still read it; hide what we can
            rows = []
    hidden = hidden_values(rows, [*fills.values(), *forms])
    try:
        k6 = ensure_k6()
        with tempfile.TemporaryDirectory(prefix="perfagent_browser_try_") as tmpdir:
            directory = Path(tmpdir)
            (directory / "loadtest.js").write_text(content, encoding="utf-8")
            write_side_files(directory, content)
            if data_filename and data_content:
                (directory / safe_runner_data_filename(data_filename)).write_text(data_content, encoding="utf-8")
            entry = directory / "perfagent-browser-try.js"
            entry.write_text(_WRAPPER % {"max": max(10, int(timeout) - 10)}, encoding="utf-8")
            proc = subprocess.run(
                [k6, "run", "--address=", "--quiet", "--log-format", "raw", "-e", "PERFAGENT_VERIFY=1", str(entry)],
                cwd=tmpdir,
                env=k6_process_environment(tmpdir, browser_path=browser_path, short_sessions=True, fill_env=fills),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                errors="replace",
                timeout=timeout,
            )
            results = mask(journey_results(model, step_lines(proc.stderr or ""), directory, hidden), forms, HIDDEN)
    except subprocess.TimeoutExpired:
        return {**result, "message": f"Try in browser stopped after {int(timeout)} seconds."}
    except (K6Unavailable, OSError, ValueError):
        return {**result, "message": "Try in browser could not start. Check that k6 and Chrome are available."}
    all_ok = all(journey["ok"] for journey in results)
    failed = sum(not journey["ok"] for journey in results)
    if all_ok:
        message = f"{len(results)} {'journey' if len(results) == 1 else 'journeys'} worked in the browser."
    else:
        message = f"{failed} of {len(results)} {'journey' if len(results) == 1 else 'journeys'} failed. See the step."
    return {**result, "all_ok": all_ok, "journeys": results, "message": message}
