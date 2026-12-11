"""Time every GET endpoint of the API against a scratch database.

    uv run python scripts/profile_api.py /tmp/perfagent-profile --runs 300

The folder must be new or empty: a SQLite database is created there, filled with the
sample project plus ``--runs`` copies of its saved runs, and every GET route in the API
description is called (path IDs filled from that data). Your .env database is never used.
The output is a Markdown table: median time, database queries (from the Server-Timing
header) and response size, slowest first. ``--json`` also writes the numbers to a file,
so two runs can be compared.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import sys
import time
import uuid
from pathlib import Path


def _prepare(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    if any(folder.iterdir()):
        sys.exit(f"{folder} is not empty. Give a new or empty folder, so no real data is touched.")
    os.environ["DATABASE_URL"] = f"sqlite:///{folder / 'profile.db'}"
    os.environ["PERFAGENT_HOME"] = str(folder)
    os.environ["PERFAGENT_ALLOWED_HOSTS"] = '["testserver"]'
    os.environ["PERFAGENT_RATE_LIMITS_ENABLED"] = "false"
    os.environ["PERFAGENT_ACCESS_MODE"] = "local"
    for key in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "PERFAGENT_AI_MODEL"):
        os.environ[key] = ""


def _seed(client, runs: int) -> dict:
    from perfagent.db import PlanRow, RunResultRow, ScriptRow, get_session

    response = client.post("/api/sample-project")
    if response.status_code >= 400:
        sys.exit(f"Could not create the sample project: {response.status_code} {response.text[:200]}")
    with get_session() as s:
        templates = s.query(RunResultRow).all()
        for index in range(runs):
            source = templates[index % len(templates)]
            s.add(
                RunResultRow(
                    id=uuid.uuid4().hex,
                    plan_id=source.plan_id,
                    target_base_url=source.target_base_url,
                    verdict=source.verdict,
                    requests=source.requests,
                    error_rate=source.error_rate,
                    rps=source.rps,
                    p95_ms=source.p95_ms,
                    p99_ms=source.p99_ms,
                    avg_ms=source.avg_ms,
                    goal=source.goal,
                    report_json=source.report_json,
                )
            )
        s.commit()
        plan = s.query(PlanRow).filter(PlanRow.project_id.is_not(None)).first()
        script = s.query(ScriptRow).first()
        run = s.query(RunResultRow).first()
        return {
            "project_id": plan.project_id if plan else "",
            "plan_id": plan.id if plan else "",
            "script_id": script.id if script else "",
            "run_id": run.id if run else "",
            "result_id": run.id if run else "",
            "total_runs": s.query(RunResultRow).count(),
        }


# Routes that stream, download big files, wait on outside services or need an ID kind we do
# not seed are left out; they are listed in the output.
_SKIP = re.compile(r"/events$|/stream|/download|/metrics$|/docs|/openapi|/export$|/ws|/live")


def _fill(path: str, ids: dict) -> str | None:
    names = re.findall(r"\{([^}]+)\}", path)
    for name in names:
        value = ids.get(name)
        if not value:
            return None
        path = path.replace("{" + name + "}", value)
    return path


def _queries(header: str) -> int | None:
    match = re.search(r'desc="(\d+) queries"', header or "")
    return int(match.group(1)) if match else None


def profile(client, ids: dict, repeats: int) -> tuple[list[dict], list[str]]:
    from perfagent.api.app import app

    rows, skipped = [], []
    for path, operations in sorted(app.openapi()["paths"].items()):
        if "get" not in operations or not path.startswith("/api/"):
            continue
        url = _fill(path, ids) if not _SKIP.search(path) else None
        if url is None:
            skipped.append(path)
            continue
        if path == "/api/reporting/trend":
            url += f"?plan_id={ids['plan_id']}"
        times, status, size, queries = [], 0, 0, None
        for _ in range(repeats):
            started = time.perf_counter()
            response = client.get(url)
            times.append((time.perf_counter() - started) * 1000)
            status, size, queries = (
                response.status_code,
                len(response.content),
                _queries(response.headers.get("server-timing", "")),
            )
        rows.append(
            {
                "route": path,
                "status": status,
                "median_ms": round(statistics.median(times), 1),
                "queries": queries,
                "kb": round(size / 1024, 1),
            }
        )
    rows.sort(key=lambda row: -row["median_ms"])
    return rows, skipped


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path, help="A new or empty folder for the scratch database.")
    parser.add_argument("--runs", type=int, default=300, help="Saved runs to add (default 300).")
    parser.add_argument("--repeats", type=int, default=5, help="Calls per route; the median is reported.")
    parser.add_argument("--json", type=Path, default=None, help="Also write the rows to this JSON file.")
    args = parser.parse_args()
    _prepare(args.folder)

    from fastapi.testclient import TestClient

    from perfagent.api.app import app

    client = TestClient(app)
    ids = _seed(client, args.runs)
    rows, skipped = profile(client, ids, args.repeats)
    print(f"{ids['total_runs']} saved runs, {args.repeats} calls per route, median shown.\n")
    print("| Route | Status | Median ms | Queries | KB |")
    print("|---|---|---|---|---|")
    for row in rows:
        print(f"| `{row['route']}` | {row['status']} | {row['median_ms']} | {row['queries']} | {row['kb']} |")
    print(f"\nNot timed ({len(skipped)}): " + ", ".join(skipped))
    if args.json:
        args.json.write_text(json.dumps({"ids": ids, "rows": rows, "skipped": skipped}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
