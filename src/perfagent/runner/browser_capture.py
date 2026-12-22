"""Browser sign-in before a load test (F6, auth kind browser_capture).

Single sign-on pages (authorization code with PKCE, MFA, SAML) cannot be walked with plain
requests. Before k6 starts the load, PerfAgent walks the plan's sign-in steps in headless
Chrome once per account, reads the session the site keeps (local or session storage, or a
cookie) and writes the sessions to perfagent-sessions.json in the run folder. The load script
reads that file in its init stage.

Safety:
- the browser may load the target and the plan's sign-in sites only; everything else is blocked;
- sign-ins are spaced to the plan's rate (at most 10 a second);
- an account signs in at most once, so one-time codes are never replayed;
- tokens pass only through k6's output pipe and the sessions file: they are never logged,
  stored in the database or returned to the browser, and the file goes with the run folder.
"""

from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

from perfagent.contracts.load_model import BrowserCaptureAuth, LoadModel
from perfagent.generator.k6_data import CSV_PARSER
from perfagent.generator.k6_signin import CAPTURE_FILE, TOTP_HELPER
from perfagent.runner.k6_binary import K6Unavailable, ensure_k6
from perfagent.runner.process_environment import k6_process_environment
from perfagent.verify_reply import HIDDEN

SESSION_LINE = "PERFAGENT_SESSION "
FAIL_LINE = "PERFAGENT_CAPTURE_FAIL "
ROWS_FILE = "perfagent-capture-rows.json"
SCRIPT_FILE = "perfagent-capture.js"
MAX_BROWSERS = 4  # Chrome takes about 300 MB each
SECONDS_PER_ACCOUNT = 60


class CaptureFailed(RuntimeError):
    """The browser sign-in signed nobody in; the message says which step failed."""


def capture_auth(model: LoadModel | None) -> BrowserCaptureAuth | None:
    auth = model.auth if model else None
    return auth if isinstance(auth, BrowserCaptureAuth) else None


def accounts_to_sign_in(auth: BrowserCaptureAuth, rows: list[dict], *, verify: bool = False) -> int:
    """One account for Verify or a shared session; otherwise the pool, but never more accounts
    than the data file has rows (an account signing in twice could replay a one-time code)."""
    if verify or auth.session == "shared":
        return 1
    return min(auth.pool_size, len(rows)) if auth.columns() and rows else auth.pool_size


def capture_seconds(auth: BrowserCaptureAuth, count: int) -> int:
    """Time allowed for the whole capture: the rate spacing plus a minute per account per browser."""
    browsers = min(MAX_BROWSERS, count)
    return math.ceil(count / auth.rate_per_second) + math.ceil(count / browsers) * SECONDS_PER_ACCOUNT


def _step_js(step, timeout: int) -> list[str]:
    from perfagent.generator.k6_renderer import _fill_value_js

    locator = f"page.locator({json.dumps(step.selector)})"
    if step.kind == "goto":
        return [
            f"const res = await page.goto(BASE_URL + {json.dumps(step.path)}, {{ waitUntil: 'load', timeout: {timeout} }});",
            "if (!res || res.status() >= 400) throw new Error('The page answered ' + (res ? 'HTTP ' + res.status() : 'nothing'));",
        ]
    if step.kind == "click" and step.navigates:
        return [
            "await Promise.all([",
            f"  page.waitForNavigation({{ waitUntil: 'load', timeout: {timeout} }}),",
            f"  {locator}.click({{ timeout: {timeout} }}),",
            "]);",
        ]
    if step.kind == "click":
        return [f"await {locator}.click({{ timeout: {timeout} }});"]
    if step.kind == "fill":
        return [f"await {locator}.fill({_fill_value_js(step.value)}, {{ timeout: {timeout} }});"]
    if step.kind == "press":
        return [f"await {locator}.press({json.dumps(step.key)}, {{ timeout: {timeout} }});"]
    if step.kind == "wait_for":
        return [f"await {locator}.waitFor({{ state: 'visible', timeout: {timeout} }});"]
    return [
        f"await {locator}.waitFor({{ state: 'visible', timeout: {timeout} }});",
        f"if (String((await {locator}.textContent()) || '').indexOf({json.dumps(step.text)}) === -1) "
        f"throw new Error('Text ' + {json.dumps(json.dumps(step.text))} + ' is not on the page.');",
    ]


def capture_script(
    model: LoadModel, auth: BrowserCaptureAuth, count: int, timeout_seconds: int = 30, *, from_data_file: bool = False
) -> str:
    """The k6 browser script that signs `count` accounts in and prints one line per session.

    Locally the accounts come from a small JSON file PerfAgent writes and removes. In an export
    (from_data_file) they are read from the test's CSV or TSV file beside the script."""
    timeout = timeout_seconds * 1000
    parts = urlsplit(model.target_base_url)
    target = f"{parts.scheme}://{parts.netloc}".lower()
    allowed = [target, *auth.idp_origins]
    browsers = min(MAX_BROWSERS, count)
    steps = []
    for index, step in enumerate(auth.steps):
        steps.append(f"    step = {index};")
        steps += ["    " + line for line in _step_js(step, timeout)]
    if auth.store == "cookie":
        read = (
            f"const found = (await context.cookies()).find((c) => c.name === {json.dumps(auth.key)});\n"
            "      raw = found ? found.value : '';"
        )
    else:
        storage = "localStorage" if auth.store == "local_storage" else "sessionStorage"
        read = f"raw = await page.evaluate((key) => {storage}.getItem(key) || '', {json.dumps(auth.key)});"
    pick = (
        "let token = raw;\n"
        f"    if (raw && {json.dumps(auth.token_field)}) {{\n"
        "      try {\n"
        "        let value = JSON.parse(raw);\n"
        f"        for (const part of {json.dumps(auth.token_field.split('.'))}) value = value == null ? '' : value[part];\n"
        "        token = value == null ? '' : String(value);\n"
        "      } catch (e) { token = ''; }\n"
        "    }"
    )
    rows_js = f"const ROWS = JSON.parse(open('./{ROWS_FILE}'));"
    if from_data_file and auth.columns() and model.data_file:
        delimiter = "\\t" if model.data_file.source_format == "tsv" else ","
        rows_js = (
            CSV_PARSER
            + f"\nconst ROWS = perfagentParseDelimited(open({json.dumps('./' + model.data_file.filename)}), '{delimiter}');"
        )
    elif from_data_file:
        rows_js = "const ROWS = [];"
    totp = TOTP_HELPER if any(step.kind == "fill" and step.value.startswith("${totp:") for step in auth.steps) else ""
    return f"""import {{ browser }} from 'k6/browser';
import perfagentExecution from 'k6/execution';
import {{ sleep }} from 'k6';
{totp}
const BASE_URL = {json.dumps(model.target_base_url)};
const ALLOWED = {json.dumps(allowed)};
{rows_js}
const RATE = {auth.rate_per_second:g};
export const options = {{
  scenarios: {{
    capture: {{
      executor: 'shared-iterations', vus: {browsers}, iterations: {count}, maxDuration: '{capture_seconds(auth, count)}s',
      options: {{ browser: {{ type: 'chromium' }} }},
    }},
  }},
}};
export function handleSummary() {{ return {{}}; }}
function perfagentFillEnv(name) {{
  const value = __ENV[name];
  if (value === undefined || value === '') throw new Error(name + ' is not set where PerfAgent runs.');
  return value;
}}
function perfagentAllowed(url) {{
  const lower = String(url || '').toLowerCase();
  if (lower.indexOf('data:') === 0 || lower.indexOf('blob:') === 0 || lower === 'about:blank') return true;
  return ALLOWED.some((origin) => lower === origin || lower.indexOf(origin + '/') === 0 || lower.indexOf(origin + '?') === 0);
}}
export default async function () {{
  const i = perfagentExecution.scenario.iterationInTest;
  // Space the sign-ins to the rate cap: the identity provider is never the load target.
  const due = perfagentExecution.scenario.startTime + i * 1000 / RATE;
  if (due > Date.now()) sleep((due - Date.now()) / 1000);
  const row = ROWS.length ? ROWS[i % ROWS.length] : {{}};
  const context = await browser.newContext();
  const page = await context.newPage();
  let step = -1;
  try {{
    await page.route(/.*/, async (route) => {{
      if (perfagentAllowed(route.request().url())) await route.continue();
      else await route.abort();
    }});
{chr(10).join(steps)}
    step = {len(auth.steps)};
    let raw = '';
    const until = Date.now() + {timeout};
    for (;;) {{
      {read}
      if (raw || Date.now() > until) break;
      await page.waitForTimeout(250);
    }}
    {pick}
    if (!token) throw new Error({json.dumps(f"No session was found in {auth.store.replace('_', ' ')} {auth.key!r} after the last step.")});
    console.log('{SESSION_LINE}' + JSON.stringify({{ i: i, token: token, at: Date.now() }}));
  }} catch (err) {{
    const error = String((err && err.message) || err).split('\\n')[0].slice(0, 300);
    console.log('{FAIL_LINE}' + JSON.stringify({{ i: i, step: step, error: error }}));
  }} finally {{
    await page.close().catch(() => {{}});
    await context.close().catch(() => {{}});
  }}
}}
"""


def parse_capture(output: str) -> tuple[list[dict], list[dict]]:
    """The sessions and the failures k6 printed. Lines that do not parse are skipped."""
    sessions: dict[int, dict] = {}
    failures = []
    for line in output.splitlines():
        for marker in (SESSION_LINE, FAIL_LINE):
            if marker not in line:
                continue
            try:
                entry = json.loads(line.split(marker, 1)[1].strip().rstrip('"'))
            except ValueError:
                try:  # k6 may print console.log text quoted, with escaped quotes
                    entry = json.loads(json.loads('"' + line.split(marker, 1)[1].strip().rstrip('"') + '"'))
                except ValueError:
                    continue
            if not isinstance(entry, dict) or not isinstance(entry.get("i"), int):
                continue
            if marker == SESSION_LINE and isinstance(entry.get("token"), str) and entry["token"]:
                sessions[entry["i"]] = {"token": entry["token"], "at": int(entry.get("at") or 0)}
            elif marker == FAIL_LINE:
                failures.append(entry)
    return [sessions[index] for index in sorted(sessions)], failures


def _failure_message(auth: BrowserCaptureAuth, failure: dict, hidden: list[str]) -> str:
    step = failure.get("step", -1)
    error = str(failure.get("error") or "it failed")
    for value in hidden:
        error = error.replace(value, HIDDEN)
    if isinstance(step, int) and 0 <= step < len(auth.steps):
        where = f"step {step + 1} ({auth.steps[step].kind})"
    else:
        where = "reading the session"
    return f"Browser sign-in failed at {where}: {error}"


def capture_sessions(
    model: LoadModel,
    directory: str | Path,
    *,
    browser_path: str,
    rows: list[dict],
    fill_env: dict[str, str],
    verify: bool = False,
    timeout: float | None = None,
) -> dict:
    """Sign the accounts in and write perfagent-sessions.json into `directory`.

    Returns {"signed_in": n, "wanted": n, "message": str}. Raises CaptureFailed when nobody
    signed in. Nothing secret is returned."""
    auth = capture_auth(model)
    if auth is None:
        return {"signed_in": 0, "wanted": 0, "message": ""}
    if not browser_path:
        raise CaptureFailed("Browser sign-in needs Chrome or Edge on this machine.")
    directory = Path(directory)
    count = accounts_to_sign_in(auth, rows, verify=verify)
    columns = auth.columns()
    picked = [{key: str(row.get(key, "")) for key in columns} for row in rows[:count]] if columns else []
    rows_path = directory / ROWS_FILE
    script_path = directory / SCRIPT_FILE
    hidden = sorted(
        {value for row in picked for value in row.values() if value} | set(fill_env.values()), key=len, reverse=True
    )
    try:
        rows_path.write_text(json.dumps(picked), encoding="utf-8")
        script_path.write_text(capture_script(model, auth, count), encoding="utf-8")
        k6 = ensure_k6()
        proc = subprocess.run(
            [k6, "run", "--address=", "--quiet", "--log-format", "raw", str(script_path)],
            cwd=directory,
            env=k6_process_environment(directory, browser_path=browser_path, fill_env=fill_env),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",
            timeout=timeout or capture_seconds(auth, count) + 30,
        )
        output = proc.stderr or ""
    except subprocess.TimeoutExpired as exc:
        raise CaptureFailed("Browser sign-in took too long and was stopped.") from exc
    except (K6Unavailable, OSError) as exc:
        raise CaptureFailed("Browser sign-in could not start. Check that k6 and Chrome are available.") from exc
    finally:
        rows_path.unlink(missing_ok=True)
        script_path.unlink(missing_ok=True)
    sessions, failures = parse_capture(output)
    del output
    if not sessions:
        if failures:
            raise CaptureFailed(_failure_message(auth, failures[0], hidden))
        raise CaptureFailed("Browser sign-in signed nobody in. Check that k6 can open Chrome.")
    (directory / CAPTURE_FILE).write_text(json.dumps({"sessions": sessions}), encoding="utf-8")
    message = f"Signed {len(sessions)} of {count} {'account' if count == 1 else 'accounts'} in through the browser."
    if failures:
        message += " " + _failure_message(auth, failures[0], hidden)
    return {"signed_in": len(sessions), "wanted": count, "message": message}
