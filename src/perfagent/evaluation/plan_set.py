"""Plan-quality evaluation set: score a planner over realistic, domain-diverse requests.

Each case (a JSON file in ``evaluation/cases``) holds a ``PlanRequest`` and a list of
expectations a good plan should meet. The scorer runs a planner over every case and
grades the resulting ``LoadModel`` with deterministic checks only, so a prompt or
planner change can be compared before and after on the same set.

Expectations a case may list (all optional):

  grounding            the grounding checks from ``evaluate_plan`` (no invented requests,
                       target kept, every request covered, the user's checks and rules kept)
  no_blocking_findings review (``planner/review.py``) finds nothing that blocks approval
  blocking_findings    [code, ...] review blocks approval for exactly these reasons (the
                       input really needs the tester, e.g. a personal token)
  own_bodies           every supplied body is sent by a step on its address (requests that
                       share an address, like GraphQL operations, keep their own body)
  captures             [var, ...] each value is captured before the first request that uses it
  auth_header          var: an Authorization header sends ``${var}``
  checks_on_writes     every POST/PUT/PATCH/DELETE has at least one response check
  think_time           every journey pauses between requests (not needed for rate-based load)
  profile              load shape, users, duration and rate match what was asked
  weights_sum          journey weights add up to 1
  pass_rules           a latency rule and a sensible error-rate rule exist
  unique_step_names    no two requests in a journey share a name
  step_order           ["METHOD /path", ...] appear in this order in one journey
  max_scenarios        at most this many journeys (no invented journeys)
  script_valid         the k6 script renders and, when k6 is installed, passes ``k6 inspect``
                       (on by default; set false to skip)

Think time must also be realistic: each pause between 0.5 and 30 seconds, minimum not
above maximum.

The planner under test is any ``Callable[[PlanRequest], LoadModel | PlanArtifact]``. The
default is the rules-only ``draft_plan_without_ai``; ``provider_planner`` wraps the
guarded AI planner for a configured (or fake) provider.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

from perfagent.contracts.load_model import LoadModel, LoadProfileType
from perfagent.evaluation.plan_eval import Check, evaluate_plan
from perfagent.planner.review import blocking, review_plan
from perfagent.planner.spec import PlanRequest

CASES_DIR = Path(__file__).with_name("cases")
_WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
_LATENCY = {"p50_ms", "p90_ms", "p95_ms", "p99_ms", "avg_ms", "median_ms", "max_ms"}
STRESS_OVERSHOOT = 1.3  # the stress profile deliberately pushes past the requested peak

KNOWN_EXPECTATIONS = (
    "grounding",
    "no_blocking_findings",
    "blocking_findings",
    "own_bodies",
    "captures",
    "auth_header",
    "checks_on_writes",
    "think_time",
    "profile",
    "weights_sum",
    "pass_rules",
    "unique_step_names",
    "step_order",
    "max_scenarios",
    "script_valid",
)
THINK_MIN_SECONDS, THINK_MAX_SECONDS = 0.5, 30.0

Planner = Callable[[PlanRequest], object]


@dataclass
class EvalCase:
    id: str
    domain: str
    description: str
    request: PlanRequest
    expect: dict

    @classmethod
    def from_dict(cls, data: dict) -> EvalCase:
        unknown = set(data.get("expect", {})) - set(KNOWN_EXPECTATIONS)
        if unknown:
            raise ValueError(f"Case {data.get('id')!r} has unknown expectations: {', '.join(sorted(unknown))}")
        return cls(
            id=data["id"],
            domain=data.get("domain", ""),
            description=data.get("description", ""),
            request=PlanRequest.model_validate(data["request"]),
            expect=dict(data.get("expect", {})),
        )


@dataclass
class CaseResult:
    case: EvalCase
    checks: list[Check] = field(default_factory=list)
    error: str | None = None
    # The drafted plan, kept for the AI judge; not part of the saved result.
    model: LoadModel | None = None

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
            "error": self.error,
            "checks": [{"name": c.name, "passed": c.passed, "detail": c.detail} for c in self.checks],
        }


@dataclass
class SetResult:
    planner: str
    cases: list[CaseResult]

    @property
    def score(self) -> float:
        """Mean case score, 0.0–1.0. A case the planner failed on counts as 0."""
        return sum(case.score for case in self.cases) / len(self.cases) if self.cases else 0.0

    def by_expectation(self) -> dict[str, dict]:
        """Pass counts per expectation across cases (one row per capture variable group)."""
        out: dict[str, dict] = {}
        for case in self.cases:
            for check in case.checks:
                key = check.name.split(":", 1)[0]
                row = out.setdefault(key, {"passed": 0, "total": 0})
                row["total"] += 1
                row["passed"] += int(check.passed)
        return dict(sorted(out.items()))

    def to_dict(self) -> dict:
        return {
            "planner": self.planner,
            "score": round(self.score, 3),
            "cases_total": len(self.cases),
            "cases_perfect": sum(1 for case in self.cases if not case.error and case.passed == case.total),
            "cases_failed": sum(1 for case in self.cases if case.error),
            "by_expectation": self.by_expectation(),
            "cases": [case.to_dict() for case in self.cases],
        }


def load_cases(directory: Path | str | None = None) -> list[EvalCase]:
    """Load every ``*.json`` case in the directory, sorted by file name."""
    folder = Path(directory) if directory else CASES_DIR
    if not folder.is_dir():
        raise FileNotFoundError(f"Case folder not found: {folder}")
    return [EvalCase.from_dict(json.loads(path.read_text())) for path in sorted(folder.glob("*.json"))]


# ---- individual expectations ---------------------------------------------------------


def _key(step) -> str:
    return f"{step.method.value} {step.path}"


def _uses(step, var: str) -> bool:
    marker = "${" + var + "}"
    text = step.path + json.dumps(step.body or {}) + (step.graphql_query or "")
    return marker in text


def _check_captures(model: LoadModel, variables: list[str]) -> list[Check]:
    """Each k6 journey keeps its own variables, so every journey that uses ``${var}``
    must capture it in an earlier step of that same journey."""
    checks = []
    for var in variables:
        captured_in, problems = None, []
        for scenario in model.scenarios:
            captured_at = next(
                (i for i, step in enumerate(scenario.steps) if any(ex.var == var for ex in step.extract or [])), None
            )
            used_at = next((i for i, step in enumerate(scenario.steps) if _uses(step, var)), None)
            if used_at is not None and (captured_at is None or used_at <= captured_at):
                where = (
                    f"captured in step {captured_at + 1}"
                    if captured_at is not None
                    else "never captured in that journey"
                )
                problems.append(f"“{scenario.name}” uses ${{{var}}} in step {used_at + 1} but it is {where}")
            elif captured_at is not None and captured_in is None:
                captured_in = f"captured in “{scenario.name}” step {captured_at + 1}"
        if problems:
            checks.append(Check(f"captures:{var}", False, "; ".join(problems)))
        elif captured_in is None:
            checks.append(Check(f"captures:{var}", False, f"${{{var}}} is never captured"))
        else:
            checks.append(Check(f"captures:{var}", True, captured_in))
    return checks


def _check_auth_header(model: LoadModel, var: str) -> Check:
    value = next((v for k, v in model.headers.items() if k.lower() == "authorization"), None)
    ok = value is not None and "${" + var + "}" in value
    return Check("auth_header", ok, f"Authorization: {value}" if value else "no Authorization header")


def _check_writes(model: LoadModel) -> Check:
    bare = [
        f"{_key(step)}"
        for scenario in model.scenarios
        for step in scenario.steps
        if step.method.value in _WRITE_METHODS and not step.assertions
    ]
    return Check(
        "checks_on_writes",
        not bare,
        "every write has a response check" if not bare else f"no response check on: {', '.join(bare)}",
    )


def _rate_based(model: LoadModel) -> bool:
    profile = model.load_profile
    return bool(profile.arrival_rate) or bool(
        profile.executor_options and profile.executor_options.executor == "ramping-arrival-rate"
    )


def _check_think_time(model: LoadModel) -> Check:
    if _rate_based(model):
        return Check("think_time", True, "rate-based load sets the pace")
    missing = [sc.name for sc in model.scenarios if sc.think_time.max_seconds <= 0]
    if missing:
        return Check("think_time", False, f"no pause in: {', '.join(missing)}")
    odd = [
        f"{sc.name} ({sc.think_time.min_seconds:g}–{sc.think_time.max_seconds:g}s)"
        for sc in model.scenarios
        if not (THINK_MIN_SECONDS <= sc.think_time.min_seconds <= sc.think_time.max_seconds <= THINK_MAX_SECONDS)
    ]
    if odd:
        return Check(
            "think_time",
            False,
            f"pauses outside {THINK_MIN_SECONDS:g}–{THINK_MAX_SECONDS:g}s: {', '.join(odd)}",
        )
    return Check("think_time", True, "every journey pauses for a realistic time")


def _check_script(model: LoadModel) -> Check:
    """The k6 script renders, and parses with ``k6 inspect`` when k6 is already installed.

    k6 is never downloaded for this: without it only rendering is checked.
    """
    from perfagent.generator import render

    try:
        _, content = render(model, "k6")
    except Exception as exc:  # noqa: BLE001 - a script that cannot be written fails the check
        return Check("script_valid", False, f"could not write the k6 script: {type(exc).__name__}: {exc}"[:300])
    from perfagent.runner.k6_binary import find_k6

    if find_k6() is None:
        return Check("script_valid", True, "k6 script written (k6 not installed, so not parsed)")
    from perfagent.runner.validator import validate_script

    result = validate_script(content)
    if result.get("ok"):
        return Check("script_valid", True, "k6 script written and parsed by k6 inspect")
    detail = (result.get("detail") or result.get("message") or "").strip().splitlines()
    return Check("script_valid", False, (detail[-1] if detail else "k6 inspect failed")[:300])


def _check_profile(model: LoadModel, request: PlanRequest) -> Check:
    profile = model.load_profile
    problems = []
    if profile.total_seconds != request.duration_seconds:
        problems.append(f"lasts {profile.total_seconds}s, asked {request.duration_seconds}s")
    rate = request.target_request_rate or request.target_iteration_rate
    if rate is not None:
        if profile.arrival_rate != rate:
            problems.append(f"rate {profile.arrival_rate}, asked {rate}")
        if request.target_request_rate is not None and profile.target_request_rate != request.target_request_rate:
            problems.append(
                f"HTTP request rate {profile.target_request_rate}, asked {request.target_request_rate} "
                "(without it the rate counts journeys, not requests)"
            )
        if request.target_iteration_rate is not None and profile.target_request_rate is not None:
            problems.append(
                f"HTTP request rate {profile.target_request_rate} set, but the request asked for "
                f"{request.target_iteration_rate} journeys per second"
            )
    else:
        peak, asked = profile.peak_users, request.max_users
        if profile.type != request.profile_type and not (request.stages or request.executor_options):
            problems.append(f"shape {profile.type.value}, asked {request.profile_type.value}")
        if request.profile_type == LoadProfileType.STRESS and not (request.stages or request.executor_options):
            if not asked <= peak <= math.ceil(asked * STRESS_OVERSHOOT):
                problems.append(f"stress peak {peak}, expected {asked}–{math.ceil(asked * STRESS_OVERSHOOT)}")
        elif peak != asked:
            problems.append(f"peak {peak} users, asked {asked}")
        if request.stages is not None and profile.stages != request.stages:
            problems.append("stages differ from the ones supplied")
        if request.executor_options is not None and profile.executor_options != request.executor_options:
            problems.append("executor differs from the one chosen")
    return Check("profile", not problems, "; ".join(problems) or "matches the request")


def _check_weights(model: LoadModel) -> Check:
    total = sum(sc.weight for sc in model.scenarios)
    return Check("weights_sum", abs(total - 1.0) <= 0.01, f"weights add up to {total:g}")


def _check_pass_rules(model: LoadModel) -> Check:
    metrics = {th.metric: th for th in model.thresholds}
    problems = []
    if not _LATENCY & metrics.keys():
        problems.append("no latency rule")
    error = metrics.get("error_rate")
    if error is None:
        problems.append("no error-rate rule")
    elif error.op in {"<", "<="} and not 0 < error.value <= 0.2:
        problems.append(f"error-rate limit {error.value:g} is not meaningful")
    return Check("pass_rules", not problems, "; ".join(problems) or "latency and error-rate rules")


def _check_unique_names(model: LoadModel) -> Check:
    dupes = sorted(
        {
            step.name
            for sc in model.scenarios
            for step in sc.steps
            if [s.name.strip().lower() for s in sc.steps].count(step.name.strip().lower()) > 1
        }
    )
    return Check("unique_step_names", not dupes, "all distinct" if not dupes else f"repeated: {', '.join(dupes)}")


def _check_order(model: LoadModel, order: list[str]) -> Check:
    for scenario in model.scenarios:
        it = iter(_key(step) for step in scenario.steps)
        if all(any(item == key for key in it) for item in order):
            return Check("step_order", True, f"in order in “{scenario.name}”")
    return Check("step_order", False, "no journey runs " + " → ".join(order) + " in that order")


def _check_own_bodies(model: LoadModel, request: PlanRequest) -> Check:
    missing = [
        f"{ep.method.value} {ep.path} ({ep.description or 'no name'})"
        for ep in request.endpoints
        if ep.example_body is not None
        and not any(
            step.method == ep.method and step.path == ep.path and step.body == ep.example_body
            for sc in model.scenarios
            for step in sc.steps
        )
    ]
    return Check("own_bodies", not missing, "each request sends its own body" if not missing else "; ".join(missing))


def _check_max_scenarios(model: LoadModel, limit: int) -> Check:
    count = len(model.scenarios)
    return Check("max_scenarios", count <= limit, f"{count} journey(s), at most {limit}")


def score_plan(model: LoadModel, case: EvalCase) -> list[Check]:
    """Grade one drafted plan against the case's expectations."""
    expect, request = case.expect, case.request
    checks: list[Check] = []
    if expect.get("grounding"):
        stress = request.profile_type == LoadProfileType.STRESS
        # One check, so the many grounding sub-checks do not outweigh the others.
        # Stress overshoots the peak on purpose; the "profile" expectation judges that.
        failed = [
            f"{c.name} ({c.detail})" if c.detail else c.name
            for c in evaluate_plan(model, request).checks
            if not c.passed and not (stress and c.name == "within_guardrails")
        ]
        checks.append(
            Check(
                "grounding",
                not failed,
                "only the supplied requests, target and rules" if not failed else "; ".join(failed),
            )
        )
    if expect.get("no_blocking_findings"):
        errors = blocking(review_plan(model))
        checks.append(
            Check(
                "no_blocking_findings",
                not errors,
                "nothing blocks approval" if not errors else "; ".join(f.message for f in errors[:3]),
            )
        )
    if expect.get("blocking_findings") is not None:
        wanted = set(expect["blocking_findings"])
        found = {f.code for f in blocking(review_plan(model))}
        checks.append(
            Check(
                "blocking_findings",
                found == wanted,
                f"blocks for {', '.join(sorted(found)) or 'nothing'}"
                + ("" if found == wanted else f"; expected {', '.join(sorted(wanted)) or 'nothing'}"),
            )
        )
    if expect.get("own_bodies"):
        checks.append(_check_own_bodies(model, request))
    checks += _check_captures(model, list(expect.get("captures") or []))
    if expect.get("auth_header"):
        checks.append(_check_auth_header(model, expect["auth_header"]))
    if expect.get("checks_on_writes"):
        checks.append(_check_writes(model))
    if expect.get("think_time"):
        checks.append(_check_think_time(model))
    if expect.get("profile"):
        checks.append(_check_profile(model, request))
    if expect.get("weights_sum"):
        checks.append(_check_weights(model))
    if expect.get("pass_rules"):
        checks.append(_check_pass_rules(model))
    if expect.get("unique_step_names"):
        checks.append(_check_unique_names(model))
    if expect.get("step_order"):
        checks.append(_check_order(model, list(expect["step_order"])))
    if expect.get("max_scenarios") is not None:
        checks.append(_check_max_scenarios(model, int(expect["max_scenarios"])))
    if expect.get("script_valid", True):
        checks.append(_check_script(model))
    return checks


# ---- planners and the runner ---------------------------------------------------------


def rules_planner(request: PlanRequest) -> LoadModel:
    from perfagent.planner.planner import draft_plan_without_ai

    return draft_plan_without_ai(request).load_model


def provider_planner(provider) -> Planner:
    """Plan with the guarded AI planner. Pass a provider from ``build_provider`` or a fake."""
    from perfagent.planner.planner import draft_plan

    def plan(request: PlanRequest) -> LoadModel:
        return draft_plan(request, provider).load_model

    return plan


def _as_model(result) -> LoadModel:
    return result if isinstance(result, LoadModel) else result.load_model


def run_case(case: EvalCase, planner: Planner) -> CaseResult:
    try:
        model = _as_model(planner(case.request.model_copy(deep=True)))
    except Exception as exc:  # a planner failure is a scored result, not a crash
        return CaseResult(case=case, error=f"{type(exc).__name__}: {exc}"[:300])
    return CaseResult(case=case, checks=score_plan(model, case), model=model)


def run_set(
    planner: Planner = rules_planner, cases: Iterable[EvalCase] | None = None, name: str = "rules", workers: int = 1
) -> SetResult:
    """Score every case. With ``workers`` > 1 the cases are drafted side by side (each is an
    independent AI call); results keep the case order."""
    selected = list(cases) if cases is not None else load_cases()
    if workers <= 1 or len(selected) <= 1:
        return SetResult(planner=name, cases=[run_case(case, planner) for case in selected])
    import contextvars
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=min(workers, len(selected)), thread_name_prefix="eval") as pool:
        futures = [pool.submit(contextvars.copy_context().run, run_case, case, planner) for case in selected]
        return SetResult(planner=name, cases=[future.result() for future in futures])


def format_table(result: SetResult) -> str:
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
        lines.append(f"  {name.ljust(22)} {row['passed']}/{row['total']}")
    lines.append("")
    lines.append(f"Planner: {result.planner}   Overall score: {result.score:.0%} over {len(result.cases)} cases")
    return "\n".join(lines)


__all__ = [
    "CASES_DIR",
    "CaseResult",
    "EvalCase",
    "KNOWN_EXPECTATIONS",
    "SetResult",
    "format_table",
    "load_cases",
    "provider_planner",
    "rules_planner",
    "run_case",
    "run_set",
    "score_plan",
]
