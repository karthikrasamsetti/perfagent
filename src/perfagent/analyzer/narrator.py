"""Narrate a finished run in plain English for stakeholders.

The narration is the ONLY place the LLM is involved in analysis, and it is given
the already-computed numbers and verdict — it explains them, it does not compute
them. If no provider is configured, a deterministic template summary is used
instead, so a report can always be produced.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from perfagent.analyzer.verdict import format_threshold_value, threshold_label
from perfagent.providers.base import LLMProvider


class Narrative(BaseModel):
    """Structured narration so we can render it cleanly and keep it grounded."""

    headline: str = Field(..., description="One-sentence verdict in plain language.")
    summary: str = Field(..., description="2-4 sentences explaining what happened.")
    observations: list[str] = Field(default_factory=list, description="Bullet points on notable findings.")
    recommendations: list[str] = Field(
        default_factory=list, description="Suggested next steps (hypotheses, not proven)."
    )


_SYSTEM = """\
You explain the results of a performance test to non-expert stakeholders. You are \
given the computed metrics and the pass/fail verdict — these are FACTS you must not \
change. Write a clear, honest, plain-language explanation.

Rules:
- Use ONLY the numbers provided. Never invent or estimate figures.
- Be plain and non-alarmist. Explain what the numbers mean in practice.
- Describe this run’s k6 thresholds. Release readiness and regression budgets are separate decisions.
- Describe measured throughput. Only call it acceptable if a provided threshold evaluates it.
- Error-rate targets and measurements include percent signs. Preserve their units.
- Recommendations are hypotheses to investigate, not proven causes. Phrase them as \
suggestions ("consider", "investigate"), never as certainties.
- When an endpoint investigation is supplied, link the next check to its observed status and count.
- Suggest changing one variable per experiment. Attribute resource saturation only when supporting server telemetry is supplied.
- Keep it concise.
"""


def _verdict_word(passed) -> str:
    if passed is True:
        return "PASS"
    if passed is False:
        return "FAIL"
    return "INCONCLUSIVE"


def _measured(value, unit: str = "", *, percent: bool = False) -> str:
    if value is None:
        return "unavailable"
    return f"{value:.2%}" if percent else f"{value}{unit}"


def _facts_block(target: str, snapshot: dict, verdict: dict) -> str:
    lat = snapshot.get("latency") or {}
    lines = [
        f"Target: {target}",
        f"Total requests: {_measured(snapshot.get('requests'))}",
        f"Failed requests: {_measured(snapshot.get('failed'))}",
        f"Error rate: {_measured(snapshot.get('error_rate'), percent=True)}",
        f"Throughput: {_measured(snapshot.get('rps'), ' requests/sec')}",
        *(
            f"Latency {label}: {_measured(lat.get(label + '_ms'), ' ms')}"
            for label in ("avg", "p50", "p95", "p99", "max")
        ),
        "",
        f"Overall verdict: {_verdict_word(verdict.get('overall_passed'))}",
        "Threshold checks:",
    ]
    for c in verdict.get("checks", []):
        status = "PASS" if c["passed"] else "FAIL" if c["passed"] is False else "N/A"
        lines.append(
            f"  - {threshold_label(c)} {c['op']} {format_threshold_value(c['metric'], c['target'])}"
            f" | actual {format_threshold_value(c['metric'], c['actual'])} | {status}"
        )
    lines.append("")
    if snapshot.get("traffic_objective"):
        lines.append(snapshot["traffic_objective"])
    from perfagent.analyzer.report_evidence import failure_follow_up, failure_groups, status_breakdown

    for row in status_breakdown(snapshot):
        lines.append(f"HTTP {row['status']}: {row['count']} requests ({row['percent']}% of all requests)")
    if follow := failure_follow_up(failure_groups(snapshot)):
        lines.append(
            f"Investigation supported by {follow['signal']} × {follow['count']} at {follow['endpoint']}: {follow['action']}"
        )
    lines.append("Per-endpoint:")
    for e in snapshot.get("per_endpoint", []):
        lines.append(
            f"  - {e['name']}: {e['requests']} reqs, {e['failed']} failed, avg {e['avg_ms']}ms, p95 {e['p95_ms']}ms"
        )
    if decision := snapshot.get("release_decision"):
        lines.append("Release decision: " + str(decision.get("status")))
        lines.append(str(decision.get("reason", "")))
        for rule in decision.get("rules", []):
            lines.append(
                f"{rule['name']}: {rule.get('actual')} {rule['unit']}; budget {rule['op']} {rule['limit']} {rule['unit']}."
            )
    if snapshot.get("evidence_scope"):
        lines.append(snapshot["evidence_scope"])
    return "\n".join(lines)


def _fallback_narrative(target: str, snapshot: dict, verdict: dict) -> Narrative:
    passed = verdict.get("overall_passed")
    lat = snapshot.get("latency") or {}
    reqs = _measured(snapshot.get("requests"))
    err = _measured(snapshot.get("error_rate"), percent=True)
    p95 = _measured(lat.get("p95_ms"), " ms")

    if passed is True:
        headline = f"The test PASSED: {target} met all performance thresholds."
    elif passed is False:
        headline = f"The test FAILED: {target} missed one or more thresholds."
    else:
        headline = f"The test ran against {target}; no thresholds were evaluable."

    summary = f"Requests recorded: {reqs}. Error rate: {err}. p95 latency: {p95}. "
    if snapshot.get("traffic_objective"):
        summary += snapshot["traffic_objective"] + " "
    checks = verdict.get("checks", [])
    failed_checks = [check for check in checks if check["passed"] is False]
    display_checks = failed_checks if failed_checks else checks
    for check in display_checks[:4]:
        metric = check["metric"]
        label = threshold_label(check)
        target_value = format_threshold_value(metric, check["target"])
        actual_value = format_threshold_value(metric, check["actual"])
        outcome = {True: "passed", False: "failed", None: "was inconclusive"}[check["passed"]]
        if check["target"] is None:
            summary += f"{label} {outcome}. "
        else:
            summary += f"{label} {check['op']} {target_value} {outcome} (measured {actual_value}). "
    if len(display_checks) > 4:
        summary += "See threshold results for the remaining rules. "
    if passed is None:
        summary += "A final pass/fail verdict is unavailable."

    observations = []
    for e in snapshot.get("per_endpoint", []):
        if e["failed"] > 0:
            observations.append(f"{e['name']} had {e['failed']} failed request(s) out of {e['requests']}.")
    if not observations and snapshot.get("per_endpoint"):
        observations.append("No endpoint returned errors during the run.")

    return Narrative(
        headline=headline,
        summary=summary,
        observations=observations,
        recommendations=[]
        if passed
        else [
            "Investigate the endpoint(s) contributing most to the missed threshold.",
        ],
    )


def narrate(
    target: str,
    snapshot: dict,
    verdict: dict,
    provider: LLMProvider | None,
    *,
    fallback_on_error: bool = True,
) -> Narrative:
    """Produce a stakeholder narrative. Uses the LLM if available, else a fallback."""
    if provider is None:
        return _fallback_narrative(target, snapshot, verdict)

    facts = _facts_block(target, snapshot, verdict)
    user = "Here are the computed results of a performance test. Write the explanation.\n\n" + facts
    try:
        narrative = provider.structured(response_model=Narrative, system=_SYSTEM, user=user)
    except Exception:  # noqa: BLE001
        if not fallback_on_error:
            raise
        return _fallback_narrative(target, snapshot, verdict)
    from perfagent.evaluation import evaluate_report

    text = " ".join([narrative.headline, narrative.summary, *narrative.observations, *narrative.recommendations])
    if not evaluate_report(text, snapshot, verdict).grounded:
        return _fallback_narrative(target, snapshot, verdict)
    return narrative
