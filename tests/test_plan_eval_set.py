"""The plan-quality evaluation set (roadmap phase F): cases, scorer and CLI.

No real LLM is called: the AI path uses a fake provider, and the CLI's AI mode is
checked with a provider factory that reports no configuration.
"""

from __future__ import annotations

import json

import pytest

from perfagent.contracts.load_model import Assertion, Extract, LoadModel
from perfagent.evaluation import run as cli
from perfagent.evaluation.plan_set import (
    KNOWN_EXPECTATIONS,
    EvalCase,
    load_cases,
    provider_planner,
    rules_planner,
    run_set,
    score_plan,
)

# The rules planner scores about 0.78 today. Keep the floor below that so small,
# intended changes do not break the build, but a real regression does.
RULES_MIN_SCORE = 0.65


def _case(case_id):
    return next(case for case in load_cases() if case.id == case_id)


def test_the_set_is_realistic_and_diverse():
    cases = load_cases()
    assert len(cases) >= 10
    assert len({case.id for case in cases}) == len(cases)
    assert len({case.domain for case in cases}) >= 8
    for case in cases:
        assert case.expect and set(case.expect) <= set(KNOWN_EXPECTATIONS)
        assert case.description
    # Both the shapes and the ways of asking for load are covered.
    assert {case.request.profile_type.value for case in cases} >= {"ramp", "spike", "soak", "stress"}
    assert any(case.request.target_request_rate for case in cases)
    assert any(case.request.target_iteration_rate for case in cases)
    assert any(case.request.stages for case in cases)
    assert any(case.request.executor_options for case in cases)
    assert any(case.expect.get("captures") for case in cases)


def test_rules_planner_meets_the_minimum_score():
    result = run_set(rules_planner, name="rules")
    assert result.score >= RULES_MIN_SCORE, result.to_dict()
    assert not any(case.error for case in result.cases)
    rows = result.by_expectation()
    # Code owns these, so the rules planner must always get them right.
    for name in ("grounding", "profile", "think_time", "weights_sum", "pass_rules", "unique_step_names"):
        assert rows[name]["passed"] == rows[name]["total"], (name, rows[name])


def test_rules_planner_fills_captures_and_marks_its_guesses():
    """With no response evidence the rules planner still finds where each value comes from,
    but marks the guesses so Review asks the tester to confirm them."""
    result = run_set(rules_planner, [_case("banking-login-balance")])
    assert all(c.passed for c in result.cases[0].checks), [c for c in result.cases[0].checks if not c.passed]
    model = rules_planner(_case("banking-login-balance").request)
    guessed = {e.var for st in model.scenarios[0].steps for e in st.extract if e.inferred}
    assert guessed == {"token", "account_id"}


def test_rules_planner_scores_every_case():
    result = run_set(rules_planner)
    assert [c.case.id for c in result.cases if c.error or any(not k.passed for k in c.checks)] == []


def _good_banking_plan(request) -> LoadModel:
    model = rules_planner(request)
    login, accounts, balance = model.scenarios[0].steps
    check = [Assertion(kind="json_path", op="exists", path="id")]
    login.extract = [Extract(var="token", source="json", path="token")]
    login.assertions = check
    accounts.extract = [Extract(var="account_id", source="json", path="[0].id")]
    accounts.assertions = check
    balance.assertions = check
    model.headers = {"Authorization": "Bearer ${token}"}
    return model


def test_a_plan_that_captures_values_scores_full_marks():
    case = _case("banking-login-balance")
    checks = score_plan(_good_banking_plan(case.request), case)
    assert all(check.passed for check in checks), [c for c in checks if not c.passed]


def test_capture_after_use_is_not_resolved():
    case = _case("banking-login-balance")
    model = _good_banking_plan(case.request)
    steps = model.scenarios[0].steps
    steps[2].extract, steps[1].extract = steps[1].extract, []  # captured in the step that uses it
    names = {c.name: c for c in score_plan(model, case)}
    assert not names["captures:account_id"].passed
    assert "captured in step 3" in names["captures:account_id"].detail


def test_every_journey_that_uses_a_value_must_capture_it():
    """k6 journeys do not share variables: one journey capturing it is not enough."""
    case = _case("banking-login-balance")
    model = _good_banking_plan(case.request)
    second = model.scenarios[0].model_copy(deep=True)
    second.name = "Balance only"
    for step in second.steps:
        step.extract = []
    first = model.scenarios[0].model_copy(update={"weight": 0.5})
    second.weight = 0.5
    model.scenarios = [first, second]
    names = {c.name: c for c in score_plan(model, case)}
    assert not names["captures:account_id"].passed
    assert "Balance only" in names["captures:account_id"].detail
    assert "never captured in that journey" in names["captures:account_id"].detail


def test_profile_checks_request_rate_versus_journey_rate():
    case = _case("media-catalog-rate")
    model = rules_planner(case.request)
    assert {c.name: c for c in score_plan(model, case)}["profile"].passed
    model.load_profile.target_request_rate = None  # 50 journeys/s = 150 requests/s
    profile = {c.name: c for c in score_plan(model, case)}["profile"]
    assert not profile.passed and "HTTP request rate" in profile.detail

    iot = _case("iot-telemetry-ingest")
    model = rules_planner(iot.request)
    assert model.load_profile.target_request_rate is None
    assert {c.name: c for c in score_plan(model, iot)}["profile"].passed
    model.load_profile.target_request_rate = iot.request.target_iteration_rate
    assert not {c.name: c for c in score_plan(model, iot)}["profile"].passed


def test_scorer_catches_invented_requests_and_wrong_load():
    case = _case("public-api-smoke")
    model = rules_planner(case.request)
    model.scenarios[0].steps[0].path = "/admin"
    model.scenarios[0].think_time.max_seconds = 0
    model.scenarios[0].think_time.min_seconds = 0
    model.load_profile.stages[0].target_users = 50
    model.thresholds = []
    failed = {c.name for c in score_plan(model, case) if not c.passed}
    assert {"grounding", "think_time", "profile", "pass_rules"} <= failed


def test_explicit_checkout_contract_is_preserved_and_weakening_it_fails_evaluation():
    case = _case("checkout-explicit-response")
    plan = rules_planner(case.request)
    assert all(check.passed for check in score_plan(plan, case))
    plan.scenarios[0].steps[0].assertions.pop()
    plan.thresholds[1].value = 0.05
    grounding = next(check for check in score_plan(plan, case) if check.name == "grounding")
    assert not grounding.passed
    assert "requested_assertions" in grounding.detail and "requested_thresholds" in grounding.detail


class FakeProvider:
    """Returns a preset LoadModel, as the guarded provider would after validation."""

    name = "fake"

    def __init__(self, plan_for):
        self.plan_for = plan_for

    def structured(self, *, response_model, system, user):
        assert response_model is LoadModel
        return self.plan_for()


def test_provider_planner_is_scored_and_failures_do_not_crash():
    case = _case("banking-login-balance")
    good = FakeProvider(lambda: _good_banking_plan(case.request))
    result = run_set(provider_planner(good), [case], name="fake")
    assert result.score == 1.0

    other = _case("public-api-smoke")
    wrong = FakeProvider(lambda: rules_planner(case.request))  # covers the wrong requests
    failed = run_set(provider_planner(wrong), [other], name="fake")
    assert failed.score == 0.0 and failed.cases[0].error
    assert failed.to_dict()["cases_failed"] == 1


def test_unknown_expectation_is_rejected():
    with pytest.raises(ValueError, match="unknown expectations"):
        EvalCase.from_dict(
            {
                "id": "x",
                "request": {"target_base_url": "http://a.test", "endpoints": [{"path": "/"}]},
                "expect": {"made_up": True},
            }
        )


def test_cli_prints_a_table_and_writes_json(tmp_path, capsys):
    out = tmp_path / "result.json"
    code = cli.main(["--case", "public-api-smoke", "--case", "ecommerce-checkout", "--json", str(out)])
    assert code == 0
    text = capsys.readouterr().out
    assert "public-api-smoke" in text and "Overall score" in text
    data = json.loads(out.read_text())
    assert data["planner"] == "rules" and data["cases_total"] == 2
    assert set(data) >= {"score", "cases_perfect", "cases_failed", "by_expectation", "cases"}
    assert set(data["cases"][0]) >= {"id", "domain", "score", "passed", "total", "error", "checks"}


def test_cli_min_score_and_unknown_case(capsys):
    assert cli.main(["--case", "banking-login-balance", "--min-score", "0.99"]) == 0  # rules now score it fully
    assert cli.main(["--case", "banking-login-balance", "--min-score", "1.01"]) == 1
    assert cli.main(["--case", "nope"]) == 2
    assert "Unknown case id" in capsys.readouterr().err


def test_cli_ai_without_provider_explains_and_exits(monkeypatch, capsys):
    import perfagent.providers as providers

    def no_provider(*_args, **_kwargs):
        raise ValueError("OPENAI_API_KEY is not set (see .env).")

    monkeypatch.setattr(providers, "build_provider", no_provider)
    assert cli.main(["--planner", "ai"]) == 2
    assert "No AI provider is configured" in capsys.readouterr().err


def test_cli_rejects_a_missing_or_empty_case_folder(tmp_path, capsys):
    assert cli.main(["--cases", str(tmp_path / "nope")]) == 2
    assert "Case folder not found" in capsys.readouterr().err
    assert cli.main(["--cases", str(tmp_path), "--min-score", "0"]) == 2
    assert "No evaluation cases" in capsys.readouterr().err
    with pytest.raises(FileNotFoundError):
        load_cases(tmp_path / "nope")
