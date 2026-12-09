"""FEAT-4: pass rules suggested from a test's own earlier full runs."""

from __future__ import annotations

import json

from perfagent.analyzer.rule_history import nice_ceiling, suggest_rules, usable
from perfagent.db import get_session
from perfagent.db.models import RunResultRow
from tests.test_run_reliability import setup  # noqa: F401 - pytest fixture


def runs(*p95s, errors=0.0):
    return [{"p95_ms": p, "p99_ms": p * 1.5, "error_rate": errors} for p in p95s]


def test_readable_limits():
    assert [nice_ceiling(v) for v in (62.4, 312, 1.3, 0.0075, 9.9, 0)] == [70, 400, 1.5, 0.008, 10, 0]


def test_too_few_runs_say_how_many_are_needed():
    result = suggest_rules(runs(40, 50), [])
    assert result["suggestions"] == [] and "after 3 full runs" in result["message"] and "it has 2" in result["message"]


def test_latency_limits_leave_headroom_over_the_slowest_run():
    result = suggest_rules(runs(41, 52, 47), [{"metric": "p95_ms", "op": "<", "value": 500}])
    p95 = next(s for s in result["suggestions"] if s["metric"] == "p95_ms")
    assert p95["value"] == 70 and p95["op"] == "<" and p95["current"] == 500
    assert "from 41 to 52 ms" in p95["why"] and "35% headroom" in p95["why"]
    assert {s["metric"] for s in result["suggestions"]} == {"p95_ms", "p99_ms", "error_rate"}


def test_error_rate_limits():
    clean = suggest_rules(runs(40, 40, 40, errors=0.001), [])
    assert next(s for s in clean["suggestions"] if s["metric"] == "error_rate")["value"] == 0.01
    noisy = suggest_rules(runs(40, 40, 40, errors=0.03), [])
    rule = next(s for s in noisy["suggestions"] if s["metric"] == "error_rate")
    assert rule["value"] == 0.05 and "worth fixing first" in rule["why"]


def test_scoped_rules_are_not_treated_as_the_current_whole_test_rule():
    result = suggest_rules(runs(40, 40, 40), [{"metric": "p95_ms", "op": "<", "value": 90, "step": "Login"}])
    assert next(s for s in result["suggestions"] if s["metric"] == "p95_ms")["current"] is None


def test_only_finished_full_runs_count():
    assert usable({"status": "finished", "execution": {"mode": "full"}})
    assert not usable({"status": "stopped", "execution": {"mode": "full"}})
    assert not usable({"status": "finished", "execution": {"mode": "smoke"}})
    assert not usable({"status": "finished", "execution": {"mode": "full", "sample": True}})


def test_route_suggests_from_saved_runs(setup):
    client, _, _, _, _ = setup
    with get_session() as session:
        for index, p95 in enumerate((41, 52, 47, 900)):
            mode = "smoke" if p95 == 900 else "full"
            session.add(
                RunResultRow(
                    id=f"hist{index}",
                    plan_id="plan",
                    verdict="pass",
                    p95_ms=p95,
                    p99_ms=p95 + 10,
                    error_rate=0.0,
                    report_json=json.dumps({"status": "finished", "execution": {"mode": mode}}),
                )
            )
        session.commit()
    response = client.get("/api/plans/plan/rule-suggestions")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["runs"] == 3
    assert next(s for s in body["suggestions"] if s["metric"] == "p95_ms")["value"] == 70
    assert client.get("/api/plans/missing/rule-suggestions").status_code == 404
