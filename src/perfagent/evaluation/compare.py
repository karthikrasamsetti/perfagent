"""Run an evaluation set on one or more AI models and compare score, cost and speed.

    python -m perfagent.evaluation.run --models all --save           # every configured model
    python -m perfagent.evaluation.run --models openai:gpt-4o,ollama:llama3.1 --judge

Each model gets the same cases through the same guardrails. Cost, tokens and time come
from ``Meter``. With ``--judge`` one fixed judge model (the review job's model, or
``--judge-model``) scores every plan, so models are judged by the same reader.
"""

from __future__ import annotations

from perfagent.config import Settings
from perfagent.evaluation.metering import Meter
from perfagent.providers.factory import JOBS, AIConfigError, local_only_problem, make_adapter, models_for


def configured_models(settings: Settings) -> list[str]:
    """Every model set for a job or as a fallback, in a stable order."""
    seen: list[str] = []
    for job in JOBS:
        for text in models_for(job, settings):
            if text not in seen:
                seen.append(text)
    return seen


def provider_for(model: str, settings: Settings):
    """A guarded provider for exactly one model (no fallback), honouring local AI only."""
    from perfagent.guardrails import GuardedProvider

    problem = local_only_problem(model, settings)
    if problem:
        raise AIConfigError(problem)
    return GuardedProvider(make_adapter(model, settings))


def evaluate_with(eval_set: str, provider, cases=None, *, judge=None, workers: int = 1) -> dict:
    """Score one set with one provider; adds ``usage`` and, for plans, the judge's score."""
    meter = Meter(provider)
    if eval_set == "plan":
        from perfagent.evaluation.plan_set import load_cases, provider_planner, run_set

        result = run_set(
            provider_planner(meter), cases if cases is not None else load_cases(), name="ai", workers=workers
        )
        data = result.to_dict()
        if judge is not None:
            data["judge"] = judge_set(judge, result)
    elif eval_set == "describe":
        from perfagent.evaluation.describe_set import load_describe_cases, provider_chooser, run_describe_set

        chosen = cases if cases is not None else load_describe_cases()
        data = run_describe_set(provider_chooser(meter), chosen, name="ai").to_dict()
    elif eval_set == "report":
        from perfagent.evaluation.report_set import load_report_cases, provider_writer, run_report_set

        chosen = cases if cases is not None else load_report_cases()
        data = run_report_set(provider_writer(meter), chosen, name="ai").to_dict()
    elif eval_set == "verify":
        from perfagent.evaluation.verify_set import load_verify_cases, provider_diagnoser, run_verify_set

        chosen = cases if cases is not None else load_verify_cases()
        data = run_verify_set(provider_diagnoser(meter), chosen, name="ai").to_dict()
    else:
        raise ValueError(f"Unknown evaluation set {eval_set!r}")
    usage = meter.snapshot()
    count = max(len(data.get("cases", [])), 1)
    usage["seconds_per_case"] = round(usage["seconds"] / count, 2)
    usage["cost_per_case_usd"] = round(usage["cost_usd"] / count, 6)
    data["usage"] = usage
    return data


def judge_set(judge_provider, result) -> dict:
    """The judge's mean score over the plans that were drafted, and each case's criteria."""
    from perfagent.evaluation.judge import judge_plan

    meter = Meter(judge_provider)
    cases = []
    for case in result.cases:
        if case.model is None:
            continue
        try:
            scored = judge_plan(meter, case.model, case.case.request.goal or case.case.description)
        except Exception as exc:  # noqa: BLE001 - a judge failure is reported, not fatal
            from perfagent.guardrails import safe_error

            cases.append({"id": case.case.id, "error": safe_error(exc)})
            continue
        cases.append({"id": case.case.id, **scored})
    scored_cases = [item for item in cases if "score" in item]
    return {
        "score": round(sum(item["score"] for item in scored_cases) / len(scored_cases), 3) if scored_cases else None,
        "cases": cases,
        "usage": meter.snapshot(),
    }


def compare_models(
    eval_set: str, models: list[str], settings: Settings, cases=None, *, judge=None, workers: int = 1
) -> list[dict]:
    """One row per model: score, judge score, cost, tokens and time; failures are rows too."""
    rows = []
    for model in models:
        try:
            provider = provider_for(model, settings)
        except (AIConfigError, ValueError) as exc:
            rows.append({"model": model, "error": str(exc)})
            continue
        data = evaluate_with(eval_set, provider, cases, judge=judge, workers=workers)
        rows.append({"model": model, "result": data})
    return rows


def format_comparison(eval_set: str, rows: list[dict]) -> str:
    table = [("Model", "Score", "Judge", "Cost", "Per case", "Tokens", "Seconds/case")]
    for row in rows:
        if row.get("error"):
            table.append((row["model"], "-", "-", "-", "-", "-", row["error"][:80]))
            continue
        data, usage = row["result"], row["result"]["usage"]
        judge = (data.get("judge") or {}).get("score")
        cost = "unknown" if usage["unpriced_calls"] and not usage["cost_usd"] else f"${usage['cost_usd']:.4f}"
        table.append(
            (
                row["model"],
                f"{data['score']:.0%}",
                "-" if judge is None else f"{judge:.0%}",
                cost,
                f"${usage['cost_per_case_usd']:.4f}",
                f"{usage['tokens']:,}",
                f"{usage['seconds_per_case']:.1f}",
            )
        )
    widths = [max(len(line[i]) for line in table) for i in range(len(table[0]))]
    lines = ["  ".join(cell.ljust(widths[i]) for i, cell in enumerate(line)) for line in table]
    lines.insert(1, "  ".join("-" * width for width in widths))
    return f"Evaluation set: {eval_set}\n" + "\n".join(lines)


__all__ = [
    "compare_models",
    "configured_models",
    "evaluate_with",
    "format_comparison",
    "judge_set",
    "provider_for",
]
