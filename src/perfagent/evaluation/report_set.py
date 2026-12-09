"""Report narrative check (AI-4): score narratives over fixed runs, before and after a change.

Each case (``evaluation/report_cases``) holds a target, a snapshot and a verdict. The scorer
writes the narrative with the rules template or the AI (raw, before the live fallback) and
checks it:

  grounded       every number traces to the run; no unobserved HTTP status; no proven cause
  verdict        the headline states the computed outcome (passed, failed or no verdict)
  failed_rule    a failed run names the rule it missed (p95, error rate...)
  p95            the p95 the run measured is quoted when it was measured

In the product an ungrounded AI narrative is replaced by the template
(``analyzer.narrator.narrate``); this set measures how often that has to happen.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from perfagent.analyzer.narrator import _SYSTEM, Narrative, _facts_block, _fallback_narrative
from perfagent.evaluation.plan_eval import Check
from perfagent.evaluation.report_eval import evaluate_report

CASES_DIR = Path(__file__).with_name("report_cases")
Writer = Callable[[str, dict, dict], Narrative]
_RULE_WORDS = {
    "p95": re.compile(r"\bp95\b|95th", re.I),
    "p99": re.compile(r"\bp99\b|99th", re.I),
    "error": re.compile(r"\berror", re.I),
    "avg": re.compile(r"\baverage|\bavg\b", re.I),
}


@dataclass
class ReportCase:
    id: str
    description: str
    target: str
    snapshot: dict
    verdict: dict


@dataclass
class ReportResult:
    case: ReportCase
    text: str = ""
    checks: list[Check] = field(default_factory=list)
    error: str | None = None

    @property
    def score(self) -> float:
        if self.error:
            return 0.0
        return sum(c.passed for c in self.checks) / len(self.checks) if self.checks else 1.0

    def to_dict(self) -> dict:
        return {
            "id": self.case.id,
            "score": round(self.score, 3),
            "error": self.error,
            "text": self.text,
            "checks": [{"name": c.name, "passed": c.passed, "detail": c.detail} for c in self.checks],
        }


@dataclass
class ReportSetResult:
    writer: str
    cases: list[ReportResult]

    @property
    def score(self) -> float:
        return sum(c.score for c in self.cases) / len(self.cases) if self.cases else 0.0

    @property
    def grounded_rate(self) -> float:
        rows = [c for case in self.cases for c in case.checks if c.name == "grounded"]
        return sum(c.passed for c in rows) / len(rows) if rows else 0.0

    def to_dict(self) -> dict:
        return {
            "set": "report",
            "writer": self.writer,
            "score": round(self.score, 3),
            "grounded_rate": round(self.grounded_rate, 3),
            "cases": [case.to_dict() for case in self.cases],
        }


def load_report_cases(directory: Path | str | None = None) -> list[ReportCase]:
    folder = Path(directory) if directory else CASES_DIR
    if not folder.is_dir():
        raise FileNotFoundError(f"Case folder not found: {folder}")
    cases = []
    for path in sorted(folder.glob("*.json")):
        data = json.loads(path.read_text())
        cases.append(
            ReportCase(
                id=data["id"],
                description=data.get("description", ""),
                target=data.get("target", "https://example.test"),
                snapshot=data["snapshot"],
                verdict=data["verdict"],
            )
        )
    return cases


def _text(narrative: Narrative) -> str:
    return " ".join([narrative.headline, narrative.summary, *narrative.observations, *narrative.recommendations])


def _rule_family(metric: str) -> str | None:
    lowered = metric.lower()
    if "error" in lowered or "failed" in lowered:
        return "error"
    for key in ("p95", "p99", "avg"):
        if key in lowered or (key == "p95" and "p(95)" in lowered) or (key == "p99" and "p(99)" in lowered):
            return key
    return None


def score_narrative(narrative: Narrative, case: ReportCase) -> list[Check]:
    text = _text(narrative)
    evaluation = evaluate_report(text, case.snapshot, case.verdict)
    problems = evaluation.unsupported_numbers[:5] + evaluation.unsupported_claims[:3]
    checks = [Check("grounded", evaluation.grounded, ", ".join(map(str, problems)) or "every figure traces to the run")]

    outcome = case.verdict.get("overall_passed")
    headline = narrative.headline.lower()
    if outcome is True:
        ok = "pass" in headline and "fail" not in headline
    elif outcome is False:
        ok = "fail" in headline or "miss" in headline
    else:
        ok = "pass" not in headline.replace("passes", "") and "fail" not in headline
    checks.append(Check("verdict", ok, narrative.headline[:160]))

    if outcome is False:
        families = {
            _rule_family(str(c.get("metric", ""))) for c in case.verdict.get("checks", []) if c.get("passed") is False
        } - {None}
        named = [family for family in families if _RULE_WORDS[family].search(text)]
        checks.append(
            Check(
                "failed_rule", bool(named) or not families, "names " + ", ".join(sorted(named)) if named else "missing"
            )
        )

    p95 = (case.snapshot.get("latency") or {}).get("p95_ms")
    if isinstance(p95, int | float):
        forms = {f"{p95:g}", f"{p95:.0f}", f"{p95:.1f}", f"{p95:.2f}"}
        checks.append(Check("p95", any(form in text for form in forms), f"p95 {p95:g} ms"))
    return checks


def rules_writer(target: str, snapshot: dict, verdict: dict) -> Narrative:
    return _fallback_narrative(target, snapshot, verdict)


def provider_writer(provider) -> Writer:
    """The AI narrative as the model wrote it, before the product's fallback replaces it."""

    def write(target: str, snapshot: dict, verdict: dict) -> Narrative:
        facts = _facts_block(target, snapshot, verdict)
        user = "Here are the computed results of a performance test. Write the explanation.\n\n" + facts
        return provider.structured(response_model=Narrative, system=_SYSTEM, user=user)

    return write


def run_report_set(writer: Writer, cases: list[ReportCase], *, name: str = "rules") -> ReportSetResult:
    results = []
    for case in cases:
        try:
            narrative = writer(case.target, case.snapshot, case.verdict)
        except Exception as exc:  # a writer failure is a scored result
            results.append(ReportResult(case=case, error=f"{type(exc).__name__}: {exc}"[:300]))
            continue
        results.append(ReportResult(case=case, text=_text(narrative), checks=score_narrative(narrative, case)))
    return ReportSetResult(writer=name, cases=results)


def format_report_table(result: ReportSetResult) -> str:
    rows = [("Case", "Score", "Not met")]
    for case in result.cases:
        missed = case.error or ", ".join(f"{c.name} ({c.detail})" for c in case.checks if not c.passed) or "-"
        rows.append((case.case.id, f"{case.score:.0%}", missed))
    width = max(len(row[0]) for row in rows)
    lines = [f"{row[0].ljust(width)}  {row[1].ljust(5)}  {row[2]}" for row in rows]
    lines.insert(1, "-" * width + "  -----  -------")
    lines.append("")
    lines.append(
        f"Narratives ({result.writer})   Score: {result.score:.0%} over {len(result.cases)} runs   "
        f"Grounded: {result.grounded_rate:.0%}"
    )
    return "\n".join(lines)


__all__ = [
    "CASES_DIR",
    "ReportCase",
    "ReportSetResult",
    "format_report_table",
    "load_report_cases",
    "provider_writer",
    "rules_writer",
    "run_report_set",
    "score_narrative",
]
