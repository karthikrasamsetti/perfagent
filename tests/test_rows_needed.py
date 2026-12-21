"""F5 batch 4: whether a test's data has enough rows, before it runs."""

from __future__ import annotations

import pytest

from perfagent.contracts.load_model import LoadModel
from perfagent.data.rows_needed import journey_iterations, rows_needed
from tests.test_run_reliability import setup  # noqa: F401 - pytest fixture


def plan(*, rows=100, mode="unique", users=4, journeys=1, per_user=False, profile=None, generator=True):
    step = {"name": "Buy", "method": "POST", "path": "/buy", "body": {"email": "${email}"}}
    scenarios = []
    for j in range(journeys):
        steps = [{**step, "name": f"Sign in {j}", "once_per_user": True}] if per_user else []
        scenarios.append({"name": f"Journey {j}", "steps": [*steps, {**step, "name": f"Buy {j}"}]})
    data_file = {"filename": "users.csv", "fields": ["email"], "row_mode": mode, "row_count": rows}
    if generator:
        data_file["generator"] = {
            "rows": rows,
            "columns": [{"name": "email", "kind": "pattern", "pattern": "u{n}@x.test"}],
        }
    return LoadModel.model_validate(
        {
            "target_base_url": "https://shop.example.test",
            "scenarios": scenarios,
            "load_profile": profile or {"stages": [{"duration_seconds": 60, "target_users": users}]},
            "data_file": data_file,
        }
    )


FIXED = {
    "stages": [{"duration_seconds": 60, "target_users": 4}],
    "executor_options": {"executor": "per-vu-iterations", "iterations": 25},
}
ARRIVAL = {"stages": [{"duration_seconds": 100, "target_users": 10}], "arrival_rate": 2}


def test_fixed_iterations_are_exact_and_journeys_take_turns():
    # 4 users x 25 iterations = 100, split over 2 journeys: 50 each (+1 for rounding).
    # Unique rows are dealt out in turn, so 2 journeys need 2 x 51 = 102.
    short = rows_needed(plan(rows=101, journeys=2, profile=FIXED))
    assert short["status"] == "short" and short["needed"] == 102 and short["basis"] == "exact"
    assert short["detail"] == "The test needs 102 rows, each used once; the file has 101."
    assert rows_needed(plan(rows=200, journeys=2, profile=FIXED))["status"] == "ok"


def test_arrival_rate_is_planned_with_a_small_margin():
    iterations, basis = journey_iterations(plan(profile=ARRIVAL))
    assert basis == "planned" and iterations == [pytest.approx(200)]
    verdict = rows_needed(plan(rows=1000, profile=ARRIVAL))
    assert verdict["needed"] == 204 and verdict["status"] == "ok"
    assert rows_needed(plan(rows=210, profile=ARRIVAL))["status"] == "warn"  # under 10% to spare
    assert rows_needed(plan(rows=150, profile=ARRIVAL))["status"] == "short"


def test_looping_users_are_estimated_from_the_last_full_run():
    unknown = rows_needed(plan(rows=10))
    assert unknown["status"] == "ok" and unknown["needed"] is None and "after the first full run" in unknown["detail"]
    estimate = rows_needed(plan(rows=100), last_iterations=500)
    assert estimate["basis"] == "estimate" and estimate["needed"] == 550
    assert estimate["status"] == "warn" and "The test stops if rows run out." in estimate["detail"]


def test_each_extra_machine_adds_two_percent():
    assert rows_needed(plan(rows=1000, profile=FIXED), machines=1)["needed"] == 101
    assert rows_needed(plan(rows=1000, profile=FIXED), machines=3)["needed"] == 106  # 101 x 1.04, rounded up


def test_once_per_user_rows_need_one_per_user():
    unique = rows_needed(plan(rows=3, users=4, per_user=True, mode="unique"))
    assert unique["status"] == "short" and unique["users"] == 4
    assert "Each of 4 users signs in with its own row, but the file has 3." in unique["detail"]
    shared = rows_needed(plan(rows=3, users=4, per_user=True, mode="random"))
    assert shared["status"] == "warn" and "4 users share 3 rows" in shared["detail"]
    assert rows_needed(plan(rows=4, users=4, per_user=True, mode="random"))["status"] == "ok"


def test_random_and_sequential_rows_never_block():
    assert rows_needed(plan(rows=5, mode="random", profile=FIXED)) == {
        "status": "ok",
        "needed": 101,
        "available": 5,
        "users": None,
        "basis": "exact",
        "row_mode": "random",
        "detail": "5 rows, picked at random; repeats are fine.",
    }
    sequential = rows_needed(plan(rows=5, mode="sequential", profile=FIXED))
    assert sequential["status"] == "warn" and "rows start again from the top" in sequential["detail"]


def test_repeating_columns_warn_for_unique_rows():
    verdict = rows_needed(plan(rows=1000, profile=FIXED, generator=False), repeats={"email": 3})
    assert verdict["status"] == "warn" and "Column email repeats 3 times" in verdict["detail"]


def test_a_test_that_reads_no_data_has_no_check():
    model = plan()
    model.scenarios[0].steps[0].body = {"email": "fixed@x.test"}
    assert rows_needed(model) is None


def test_routes_check_preview_and_download_generated_rows(setup):  # noqa: F811
    client, *_ = setup
    spec = {
        "rows": 1000,
        "columns": [
            {"name": "email", "kind": "pattern", "pattern": "u{n:04}+{run}@x.test"},
            {"name": "password", "kind": "env", "env": "PERF_FILL_PASSWORD"},
        ],
    }
    preview = client.post("/api/data/generate", json={"spec": spec, "filename": "users.csv"})
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["fields"] == ["email", "password"] and body["row_count"] == 1000
    assert body["env_columns"] == {"password": "PERF_FILL_PASSWORD"} and len(body["sample_rows"]) == 3
    assert all(row["password"] == "from PERF_FILL_PASSWORD" for row in body["sample_rows"])
    bad = client.post("/api/data/generate", json={"spec": {**spec, "rows": 0}})
    assert bad.status_code == 422 and bad.json()["detail"].startswith("Generated rows: rows:")
    csv = client.post("/api/data/generate.csv", json={"spec": spec, "filename": "users.csv"})
    assert csv.status_code == 200 and csv.headers["content-disposition"] == 'attachment; filename="users.csv"'
    assert csv.text.splitlines()[0] == "email" and len(csv.text.splitlines()) == 1001
    needed = client.post("/api/data/rows-needed", json={"load_model": plan(profile=FIXED, rows=50).model_dump()})
    assert needed.json()["status"] == "short"


def test_readiness_shows_enough_rows_and_a_short_full_run_is_refused(setup):  # noqa: F811
    client, *_ = setup
    short = plan(rows=50, profile=FIXED).model_dump(mode="json")
    generated = client.post("/api/plan/plan/generate", json={"tool": "k6", "load_model": short})
    assert generated.status_code == 200, generated.text
    script_id = generated.json()["script_id"]
    checks = client.get(f"/api/scripts/{script_id}/readiness").json()["checks"]
    [rows] = [check for check in checks if check["key"] == "data_rows"]
    assert rows == {
        "key": "data_rows",
        "name": "Enough rows",
        "ok": False,
        "warn": False,
        "detail": "The test needs 101 rows, each used once; the file has 50.",
    }
    refused = client.post(f"/api/scripts/{script_id}/run", json={})
    assert refused.status_code == 409
    assert refused.json()["detail"].startswith("The test needs 101 rows, each used once; the file has 50. Add rows")
