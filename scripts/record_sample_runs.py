"""Record the sample project's fixtures from real runs (developers only; run rarely).

Drives PerfAgent's own API in-process against the practice shop on 127.0.0.1:8010, the
way a person would: create the project, upload the practice accounts, explore the
shop, draft the plan, approve it, run a smoke test, then three full runs labelled
releases 1.3, 1.4 and 1.5. The results are written to src/perfagent/sample_project/,
which the "Add the sample project" seeder copies into a new user's workspace.

Refuses to run unless DATABASE_URL is a SQLite file inside a temporary directory, so
the database named in .env is never touched. No AI provider is used (rule-based
report text). Total load is small: about 5 requests/s for a few minutes, to :8010 only.

    uv run python -m perfagent.practice_api --port 8010    # in another terminal
    DATABASE_URL=sqlite:////tmp/sample-record/record.db uv run python scripts/record_sample_runs.py
"""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import time
import uuid
from pathlib import Path

SHOP = "http://127.0.0.1:8010"
OUT = Path(__file__).resolve().parent.parent / "src" / "perfagent" / "sample_project"
RELEASES = ["1.3", "1.4", "1.5"]
LOG_LINES = 30
STEP_NAMES = ["sign in", "list products", "search", "new cart", "add item", "place order"]


def _guard_database() -> Path:
    url = os.environ.get("DATABASE_URL", "")
    if not url.startswith("sqlite:///"):
        sys.exit("Set DATABASE_URL to a SQLite file in a temporary directory, e.g. sqlite:////tmp/x/record.db")
    path = Path(url.removeprefix("sqlite:///")).resolve()
    temp_roots = {Path(tempfile.gettempdir()).resolve(), Path("/tmp").resolve()}
    if not any(path.is_relative_to(root) for root in temp_roots):
        sys.exit(f"Refusing to record into {path}: DATABASE_URL must point into a temporary directory.")
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


_BEARER = re.compile(r"(Bearer\s+)(?!\$\{)[A-Za-z0-9._~+/=-]{8,}")
_TOKEN_FIELD = re.compile(r'("(?:access_token|refresh_token|token)"\s*:\s*")[^"$][^"]*(")')


def _mask(text: str) -> str:
    return _TOKEN_FIELD.sub(r"\1***\2", _BEARER.sub(r"\1***", text))


def _trim(report: dict) -> dict:
    report = dict(report)
    report["logs"] = (report.get("logs") or [])[-LOG_LINES:]
    report.pop("release_readiness", None)
    report.pop("evidence", None)  # recomputed from the saved report when opened
    execution = dict(report.get("execution") or {})
    execution.pop("verification", None)
    report["execution"] = execution
    return report


def main() -> None:
    db_path = _guard_database()
    # Run from the temporary directory so no .env file is read; no AI provider.
    os.chdir(db_path.parent)
    os.environ["LLM_PROVIDER"] = "none"
    os.environ["PERFAGENT_ACCESS_MODE"] = "local"
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

    import httpx
    from fastapi.testclient import TestClient

    from perfagent.api.app import app
    from perfagent.db import RunResultRow, get_session

    if httpx.get(SHOP + "/health", timeout=2).status_code != 200:
        sys.exit("Start the practice shop first: uv run python -m perfagent.practice_api --port 8010")
    client = TestClient(app)

    def ok(response):
        if response.status_code >= 300:
            sys.exit(
                f"{response.request.method} {response.request.url.path} -> {response.status_code}: {response.text}"
            )
        return response.json()

    project = ok(
        client.post(
            "/api/projects",
            json={"name": "Sample shop", "target_url": SHOP, "environment": "local", "description": "Recorded sample"},
        )
    )
    accounts = httpx.get(SHOP + "/practice/users.csv", timeout=5).text
    data = ok(client.post("/api/data", files={"file": ("practice-users.csv", accounts, "text/csv")}))
    order_body = {
        "cart_id": "c0",
        "shipping": {
            "name": "Practice User",
            "address": {"line1": "12 MG Road", "city": "Bengaluru", "postcode": "560001", "country": "IN"},
        },
        "payment": {"method": "upi"},
    }
    endpoints = [
        {
            "method": "POST",
            "path": "/auth/login",
            "example_body": {"email": "user001@practice.test", "password": "Practice-123"},
        },
        {"method": "GET", "path": "/products", "query_params": {"page": "1", "size": "20"}},
        {"method": "GET", "path": "/search", "query_params": {"q": "shoes"}},
        {"method": "POST", "path": "/carts"},
        {"method": "POST", "path": "/carts/{cart_id}/items", "example_body": {"product_id": 3, "quantity": 1}},
        {
            "method": "POST",
            "path": "/orders",
            "headers": {"Idempotency-Key": "explore-" + uuid.uuid4().hex[:12]},
            "example_body": order_body,
        },
    ]
    explored = ok(
        client.post(
            "/api/explore",
            json={
                "target_base_url": SHOP,
                "site_kind": "test",
                "allow_writes": True,
                "account_columns": ["email", "password"],
                "data_file_id": data["data_file_id"],
                "endpoints": endpoints,
            },
        )
    )
    journey = explored["journey"]
    if explored["failed"] or len(journey["steps"]) != len(STEP_NAMES):
        sys.exit(f"Exploring the shop did not give the six-step journey: {explored['failed']}")
    # What a person fixes in Review: readable step names, and a fresh Idempotency-Key per order.
    journey["name"] = "Checkout"
    for step, name in zip(journey["steps"], STEP_NAMES, strict=True):
        step["name"] = name
    journey["steps"][-1]["headers"]["Idempotency-Key"] = "${uuid}"

    drafted = ok(
        client.post(
            "/api/plan",
            json={
                "target_base_url": SHOP,
                "project_id": project["project_id"],
                "test_name": "Checkout journey",
                "goal": "Shoppers can sign in, find a product and place an order at 5 requests per second.",
                "environment": "local",
                "endpoints": endpoints,
                "explored_journey": journey,
                "data_file_id": data["data_file_id"],
                "data_row_mode": "random",
                "max_users": 20,
                "duration_seconds": 75,
                "target_request_rate": 5,
                "ramp_request_rate": True,
                "test_intent": "release",
                "thresholds": [
                    {"metric": "p95_ms", "op": "<", "value": 800},
                    {"metric": "error_rate", "op": "<", "value": 0.01},
                ],
                "success_criteria": ["Place order p95 under 800 ms", "Sustains 5 req/s"],
            },
        )
    )
    warnings = [f for f in drafted["findings"] if f.get("code") == "short_rate_hold"]
    if warnings:
        sys.exit("The hold is too short for a fair rate: " + warnings[0]["message"])
    plan_id = drafted["plan_id"]
    generated = ok(client.post(f"/api/plan/{plan_id}/generate", json={"tool": "k6"}))
    script_id = generated["script_id"]

    def run(body: dict) -> str:
        run_id = ok(client.post(f"/api/scripts/{script_id}/run", json=body))["run_id"]
        deadline = time.monotonic() + 300
        while time.monotonic() < deadline:
            with get_session() as session:
                row = session.get(RunResultRow, run_id)
                if row is not None and row.report_json:
                    return run_id
            time.sleep(1)
        sys.exit(f"Run {run_id} did not save a report in time.")

    labels = {run(body={"smoke": True}): "smoke"}
    for release in RELEASES:
        labels[run(body={"release_label": release})] = release

    plan = ok(client.get(f"/api/plans/{plan_id}"))
    model = plan["load_model"]
    model["data_file"]["data_file_id"] = None  # the seeder attaches its own copy
    OUT.joinpath("runs").mkdir(parents=True, exist_ok=True)
    OUT.joinpath("practice-users.csv").write_text(accounts, encoding="utf-8")
    OUT.joinpath("plan.json").write_text(
        _mask(
            json.dumps(
                {
                    "version": 1,
                    "recorded_target": SHOP,
                    "goal": plan["goal"],
                    "load_model": model,
                    "review_sources": plan["review_sources"],
                },
                indent=1,
            )
        )
        + "\n",
        encoding="utf-8",
    )
    with get_session() as session:
        for run_id, label in labels.items():
            row = session.get(RunResultRow, run_id)
            fixture = {
                "label": label,
                "recorded_run_id": run_id,
                "recorded_created_at": row.created_at.isoformat(),
                "row": {
                    key: getattr(row, key)
                    for key in ("verdict", "requests", "error_rate", "rps", "p95_ms", "p99_ms", "avg_ms", "goal")
                },
                "report": _trim(json.loads(row.report_json)),
            }
            OUT.joinpath("runs", f"{label}.json").write_text(
                _mask(json.dumps(fixture, separators=(",", ":"))) + "\n", encoding="utf-8"
            )
            print(label, fixture["row"])
    print("Wrote", OUT)


if __name__ == "__main__":
    main()
