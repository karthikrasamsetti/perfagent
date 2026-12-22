#!/usr/bin/env python3
"""Sign test accounts in through Chrome before a load test (PerfAgent browser sign-in, F6).

Usage: python3 scripts/browser_sign_in.py tests/<test>

Runs tests/<test>/perfagent-capture.js with k6's browser module, reads the sessions it prints
and writes tests/<test>/perfagent-sessions.json, which loadtest.js reads. The sessions file is
gitignored; run-tests deletes it after the test. Tokens are never printed. The runner needs
Chrome or Chromium (hosted GitHub and Azure Ubuntu runners have it; on GitLab use the
grafana/k6:latest-with-browser image). Standard library only.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

SESSION_LINE = "PERFAGENT_SESSION "
FAIL_LINE = "PERFAGENT_CAPTURE_FAIL "


def parse(output: str) -> tuple[list[dict], list[dict]]:
    sessions: dict[int, dict] = {}
    failures = []
    for line in output.splitlines():
        for marker in (SESSION_LINE, FAIL_LINE):
            if marker not in line:
                continue
            try:
                entry = json.loads(line.split(marker, 1)[1].strip())
            except ValueError:
                continue
            if not isinstance(entry, dict) or not isinstance(entry.get("i"), int):
                continue
            if marker == SESSION_LINE and isinstance(entry.get("token"), str) and entry["token"]:
                sessions[entry["i"]] = {"token": entry["token"], "at": int(entry.get("at") or 0)}
            elif marker == FAIL_LINE:
                failures.append(entry)
    return [sessions[index] for index in sorted(sessions)], failures


def _hide(text: str) -> str:
    for name, value in os.environ.items():
        if name.startswith("PERF_FILL_") and len(value) >= 4:
            text = text.replace(value, "<hidden>")
    return text


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: browser_sign_in.py tests/<test>", file=sys.stderr)
        return 2
    folder = Path(argv[1])
    script = folder / "perfagent-capture.js"
    if not script.is_file():
        return 0  # this test signs nobody in through the browser
    env = dict(os.environ, K6_BROWSER_HEADLESS="true")
    try:
        proc = subprocess.run(
            ["k6", "run", "--quiet", "--log-format", "raw", "perfagent-capture.js"],
            cwd=folder,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",
            timeout=int(os.environ.get("PERFAGENT_SIGN_IN_TIMEOUT", "3600")),
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        print(f"Browser sign-in could not finish: {type(error).__name__}", file=sys.stderr)
        return 1
    sessions, failures = parse(proc.stderr or "")
    for failure in failures[:3]:
        step = failure.get("step", -1)
        where = f"step {step + 1}" if isinstance(step, int) and step >= 0 else "reading the session"
        print(f"Browser sign-in failed at {where}: {_hide(str(failure.get('error', '')))[:300]}", file=sys.stderr)
    if not sessions:
        # k6's own last lines say why (no Chrome, a script error); session lines never get here.
        tail = [
            line
            for line in (proc.stderr or "").splitlines()
            if line.strip() and SESSION_LINE not in line and FAIL_LINE not in line
        ][-5:]
        for line in tail:
            print(_hide(line)[:300], file=sys.stderr)
        print("Browser sign-in signed nobody in. Check that Chrome is on the runner.", file=sys.stderr)
        return 1
    (folder / "perfagent-sessions.json").write_text(json.dumps({"sessions": sessions}), encoding="utf-8")
    print(f"Signed {len(sessions)} account(s) in through the browser.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
