"""Run the plan-quality evaluation set from the command line.

    python -m perfagent.evaluation.run                    # rules-only planner (no AI)
    python -m perfagent.evaluation.run --planner ai       # the configured AI provider
    python -m perfagent.evaluation.run --json out.json    # also write the full result
    python -m perfagent.evaluation.run --case banking-login-balance --min-score 0.7
    python -m perfagent.evaluation.run --set describe     # Describe accuracy (requests, order, values)
    python -m perfagent.evaluation.run --set describe --planner ai
    python -m perfagent.evaluation.run --set report       # report narratives: grounded, verdict, rules named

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
        choices=["plan", "describe", "report"],
        default="plan",
        help=(
            "plan: plan quality (default). describe: Describe accuracy from notes and an API description. "
            "report: report narratives (every number traces to the run)."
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
    args = parser.parse_args(argv)
    if args.eval_set == "describe":
        return _run_describe(args)
    if args.eval_set == "report":
        return _run_report(args)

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


if __name__ == "__main__":
    raise SystemExit(main())
