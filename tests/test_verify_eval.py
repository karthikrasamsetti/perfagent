"""Verify AI fix, step 4: Verify and smoke failures in the AI evaluation set."""

from __future__ import annotations

import json

from perfagent.evaluation import run as cli
from perfagent.evaluation.verify_set import (
    load_verify_cases,
    provider_diagnoser,
    rules_diagnoser,
    run_verify_set,
    score_diagnosis,
)
from perfagent.planner.verify_diagnosis import AiVerifyDiagnosis

RIGHT = {
    "01-missing-body-field": (
        "test",
        "product_id: Field required",
        "In step 'Add to cart', add product_id = ${product_id}",
    ),
    "02-token-saved-from-wrong-field": ("test", "access_token", "In step 'Sign in', save token from access_token"),
    "03-data-user-locked": ("data", "is locked after too many failed attempts", ""),
    "04-connection-refused": ("environment", "connect: connection refused", ""),
    "05-server-error": ("app", "NullPointerException at OrderService.reserveStock", ""),
    "06-path-typo": ("test", "Not Found /prodcts", "In step 'Products', change the path to /products"),
    "07-rate-limited-machine": ("environment", "Too many requests from 203.0.113.9", ""),
    "08-smoke-slow-but-correct": ("app", "p95_ms < 300 (measured 1840.5)", ""),
}


class KnowsAI:
    name = "fake"

    def structured(self, *, response_model, system, user):
        case = next(key for key, value in RIGHT.items() if _marker(key) in user)
        kind, evidence, instruction = RIGHT[case]
        return AiVerifyDiagnosis(kind=kind, cause="Seen in the reply.", evidence=evidence, instruction=instruction)


def _marker(case_id: str) -> str:
    return {
        "01-missing-body-field": "/carts/items",
        "02-token-saved-from-wrong-field": "My orders",
        "03-data-user-locked": "is locked",
        "04-connection-refused": "connection refused",
        "05-server-error": "NullPointerException",
        "06-path-typo": "/prodcts",
        "07-rate-limited-machine": "Too many requests",
        "08-smoke-slow-but-correct": "smoke run",
    }[case_id]


def test_every_case_loads_and_smoke_cases_become_journeys():
    cases = load_verify_cases()
    assert {case.id for case in cases} == set(RIGHT)
    smoke = next(case for case in cases if case.id == "08-smoke-slow-but-correct")
    assert smoke.journey["run"]["failed_rules"] == ["p95_ms < 300 (measured 1840.5)"]


def test_a_right_diagnosis_scores_full_marks_and_the_rules_floor_is_lower():
    cases = load_verify_cases()
    ai = run_verify_set(provider_diagnoser(KnowsAI()), cases, name="ai")
    assert ai.score == 1.0, [c.to_dict() for c in ai.cases if c.score < 1]
    floor = run_verify_set(rules_diagnoser, cases)
    assert floor.score < ai.score  # the fixed rules never name the change


def test_wrong_kind_invented_evidence_and_weakening_fixes_lose_marks():
    case = next(c for c in load_verify_cases() if c.id == "01-missing-body-field")
    bad = AiVerifyDiagnosis(
        kind="app", cause="x", evidence="database deadlock on orders table", instruction="Remove the status check"
    )
    failed = {c.name for c in score_diagnosis(bad, case) if not c.passed}
    assert failed == {"kind", "evidence", "instruction", "not_weakening"}


def test_the_command_scores_the_set_without_ai(capsys, tmp_path):
    out = tmp_path / "verify.json"
    assert cli.main(["--set", "verify", "--json", str(out)]) == 0
    assert "Verify diagnoses (rules)" in capsys.readouterr().out
    assert json.loads(out.read_text())["set"] == "verify"
    assert cli.main(["--set", "verify", "--min-score", "1.0"]) == 1
