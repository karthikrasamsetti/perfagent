"""AI evaluation with parameters (security plan, batch 6): script and think-time checks,
cost/time/tokens, the AI judge, model comparison and score drops."""

from __future__ import annotations

import json

import pytest

from perfagent.config import Settings
from perfagent.contracts.load_model import LoadModel
from perfagent.evaluation import compare, history
from perfagent.evaluation import run as eval_run
from perfagent.evaluation.judge import CRITERIA, JudgeScores, judge_plan
from perfagent.evaluation.metering import Meter
from perfagent.evaluation.plan_set import _check_script, _check_think_time, load_cases, rules_planner, run_set
from perfagent.usage import Usage


def _case(case_id: str):
    return next(case for case in load_cases() if case.id == case_id)


class PlanFake:
    """Answers the planner with the rules plan and the judge with fixed scores."""

    name = provider = "fake"
    model = "gpt-4o"

    def __init__(self, request=None, points=2):
        self.request = request
        self.points = points
        self.calls = 0
        self.last_usage = Usage()

    def structured(self, *, response_model, system, user):
        self.calls += 1
        self.last_usage = Usage(prompt_tokens=1000, completion_tokens=500, model="gpt-4o", provider="openai")
        if response_model is JudgeScores:
            return JudgeScores(
                scores=[{"criterion": key, "points": self.points, "reason": "ok"} for key in CRITERIA][:3]
            )
        assert response_model is LoadModel
        return rules_planner(self.request)


# ---- fixed checks ----------------------------------------------------------------------


def test_every_plan_case_now_checks_its_script():
    result = run_set(rules_planner, [_case("ecommerce-checkout")])
    script = [c for c in result.cases[0].checks if c.name == "script_valid"]
    assert script and script[0].passed


def test_a_script_that_cannot_be_written_fails(monkeypatch):
    import perfagent.generator as generator

    monkeypatch.setattr(generator, "render", lambda *_: (_ for _ in ()).throw(ValueError("bad stage")))
    check = _check_script(rules_planner(_case("ecommerce-checkout").request))
    assert not check.passed and "bad stage" in check.detail


def test_think_time_must_be_realistic():
    model = rules_planner(_case("ecommerce-checkout").request)
    model.scenarios[0].think_time.min_seconds = 0.0
    model.scenarios[0].think_time.max_seconds = 0.1
    check = _check_think_time(model)
    assert not check.passed and "outside 0.5–30s" in check.detail
    model.scenarios[0].think_time.min_seconds, model.scenarios[0].think_time.max_seconds = 1, 120
    assert not _check_think_time(model).passed


def test_rules_planner_still_scores_full_marks():
    assert run_set(rules_planner).score == 1.0


# ---- cost, time and tokens ---------------------------------------------------------------


def test_meter_adds_up_tokens_cost_and_time():
    fake = PlanFake(_case("ecommerce-checkout").request)
    meter = Meter(fake)
    meter.structured(response_model=LoadModel, system="s", user="u")
    meter.structured(response_model=LoadModel, system="s", user="u")
    snap = meter.snapshot()
    assert snap["calls"] == 2 and snap["tokens"] == 3000
    assert snap["cost_usd"] == pytest.approx(2 * (1000 * 2.5 + 500 * 10) / 1_000_000)
    assert meter.name == "fake"  # other attributes pass through


def test_unpriced_models_are_counted_not_guessed():
    class Unknown(PlanFake):
        def structured(self, **kw):
            self.last_usage = Usage(prompt_tokens=10, model="mystery/model", provider="openrouter")
            return None

    meter = Meter(Unknown())
    meter.structured(response_model=LoadModel, system="s", user="u")
    assert meter.snapshot()["unpriced_calls"] == 1 and meter.snapshot()["cost_usd"] == 0


def test_evaluate_with_reports_usage_per_case():
    case = _case("ecommerce-checkout")
    data = compare.evaluate_with("plan", PlanFake(case.request), [case])
    assert data["score"] == 1.0
    assert data["usage"]["calls"] >= 1 and data["usage"]["seconds_per_case"] >= 0
    assert data["usage"]["cost_per_case_usd"] > 0


# ---- the judge ---------------------------------------------------------------------------


def test_the_judge_uses_a_fixed_guide_and_missing_criteria_score_zero():
    case = _case("ecommerce-checkout")
    judge = PlanFake(points=2)
    scored = judge_plan(judge, rules_planner(case.request), case.request.goal)
    assert scored["max"] == 2 * len(CRITERIA)
    assert scored["points"] == 6  # three of four criteria answered
    assert scored["criteria"][-1]["reason"] == "not scored by the judge"


def test_judge_scores_are_added_to_a_plan_run():
    case = _case("ecommerce-checkout")
    data = compare.evaluate_with("plan", PlanFake(case.request), [case], judge=PlanFake(points=1))
    assert data["judge"]["score"] == 0.375
    assert data["judge"]["usage"]["calls"] == 1


# ---- model comparison --------------------------------------------------------------------


def test_configured_models_lists_each_job_model_and_fallback_once():
    settings = Settings(
        _env_file=None,
        perfagent_ai_model="openai:gpt-4o",
        perfagent_ai_models={"reports": "anthropic:claude-sonnet-4-5"},
        perfagent_ai_fallbacks={"default": "ollama:llama3.1"},
    )
    assert compare.configured_models(settings) == ["openai:gpt-4o", "ollama:llama3.1", "anthropic:claude-sonnet-4-5"]


def test_compare_runs_each_model_and_reports_refused_ones(monkeypatch):
    case = _case("ecommerce-checkout")
    built = []

    def fake_provider(model, settings):
        if model.startswith("openai"):
            raise compare.AIConfigError("refused under local AI only")
        built.append(model)
        return PlanFake(case.request)

    monkeypatch.setattr(compare, "provider_for", fake_provider)
    rows = compare.compare_models("plan", ["ollama:a", "openai:gpt-4o"], Settings(_env_file=None), [case])
    assert built == ["ollama:a"]
    assert rows[0]["result"]["score"] == 1.0
    assert "local AI only" in rows[1]["error"]
    table = compare.format_comparison("plan", rows)
    assert "ollama:a" in table and "100%" in table and "refused" in table


def test_command_line_compares_models_and_saves_each(tmp_path, monkeypatch, capsys):
    case = _case("ecommerce-checkout")
    path = tmp_path / "evaluations.jsonl"
    monkeypatch.setattr(history, "history_path", lambda: path)
    monkeypatch.setattr(compare, "provider_for", lambda model, settings: PlanFake(case.request))
    code = eval_run.main(
        [
            "--models",
            "ollama:a,ollama:b",
            "--case",
            "ecommerce-checkout",
            "--judge",
            "--judge-model",
            "ollama:j",
            "--save",
        ]
    )
    assert code == 0
    out = capsys.readouterr().out
    assert "ollama:a" in out and "ollama:b" in out
    entries = history.load_history(path=path)
    assert [e["model"] for e in entries] == ["ollama:a", "ollama:b"]
    assert entries[0]["usage"]["calls"] >= 1 and entries[0]["judge_score"] == 0.75


def test_judge_only_scores_plans(capsys):
    assert eval_run.main(["--set", "describe", "--judge"]) == 2
    assert "plans only" in capsys.readouterr().err


# ---- history and drops ---------------------------------------------------------------------


def test_a_drop_is_found_per_set_and_model(tmp_path):
    path = tmp_path / "evaluations.jsonl"
    for model, score, judge in [
        ("m1", 0.9, {"score": 0.8}),
        ("m2", 0.7, None),
        ("m1", 0.8, {"score": 0.8}),
        ("m2", 0.72, None),
    ]:
        history.save_result("plan", "ai", {"score": score, "cases": [], "judge": judge}, path=path, model=model)
    drops = history.score_drops(history.load_history(path=path))
    assert [(d["model"], d["measure"], d["before"], d["now"]) for d in drops] == [("m1", "score", 0.9, 0.8)]
    latest = history.latest_by_model(history.load_history(path=path))
    assert [(row["model"], row["score"]) for row in latest] == [("m1", 0.8), ("m2", 0.72)]


def test_the_quality_route_returns_models_and_drops(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from perfagent.api.app import app

    path = tmp_path / "evaluations.jsonl"
    monkeypatch.setattr(history, "history_path", lambda: path)
    history.save_result("plan", "ai", {"score": 0.9, "cases": []}, path=path, model="m1")
    history.save_result("plan", "ai", {"score": 0.6, "cases": [], "usage": {"calls": 1}}, path=path, model="m1")
    body = TestClient(app).get("/api/ai-quality").json()
    assert body["models"][0]["model"] == "m1" and body["models"][0]["usage"] == {"calls": 1}
    assert body["drops"][0]["title"] == "Plan quality" and body["drops"][0]["now"] == 0.6
    assert json.dumps(body)  # serialisable
