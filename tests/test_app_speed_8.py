"""Speed of our own app (security plan, batch 8): request timing, stored run summaries,
faster report reading and the indexes the lists rely on."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient
from sqlalchemy import inspect

from perfagent import fastjson
from perfagent.api import timing
from perfagent.api.app import app
from perfagent.db import PlanRow, RunResultRow, get_session
from perfagent.db import models as dbmodels
from perfagent.db.models import run_summary


def _report(**execution) -> str:
    status = execution.pop("status", "finished")
    return json.dumps({"status": status, "execution": execution})


def test_every_api_response_says_how_long_it_took_and_how_many_queries_it_made():
    timing.reset()
    client = TestClient(app)
    response = client.get("/api/projects")
    header = response.headers["server-timing"]
    assert header.startswith("app;dur=") and 'queries"' in header
    rows = client.get("/api/timings").json()["routes"]
    projects = next(row for row in rows if row["route"] == "/api/projects")
    assert projects["count"] == 1 and projects["avg_queries"] >= 1


def test_timings_keep_route_templates_not_ids():
    timing.reset()
    client = TestClient(app)
    client.get("/api/runs/secret-run-id/guardrails")
    routes = {row["route"] for row in client.get("/api/timings").json()["routes"]}
    assert "/api/runs/{run_id}/guardrails" in routes
    assert not any("secret-run-id" in route for route in routes)


def test_slow_requests_are_logged(monkeypatch):
    logged = []
    monkeypatch.setattr(timing, "_slow_ms", lambda: 0)
    monkeypatch.setattr(timing._log, "warning", lambda event, **kw: logged.append((event, kw)))
    TestClient(app).get("/api/projects")
    assert logged and logged[0][0] == "request.slow" and logged[0][1]["route"] == "/api/projects"


def test_saved_runs_keep_summary_columns_in_step_with_their_report():
    with get_session() as s:
        s.add(PlanRow(id="plan-s8", target_base_url="https://x.test", goal="g", load_model_json="{}"))
        row = RunResultRow(
            id="run-s8",
            plan_id="plan-s8",
            report_json=_report(mode="smoke", release_label=" 1.2 ", environment="staging"),
        )
        s.add(row)
        s.commit()
        assert (row.run_mode, row.release_label, row.environment, row.run_status) == (
            "smoke",
            "1.2",
            "staging",
            "finished",
        )
        row.report_json = _report(status="stopped", sample=True)
        s.commit()
        s.refresh(row)
        assert (row.run_status, row.run_mode, row.is_sample, row.release_label) == ("stopped", "full", True, "")


def test_summaries_tolerate_odd_reports():
    assert run_summary("")["run_status"] == "finished"
    assert run_summary("not json")["run_mode"] == "full"
    assert run_summary("[]")["environment"] == ""


def test_rule_suggestions_use_only_full_finished_real_runs():
    from perfagent.analyzer.rule_history import history_rows

    with get_session() as s:
        for index, report in enumerate(
            [_report(), _report(mode="smoke"), _report(status="stopped"), _report(sample=True), _report()]
        ):
            s.add(RunResultRow(id=f"r{index}", plan_id="plan-r8", p95_ms=100 + index, report_json=report))
        s.commit()
        assert sorted(row["p95_ms"] for row in history_rows(s, "plan-r8")) == [100, 104]


def test_the_run_list_reads_status_and_labels_from_the_summary():
    with get_session() as s:
        s.add(
            RunResultRow(
                id="run-l8",
                plan_id="plan-l8",
                report_json=_report(mode="smoke", release_label="2.0", environment="prod"),
            )
        )
        s.commit()
    run = next(r for r in TestClient(app).get("/api/runs").json()["runs"] if r["run_id"] == "run-l8")
    assert (run["mode"], run["release_label"], run["environment"], run["status"]) == (
        "smoke",
        "2.0",
        "prod",
        "finished",
    )


def test_fast_json_reads_what_the_standard_library_wrote():
    assert fastjson.loads('{"a": [1, 2.5, "x"]}') == {"a": [1, 2.5, "x"]}
    nan = fastjson.loads('{"v": NaN}')["v"]
    assert nan != nan  # NaN still reads, through the fallback
    assert fastjson.loads(str(2**70)) == 2**70


def test_the_lists_have_their_indexes():
    indexes = {index["name"] for index in inspect(dbmodels.get_engine()).get_indexes("run_results")}
    assert {"ix_run_results_org_created", "ix_run_results_org_plan_created"} <= indexes
    trace_indexes = {index["name"] for index in inspect(dbmodels.get_engine()).get_indexes("traces")}
    assert {"ix_traces_run_id", "ix_traces_plan_id", "ix_traces_project_id"} <= trace_indexes


def test_a_database_stamped_at_the_first_speed_migration_still_gets_the_run_summaries(tmp_path):
    """An early 0023 added only the trace indexes; 0024 must still add the columns."""
    import sqlalchemy as sa
    from alembic import command

    from perfagent.db.connection import build_engine
    from perfagent.db.migrate import alembic_config, current_revision, head_revision, prepare_database

    engine = build_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with engine.connect() as conn:
        command.upgrade(alembic_config(conn), "0023_speed_indexes")
        conn.commit()
    with engine.begin() as conn:
        conn.execute(
            sa.text(
                "INSERT INTO run_results (id, org_id, plan_id, target_base_url, verdict, goal, rps, p95_ms,"
                " p99_ms, avg_ms, error_rate, requests, report_json, created_at) VALUES ('r1', 'default', 'p1',"
                " 'http://x', 'pass', '', 1, 1, 1, 1, 0, 1, :report, CURRENT_TIMESTAMP)"
            ),
            {
                "report": json.dumps(
                    {"status": "stopped", "execution": {"release_label": "v2", "environment": "Staging"}}
                )
            },
        )
    prepare_database(engine)
    assert current_revision(engine) == head_revision()
    with engine.connect() as conn:
        row = conn.execute(sa.text("SELECT run_status, release_label, environment FROM run_results")).one()
    assert tuple(row) == ("stopped", "v2", "Staging")
    assert "ix_run_results_org_created" in {index["name"] for index in inspect(engine).get_indexes("run_results")}
    engine.dispose()


def test_evaluation_cases_can_run_side_by_side_and_keep_their_order():
    import threading

    from perfagent.evaluation.plan_set import load_cases, rules_planner, run_set

    threads = set()

    def planner(request):
        threads.add(threading.get_ident())
        return rules_planner(request)

    cases = load_cases()[:4]
    result = run_set(planner, cases, name="rules", workers=4)
    assert [case.case.id for case in result.cases] == [case.id for case in cases]
    assert result.score == 1.0
    assert len(threads) >= 1
