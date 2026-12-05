"""A smoke run does not judge the written requirements, so it lists none."""

from perfagent.analyzer.requirements import criteria_results

CRITERIA = {"success_criteria": [{"text": "p95 under 500 ms", "links": ["threshold:p95_ms"]}]}


def test_a_smoke_run_lists_no_requirement_outcomes():
    assert criteria_results({**CRITERIA, "mode": "smoke"}, []) == []


def test_a_full_run_still_reports_an_unlinked_requirement():
    assert criteria_results(CRITERIA, [])[0]["result"] == "Not measured"
