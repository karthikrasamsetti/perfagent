"""AI-3: the Describe accuracy set scores requests found, order, safety and wired values."""

from __future__ import annotations

import json

import pytest

from perfagent.describe.compose import ChosenJourney, ChosenStep
from perfagent.evaluation import run as eval_run
from perfagent.evaluation.describe_set import (
    DescribeCase,
    load_describe_cases,
    provider_chooser,
    request_key,
    rules_chooser,
    run_describe_case,
    run_describe_set,
)

RULES_FLOOR = 0.95  # the word match without AI; raise it when Describe gets better


def test_request_key_blanks_parameters():
    assert request_key("post", "/carts/${cart_id}/items") == request_key("POST", "/carts/{id}/items")


def test_every_case_loads_and_uses_known_expectations():
    cases = load_describe_cases()
    assert len(cases) >= 12
    assert len({case.id for case in cases}) == len(cases)
    assert all(case.endpoints and case.expect for case in cases)


def test_rules_chooser_keeps_its_accuracy():
    result = run_describe_set(rules_chooser, load_describe_cases())
    assert not [case.case.id for case in result.cases if case.error]
    assert result.score >= RULES_FLOOR, result.to_dict()
    # Safety never slips: no case chooses a request it must not send.
    assert result.by_expectation()["never"]["passed"] == result.by_expectation()["never"]["total"]


def test_negated_notes_do_not_choose_purchases():
    case = next(c for c in load_describe_cases() if c.id == "shop-browse-only")
    assert run_describe_case(case, rules_chooser).journey == ["GET /products"]


def test_misses_extras_and_order_are_scored():
    case = DescribeCase.from_dict(
        {
            "id": "t",
            "notes": "people browse products and order",
            "api": "practice-shop",
            "expect": {"requests": ["POST /orders", "GET /products", "GET /search"], "never": ["POST /orders"]},
        }
    )
    result = run_describe_case(case, rules_chooser)
    failed = {check.name for check in result.checks if not check.passed}
    assert {"found:GET /search", "order", "never", "no_extra"} <= failed
    assert 0 < result.score < 1


def test_vague_notes_must_ask_not_guess():
    case = DescribeCase.from_dict(
        {"id": "t", "notes": "people browse products", "api": "practice-shop", "expect": {"asks": True}}
    )
    assert run_describe_case(case, rules_chooser).score == 0


def test_ai_chooser_is_scored_through_the_same_guards():
    case = next(c for c in load_describe_cases() if c.id == "shop-sale")
    index = {(ep.method, ep.path): i for i, ep in enumerate(case.endpoints)}

    class FakeAI:
        def structured(self, *, response_model, system, user):
            picks = [("GET", "/products"), ("POST", "/carts/{cart_id}/items"), ("POST", "/orders")]
            picks.append(("POST", "/practice/reset"))  # unsafe: compose drops it
            return ChosenJourney(steps=[ChosenStep(index=index[p], why="sale") for p in picks])

    result = run_describe_case(case, provider_chooser(FakeAI()))
    assert result.chosen_by == "ai"
    assert result.score == 1, result.to_dict()


def test_a_crashing_chooser_scores_zero_instead_of_stopping_the_set():
    case = load_describe_cases()[0]

    def broken(endpoints, notes):
        raise RuntimeError("down")

    result = run_describe_case(case, broken)
    assert result.score == 0 and "down" in result.error


def test_unknown_expectations_and_missing_api_are_rejected():
    with pytest.raises(ValueError, match="unknown expectations"):
        DescribeCase.from_dict({"id": "x", "api": "practice-shop", "expect": {"oops": 1}})
    with pytest.raises(ValueError, match="practice-shop"):
        DescribeCase.from_dict({"id": "x", "expect": {}})


def test_command_line_scores_the_describe_set(capsys, tmp_path):
    out = tmp_path / "describe.json"
    assert eval_run.main(["--set", "describe", "--json", str(out)]) == 0
    assert "Describe (rules)" in capsys.readouterr().out
    data = json.loads(out.read_text())
    assert data["set"] == "describe" and data["score"] >= RULES_FLOOR and data["found_rate"] > 0.9
    assert eval_run.main(["--set", "describe", "--case", "shop-sale", "--min-score", "1.0"]) == 0
    assert eval_run.main(["--set", "describe", "--case", "nope"]) == 2
