"""The Planner: turn a PlanRequest into a validated LoadModel (a PlanArtifact).

Flow:
  1. Build the prompt from the request.
  2. Ask the provider for a LoadModel (Instructor validates it against the schema).
  3. Apply deterministic controls in code — never trusted to the LLM:
       - force the target URL to exactly what was requested
       - replace the load-profile SHAPE with a deterministic ramp
       - collapse duplicate/near-identical scenarios (no fake journeys from thin input)
       - sanity-fix nonsensical thresholds (e.g. "error rate < 100%")
       - auto-add an Authorization header when a token is captured (correlation)
  4. Wrap it as a PlanArtifact ready for the Generator.
"""

from __future__ import annotations

from collections import Counter

from perfagent.contracts.artifacts import PlanArtifact
from perfagent.contracts.load_model import (
    GRPC_METRICS,
    JOURNEY_METRICS,
    PAGE_METRICS,
    WS_METRICS,
    LoadModel,
    LoadProfile,
    Stage,
    Threshold,
)
from perfagent.contracts.secret_refs import check_not_invented
from perfagent.planner.evidence import apply_evidence, frequent_journey
from perfagent.planner.profile import build_profile
from perfagent.planner.prompts import SYSTEM_PROMPT, build_user_prompt
from perfagent.planner.spec import PlanRequest, endpoint_step_name, step_endpoints
from perfagent.providers.base import LLMProvider


def _captured_vars(model: LoadModel) -> set[str]:
    out: set[str] = set()
    for sc in model.scenarios:
        for st in sc.steps:
            for ex in getattr(st, "extract", []) or []:
                out.add(ex.var)
    return out


def _step_signature(scenario) -> tuple:
    """A signature of what a scenario actually does — (method, path) for each step."""
    return tuple((st.method.value, st.path) for st in scenario.steps)


def _collapse_duplicate_scenarios(model: LoadModel) -> LoadModel:
    """Merge scenarios that do the same thing, so the AI can't invent fake journeys.

    Example: given only /login, the AI may produce 'Browsing' and 'Checkout' that both
    just hit /login. That's not two journeys — it's one. We keep the first, sum the
    weights, and drop the duplicates.
    """
    seen: dict[tuple, int] = {}  # signature -> index in kept list
    kept = []
    for sc in model.scenarios:
        sig = _step_signature(sc)
        if sig in seen:
            kept[seen[sig]].weight += sc.weight  # fold weight into the kept one
        else:
            seen[sig] = len(kept)
            kept.append(sc)
    # if we collapsed everything to one scenario, give it a clear generic name
    if len(kept) == 1 and len(model.scenarios) > 1:
        kept[0].name = kept[0].name or "Main journey"
    model.scenarios = kept
    return model


# Sensible bounds for threshold sanity-fixing.
_LATENCY_METRICS = {"p50_ms", "p90_ms", "p95_ms", "p99_ms", "avg_ms", "median_ms", "max_ms"}


def _sanitize_thresholds(model: LoadModel) -> LoadModel:
    """Fix or drop nonsensical thresholds so the pass/fail criteria are meaningful."""
    fixed: list[Threshold] = []
    seen_metrics: set[tuple[str, ...]] = set()
    step_tags = {tag for scenario in model.scenarios for step in scenario.steps for tag in step.tags}
    step_names = {step.name for scenario in model.scenarios for step in scenario.steps}
    journey_names = {scenario.name for scenario in model.scenarios}
    page_names = {page.name for page in model.browser.pages} if model.browser else set()
    browser_steps = {j.name: set(j.step_names()) for j in model.browser.journeys} if model.browser else {}
    for th in model.thresholds:
        key = (th.metric, th.step, th.journey, th.tag, th.page, th.browser_journey, th.browser_step)
        if key in seen_metrics:
            continue  # drop duplicate metric for the same scope
        if (
            (th.step and th.step not in step_names)
            or (th.journey and th.journey not in journey_names)
            or (th.tag and th.tag not in step_tags)
            or (th.page and th.page not in page_names)
            or (th.browser_journey and th.browser_journey not in browser_steps)
            or (th.browser_step and th.browser_step not in browser_steps.get(th.browser_journey, set()))
        ):
            continue  # a rule for a request or journey that is not in the plan
        seen_metrics.add(key)

        if th.metric == "error_rate":
            # error_rate is a fraction 0..1. "< 1" (100%) or "< 0" is meaningless.
            if th.op in ("<", "<="):
                if th.value >= 1.0 or th.value <= 0.0:
                    th.value = 0.05  # default: under 5% errors
            # keep sensible ones as-is
            fixed.append(th)
        elif th.metric in _LATENCY_METRICS:
            # latency must be a positive number of ms
            if th.value <= 0:
                th.value = 500.0
            fixed.append(th)
        elif th.metric == "checks_rate":
            # share of checks that must pass, 0..1, as a lower bound
            if th.op in (">", ">="):
                fixed.append(th)
        elif th.metric in WS_METRICS or th.metric in GRPC_METRICS:
            if th.op in ("<", "<=") and th.value > 0:
                fixed.append(th)
        elif th.metric == "journey_error_rate":
            if th.op in ("<", "<=") and 0 < th.value < 1:
                fixed.append(th)
        elif th.metric in JOURNEY_METRICS:
            if th.op in ("<", "<=") and th.value > 0:
                fixed.append(th)
        elif th.metric in PAGE_METRICS:
            # page speed rules are upper limits on a positive number
            if th.op in ("<", "<=") and th.value > 0:
                fixed.append(th)
        else:
            # unknown metric — drop it (the verdict would be INCONCLUSIVE otherwise)
            continue

    # ensure at least a basic, meaningful pass criterion exists
    if not any(t.metric == "error_rate" and not t.step and not t.journey for t in fixed):
        fixed.append(Threshold(metric="error_rate", op="<", value=0.05))
    if not any(t.metric in _LATENCY_METRICS and not t.step and not t.journey for t in fixed):
        fixed.append(Threshold(metric="p95_ms", op="<=", value=500))

    model.thresholds = fixed
    return model


def _apply_endpoint_inputs(model: LoadModel, request: PlanRequest) -> None:
    """Restore explicit bodies and response checks after guarded planning."""
    matched = step_endpoints(model.scenarios, request.endpoints)
    for scenario in model.scenarios:
        for step in scenario.steps:
            endpoint = matched[id(step)]
            step.headers.update(endpoint.headers)
            step.query_params.update(endpoint.query_params)
            if endpoint.example_body is not None:
                step.body = endpoint.example_body
            if endpoint.assertions is not None:
                step.assertions = [check.model_copy(deep=True) for check in endpoint.assertions]
            _apply_body_inputs(step, endpoint)


def _apply_body_inputs(step, endpoint) -> None:
    """Imported body encoding (raw text, file upload, form) and captures, kept exactly."""
    if endpoint.body_format:
        step.body_format = endpoint.body_format
        step.raw_body = endpoint.raw_body if endpoint.body_format == "raw" else ""
        step.content_type = endpoint.content_type if endpoint.body_format == "raw" else ""
        step.files = list(endpoint.files) if endpoint.body_format == "multipart" else []
    if endpoint.extract:
        known = {item.var for item in step.extract}
        step.extract = [*step.extract, *(item for item in endpoint.extract if item.var not in known)]


def _apply_deterministic_controls(model: LoadModel, request: PlanRequest) -> LoadModel:
    # 1. Target is exactly what was requested.
    model.target_base_url = request.target_base_url
    model.environment = getattr(request, "environment", "") or ""
    model.insecure_tls = getattr(request, "insecure_tls", False)

    # 1b. Restore the user's real bodies (the LLM only saw redacted ones).
    _apply_endpoint_inputs(model, request)

    # 2. Deterministic ramp shape sized to the guard rails.
    model.load_profile = build_profile(
        profile_type=request.profile_type,  # the user's chosen test type wins
        peak_users=request.max_users,
        total_seconds=request.duration_seconds,
    )

    if request.target_request_rate is not None:
        # Schedule the explicit endpoint sequence as one iteration.
        journey = model.scenarios[0]
        matched = step_endpoints(model.scenarios, request.endpoints)
        by_endpoint: dict[int, object] = {}
        by_address: dict[tuple, object] = {}
        for scenario in model.scenarios:
            for step in scenario.steps:
                by_address.setdefault((step.method, step.path), step)
                if id(step) in matched:
                    by_endpoint.setdefault(id(matched[id(step)]), step)
        journey.steps = [
            by_endpoint.get(id(endpoint), by_address[(endpoint.method, endpoint.path)]).model_copy(
                update={
                    **({"body": endpoint.example_body} if endpoint.example_body is not None else {}),
                    **(
                        {"assertions": [check.model_copy(deep=True) for check in endpoint.assertions]}
                        if endpoint.assertions is not None
                        else {}
                    ),
                }
            )
            for endpoint in request.endpoints
        ]
        model.scenarios = [journey]
    if request.target_request_rate is not None or request.target_iteration_rate is not None:
        model.load_profile = LoadProfile(
            stages=[Stage(duration_seconds=request.duration_seconds, target_users=request.max_users)],
            arrival_rate=request.target_request_rate or request.target_iteration_rate,
            target_request_rate=request.target_request_rate,
            pre_allocated_vus=request.max_users,
        )
        if request.ramp_request_rate:
            from perfagent.contracts.load_model import ExecutorOptions, RateStage

            ramp = max(1, request.duration_seconds // 5)
            hold = request.duration_seconds - 2 * ramp
            model.load_profile = LoadProfile(
                stages=model.load_profile.stages,
                target_request_rate=request.target_request_rate,
                pre_allocated_vus=request.max_users,
                executor_options=ExecutorOptions(
                    executor="ramping-arrival-rate",
                    start_rate=0,
                    rate_stages=[
                        RateStage(duration_seconds=ramp, target_rate=request.target_request_rate),
                        RateStage(duration_seconds=hold, target_rate=request.target_request_rate),
                        RateStage(duration_seconds=ramp, target_rate=0),
                    ],
                ),
            )
    elif request.executor_options:
        model.load_profile = LoadProfile(
            stages=[Stage(duration_seconds=request.duration_seconds, target_users=request.max_users)],
            executor_options=request.executor_options,
        )
    elif request.stages is not None:
        model.load_profile.stages = request.stages
    if request.think_time is not None:
        for scenario in model.scenarios:
            scenario.think_time = request.think_time.model_copy()

    # 2b. Import evidence: captures for detected correlations, status/field checks.
    apply_evidence(model, request)

    # 3. Collapse duplicate/near-identical scenarios (no fake journeys from thin input).
    model = _collapse_duplicate_scenarios(model)

    # 4. Make thresholds meaningful.
    if request.thresholds is None:
        _sanitize_thresholds(model)
    else:
        model.thresholds = [rule.model_copy(deep=True) for rule in request.thresholds]

    # 5. Auto-add the Authorization header when an auth token is captured.
    caps = _captured_vars(model)
    auth_var = next((v for v in ("token", "access_token", "jwt", "auth_token", "accessToken") if v in caps), None)
    if auth_var and (request.target_request_rate is None or len(model.scenarios[0].steps) > 1):
        headers = dict(model.headers or {})
        if not any(k.lower() == "authorization" for k in headers):
            headers["Authorization"] = "Bearer ${" + auth_var + "}"
            model.headers = headers

    model.test_intent = request.test_intent

    # 6. Trace the tester's success criteria to checks and pass rules.
    from perfagent.planner.criteria import link_success_criteria

    link_success_criteria(model, request.success_criteria, request.endpoints, tighten_rules=request.thresholds is None)

    return model


class DraftEndpointMismatch(ValueError):
    """The provider did not cover the requested HTTP methods and paths."""


def draft_plan(request: PlanRequest, provider: LLMProvider) -> PlanArtifact:
    user = build_user_prompt(request)
    expected = {(ep.method.value, ep.path) for ep in request.endpoints}
    needed = Counter((ep.method.value, ep.path) for ep in request.endpoints)
    feedback = ""
    for _ in range(2):
        model = provider.structured(response_model=LoadModel, system=SYSTEM_PROMPT, user=user + feedback)
        actual = {step for scenario in model.scenarios for step in _step_signature(scenario)}
        drafted = Counter(step for scenario in model.scenarios for step in _step_signature(scenario))
        merged = sorted(key for key, count in needed.items() if drafted[key] < count)
        if actual == expected and not merged:
            # A secret reference the request did not have would send a stored value somewhere new.
            check_not_invented([request], model)
            model = _apply_deterministic_controls(model, request)
            for scenario, weight in zip(model.scenarios, model.normalised_weights(), strict=True):
                scenario.weight = weight
            return PlanArtifact(load_model=model)
        missing = ", ".join(f"{method} {path}" for method, path in sorted(expected - actual))
        unexpected = ", ".join(f"{method} {path}" for method, path in sorted(actual - expected))
        feedback = f"\nEndpoint coverage mismatch. Missing: {missing or 'none'}. Unexpected: {unexpected or 'none'}."
        if merged:
            feedback += " Keep one step for each supplied request, even when requests share an address: " + ", ".join(
                f"{method} {path} needs {needed[(method, path)]} steps" for method, path in merged
            )
            feedback += "."
    raise DraftEndpointMismatch(feedback.strip())


def draft_plan_without_ai(request: PlanRequest) -> PlanArtifact:
    """A plan built only from what the user supplied, for workspaces without an AI provider.

    One journey runs the requests in the order given, with a short realistic pause and
    the same deterministic load, threshold and target controls as an AI draft. Nothing
    is invented: captures, checks and a second journey are added only from import
    evidence (detected correlations, expected statuses, call counts).
    """
    from perfagent.contracts.load_model import Scenario, Step, ThinkTime

    seen: dict[str, int] = {}
    steps = []
    for endpoint in request.endpoints:
        name = endpoint_step_name(endpoint)
        seen[name] = seen.get(name, 0) + 1
        steps.append(
            Step(
                name=name if seen[name] == 1 else f"{name} ({seen[name]})",
                method=endpoint.method,
                path=endpoint.path,
                body=endpoint.example_body,
                headers=endpoint.headers,
                query_params=endpoint.query_params,
                assertions=endpoint.assertions or [],
            )
        )
        _apply_body_inputs(steps[-1], endpoint)
    think_time = ThinkTime(min_seconds=1.0, max_seconds=3.0)
    scenarios = [Scenario(name="Main journey", weight=1.0, steps=steps, think_time=think_time)]
    extra = frequent_journey(request, steps, think_time)
    if extra is not None:
        scenarios.append(extra)
    model = LoadModel(
        target_base_url=request.target_base_url,
        scenarios=scenarios,
        load_profile=build_profile(
            profile_type=request.profile_type, peak_users=request.max_users, total_seconds=request.duration_seconds
        ),
        thresholds=[],
    )
    return PlanArtifact(load_model=_apply_deterministic_controls(model, request))


__all__ = ["draft_plan", "draft_plan_without_ai", "PlanRequest"]
