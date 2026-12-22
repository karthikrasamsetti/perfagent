"""Why a Verify journey failed, and what to change (AI, after the fixed-rule hints).

The AI reads the failed journey (each request's step, status, failed checks, the fixed-rule
hint and the masked start of the reply) beside the journey's part of the plan, and answers:

  kind         test         the test is wrong (a missing field, a value not saved, a wrong path)
               data         a data-file value is wrong (an expired user, a bad id)
               environment  the site cannot be reached or refuses this machine
               app          the site itself looks broken: there is nothing to change in the test
  cause        one or two plain sentences
  evidence     the reply text or status that shows it
  instruction  for ``test`` only: the plan change, in plain words, previewed through refine

Code then decides what may be offered. Only a ``test`` diagnosis gets a plan change, and a
change that removes steps or checks, loosens pass rules or turns off TLS checks is marked
as weakening the test, so a broken site is never hidden by "fixing" the test.
"""

from __future__ import annotations

import json
import re
from typing import Literal

from pydantic import BaseModel, Field

from perfagent.contracts.load_model import LoadModel

KINDS = ("test", "data", "environment", "app")

SYSTEM_PROMPT = """You diagnose why one journey of a performance test failed its single verification run.

You get the journey's steps from the test plan and what happened to each request: its status,
failed checks, a hint from fixed rules, and the start of the reply (secrets and personal data
were replaced before you see it). When the context has "run", the failure comes from a short
smoke run instead: you get counts, status codes and failed pass rules, but no replies. A pass
rule on response time or error rate failing with every request succeeding is not a "test"
problem. Without replies, never guess which field or value is wrong: when requests failed
with 4xx, use "low" confidence, leave "instruction" empty and say in "next_step" to verify
the test to see the reply.

Decide which kind of problem it is:
- "test": the test sends or checks the wrong thing (missing or misnamed field, wrong path or
  method, a value from an earlier reply not saved or not used, wrong header, a check that
  expects the wrong status or field while the site behaved correctly).
- "data": a value from the test's data file is wrong or used up (unknown user, expired token,
  an id that no longer exists).
- "environment": the site could not be reached, timed out, or refused this machine
  (DNS, TLS, connection refused, firewall, rate limit for this address).
- "app": the site itself looks broken (5xx with a server error, a crash, a reply that
  contradicts its own API). Then nothing in the test should change.

Rules:
- Base the answer only on the evidence given. Quote the reply or status that shows it.
- Never suggest removing a failing step or check, accepting an error status, raising error
  limits or skipping TLS checks to make the run pass.
- "instruction" is only for "test": one plain change to the plan, naming the step, the field
  and the new value, e.g. "In step 'Create order', add the body field sku with the value
  ${sku}". Leave it empty for other kinds.
- A ${name} in the instruction must be one of "values_the_test_has" in the context (values
  saved by earlier steps, data-file columns, generators such as ${uuid}). A value the test does
  not have would be sent empty. Generators make new random values: use them only for values
  that must be new (an email to sign up, an idempotency key), never for an id that must point
  at something that exists (a product, user, order). For those, either use a literal value
  the replies or the plan show,
  or add the step that gets it, e.g. "Before step 'Add to cart', add a step GET /products that
  saves items.0.id as product_id, and in step 'Add to cart' add the body field product_id with
  the value ${product_id}".
- "fix_title" is a short imperative label (under 80 characters).
- "next_step" tells the tester what to do when there is no plan change (for data,
  environment and app), in one sentence.
- Use "low" confidence when the evidence does not show the cause.
"""


class AiVerifyDiagnosis(BaseModel):
    kind: Literal["test", "data", "environment", "app"]
    cause: str = Field(max_length=600)
    evidence: str = Field(default="", max_length=600)
    confidence: Literal["high", "medium", "low"] = "medium"
    fix_title: str = Field(default="", max_length=120)
    instruction: str = Field(default="", max_length=800)
    next_step: str = Field(default="", max_length=400)


def failed_rows(journey: dict) -> list[dict]:
    rows = []
    checks = [check for check in journey.get("checks") or [] if isinstance(check, dict)]
    for index, row in enumerate(journey.get("requests") or []):
        if not isinstance(row, dict):
            continue
        name = str(row.get("name") or "")
        failed_checks = [
            str(check.get("name"))
            for check in checks
            if not check.get("ok") and str(check.get("name", "")).startswith(name + " ")
        ]
        if row.get("ok") and not failed_checks:
            continue
        reply = row.get("reply") if isinstance(row.get("reply"), dict) else {}
        fix = row.get("fix") if isinstance(row.get("fix"), dict) else {}
        rows.append(
            {
                "request": index + 1,
                "step": name[:200],
                "method": str(row.get("method") or "")[:10],
                "status": row.get("status"),
                "error": str(row.get("error") or "")[:300],
                "failed_checks": failed_checks[:10],
                "rule_hint": str(fix.get("title") or "")[:200],
                "reply_type": str(reply.get("content_type") or "")[:120],
                "reply": str(reply.get("body") or "")[:2500],
            }
        )
    return rows


def _scenario(model: LoadModel, journey_name: str):
    for scenario in model.scenarios:
        if scenario.name == journey_name:
            return scenario
    return model.scenarios[0] if len(model.scenarios) == 1 else None


def _top_error_status(codes: dict) -> int | None:
    errors = [(count, code) for code, count in (codes or {}).items() if str(code)[:1] in {"0", "4", "5"} and count]
    if not errors:
        return None
    code = max(errors)[1]
    return int(code) if str(code).isdigit() and int(code) else None


def bot_vendor_label(vendor) -> str:
    from perfagent.generator.k6_bot import VENDOR_LABELS

    return VENDOR_LABELS.get(str(vendor or ""), VENDOR_LABELS["unknown"])


def blocked_message(journey: dict) -> str | None:
    """Why no AI fix is offered when bot protection, not the test, failed the requests (F6)."""
    vendor = journey.get("blocked_by") or next(
        (row["blocked_by"] for row in journey.get("requests") or [] if isinstance(row, dict) and row.get("blocked_by")),
        None,
    )
    if not vendor:
        return None
    return (
        f"The site's bot protection ({vendor}) blocked these requests, so the test itself is not wrong. "
        "Ask the client for a bypass header and add it in Review, or ask them to allow-list the load machines."
    )


def journey_from_run(report: dict) -> dict:
    """A smoke run's report as one journey, in the shape Verify returns, for ``diagnose``.

    A run keeps counts, not replies: each request's row says how many failed and with which
    status codes. ``run`` adds the failed pass rules, which a single Verify pass never has."""
    snapshot = report.get("snapshot") or {}
    endpoints = [e for e in snapshot.get("per_endpoint") or [] if isinstance(e, dict)]
    checks = [
        {"name": str(c.get("name") or ""), "ok": not (c.get("failed") or 0)}
        for c in snapshot.get("checks") or []
        if isinstance(c, dict)
    ]
    requests = []
    for endpoint in endpoints:
        total, failed = endpoint.get("requests") or 0, endpoint.get("failed") or 0
        checks_failed = endpoint.get("checks_failed") or 0
        codes = {str(k): v for k, v in (endpoint.get("status_codes") or {}).items()}
        error = ""
        if failed or checks_failed:
            error = f"{failed} of {total} requests failed, {checks_failed} checks failed; status codes {codes}"
        requests.append(
            {
                "name": str(endpoint.get("name") or "")[:200],
                "ok": not failed and not checks_failed,
                "status": _top_error_status(codes),
                "error": error,
            }
        )
    rules = [
        _rule(check) for check in (report.get("verdict") or {}).get("checks") or [] if check.get("passed") is False
    ]
    scenarios = (report.get("load_model") or {}).get("scenarios") or []
    blocked = snapshot.get("bot_blocked") or []
    return {
        **({"blocked_by": bot_vendor_label(blocked[0].get("vendor"))} if blocked else {}),
        "name": scenarios[0].get("name", "") if len(scenarios) == 1 and isinstance(scenarios[0], dict) else "",
        "completed": report.get("status", "finished") == "finished",
        "ok": all(r["ok"] for r in requests) and all(c["ok"] for c in checks) and not rules,
        "requests": requests,
        "checks": checks,
        "run": {
            "kind": "smoke run",
            "requests": snapshot.get("requests"),
            "error_rate": snapshot.get("error_rate"),
            "failed_rules": rules[:10],
            "note": "A run records counts and status codes, not reply bodies.",
        },
    }


def _rule(check: dict) -> str:
    target, actual = check.get("target"), check.get("actual")
    measured = f" (measured {actual:g})" if isinstance(actual, int | float) else ""
    limit = f" {check.get('op', '')} {target:g}" if isinstance(target, int | float) else ""
    return f"{check.get('metric', 'rule')}{limit}{measured}"[:200]


_GENERATORS = ("uuid", "randomEmail", "randomInt(1,100)", "randomString(8)", "timestamp", "vu", "iter")


def available_values(model: LoadModel) -> dict:
    saved = sorted({extract.var for s in model.scenarios for step in s.steps for extract in step.extract or []})
    return {
        "saved_from_replies": saved[:60],
        "data_file_columns": list(model.data_file.fields)[:60] if model.data_file else [],
        "generators": list(_GENERATORS),
    }


def build_prompt(model: LoadModel, journey: dict) -> str:
    scenario = _scenario(model, str(journey.get("name") or ""))
    steps = scenario.model_dump(mode="json", exclude_none=True) if scenario else {}
    context = {
        "target": model.target_base_url,
        "journey": str(journey.get("name") or "")[:200],
        "completed": bool(journey.get("completed")),
        "uses_data_file": bool(model.data_file),
        "shared_headers": sorted(model.headers),
        "signs_in_with_client_credentials": bool(model.auth),
        "values_the_test_has": available_values(model),
    }
    if isinstance(journey.get("run"), dict):
        context["run"] = journey["run"]
    return (
        "Test context:\n"
        + json.dumps(context, ensure_ascii=False)
        + "\n\nJourney in the plan:\n"
        + json.dumps(steps, ensure_ascii=False)[:40_000]
        + "\n\nWhat failed:\n"
        + json.dumps(failed_rows(journey), ensure_ascii=False, indent=1)[:20_000]
    )


def diagnose(model: LoadModel, journey: dict, provider) -> AiVerifyDiagnosis:
    from perfagent import tracing

    tracing.set_step("verify_diagnosis")
    try:
        result = provider.structured(
            response_model=AiVerifyDiagnosis, system=SYSTEM_PROMPT, user=build_prompt(model, journey)
        )
    finally:
        tracing.set_step("")
    if result.kind != "test":
        result.instruction = ""  # only the test itself is ever changed
    return result


SOURCE_PROMPT = """A fix for a failed performance-test journey needs values the test does not have.
Rewrite the fix as one instruction that FIRST adds the request that gets an existing value from
the site, then uses it. Name the new request's method and path (guess it from how the API names
things, e.g. product_id comes from GET /products), the reply field to save (e.g. items.0.id) and
the name to save it as, and where the step goes. Example: "Before step 'Add to cart', add a step
'List products' GET /products that saves items.0.id as product_id; in step 'Add to cart' add the
body field product_id with the value ${product_id}". Never use a random generator for an id
that must exist. Keep the rest of the original fix."""


class AiSourcedFix(BaseModel):
    instruction: str = Field(max_length=800)


VALUE_TOKEN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


def unsourced(findings: list[dict], before: list[dict]) -> list[str]:
    """Values the change uses that nothing provides (review's unresolved_value), new in the change."""

    def names(rows):
        return {n for row in rows if row.get("code") == "unresolved_value" for n in VALUE_TOKEN.findall(row["message"])}

    return sorted(names(findings) - names(before))


def sourced_instruction(
    model: LoadModel, journey: dict, result: AiVerifyDiagnosis, missing: list[str], provider
) -> str:
    """Ask once more for the fix, this time getting ``missing`` from the site first."""
    from perfagent import tracing

    paths = sorted({f"{step.method.value} {step.path}" for s in model.scenarios for step in s.steps})
    user = (
        "Original fix:\n"
        + result.instruction
        + "\n\nValues it uses that the test does not have: "
        + ", ".join("${" + name + "}" for name in missing)
        + "\n\nRequests in the plan now:\n"
        + "\n".join(paths[:60])
        + "\n\nWhat failed:\n"
        + json.dumps(failed_rows(journey), ensure_ascii=False)[:8000]
    )
    tracing.set_step("verify_diagnosis")
    try:
        return provider.structured(response_model=AiSourcedFix, system=SOURCE_PROMPT, user=user).instruction
    finally:
        tracing.set_step("")


def _checks(model: LoadModel) -> dict[tuple[str, str], list[str]]:
    return {
        (scenario.name, step.name): sorted(assertion.model_dump_json() for assertion in step.assertions)
        for scenario in model.scenarios
        for step in scenario.steps
    }


def weakening(before: LoadModel, after: LoadModel) -> list[str]:
    """How a proposed change makes the test less strict. Empty when it does not."""
    reasons = []
    old_steps = {(scenario.name, step.name) for scenario in before.scenarios for step in scenario.steps}
    new_steps = {(scenario.name, step.name) for scenario in after.scenarios for step in scenario.steps}
    if sum(len(s.steps) for s in after.scenarios) < sum(len(s.steps) for s in before.scenarios) or (
        len(after.scenarios) < len(before.scenarios)
    ):
        reasons.append("It removes a step.")
    old_checks, new_checks = _checks(before), _checks(after)
    for key, checks in old_checks.items():
        if key in new_steps and not set(checks) <= set(new_checks.get(key, [])):
            reasons.append(f"It removes or changes a check in “{key[1]}”.")
    if [t.model_dump() for t in after.thresholds] != [t.model_dump() for t in before.thresholds]:
        reasons.append("It changes the pass rules.")
    if [c.model_dump() for c in after.success_criteria] != [c.model_dump() for c in before.success_criteria]:
        reasons.append("It changes the requirements.")
    if after.insecure_tls and not before.insecure_tls:
        reasons.append("It turns off certificate checks.")
    if not old_steps <= new_steps and "It removes a step." not in reasons:
        reasons.append("It removes or renames a step.")
    return reasons


__all__ = [
    "KINDS",
    "SYSTEM_PROMPT",
    "AiVerifyDiagnosis",
    "VALUE_TOKEN",
    "available_values",
    "build_prompt",
    "diagnose",
    "failed_rows",
    "journey_from_run",
    "sourced_instruction",
    "unsourced",
    "weakening",
]
