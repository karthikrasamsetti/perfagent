"""Evaluate release budgets against an approved, comparable full run."""

from decimal import Decimal
from math import isfinite

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ReleaseBudgets(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    max_p95_ms: float | None = Field(default=None, gt=0, le=3_600_000)
    max_error_percent: float | None = Field(default=None, ge=0, le=100)
    min_rps: float | None = Field(default=None, gt=0, le=1_000_000)
    max_p95_regression_percent: float | None = Field(default=None, ge=0, le=1000)
    # Each request's own p95 against the same request in the baseline. The first applies to every
    # request without its own limit; the second names requests (by step name) with their own limit.
    max_request_p95_regression_percent: float | None = Field(default=None, ge=0, le=1000)
    request_p95_regression_percent: dict[str, float] = Field(default_factory=dict, max_length=100)

    @model_validator(mode="after")
    def require_budget(self):
        for name, limit in self.request_p95_regression_percent.items():
            if not name.strip() or len(name) > 300:
                raise ValueError("Name each request budget by its request name (300 characters at most).")
            if not (isfinite(limit) and 0 <= limit <= 1000):
                raise ValueError(f"The p95 increase for {name!r} must be between 0 and 1000%.")
        if all(value is None or value == {} for value in self.model_dump().values()):
            raise ValueError("Add at least one release budget.")
        return self

    @property
    def compares_requests(self) -> bool:
        return self.max_request_p95_regression_percent is not None or bool(self.request_p95_regression_percent)


def environment(report: dict) -> str:
    return (report.get("execution", {}).get("environment") or "").strip().lower()


def _measurement(value):
    return value if type(value) in (int, float) and isfinite(value) and value >= 0 else None


def measurements(report: dict) -> dict:
    snapshot = report.get("snapshot") or {}
    latency = snapshot.get("latency") or {}
    if not snapshot.get("requests"):
        return {}
    error = _measurement(snapshot.get("error_rate"))
    return {
        "p95_ms": _measurement(latency.get("p95_ms")) if latency.get("samples") != 0 else None,
        "error_percent": float(Decimal(str(error)) * 100) if error is not None else None,
        "rps": _measurement(snapshot.get("rps")),
    }


def request_p95(report: dict) -> dict[str, float]:
    """Measured p95 per request name, for requests that ran."""
    result = {}
    for item in (report.get("snapshot") or {}).get("per_endpoint") or []:
        value = _measurement(item.get("p95_ms"))
        if item.get("name") and item.get("requests") and value is not None:
            result[item["name"]] = value
    return result


def _change_percent(before, after):
    if not before or after is None:
        return None
    reference = Decimal(str(before))
    return float((Decimal(str(after)) - reference) / reference * 100)


def full_measurement(report: dict) -> bool:
    execution = report.get("execution") or {}
    return bool(
        report.get("status") == "finished"
        and (
            (execution.get("mode", "full") == "full" and execution.get("workload_version"))
            or (execution.get("mode") == "external" and execution.get("source") == "ci_summary")
        )
        and any(value is not None for value in measurements(report).values())
    )


def compatible(candidate: dict, baseline: dict) -> bool:
    return (
        full_measurement(candidate)
        and full_measurement(baseline)
        and candidate.get("target") == baseline.get("target")
        and candidate.get("tool", "k6") == baseline.get("tool", "k6")
        and environment(candidate) == environment(baseline)
        and bool(candidate["execution"].get("workload_version"))
        and candidate["execution"].get("mode", "full") == baseline["execution"].get("mode", "full")
        and candidate["execution"]["workload_version"] == baseline["execution"].get("workload_version")
    )


def evaluate_release(candidate: dict, baseline: dict, budgets: ReleaseBudgets, *, comparable: bool) -> dict:
    observed = measurements(candidate)
    reference = measurements(baseline) if comparable else {}
    rules = []

    def check(name, actual, limit, op, unit):
        if limit is None:
            return
        if actual is None:
            passed = None
        elif op == "≤":
            passed = actual <= limit
        else:
            passed = actual >= limit
        rules.append(
            {
                "name": name,
                "actual": actual,
                "limit": limit,
                "op": op,
                "unit": unit,
                "passed": passed,
            }
        )

    if full_measurement(candidate):
        check("p95 latency", observed.get("p95_ms"), budgets.max_p95_ms, "≤", "ms")
        check("Request error rate", observed.get("error_percent"), budgets.max_error_percent, "≤", "%")
        check("Request throughput", observed.get("rps"), budgets.min_rps, "≥", "req/s")
        delta = _change_percent(reference.get("p95_ms"), observed.get("p95_ms"))
        check("p95 change from baseline", delta, budgets.max_p95_regression_percent, "≤", "%")
        if budgets.compares_requests:
            after_by_name = request_p95(candidate)
            before_by_name = request_p95(baseline) if comparable else {}
            named = budgets.request_p95_regression_percent
            for name in sorted(named, key=str.casefold):
                change = _change_percent(before_by_name.get(name), after_by_name.get(name))
                check("p95 change · " + name, change, named[name], "≤", "%")
            if budgets.max_request_p95_regression_percent is not None:
                changes = [
                    (name, _change_percent(before_by_name.get(name), after))
                    for name, after in after_by_name.items()
                    if name not in named
                ]
                worst = max((item for item in changes if item[1] is not None), key=lambda item: item[1], default=None)
                check(
                    "Largest request p95 change" + (" · " + worst[0] if worst else ""),
                    worst[1] if worst else None,
                    budgets.max_request_p95_regression_percent,
                    "≤",
                    "%",
                )

    threshold = candidate.get("verdict", {}).get("overall_passed")
    failed = next((rule for rule in rules if rule["passed"] is False), None)
    if not full_measurement(candidate):
        status, reason = (
            "needs_evidence",
            "A completed full run with request measurements is required.",
        )
    elif failed:
        status, reason = "blocked", failed["name"] + " breached its release budget."
    elif threshold is False:
        status, reason = "blocked", "The candidate breached a k6 threshold."
    elif not comparable:
        status, reason = (
            "needs_evidence",
            "An earlier approved run with the same target and workload is required.",
        )
    elif candidate.get("snapshot", {}).get("dropped_iterations", 0):
        status, reason = (
            "needs_evidence",
            "k6 dropped iterations. Confirm the intended load with another run.",
        )
    elif threshold is None and candidate.get("verdict", {}).get("checks"):
        status, reason = "needs_evidence", "A k6 threshold could not be evaluated."
    elif any(rule["passed"] is None for rule in rules):
        status, reason = "needs_evidence", "A metric required by the release budget is unavailable."
    else:
        status, reason = (
            "ready",
            "All configured release budgets passed under a comparable workload.",
        )

    execution = candidate.get("execution") or {}
    target = execution.get("target_request_rate") if not execution.get("script_edited") else None
    return {
        "status": status,
        "reason": reason,
        "rules": rules,
        "candidate_rps": observed.get("rps"),
        "target_rps": target,
    }
