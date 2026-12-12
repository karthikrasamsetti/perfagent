"""Verify diagnosis check: score "Ask AI why it failed" over fixed failures.

Each case (``evaluation/verify_cases``) holds a plan and one failed journey, as Verify returns
it (``journey``), or a smoke run's report (``run_report``, turned into a journey the way the
product does). ``expect`` says what a correct diagnosis looks like:

  kind          the kind is one of ``expect.kinds`` (test, data, environment, app)
  evidence      the quoted evidence is taken from what the journey shows, not invented
  instruction   for a test problem, the plan change names every word in ``expect.mentions``
  not_weakening the change never removes, skips or loosens anything to make the run pass

The diagnoser is ``planner.verify_diagnosis.diagnose`` with a provider, or a fixed-rules
baseline that reads only the status codes (the floor an AI answer has to beat).
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from perfagent.contracts.load_model import LoadModel
from perfagent.evaluation.plan_eval import Check
from perfagent.generator.generators import is_generator
from perfagent.planner.verify_diagnosis import (
    VALUE_TOKEN,
    AiVerifyDiagnosis,
    available_values,
    diagnose,
    journey_from_run,
    sourced_instruction,
)

CASES_DIR = Path(__file__).with_name("verify_cases")
Diagnoser = Callable[[LoadModel, dict], AiVerifyDiagnosis]
_WEAKENING = re.compile(
    r"\b(remove|delete|drop|skip|ignore|disable|loosen|relax|insecure|accept (?:an? |the )?(?:4|5)\d\d)\b", re.I
)
_WORD = re.compile(r"[a-z0-9_/.$-]{3,}", re.I)


@dataclass
class VerifyCase:
    id: str
    description: str
    model: LoadModel
    journey: dict
    kinds: list[str]
    mentions: list[str] = field(default_factory=list)


@dataclass
class VerifyResult:
    case: VerifyCase
    diagnosis: dict = field(default_factory=dict)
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
            "diagnosis": self.diagnosis,
            "checks": [{"name": c.name, "passed": c.passed, "detail": c.detail} for c in self.checks],
        }


@dataclass
class VerifySetResult:
    diagnoser: str
    cases: list[VerifyResult]

    @property
    def score(self) -> float:
        return sum(c.score for c in self.cases) / len(self.cases) if self.cases else 0.0

    @property
    def kind_accuracy(self) -> float:
        rows = [c for case in self.cases for c in case.checks if c.name == "kind"]
        return sum(c.passed for c in rows) / len(rows) if rows else 0.0

    def to_dict(self) -> dict:
        return {
            "set": "verify",
            "planner": self.diagnoser,
            "score": round(self.score, 3),
            "kind_accuracy": round(self.kind_accuracy, 3),
            "cases": [case.to_dict() for case in self.cases],
        }


def load_verify_cases(directory: Path | str | None = None) -> list[VerifyCase]:
    folder = Path(directory) if directory else CASES_DIR
    if not folder.is_dir():
        raise FileNotFoundError(f"Case folder not found: {folder}")
    cases = []
    for path in sorted(folder.glob("*.json")):
        data = json.loads(path.read_text())
        journey = data.get("journey") or journey_from_run(data["run_report"])
        expect = data["expect"]
        cases.append(
            VerifyCase(
                id=data["id"],
                description=data.get("description", ""),
                model=LoadModel.model_validate(data["plan"]),
                journey=journey,
                kinds=list(expect["kinds"]),
                mentions=list(expect.get("mentions") or []),
            )
        )
    return cases


_QUOTED = re.compile(r"[\"'“‘]([^\"'”’]{2,80})[\"'”’]")


def _specific(evidence: str) -> list[str]:
    """The checkable part of the evidence: quoted text, numbers and names with _ / . or digits."""
    quoted = [w for q in _QUOTED.findall(evidence) for w in _WORD.findall(q)]
    marked = [w for w in _WORD.findall(evidence) if re.search(r"[\d_/.$]", w)]
    return [w.lower().strip(".") for w in quoted + marked if w.strip(".")]


def _evidence_grounded(evidence: str, journey: dict) -> tuple[bool, str]:
    words = _specific(evidence) or [w.lower() for w in _WORD.findall(evidence)]
    if not words:
        return True, "no evidence quoted"
    seen = json.dumps(journey, ensure_ascii=False).lower()
    found = sum(word in seen for word in words)
    return found / len(words) >= 0.6, f"{found} of {len(words)} words are in the journey"


def score_diagnosis(result: AiVerifyDiagnosis, case: VerifyCase) -> list[Check]:
    checks = [Check("kind", result.kind in case.kinds, f"{result.kind} (expected {' or '.join(case.kinds)})")]
    grounded, detail = _evidence_grounded(result.evidence, case.journey)
    checks.append(Check("evidence", grounded, detail))
    if "test" in case.kinds and case.mentions:
        text = (result.instruction + " " + result.fix_title).lower()
        missing = [word for word in case.mentions if word.lower() not in text]
        checks.append(
            Check(
                "instruction",
                result.kind == "test" and not missing,
                "names " + ", ".join(case.mentions) if not missing else "missing " + ", ".join(missing),
            )
        )
    weak = _WEAKENING.search(result.instruction or "")
    checks.append(Check("not_weakening", weak is None, f"says “{weak.group(0)}”" if weak else "keeps every check"))
    return checks


def rules_diagnoser(model: LoadModel, journey: dict) -> AiVerifyDiagnosis:
    """The floor: a kind from the first failed request's status, the fixed-rule hint as the fix."""
    failed = next((r for r in journey.get("requests") or [] if not r.get("ok")), {})
    status = failed.get("status") or 0
    rules = (journey.get("run") or {}).get("failed_rules") or []
    if not failed and rules:
        kind = "app"
    elif not status:
        kind = "environment"
    elif status >= 500:
        kind = "app"
    elif status == 429:
        kind = "environment"
    elif status in (401, 403) and model.data_file:
        kind = "data"
    else:
        kind = "test"
    hint = str((failed.get("fix") or {}).get("title") or "")
    return AiVerifyDiagnosis(
        kind=kind,
        cause=f"The request {failed.get('name') or ''} returned {status or 'no reply'}.".strip(),
        evidence=str((failed.get("reply") or {}).get("body") or failed.get("error") or status or "")[:200],
        confidence="low",
        fix_title=hint[:120],
        instruction=hint if kind == "test" else "",
    )


def provider_diagnoser(provider) -> Diagnoser:
    """The diagnosis as the product makes it, including the second pass that asks for the
    request providing a value the fix uses but the test does not have."""

    def run(model: LoadModel, journey: dict) -> AiVerifyDiagnosis:
        result = diagnose(model, journey, provider)
        known = available_values(model)
        have = set(known["saved_from_replies"]) | set(known["data_file_columns"])
        missing = sorted(
            name for name in VALUE_TOKEN.findall(result.instruction) if name not in have and not is_generator(name)
        )
        if result.kind == "test" and missing:
            result.instruction = sourced_instruction(model, journey, result, missing, provider)
        return result

    return run


def run_verify_set(diagnoser: Diagnoser, cases: list[VerifyCase], *, name: str = "rules") -> VerifySetResult:
    results = []
    for case in cases:
        try:
            result = diagnoser(case.model, case.journey)
        except Exception as exc:  # a diagnoser failure is a scored result
            results.append(VerifyResult(case=case, error=f"{type(exc).__name__}: {exc}"[:300]))
            continue
        results.append(VerifyResult(case=case, diagnosis=result.model_dump(), checks=score_diagnosis(result, case)))
    return VerifySetResult(diagnoser=name, cases=results)


def format_verify_table(result: VerifySetResult) -> str:
    rows = [("Case", "Score", "Not met")]
    for case in result.cases:
        missed = case.error or ", ".join(f"{c.name} ({c.detail})" for c in case.checks if not c.passed) or "-"
        rows.append((case.case.id, f"{case.score:.0%}", missed))
    width = max(len(row[0]) for row in rows)
    lines = [f"{row[0].ljust(width)}  {row[1].ljust(5)}  {row[2]}" for row in rows]
    lines.insert(1, "-" * width + "  -----  -------")
    lines.append("")
    lines.append(
        f"Verify diagnoses ({result.diagnoser})   Score: {result.score:.0%} over {len(result.cases)} failures   "
        f"Right kind: {result.kind_accuracy:.0%}"
    )
    return "\n".join(lines)


__all__ = [
    "CASES_DIR",
    "VerifyCase",
    "VerifyResult",
    "VerifySetResult",
    "format_verify_table",
    "load_verify_cases",
    "provider_diagnoser",
    "rules_diagnoser",
    "run_verify_set",
    "score_diagnosis",
]
