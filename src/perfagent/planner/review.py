"""Review findings for a LoadModel, computed on the server.

The same findings are shown while a user edits the plan and checked again when the
plan is approved, so a script is never generated with a request value that would be
sent empty or a capture that runs after it is needed.

Severity:
  error    the generated script would send something wrong; approval is refused
  warning  the script runs, but the result may not mean what the user expects
  info     a suggestion that makes the test more useful
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass
from urllib.parse import urlsplit

from perfagent.contracts.load_model import LoadModel
from perfagent.generator.generators import is_generator

_PLACEHOLDER = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*(?:\([^}]*\))?)\}")
_POSTMAN = re.compile(r"\{\{\s*\$?([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")
_WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


@dataclass(frozen=True)
class Finding:
    severity: str
    code: str
    message: str
    scenario: int | None = None
    step: int | None = None
    field: str | None = None

    def to_dict(self) -> dict:
        return {key: value for key, value in asdict(self).items() if value is not None}


def _strings(value, label):
    """Yield (field label, text) for every string inside a JSON-like value."""
    if isinstance(value, str):
        yield label, value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from _strings(item, f"{label}.{key}" if label else str(key))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _strings(item, f"{label}[{index}]")


def _tokens(text: str) -> list[str]:
    names = [match.group(1) for match in _PLACEHOLDER.finditer(text)]
    names += [match.group(1) for match in _POSTMAN.finditer(text)]
    return names


def review_plan(model: LoadModel) -> list[Finding]:
    findings: list[Finding] = []
    columns = set(model.data_file.fields) if model.data_file else set()
    captured_anywhere: dict[str, tuple[int, int]] = {}
    for si, scenario in enumerate(model.scenarios):
        for sti, step in enumerate(scenario.steps):
            for extract in step.extract or []:
                captured_anywhere.setdefault(extract.var, (si, sti))
    used: set[str] = set()

    def resolve(token, available, si, sti, field):
        if is_generator(token):
            return
        name = token.split("(")[0]
        used.add(name)
        if name in available or name in columns:
            return
        if name in captured_anywhere:
            where_si, where_sti = captured_anywhere[name]
            place = f"step {where_sti + 1}" if where_si == si else f"journey “{model.scenarios[where_si].name}”"
            findings.append(
                Finding(
                    "error",
                    "capture_order",
                    f"${{{name}}} in {field} is captured later, in {place}. Move the capture before this "
                    "request; captured values only exist after the request that saves them.",
                    si,
                    sti,
                    field,
                )
            )
            return
        findings.append(
            Finding(
                "error",
                "unresolved_value",
                f"${{{name}}} in {field} has no source, so it would be sent empty. Capture it from an "
                "earlier response, add it as a dataset column, or replace it with a generated value.",
                si,
                sti,
                field,
            )
        )

    header_reported: set[tuple[str, str]] = set()

    def check_headers(si, sti, available):
        """Headers go with every request; judge each header token once per journey."""
        for header, value in model.headers.items():
            for token in _tokens(value):
                if is_generator(token):
                    continue
                name = token.split("(")[0]
                used.add(name)
                if name in available or name in columns:
                    continue
                key = (header, name)
                if key in header_reported:
                    continue
                header_reported.add(key)
                captured_here = [
                    index
                    for index, step in enumerate(model.scenarios[si].steps)
                    if any(extract.var == name for extract in step.extract or [])
                ]
                if captured_here and captured_here[0] == sti:
                    continue  # the login step itself sends it empty before saving the token: nothing to look at
                if captured_here:
                    findings.append(
                        Finding(
                            "warning",
                            "header_before_capture",
                            f"Header {header} uses ${{{name}}}, captured in step {captured_here[0] + 1} of "
                            f"“{model.scenarios[si].name}”. Requests before that step send the header empty, "
                            "which is normal for a login request.",
                            si,
                            sti,
                            f"header {header}",
                        )
                    )
                elif name in captured_anywhere:
                    resolve(token, available, si, sti, f"header {header}")
                else:
                    findings.append(
                        Finding(
                            "error",
                            "unresolved_value",
                            f"${{{name}}} in header {header} has no source, so it would be sent empty. Capture it "
                            "from a login response, add it as a dataset column, or set the header value directly.",
                            None,
                            None,
                            f"header {header}",
                        )
                    )

    signed_in = {model.auth.var} if model.auth else set()
    for si, scenario in enumerate(model.scenarios):
        available: set[str] = set(signed_in)  # the sign-in helper's token exists from the start
        for sti, step in enumerate(scenario.steps):
            fields = [("path", step.path), *step.headers.items(), *step.query_params.items()]
            if step.body_format == "raw":
                fields.append(("body text", step.raw_body))
            elif step.body:
                fields += list(_strings(step.body, "body"))
            if step.graphql_query:
                fields.append(("GraphQL query", step.graphql_query))
            if step.ws:
                fields += [(f"WebSocket message {index + 1}", m.text) for index, m in enumerate(step.ws.messages)]
            if step.grpc:
                fields += list(_strings(step.grpc.message, "gRPC message"))
                for index, message in enumerate(step.grpc.messages):
                    fields += list(_strings(message, f"gRPC message {index + 1}"))
                fields += [(f"gRPC metadata {key}", value) for key, value in step.grpc.metadata.items()]
            check_headers(si, sti, available)
            for field, text in fields:
                for token in _tokens(text):
                    resolve(token, available, si, sti, field)
            for extract in step.extract or []:
                available.add(extract.var)

            if step.body and step.method.value == "GET":
                findings.append(
                    Finding(
                        "warning",
                        "body_on_get",
                        "GET requests normally have no body; many servers ignore it.",
                        si,
                        sti,
                        "body",
                    )
                )
            for index, check in enumerate(step.assertions or []):
                numeric = check.kind in {"status", "response_time"} or (
                    check.kind == "json_path" and check.op in {"gt", "lt"}
                )
                if numeric and not re.fullmatch(r"-?\d+(\.\d+)?", str(check.value or "").strip()):
                    what = {
                        "status": "a status code such as 200",
                        "response_time": "a number of milliseconds such as 800",
                    }.get(check.kind, "a number")
                    findings.append(
                        Finding(
                            "error",
                            "check_not_a_number",
                            f"Check {index + 1} needs {what}, but has “{check.value or ''}”. As written it would always fail.",
                            si,
                            sti,
                            f"assertions[{index}].value",
                        )
                    )
            if step.kind == "grpc" and not step.grpc.proto:
                findings.append(
                    Finding(
                        "info",
                        "grpc_reflection",
                        "gRPC calls find the method through server reflection. Turn reflection on in the "
                        "service, or add the service's .proto file to this step.",
                        si,
                        sti,
                        "grpc",
                    )
                )
            if not step.assertions and step.is_http:
                severity = "warning" if step.method.value in _WRITE_METHODS else "info"
                findings.append(
                    Finding(
                        severity,
                        "no_checks",
                        "Only the default status check runs. Add a check on the response (a field that must "
                        "exist or a value it must contain) so a wrong but successful response fails the test.",
                        si,
                        sti,
                        "checks",
                    )
                )
        names = [step.name.strip().lower() for step in scenario.steps]
        for sti, name in enumerate(names):
            if name and names.index(name) != sti:
                findings.append(
                    Finding(
                        "warning",
                        "duplicate_step_name",
                        f"Two requests in “{scenario.name}” are named “{scenario.steps[sti].name}”. "
                        "Their timings are merged in the report; give each a distinct name.",
                        si,
                        sti,
                        "name",
                    )
                )
        think = scenario.think_time
        if think.min_seconds > think.max_seconds:
            findings.append(
                Finding(
                    "error",
                    "think_time_order",
                    "Minimum think time is longer than the maximum.",
                    si,
                    None,
                    "think_time",
                )
            )
        elif (
            think.max_seconds == 0
            and not model.load_profile.arrival_rate
            and not (
                model.load_profile.executor_options
                and model.load_profile.executor_options.executor == "ramping-arrival-rate"
            )
        ):
            findings.append(
                Finding(
                    "warning",
                    "no_think_time",
                    f"“{scenario.name}” has no pause between requests, so each virtual user sends requests "
                    "back to back. Real users pause; add think time unless you are measuring raw capacity.",
                    si,
                    None,
                    "think_time",
                )
            )

    for si, scenario in enumerate(model.scenarios):
        once = scenario.setup_steps
        if once and not any(step.extract for step in once):
            findings.append(
                Finding(
                    "info",
                    "run_once_without_capture",
                    f"“{scenario.name}” runs its first {len(once)} request(s) once before the test, but they "
                    "capture nothing for later requests. Run them every iteration unless that is intended.",
                    si,
                    0,
                    "run_once",
                )
            )

    if model.data_file and model.data_file.fields:
        columns = set(model.data_file.fields)
        for si, scenario in enumerate(model.scenarios):
            for sti, step in enumerate(scenario.setup_steps):
                text = (
                    (step.raw_body if step.body_format == "raw" else json.dumps(step.body or {}))
                    + step.path
                    + json.dumps(step.headers)
                )
                if any("${" + column + "}" in text for column in columns):
                    findings.append(
                        Finding(
                            "warning",
                            "run_once_shared_account",
                            f"“{step.name}” runs once for the whole test, so every virtual user shares one "
                            "account from the data file. Real users each have their own session; choose "
                            "“once per virtual user” so each user signs in with its own row.",
                            si,
                            sti,
                            "run_once",
                        )
                    )

    for name, (si, sti) in captured_anywhere.items():
        if name not in used:
            findings.append(
                Finding(
                    "info",
                    "unused_capture",
                    f"${{{name}}} is captured but never used. Remove it, or use it in a later request.",
                    si,
                    sti,
                    "captures",
                )
            )

    step_names = {step.name for scenario in model.scenarios for step in scenario.steps}
    journey_names = {scenario.name for scenario in model.scenarios}
    for threshold in model.thresholds:
        if threshold.step and threshold.step not in step_names:
            findings.append(
                Finding(
                    "error",
                    "rule_unknown_request",
                    f"A pass rule is for the request “{threshold.step}”, but no request has that name. "
                    "Pick an existing request or remove the rule.",
                    field="thresholds",
                )
            )
        if threshold.journey and threshold.journey not in journey_names:
            findings.append(
                Finding(
                    "error",
                    "rule_unknown_journey",
                    f"A pass rule is for the journey “{threshold.journey}”, but no journey has that name. "
                    "Pick an existing journey or remove the rule.",
                    field="thresholds",
                )
            )
    if not model.thresholds:
        findings.append(
            Finding(
                "warning",
                "no_pass_rules",
                "There are no pass rules, so the run can never fail. Add at least a p95 latency and an "
                "error-rate limit.",
                field="thresholds",
            )
        )
    else:
        if not any(
            metric.startswith("p") and metric.endswith("_ms")
            for metric in {threshold.metric for threshold in model.thresholds}
        ):
            findings.append(
                Finding(
                    "info",
                    "no_latency_rule",
                    "No latency pass rule. Add a p95 limit to judge response time.",
                    field="thresholds",
                )
            )
        if "error_rate" not in {threshold.metric for threshold in model.thresholds}:
            findings.append(
                Finding(
                    "info",
                    "no_error_rule",
                    "No error-rate pass rule. Add one so failing requests fail the run.",
                    field="thresholds",
                )
            )
        for threshold in model.thresholds:
            if threshold.metric == "error_rate" and not 0 <= threshold.value <= 1:
                findings.append(
                    Finding(
                        "error",
                        "error_rule_out_of_range",
                        f"The error-rate limit is {threshold.value:.0%}; it must be between 0% and 100%.",
                        field="thresholds",
                    )
                )
                continue
            if threshold.metric == "error_rate" and threshold.op in {"<", "<="} and threshold.value > 0.2:
                findings.append(
                    Finding(
                        "warning",
                        "loose_error_rule",
                        f"The error-rate limit allows {threshold.value:.0%} of requests to fail. Most teams use 1–5%.",
                        field="thresholds",
                    )
                )
    findings += _short_hold_findings(model)
    findings += _step_option_findings(model)
    findings += _criteria_findings(model)
    findings += _inferred_capture_findings(model)
    return findings


def _inferred_capture_findings(model: LoadModel) -> list[Finding]:
    """Captures PerfAgent guessed from names, with no response that shows the field."""
    findings = []
    for si, scenario in enumerate(model.scenarios):
        for sti, step in enumerate(scenario.steps):
            for extract in step.extract or []:
                if not getattr(extract, "inferred", False):
                    continue
                where = (
                    f"the “{extract.item_field}” of a random item in the list it returns"
                    if extract.pick == "random"
                    else f"the “{extract.path}” field of its response"
                )
                cookie = (
                    " If your site signs in with a session cookie instead, remove this capture."
                    if extract.var.lower() in {"token", "access_token", "jwt"}
                    else ""
                )
                findings.append(
                    Finding(
                        "warning",
                        "inferred_capture",
                        f"${{{extract.var}}} is taken from {where}. This is a guess from the names: no sample "
                        "response or API description shows that field. Run Verify or add the API "
                        "description to confirm it, or correct the field here." + cookie,
                        si,
                        sti,
                        f"extract.{extract.var}",
                    )
                )
    return findings


def _step_option_findings(model: LoadModel) -> list[Finding]:
    """Wait-until steps, repeated steps, random picks and the sign-in helper."""
    findings = []
    rate_goal = bool(model.load_profile.target_request_rate)
    for si, scenario in enumerate(model.scenarios):
        for sti, step in enumerate(scenario.steps):
            wait = step.wait_until
            if wait is not None:
                if wait.interval_seconds == 0:
                    findings.append(
                        Finding(
                            "warning",
                            "wait_without_pause",
                            f"“{step.name}” asks again with no pause between attempts, so it sends up to "
                            f"{wait.max_attempts} requests back to back. Add a pause between attempts, such "
                            "as 1 second.",
                            si,
                            sti,
                            "wait_until",
                        )
                    )
                elif wait.max_attempts * wait.interval_seconds > 120:
                    findings.append(
                        Finding(
                            "warning",
                            "wait_too_long",
                            f"“{step.name}” can wait up to {round(wait.max_attempts * wait.interval_seconds)} "
                            "seconds. Each waiting virtual user is busy all that time; lower the attempts or "
                            "the pause unless the server really is that slow.",
                            si,
                            sti,
                            "wait_until",
                        )
                    )
                if wait.kind == "json_path" and wait.op in {"eq", "ne", "contains"} and not wait.value:
                    findings.append(
                        Finding(
                            "error",
                            "wait_without_value",
                            f"“{step.name}” waits for {wait.path} to match an empty value. Enter the value to "
                            "wait for, such as completed.",
                            si,
                            sti,
                            "wait_until",
                        )
                    )
                if wait.kind == "json_path" and wait.op in {"gt", "lt"} and not _is_number(wait.value):
                    findings.append(
                        Finding(
                            "error",
                            "wait_not_a_number",
                            f"“{step.name}” compares {wait.path} with “{wait.value}”, which is not a number.",
                            si,
                            sti,
                            "wait_until",
                        )
                    )
                if rate_goal:
                    findings.append(
                        Finding(
                            "info",
                            "wait_adds_requests",
                            f"“{step.name}” may ask more than once. Extra attempts are counted as requests on "
                            "top of the requests-per-second goal.",
                            si,
                            sti,
                            "wait_until",
                        )
                    )
            if step.repeat > 1 and (step.run_once or step.once_per_user):
                findings.append(
                    Finding(
                        "warning",
                        "repeat_runs_once",
                        f"“{step.name}” runs once {'for the whole test' if step.run_once else 'per virtual user'} "
                        f"but is set to repeat {step.repeat} times. Repeating a sign-in is rarely intended.",
                        si,
                        sti,
                        "repeat",
                    )
                )
            for extract in step.extract or []:
                if extract.pick == "random" and not extract.item_field:
                    findings.append(
                        Finding(
                            "info",
                            "random_item_whole",
                            f"${{{extract.var}}} saves a whole random item from {extract.path or 'the response'}. "
                            "To send one value, such as its ID, name the field of the item to save.",
                            si,
                            sti,
                            "captures",
                        )
                    )
    auth = model.auth
    if auth is not None:
        steps = [
            (si, sti)
            for si, scenario in enumerate(model.scenarios)
            for sti, step in enumerate(scenario.steps)
            if any(extract.var == auth.var for extract in step.extract or [])
        ]
        if steps:
            findings.append(
                Finding(
                    "warning",
                    "auth_token_overwritten",
                    f"A step also saves a value named ${{{auth.var}}}, which replaces the sign-in token until "
                    "the next request. Give one of them another name.",
                    *steps[0],
                    "captures",
                )
            )
        marker = "${" + auth.var + "}"
        for si, scenario in enumerate(model.scenarios):
            for sti, step in enumerate(scenario.steps):
                if marker in json.dumps(step.model_dump(exclude={"headers"})):
                    findings.append(
                        Finding(
                            "error",
                            "auth_token_outside_header",
                            "Send the sign-in token in a request header so URLs and request data stay clear of credentials.",
                            si,
                            sti,
                            "headers",
                        )
                    )
        text = json.dumps(model.headers) + json.dumps(
            [step.model_dump() for scenario in model.scenarios for step in scenario.steps]
        )
        if not auth.add_header and "${" + auth.var + "}" not in text:
            findings.append(
                Finding(
                    "warning",
                    "auth_token_unused",
                    "The sign-in helper gets a token, but no request sends it. Turn on “Send it with every "
                    f"request” or use ${{{auth.var}}} in a header.",
                    field="auth",
                )
            )
        # client credentials, account sign-in or browser sign-in (F6)
        sign_in_url = getattr(auth, "token_url", None) or getattr(auth, "url", None) or model.target_base_url
        endpoint = sign_in_url if "://" in sign_in_url else model.target_base_url
        try:
            token_url = urlsplit(endpoint)
            loopback = token_url.hostname in {"localhost", "127.0.0.1", "::1"}
        except ValueError:
            token_url = None
            loopback = False
        if not token_url or not token_url.hostname or token_url.username or token_url.password:
            findings.append(
                Finding(
                    "error",
                    "auth_token_url_invalid",
                    "Enter a token URL without a username or password in the address.",
                    field="auth",
                )
            )
        elif token_url.scheme != "https" and not loopback:
            findings.append(
                Finding(
                    "error",
                    "auth_token_url_insecure",
                    "Use HTTPS for the token URL. HTTP is available for local practice on loopback.",
                    field="auth",
                )
            )
    return findings


def _is_number(text: str) -> bool:
    try:
        float(text)
    except (TypeError, ValueError):
        return False
    return True


def _criteria_findings(model: LoadModel) -> list[Finding]:
    from perfagent.analyzer.requirements import approved_requirements

    refs = {row["ref"] for row in approved_requirements(model)}
    findings = []
    for index, item in enumerate(model.success_criteria):
        missing = [link for link in item.links if link not in refs]
        if missing:
            findings.append(
                Finding(
                    "warning",
                    "criterion_link_missing",
                    f"“{item.text}” is linked to a check or pass rule that no longer exists. Link it again "
                    "after renaming or removing a request.",
                    field=f"success_criteria[{index}]",
                )
            )
        elif not item.links:
            findings.append(
                Finding(
                    "warning",
                    "criterion_uncovered",
                    f"Nothing in this plan measures “{item.text}”. Add a response check, pass rule or rate "
                    "target and link it, or the report will show this requirement as not measured.",
                    field=f"success_criteria[{index}]",
                )
            )
    return findings


def blocking(findings: list[Finding]) -> list[Finding]:
    return [finding for finding in findings if finding.severity == "error"]


__all__ = ["Finding", "review_plan", "blocking"]


def _journey_seconds(scenario) -> float:
    """About how long one pass through a journey takes: the pauses between its steps."""
    steps = scenario.iteration_steps
    total = 0.0
    for step in steps[:-1]:
        pause = step.think_time or scenario.think_time
        total += (pause.min_seconds + pause.max_seconds) / 2
    return total


def _short_hold_findings(model: LoadModel) -> list[Finding]:
    """A requests-per-second test whose steady part is shorter than a few journeys.

    Requests are counted when they finish, so journeys that start during the ramp or end
    after the hold make the measured rate lag the target. Found by a real 30 s run at 5 req/s:
    the hold was 18 s, a journey took about 10 s, and the rate measured 3.9 req/s.
    """
    profile = model.load_profile
    if not profile.target_request_rate:
        return []
    hold = profile.request_hold
    hold_seconds = hold[1] if hold else profile.total_seconds
    longest = max(model.scenarios, key=_journey_seconds, default=None)
    if longest is None or len(longest.iteration_steps) < 2:
        return []
    journey = _journey_seconds(longest)
    if journey <= 0 or hold_seconds >= 3 * journey:
        return []
    # Ramped tests hold for about 60% of their length (ramp up and down take a fifth each).
    share = hold_seconds / profile.total_seconds if profile.total_seconds else 1
    needed = math.ceil(3 * journey / max(share, 0.2) / 30) * 30
    length = f"{needed // 60} min" if needed % 60 == 0 else f"{needed} s"
    steps = len(longest.iteration_steps)
    return [
        Finding(
            "warning",
            "short_rate_hold",
            f"One pass through the {steps} steps of “{longest.name}” takes about {journey:.0f} s with its pauses, "
            f"but the rate is held for only {hold_seconds} s, so the measured rate will lag behind "
            f"{profile.target_request_rate} requests/s. Run for at least {length}.",
            field="load_profile",
        )
    ]
