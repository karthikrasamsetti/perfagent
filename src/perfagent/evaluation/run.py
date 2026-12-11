"""Run the plan-quality evaluation set from the command line.

    python -m perfagent.evaluation.run                    # rules-only planner (no AI)
    python -m perfagent.evaluation.run --planner ai       # the configured AI provider
    python -m perfagent.evaluation.run --json out.json    # also write the full result
    python -m perfagent.evaluation.run --case banking-login-balance --min-score 0.7
    python -m perfagent.evaluation.run --set describe     # Describe accuracy (requests, order, values)
    python -m perfagent.evaluation.run --set describe --planner ai
    python -m perfagent.evaluation.run --set report       # report narratives: grounded, verdict, rules named
    python -m perfagent.evaluation.run --set verify --planner ai  # Verify failures: kind, evidence, the fix
    python -m perfagent.evaluation.run --models all --save            # compare every configured model
    python -m perfagent.evaluation.run --models openai:gpt-4o --judge # plus the AI judge's score

With ``--models`` or ``--judge`` each run also reports its cost, tokens and time per case,
and ``--save`` keeps them with the model name, so the AI quality screen can compare
models and show when a score drops.

The AI planner goes through ``build_provider`` (guardrails and redaction included).
When no provider is configured, the command explains that and exits with code 2.
Exit code 1 means the overall score is below ``--min-score``.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from perfagent.evaluation.plan_set import (
    format_table,
    load_cases,
    provider_planner,
    rules_planner,
    run_set,
)


def _build_provider():
    from perfagent.providers import build_provider

    try:
        return build_provider(), None
    except ValueError as exc:
        return None, (
            f"No AI provider is configured: {exc} Set the provider and key in .env, "
            "or run with --planner rules to score the drafting rules without AI."
        )


def _maybe_save(args, eval_set: str, result: dict) -> None:
    if not getattr(args, "save", False):
        return
    from perfagent.evaluation.history import history_path, save_result

    save_result(eval_set, args.planner, result)
    print(f"Saved for the AI quality screen: {history_path()}", file=sys.stderr)


def _build_ai_planner():
    provider, problem = _build_provider()
    return (provider_planner(provider), None) if provider is not None else (None, problem)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m perfagent.evaluation.run", description="Score a planner on the plan-quality evaluation set."
    )
    parser.add_argument(
        "--planner",
        choices=["rules", "ai"],
        default="rules",
        help="rules: draft without AI (default). ai: the configured AI provider.",
    )
    parser.add_argument(
        "--set",
        dest="eval_set",
        choices=["plan", "describe", "report", "verify"],
        default="plan",
        help=(
            "plan: plan quality (default). describe: Describe accuracy from notes and an API description. "
            "report: report narratives (every number traces to the run). "
            "verify: why a Verify or smoke run failed (right kind, grounded evidence, a fix that keeps every check)."
        ),
    )
    parser.add_argument("--cases", type=Path, default=None, help="Folder of case JSON files (default: built-in set).")
    parser.add_argument("--case", action="append", default=[], help="Run only this case id (repeatable).")
    parser.add_argument(
        "--json",
        dest="json_path",
        default=None,
        help="Write the full result as JSON to this file, or '-' for standard output.",
    )
    parser.add_argument("--min-score", type=float, default=None, help="Exit 1 when the overall score is lower.")
    parser.add_argument(
        "--save",
        action="store_true",
        help="Keep the score and failed checks for the AI quality screen (~/.perfagent/evaluations.jsonl).",
    )
    parser.add_argument(
        "--models",
        default="",
        help="Comma-separated provider:model names, or 'all' for every configured model. Runs the set on each.",
    )
    parser.add_argument(
        "--judge",
        action="store_true",
        help="Plan set: also score each plan with the AI judge (fixed guide; costs one extra call per case).",
    )
    parser.add_argument("--judge-model", default="", help="Model for the judge (default: the review job's model).")
    parser.add_argument(
        "--workers",
        type=int,
        default=1,
        help="Plan set with --models or --judge: draft this many cases at once (each is its own AI call).",
    )
    args = parser.parse_args(argv)
    if args.models or args.judge:
        return _run_models(args)
    if args.eval_set == "describe":
        return _run_describe(args)
    if args.eval_set == "report":
        return _run_report(args)
    if args.eval_set == "verify":
        return _run_verify(args)

    try:
        cases = load_cases(args.cases)
    except FileNotFoundError as exc:
        print(f"{exc}. Check the --cases path.", file=sys.stderr)
        return 2
    if not cases:
        print(f"No evaluation cases (*.json) found in {args.cases}. Check the --cases path.", file=sys.stderr)
        return 2
    if args.case:
        wanted = set(args.case)
        unknown = wanted - {case.id for case in cases}
        if unknown:
            print(f"Unknown case id: {', '.join(sorted(unknown))}", file=sys.stderr)
            return 2
        cases = [case for case in cases if case.id in wanted]

    if args.planner == "ai":
        planner, problem = _build_ai_planner()
        if planner is None:
            print(problem, file=sys.stderr)
            return 2
    else:
        planner = rules_planner

    result = run_set(planner, cases, name=args.planner)
    _maybe_save(args, "plan", result.to_dict())
    if args.json_path == "-":
        print(json.dumps(result.to_dict(), indent=2))
    else:
        print(format_table(result))
        if args.json_path:
            Path(args.json_path).write_text(json.dumps(result.to_dict(), indent=2) + "\n")
            print(f"Full result written to {args.json_path}")

    if args.min_score is not None and result.score < args.min_score:
        print(f"Overall score {result.score:.0%} is below the minimum {args.min_score:.0%}.", file=sys.stderr)
        return 1
    return 0


def _run_describe(args) -> int:
    from perfagent.evaluation.describe_set import (
        format_describe_table,
        load_describe_cases,
        provider_chooser,
        rules_chooser,
        run_describe_set,
    )

    try:
        cases = load_describe_cases(args.cases)
    except FileNotFoundError as exc:
        print(f"{exc}. Check the --cases path.", file=sys.stderr)
        return 2
    if args.case:
        wanted = set(args.case)
        unknown = wanted - {case.id for case in cases}
        if unknown:
            print(f"Unknown case id: {', '.join(sorted(unknown))}", file=sys.stderr)
            return 2
        cases = [case for case in cases if case.id in wanted]
    if not cases:
        print("No Describe cases (*.json) found. Check the --cases path.", file=sys.stderr)
        return 2
    if args.planner == "ai":
        provider, problem = _build_provider()
        if provider is None:
            print(problem, file=sys.stderr)
            return 2
        chooser = provider_chooser(provider)
    else:
        chooser = rules_chooser

    result = run_describe_set(chooser, cases, name=args.planner)
    _maybe_save(args, "describe", result.to_dict())
    if args.json_path == "-":
        print(json.dumps(result.to_dict(), indent=2))
    else:
        print(format_describe_table(result))
        if args.json_path:
            Path(args.json_path).write_text(json.dumps(result.to_dict(), indent=2) + "\n")
            print(f"Full result written to {args.json_path}")
    if args.min_score is not None and result.score < args.min_score:
        print(f"Accuracy {result.score:.0%} is below the minimum {args.min_score:.0%}.", file=sys.stderr)
        return 1
    return 0


def _run_report(args) -> int:
    from perfagent.evaluation.report_set import (
        format_report_table,
        load_report_cases,
        provider_writer,
        rules_writer,
        run_report_set,
    )

    try:
        cases = load_report_cases(args.cases)
    except FileNotFoundError as exc:
        print(f"{exc}. Check the --cases path.", file=sys.stderr)
        return 2
    if args.case:
        unknown = set(args.case) - {case.id for case in cases}
        if unknown:
            print(f"Unknown case id: {', '.join(sorted(unknown))}", file=sys.stderr)
            return 2
        cases = [case for case in cases if case.id in set(args.case)]
    if args.planner == "ai":
        provider, problem = _build_provider()
        if provider is None:
            print(problem, file=sys.stderr)
            return 2
        writer = provider_writer(provider)
    else:
        writer = rules_writer
    result = run_report_set(writer, cases, name=args.planner)
    _maybe_save(args, "report", result.to_dict())
    if args.json_path == "-":
        print(json.dumps(result.to_dict(), indent=2))
    else:
        print(format_report_table(result))
        if args.json_path:
            Path(args.json_path).write_text(json.dumps(result.to_dict(), indent=2) + "\n")
            print(f"Full result written to {args.json_path}")
    if args.min_score is not None and result.score < args.min_score:
        print(f"Score {result.score:.0%} is below the minimum {args.min_score:.0%}.", file=sys.stderr)
        return 1
    return 0


def _run_verify(args) -> int:
    from perfagent.evaluation.verify_set import provider_diagnoser, rules_diagnoser, run_verify_set

    cases, problem = _select_cases(args)
    if cases is None:
        print(problem, file=sys.stderr)
        return 2
    if args.planner == "ai":
        provider, problem = _build_provider()
        if provider is None:
            print(problem, file=sys.stderr)
            return 2
        diagnoser = provider_diagnoser(provider)
    else:
        diagnoser = rules_diagnoser
    result = run_verify_set(diagnoser, cases, name=args.planner)
    return _finish_verify(args, result)


def _finish_verify(args, result) -> int:
    from perfagent.evaluation.verify_set import format_verify_table

    data = result.to_dict()
    _maybe_save(args, "verify", data)
    if args.json_path == "-":
        print(json.dumps(data, indent=2))
    else:
        print(format_verify_table(result))
        if args.json_path:
            Path(args.json_path).write_text(json.dumps(data, indent=2) + "\n")
            print(f"Full result written to {args.json_path}")
    if args.min_score is not None and result.score < args.min_score:
        print(f"Score {result.score:.0%} is below the minimum {args.min_score:.0%}.", file=sys.stderr)
        return 1
    return 0


def _select_cases(args):
    """The chosen set's cases, filtered by --case; (cases, None) or (None, message)."""
    try:
        if args.eval_set == "describe":
            from perfagent.evaluation.describe_set import load_describe_cases

            cases = load_describe_cases(args.cases)
        elif args.eval_set == "report":
            from perfagent.evaluation.report_set import load_report_cases

            cases = load_report_cases(args.cases)
        elif args.eval_set == "verify":
            from perfagent.evaluation.verify_set import load_verify_cases

            cases = load_verify_cases(args.cases)
        else:
            cases = load_cases(args.cases)
    except FileNotFoundError as exc:
        return None, f"{exc}. Check the --cases path."
    if args.case:
        unknown = set(args.case) - {case.id for case in cases}
        if unknown:
            return None, f"Unknown case id: {', '.join(sorted(unknown))}"
        cases = [case for case in cases if case.id in set(args.case)]
    if not cases:
        return None, "No evaluation cases (*.json) found. Check the --cases path."
    return cases, None


def _run_models(args) -> int:
    from perfagent.config import get_settings
    from perfagent.evaluation.compare import (
        compare_models,
        configured_models,
        evaluate_with,
        format_comparison,
        provider_for,
    )
    from perfagent.providers.factory import AIConfigError, models_for

    settings = get_settings()
    cases, problem = _select_cases(args)
    if cases is None:
        print(problem, file=sys.stderr)
        return 2
    judge = None
    if args.judge:
        if args.eval_set != "plan":
            print("--judge scores plans only; use it with --set plan.", file=sys.stderr)
            return 2
        try:
            judge = provider_for(args.judge_model.strip() or models_for("review", settings)[0], settings)
        except (AIConfigError, ValueError) as exc:
            print(f"The judge model cannot be used: {exc}", file=sys.stderr)
            return 2

    if args.models:
        try:
            models = (
                configured_models(settings)
                if args.models.strip() == "all"
                else [item.strip() for item in args.models.split(",") if item.strip()]
            )
        except (AIConfigError, ValueError) as exc:
            print(f"No AI provider is configured: {exc}", file=sys.stderr)
            return 2
        rows = compare_models(args.eval_set, models, settings, cases, judge=judge, workers=args.workers)
    else:
        provider, problem = _build_provider()
        if provider is None:
            print(problem, file=sys.stderr)
            return 2
        rows = [
            {"model": "", "result": evaluate_with(args.eval_set, provider, cases, judge=judge, workers=args.workers)}
        ]

    if getattr(args, "save", False):
        from perfagent.evaluation.history import history_path, save_result

        for row in rows:
            if row.get("result"):
                save_result(args.eval_set, "ai", row["result"], model=row["model"])
        print(f"Saved for the AI quality screen: {history_path()}", file=sys.stderr)
    if args.json_path == "-":
        print(json.dumps(rows, indent=2))
    else:
        print(format_comparison(args.eval_set, [{**row, "model": row["model"] or "configured"} for row in rows]))
        if args.json_path:
            Path(args.json_path).write_text(json.dumps(rows, indent=2) + "\n")
            print(f"Full result written to {args.json_path}")
    scores = [row["result"]["score"] for row in rows if row.get("result")]
    if not scores:
        return 2
    if args.min_score is not None and min(scores) < args.min_score:
        print(f"A model scored {min(scores):.0%}, below the minimum {args.min_score:.0%}.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
