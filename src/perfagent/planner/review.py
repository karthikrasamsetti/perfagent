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

import re
from dataclasses import asdict, dataclass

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
            place = (f"step {where_sti + 1}" if where_si == si
                     else f"journey “{model.scenarios[where_si].name}”")
            findings.append(Finding(
                "error", "capture_order",
                f"${{{name}}} in {field} is captured later, in {place}. Move the capture before this "
                "request; captured values only exist after the request that saves them.",
                si, sti, field))
            return
        findings.append(Finding(
            "error", "unresolved_value",
            f"${{{name}}} in {field} has no source, so it would be sent empty. Capture it from an "
            "earlier response, add it as a dataset column, or replace it with a generated value.",
            si, sti, field))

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
                captured_here = [index for index, step in enumerate(model.scenarios[si].steps)
                                 if any(extract.var == name for extract in step.extract or [])]
                if captured_here:
                    findings.append(Finding(
                        "warning", "header_before_capture",
                        f"Header {header} uses ${{{name}}}, captured in step {captured_here[0] + 1} of "
                        f"“{model.scenarios[si].name}”. Requests before that step send the header empty, "
                        "which is normal for a login request.", si, sti, f"header {header}"))
                elif name in captured_anywhere:
                    resolve(token, available, si, sti, f"header {header}")
                else:
                    findings.append(Finding(
                        "error", "unresolved_value",
                        f"${{{name}}} in header {header} has no source, so it would be sent empty. Capture it "
                        "from a login response, add it as a dataset column, or set the header value directly.",
                        None, None, f"header {header}"))

    for si, scenario in enumerate(model.scenarios):
        available: set[str] = set()
        for sti, step in enumerate(scenario.steps):
            fields = [("path", step.path), *step.headers.items(), *step.query_params.items()]
            if step.body_format == "raw":
                fields.append(("body text", step.raw_body))
            elif step.body:
                fields += list(_strings(step.body, "body"))
            if step.graphql_query:
                fields.append(("GraphQL query", step.graphql_query))
            check_headers(si, sti, available)
            for field, text in fields:
                for token in _tokens(text):
                    resolve(token, available, si, sti, field)
            for extract in step.extract or []:
                available.add(extract.var)

            if step.body and step.method.value == "GET":
                findings.append(Finding("warning", "body_on_get",
                                        "GET requests normally have no body; many servers ignore it.",
                                        si, sti, "body"))
            if not step.assertions:
                severity = "warning" if step.method.value in _WRITE_METHODS else "info"
                findings.append(Finding(
                    severity, "no_checks",
                    "Only the default status check runs. Add a check on the response (a field that must "
                    "exist or a value it must contain) so a wrong but successful response fails the test.",
                    si, sti, "checks"))
        names = [step.name.strip().lower() for step in scenario.steps]
        for sti, name in enumerate(names):
            if name and names.index(name) != sti:
                findings.append(Finding(
                    "warning", "duplicate_step_name",
                    f"Two requests in “{scenario.name}” are named “{scenario.steps[sti].name}”. "
                    "Their timings are merged in the report; give each a distinct name.",
                    si, sti, "name"))
        think = scenario.think_time
        if think.min_seconds > think.max_seconds:
            findings.append(Finding("error", "think_time_order",
                                    "Minimum think time is longer than the maximum.", si, None, "think_time"))
        elif think.max_seconds == 0 and not model.load_profile.arrival_rate and not (
            model.load_profile.executor_options
            and model.load_profile.executor_options.executor == "ramping-arrival-rate"
        ):
            findings.append(Finding(
                "warning", "no_think_time",
                f"“{scenario.name}” has no pause between requests, so each virtual user sends requests "
                "back to back. Real users pause; add think time unless you are measuring raw capacity.",
                si, None, "think_time"))

    for si, scenario in enumerate(model.scenarios):
        once = scenario.setup_steps
        if once and not any(step.extract for step in once):
            findings.append(Finding(
                "info", "run_once_without_capture",
                f"“{scenario.name}” runs its first {len(once)} request(s) once before the test, but they "
                "capture nothing for later requests. Run them every iteration unless that is intended.",
                si, 0, "run_once"))

    if model.data_file and model.data_file.fields:
        columns = set(model.data_file.fields)
        for si, scenario in enumerate(model.scenarios):
            for sti, step in enumerate(scenario.setup_steps):
                text = (step.raw_body if step.body_format == "raw" else json.dumps(step.body or {})) + step.path + json.dumps(step.headers)
                if any("${" + column + "}" in text for column in columns):
                    findings.append(Finding(
                        "warning", "run_once_shared_account",
                        f"“{step.name}” runs once for the whole test, so every virtual user shares one "
                        "account from the data file. Real users each have their own session; choose "
                        "“once per virtual user” so each user signs in with its own row.",
                        si, sti, "run_once"))

    for name, (si, sti) in captured_anywhere.items():
        if name not in used:
            findings.append(Finding(
                "info", "unused_capture",
                f"${{{name}}} is captured but never used. Remove it, or use it in a later request.",
                si, sti, "captures"))

    whole_test = [threshold for threshold in model.thresholds
                  if not threshold.step and not threshold.journey]
    metrics = {threshold.metric for threshold in whole_test}
    step_names = {step.name for scenario in model.scenarios for step in scenario.steps}
    journey_names = {scenario.name for scenario in model.scenarios}
    for threshold in model.thresholds:
        if threshold.step and threshold.step not in step_names:
            findings.append(Finding(
                "error", "rule_unknown_request",
                f"A pass rule is for the request “{threshold.step}”, but no request has that name. "
                "Pick an existing request or remove the rule.", field="thresholds"))
        if threshold.journey and threshold.journey not in journey_names:
            findings.append(Finding(
                "error", "rule_unknown_journey",
                f"A pass rule is for the journey “{threshold.journey}”, but no journey has that name. "
                "Pick an existing journey or remove the rule.", field="thresholds"))
    if not model.thresholds:
        findings.append(Finding(
            "warning", "no_pass_rules",
            "There are no pass rules, so the run can never fail. Add at least a p95 latency and an "
            "error-rate limit.", field="thresholds"))
    else:
        if not any(metric.startswith("p") and metric.endswith("_ms")
                   for metric in {threshold.metric for threshold in model.thresholds}):
            findings.append(Finding("info", "no_latency_rule",
                                    "No latency pass rule. Add a p95 limit to judge response time.",
                                    field="thresholds"))
        if "error_rate" not in {threshold.metric for threshold in model.thresholds}:
            findings.append(Finding("info", "no_error_rule",
                                    "No error-rate pass rule. Add one so failing requests fail the run.",
                                    field="thresholds"))
        for threshold in model.thresholds:
            if threshold.metric == "error_rate" and threshold.op in {"<", "<="} and threshold.value > 0.2:
                findings.append(Finding(
                    "warning", "loose_error_rule",
                    f"The error-rate limit allows {threshold.value:.0%} of requests to fail. "
                    "Most teams use 1–5%.", field="thresholds"))
    findings += _criteria_findings(model)
    return findings


def _criteria_findings(model: LoadModel) -> list[Finding]:
    from perfagent.analyzer.requirements import approved_requirements
    refs = {row["ref"] for row in approved_requirements(model)}
    findings = []
    for index, item in enumerate(model.success_criteria):
        missing = [link for link in item.links if link not in refs]
        if missing:
            findings.append(Finding(
                "warning", "criterion_link_missing",
                f"“{item.text}” is linked to a check or pass rule that no longer exists. Link it again "
                "after renaming or removing a request.", field=f"success_criteria[{index}]"))
        elif not item.links:
            findings.append(Finding(
                "warning", "criterion_uncovered",
                f"Nothing in this plan measures “{item.text}”. Add a response check, pass rule or rate "
                "target and link it, or the report will show this requirement as not measured.",
                field=f"success_criteria[{index}]"))
    return findings


def blocking(findings: list[Finding]) -> list[Finding]:
    return [finding for finding in findings if finding.severity == "error"]


__all__ = ["Finding", "review_plan", "blocking"]
