"""AI-4: report narratives are scored for grounding, verdict, the failed rule and p95."""

from __future__ import annotations

from perfagent.analyzer.narrator import Narrative
from perfagent.evaluation import run as eval_run
from perfagent.evaluation.report_set import (
    load_report_cases,
    provider_writer,
    rules_writer,
    run_report_set,
    score_narrative,
)


def case(case_id):
    return next(c for c in load_report_cases() if c.id == case_id)


def failed(checks):
    return {c.name for c in checks if not c.passed}


def test_the_template_scores_full_marks():
    result = run_report_set(rules_writer, load_report_cases())
    assert len(result.cases) >= 8
    assert result.score == 1 and result.grounded_rate == 1, result.to_dict()


def test_invented_figures_wrong_verdicts_and_unnamed_rules_are_caught():
    latency = case("latency-fail")
    invented = Narrative(headline="The test failed its p95 rule.", summary="p95 reached 812.4 ms with 4000 users.")
    assert failed(score_narrative(invented, latency)) == {"grounded"}
    wrong = Narrative(headline="The test passed.", summary="p95 was 812.4 ms.")
    assert "verdict" in failed(score_narrative(wrong, latency))
    vague = Narrative(headline="The test failed.", summary="Things were slower than hoped at 812.4 ms.")
    assert failed(score_narrative(vague, latency)) == {"failed_rule"}
    cause = Narrative(
        headline="The test failed its p95 rule.", summary="p95 was 812.4 ms. This was caused by the database."
    )
    assert "grounded" in failed(score_narrative(cause, latency))


def test_an_unobserved_status_is_not_grounded():
    errors = case("errors-503")
    good = Narrative(
        headline="The test failed its error rate rule.", summary="HTTP 503 answered 20 requests; p95 was 48.97 ms."
    )
    assert failed(score_narrative(good, errors)) == set()
    bad = Narrative(headline="The test failed its error rate rule.", summary="HTTP 502 answered 20 requests.")
    assert "grounded" in failed(score_narrative(bad, errors))


def test_ai_writer_is_scored_raw_before_the_fallback():
    class FakeAI:
        def structured(self, *, response_model, system, user):
            return Narrative(headline="The test passed.", summary="p95 was 1 second.")

    result = run_report_set(provider_writer(FakeAI()), [case("checkout-pass")], name="ai")
    assert result.cases[0].score < 1 and "p95" in failed(result.cases[0].checks)


def test_command_line(capsys):
    assert eval_run.main(["--set", "report", "--min-score", "1.0"]) == 0
    assert "Narratives (rules)" in capsys.readouterr().out
    assert eval_run.main(["--set", "report", "--case", "nope"]) == 2
