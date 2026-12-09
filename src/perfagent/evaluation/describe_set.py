"""Describe accuracy: did Describe find the right requests, in the right order, with the right values?

Each case (a JSON file in ``evaluation/describe_cases``) holds an API description, the tester's
notes and what a good journey looks like. The scorer runs ``describe.compose`` over every case
and grades the result with deterministic checks, so a prompt, model or rule change can be
compared before and after on the same set.

Case format::

    {
      "id": "shop-sale",
      "domain": "Retail",
      "notes": "People browse products, add to cart and order.",
      "api": "practice-shop",            # or "endpoints": [{method, path, description, ...}]
      "expect": {
        "requests": ["POST /auth/login", "GET /products", ...],   # the journey, in order
        "optional": ["GET /carts/{cart_id}"],                     # allowed, not required
        "ordered": true,                                          # default true
        "never": ["POST /practice/reset"],                        # must not be chosen
        "values": {"POST /orders": {"cart_id": "${cart_id}"}},    # body fields wired from earlier replies
        "asks": true                                              # vague notes: no journey, or a question
      }
    }

Paths compare with their parameters blanked, so ``/carts/{cart_id}`` matches
``/carts/${cart_id}``.

Checks per case:

  found:<request>   each expected request is in the journey
  no_extra          nothing outside ``requests`` and ``optional`` was chosen
  order             the expected requests appear in the expected order
  never             no forbidden request was chosen
  value:<field>     a body field carries the expected value
  asks              vague notes produce a question or no journey instead of a guess
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from perfagent.describe.compose import Composed, compose
from perfagent.evaluation.plan_eval import Check
from perfagent.importers.endpoints import ImportedEndpoint

CASES_DIR = Path(__file__).with_name("describe_cases")
KNOWN_EXPECTATIONS = ("requests", "optional", "ordered", "never", "values", "asks")
_PARAM = re.compile(r"\$?\{[^}]+\}")
_ENDPOINT_FIELDS = {"method", "path", "description", "example_body", "needs_auth", "tags", "header_params"}

Chooser = Callable[[list[ImportedEndpoint], str], Composed]


def request_key(method: str, path: str) -> str:
    """``POST /carts/${cart_id}/items`` and ``POST /carts/{cart_id}/items`` give the same key."""
    return f"{method.upper()} {_PARAM.sub('{}', path)}"


def practice_shop_endpoints() -> list[ImportedEndpoint]:
    from perfagent.importers.endpoints import parse_openapi
    from perfagent.practice_api.app import app

    return parse_openapi(json.dumps(app.openapi())).endpoints


@dataclass
class DescribeCase:
    id: str
    domain: str
    notes: str
    endpoints: list[ImportedEndpoint]
    expect: dict

    @classmethod
    def from_dict(cls, data: dict) -> DescribeCase:
        expect = dict(data.get("expect", {}))
        unknown = set(expect) - set(KNOWN_EXPECTATIONS)
        if unknown:
            raise ValueError(f"Case {data.get('id')!r} has unknown expectations: {', '.join(sorted(unknown))}")
        if data.get("api") == "practice-shop":
            endpoints = practice_shop_endpoints()
        elif "endpoints" in data:
            endpoints = []
            for item in data["endpoints"]:
                extra = set(item) - _ENDPOINT_FIELDS
                if extra:
                    raise ValueError(f"Case {data.get('id')!r}: unknown endpoint fields {', '.join(sorted(extra))}")
                endpoints.append(ImportedEndpoint(**{**item, "method": item["method"].upper()}))
        else:
            raise ValueError(f'Case {data.get("id")!r} needs "api": "practice-shop" or an "endpoints" list')
        return cls(
            id=data["id"],
            domain=data.get("domain", ""),
            notes=data.get("notes", ""),
            endpoints=endpoints,
            expect=expect,
        )


@dataclass
class DescribeResult:
    case: DescribeCase
    journey: list[str] = field(default_factory=list)
    question: str = ""
    chosen_by: str = ""
    checks: list[Check] = field(default_factory=list)
    error: str | None = None

    @property
    def passed(self) -> int:
        return sum(1 for check in self.checks if check.passed)

    @property
    def total(self) -> int:
        return len(self.checks)

    @property
    def score(self) -> float:
        if self.error:
            return 0.0
        return self.passed / self.total if self.total else 1.0

    def to_dict(self) -> dict:
        return {
            "id": self.case.id,
            "domain": self.case.domain,
            "score": round(self.score, 3),
            "passed": self.passed,
            "total": self.total,
            "chosen_by": self.chosen_by,
            "journey": self.journey,
            "question": self.question,
            "error": self.error,
            "checks": [{"name": c.name, "passed": c.passed, "detail": c.detail} for c in self.checks],
        }


@dataclass
class DescribeSetResult:
    chooser: str
    cases: list[DescribeResult]

    @property
    def score(self) -> float:
        return sum(case.score for case in self.cases) / len(self.cases) if self.cases else 0.0

    def _ratio(self, prefix: str) -> float | None:
        rows = [c for case in self.cases for c in case.checks if c.name.startswith(prefix)]
        return sum(c.passed for c in rows) / len(rows) if rows else None

    @property
    def found_rate(self) -> float | None:
        """Share of the expected requests Describe found (recall)."""
        return self._ratio("found:")

    def by_expectation(self) -> dict[str, dict]:
        out: dict[str, dict] = {}
        for case in self.cases:
            for check in case.checks:
                key = check.name.split(":", 1)[0]
                row = out.setdefault(key, {"passed": 0, "total": 0})
                row["total"] += 1
                row["passed"] += int(check.passed)
        return dict(sorted(out.items()))

    def to_dict(self) -> dict:
        found = self.found_rate
        return {
            "set": "describe",
            "chooser": self.chooser,
            "score": round(self.score, 3),
            "found_rate": round(found, 3) if found is not None else None,
            "cases_total": len(self.cases),
            "cases_perfect": sum(1 for c in self.cases if not c.error and c.passed == c.total),
            "cases_failed": sum(1 for c in self.cases if c.error),
            "by_expectation": self.by_expectation(),
            "cases": [case.to_dict() for case in self.cases],
        }


def load_describe_cases(directory: Path | str | None = None) -> list[DescribeCase]:
    folder = Path(directory) if directory else CASES_DIR
    if not folder.is_dir():
        raise FileNotFoundError(f"Case folder not found: {folder}")
    return [DescribeCase.from_dict(json.loads(path.read_text())) for path in sorted(folder.glob("*.json"))]


def score_journey(composed: Composed, case: DescribeCase) -> list[Check]:
    expect = case.expect
    journey = [request_key(s["method"], s["path"]) for s in composed.steps]
    checks: list[Check] = []

    if expect.get("asks"):
        asked = not composed.steps or bool(composed.question.strip())
        detail = composed.question.strip() or ("no journey" if not composed.steps else f"guessed {len(journey)} steps")
        checks.append(Check("asks", asked, detail))

    wanted = [request_key(*item.split(" ", 1)) for item in expect.get("requests", [])]
    optional = {request_key(*item.split(" ", 1)) for item in expect.get("optional", [])}
    for key in wanted:
        checks.append(Check(f"found:{key}", key in journey, "" if key in journey else "missing"))

    if wanted:
        extra = [key for key in journey if key not in set(wanted) | optional]
        checks.append(Check("no_extra", not extra, ", ".join(extra) or "only expected requests"))
        if expect.get("ordered", True):
            positions = [journey.index(key) for key in wanted if key in journey]
            in_order = positions == sorted(positions)
            checks.append(Check("order", in_order, " → ".join(journey) if not in_order else "in order"))

    never = [request_key(*item.split(" ", 1)) for item in expect.get("never", [])]
    if never:
        chosen = [key for key in journey if key in never]
        checks.append(Check("never", not chosen, ", ".join(chosen) or "none chosen"))

    steps_by_key = {request_key(s["method"], s["path"]): s for s in composed.steps}
    for request, fields in (expect.get("values") or {}).items():
        step = steps_by_key.get(request_key(*request.split(" ", 1)))
        for name, value in fields.items():
            actual = (step or {}).get("body") or {}
            got = actual.get(name) if isinstance(actual, dict) else None
            checks.append(
                Check(
                    f"value:{name}",
                    step is not None and got == value,
                    "request not chosen" if step is None else f"sent {got!r}",
                )
            )
    return checks


def rules_chooser(endpoints: list[ImportedEndpoint], notes: str) -> Composed:
    """Describe without AI: the word match."""
    return compose(endpoints, notes)


def provider_chooser(provider) -> Chooser:
    """Describe with the AI chooser for a configured (or fake) provider."""

    def choose(endpoints: list[ImportedEndpoint], notes: str) -> Composed:
        return compose(endpoints, notes, provider=provider)

    return choose


def run_describe_case(case: DescribeCase, chooser: Chooser) -> DescribeResult:
    try:
        composed = chooser(case.endpoints, case.notes)
    except Exception as exc:  # a chooser failure is a scored result, not a crash
        return DescribeResult(case=case, error=f"{type(exc).__name__}: {exc}"[:300])
    return DescribeResult(
        case=case,
        journey=[f"{s['method']} {s['path']}" for s in composed.steps],
        question=composed.question,
        chosen_by=composed.chosen_by,
        checks=score_journey(composed, case),
    )


def run_describe_set(chooser: Chooser, cases: list[DescribeCase], *, name: str = "rules") -> DescribeSetResult:
    return DescribeSetResult(chooser=name, cases=[run_describe_case(case, chooser) for case in cases])


def format_describe_table(result: DescribeSetResult) -> str:
    rows = [("Case", "Domain", "Score", "Passed", "Not met")]
    for case in result.cases:
        missed = case.error or ", ".join(c.name for c in case.checks if not c.passed) or "-"
        rows.append((case.case.id, case.case.domain, f"{case.score:.0%}", f"{case.passed}/{case.total}", missed))
    widths = [max(len(row[i]) for row in rows) for i in range(4)]
    lines = ["  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row[:4])) + "  " + row[4] for row in rows]
    lines.insert(1, "  ".join("-" * w for w in widths) + "  " + "-" * 7)
    lines.append("")
    lines.append("By expectation:")
    for name, row in result.by_expectation().items():
        lines.append(f"  {name.ljust(10)} {row['passed']}/{row['total']}")
    lines.append("")
    found = result.found_rate
    found_text = f"   Requests found: {found:.0%}" if found is not None else ""
    lines.append(
        f"Describe ({result.chooser})   Accuracy: {result.score:.0%} over {len(result.cases)} cases{found_text}"
    )
    return "\n".join(lines)


__all__ = [
    "CASES_DIR",
    "DescribeCase",
    "DescribeResult",
    "DescribeSetResult",
    "format_describe_table",
    "load_describe_cases",
    "provider_chooser",
    "request_key",
    "rules_chooser",
    "run_describe_case",
    "run_describe_set",
    "score_journey",
]
