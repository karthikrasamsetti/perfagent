"""The assumptions behind a drafted plan, each labeled with where it came from.

  you       — the user supplied it (target, load, bodies, checks, pass rules)
  inferred  — derived from evidence (an imported spec or recording) or proposed by the AI
  default   — a PerfAgent default the user has not changed (think time, pass rules, shape)

Computed deterministically from the request and the drafted plan; nothing calls an LLM.
"""

from __future__ import annotations

from perfagent.contracts.load_model import LoadModel
from perfagent.plan_summary import duration_text, seconds_text, threshold_text
from perfagent.planner.evidence import FREQUENT_JOURNEY
from perfagent.planner.spec import PlanRequest

_ORIGIN = {"openapi": "the OpenAPI spec", "postman": "the Postman collection", "har": "the recording"}
_DEFAULT_RULES = {("p95_ms", "<=", 500.0), ("error_rate", "<", 0.05)}


def _item(text: str, source: str, field: str | None = None) -> dict:
    out = {"text": text, "source": source}
    if field:
        out["field"] = field
    return out


def _load_items(request: PlanRequest, model: LoadModel) -> list[dict]:
    given = request.model_fields_set
    profile = model.load_profile
    total = duration_text(profile.total_seconds)
    if profile.request_hold:
        ramp, hold = profile.request_hold
        return [
            _item(
                f"Ramp for {ramp} s, hold {profile.target_request_rate} HTTP requests/s for {hold} s, then ramp down.",
                "you",
                "load_profile",
            )
        ]
    if request.target_request_rate is not None:
        return [
            _item(
                f"{request.target_request_rate} requests per second for {total}"
                + (", from your traffic sample" if request.traffic_sample_rate else "")
                + ".",
                "you",
                "load_profile",
            )
        ]
    if request.target_iteration_rate is not None:
        return [_item(f"{request.target_iteration_rate} journey starts per second for {total}.", "you", "load_profile")]
    if request.executor_options is not None:
        return [
            _item(
                f"The {request.executor_options.executor} schedule with {request.max_users} virtual users for {total}.",
                "you",
                "load_profile",
            )
        ]
    if request.stages is not None:
        return [
            _item(
                f"The {len(request.stages)} load stage(s) you set, peaking at {request.max_users} virtual "
                f"users over {total}.",
                "you",
                "load_profile.stages",
            )
        ]
    items = [
        _item(
            f"Peak of {request.max_users} virtual users.",
            "you" if "max_users" in given else "default",
            "load_profile.stages",
        ),
        _item(f"Test length {total}.", "you" if "duration_seconds" in given else "default", "load_profile.stages"),
    ]
    kind = request.profile_type.value
    if "profile_type" in given:
        items.append(
            _item(
                f"The {kind} shape is the test type you chose; PerfAgent sets the stage lengths.",
                "you",
                "load_profile.type",
            )
        )
    else:
        items.append(
            _item(
                "The standard ramp: up over the first 20%, steady for 60%, down over the last 20%.",
                "default",
                "load_profile.type",
            )
        )
    return items


def plan_assumptions(request: PlanRequest, model: LoadModel, drafted_by: str = "rules") -> list[dict]:
    """A list of {text, source: you|inferred|default, field?} for the Review screen."""
    ai = drafted_by == "ai"
    endpoints = {(ep.method.value, ep.path): ep for ep in request.endpoints}
    items = [_item(f"Traffic goes to {model.target_base_url}.", "you", "target_base_url")]
    if model.environment:
        items.append(_item(f"Environment “{model.environment}”.", "you", "environment"))
    if model.insecure_tls:
        items.append(_item("TLS certificates are not verified (test hosts only).", "you", "insecure_tls"))
    items += _load_items(request, model)

    # Journeys and weights.
    if request.target_request_rate is not None:
        items.append(
            _item(
                "One journey runs every request in the order given, so the request rate can be held.",
                "default",
                "scenarios",
            )
        )
    elif ai:
        counted = all(ep.call_count for ep in request.endpoints)
        items.append(
            _item(
                f"The AI grouped the requests into {len(model.scenarios)} journey"
                f"{'s' if len(model.scenarios) != 1 else ''} and chose their weights"
                + (" using the call counts from the import." if counted else "."),
                "inferred",
                "scenarios",
            )
        )
    else:
        items.append(_item("One journey runs your requests in the order you gave.", "default", "scenarios[0]"))
        for index, scenario in enumerate(model.scenarios):
            if scenario.name == FREQUENT_JOURNEY:
                items.append(
                    _item(
                        f"“{FREQUENT_JOURNEY}” repeats the requests that were called far more often than the rest "
                        f"in the import, at weight {scenario.weight:g} against 1 for the main journey.",
                        "inferred",
                        f"scenarios[{index}].weight",
                    )
                )

    # Think time.
    for index, scenario in enumerate(model.scenarios):
        low, high = scenario.think_time.min_seconds, scenario.think_time.max_seconds
        pause = f"{seconds_text(low)}–{seconds_text(high)} s" if low != high else f"{seconds_text(low)} s"
        if ai:
            items.append(
                _item(
                    f"The AI chose a pause of {pause} between requests in “{scenario.name}”.",
                    "inferred",
                    f"scenarios[{index}].think_time",
                )
            )
        elif index == 0:
            items.append(
                _item(
                    f"Users pause {pause} between requests (the default; change it per journey).",
                    "default",
                    "scenarios[0].think_time",
                )
            )

    # Bodies and checks, once per distinct request.
    seen: set[tuple[str, str]] = set()
    user_bodies = user_checks = default_checks = ai_bodies = 0
    for si, scenario in enumerate(model.scenarios):
        for sti, step in enumerate(scenario.steps):
            key = (step.method.value, step.path)
            if key in seen:
                continue
            seen.add(key)
            endpoint = endpoints.get(key)
            if endpoint is None:
                continue
            if endpoint.example_body is not None:
                user_bodies += 1
            elif step.body is not None:
                ai_bodies += 1
            if endpoint.assertions is not None:
                user_checks += 1
            elif not step.assertions:
                default_checks += 1
            elif endpoint.success_status() or endpoint.response_fields or endpoint.correlations:
                origin = _ORIGIN.get(endpoint.evidence_source or "", "the import")
                what = ", ".join(_check_text(a) for a in step.assertions)
                items.append(
                    _item(
                        f"{key[0]} {step.path}: checks {what}, from {origin}" + (" and the AI." if ai else "."),
                        "inferred",
                        f"scenarios[{si}].steps[{sti}].assertions",
                    )
                )
            else:
                items.append(
                    _item(
                        f"{key[0]} {step.path}: the AI suggested checks; confirm them against a real response.",
                        "inferred",
                        f"scenarios[{si}].steps[{sti}].assertions",
                    )
                )
            for extract in step.extract or []:
                items.append(_capture_item(extract, step, endpoints, si, sti))
    if user_bodies:
        items.append(
            _item(f"Request bodies for {user_bodies} request{'s' if user_bodies != 1 else ''} are yours.", "you")
        )
    if ai_bodies:
        items.append(
            _item(f"The AI wrote example bodies for {ai_bodies} request{'s' if ai_bodies != 1 else ''}.", "inferred")
        )
    if user_checks:
        items.append(_item(f"Checks on {user_checks} request{'s' if user_checks != 1 else ''} are yours.", "you"))
    if default_checks:
        items.append(
            _item(
                f"{default_checks} request{'s' if default_checks != 1 else ''} only "
                f"{'use' if default_checks != 1 else 'uses'} the default check: status 200–399.",
                "default",
            )
        )

    # Headers that carry captured values.
    for name, value in (model.headers or {}).items():
        if "${" not in value:
            continue
        detected = any(
            link.used_in == "header" and link.field.lower() == name.lower()
            for ep in request.endpoints
            for link in ep.correlations or []
        )
        items.append(
            _item(
                f"Header {name}: {value} is sent on every request"
                + (", as seen in the import." if detected else ", because a login token is captured."),
                "inferred",
                f"headers.{name}",
            )
        )

    # Pass rules.
    if request.thresholds is not None:
        items.append(_item("The pass rules are yours.", "you", "thresholds"))
    else:
        rules = " and ".join(threshold_text(th) for th in model.thresholds)
        is_default = {(th.metric, th.op, float(th.value)) for th in model.thresholds} == _DEFAULT_RULES
        items.append(
            _item(
                f"Pass rules: {rules}"
                + (" (the defaults)." if is_default else ", proposed by the AI and checked by code."),
                "default" if is_default else "inferred",
                "thresholds",
            )
        )
    return items


def _check_text(assertion) -> str:
    if assertion.kind == "status":
        return f"status {assertion.value}"
    if assertion.kind == "json_path" and assertion.op == "exists":
        return f"field “{assertion.path}” exists"
    if assertion.kind == "json_path":
        return f"field “{assertion.path}” {assertion.op} {assertion.value}"
    return assertion.kind.replace("_", " ")


def _capture_item(extract, step, endpoints, si: int, sti: int) -> dict:
    field = f"scenarios[{si}].steps[{sti}].extract"
    where = f"{'header' if extract.source == 'header' else 'field'} “{extract.path}”"
    for endpoint in endpoints.values():
        for link in endpoint.correlations or []:
            if link.var == extract.var and link.from_path == step.path and link.from_method == step.method:
                origin = _ORIGIN.get(endpoint.evidence_source or "", "the import")
                return _item(
                    f"${{{extract.var}}} is saved from {step.method.value} {step.path} ({where}) and sent "
                    f"by {endpoint.method.value} {endpoint.path}, as seen in {origin}.",
                    "inferred",
                    field,
                )
    return _item(
        f"${{{extract.var}}} is saved from {step.method.value} {step.path} ({where}); confirm the response "
        "really has it.",
        "inferred",
        field,
    )


__all__ = ["plan_assumptions"]
