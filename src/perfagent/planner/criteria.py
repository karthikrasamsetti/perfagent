"""Link business statements from Describe to executable checks and pass rules.

Deterministic and conservative: a statement is linked only when its wording names
something the plan can measure. A rule or check is added only when the statement
states it exactly (an explicit percentile and limit, an error-rate percentage, a
response field the request is known to return, or a quoted body text). Anything
else stays unlinked so Review can ask the tester to clarify it.
"""

from __future__ import annotations

import re

from perfagent.analyzer.requirements import TRAFFIC_REF, check_ref, threshold_ref
from perfagent.contracts.load_model import Assertion, LoadModel, SuccessCriterion, Threshold

_NUMBER = r"(\d[\d,]*(?:\.\d+)?)"
_RATE = re.compile(
    _NUMBER
    + r"\s*(?:(?:http\s+)?req(?:uest)?s?\s*/\s*s(?:ec(?:ond)?)?|(?:http\s+)?requests?\s+(?:per|a|each)\s+second|rps)\b"
)
_LIMIT_WORDS = r"(?:under|below|less than|within|faster than|at most|no more than|<=?|≤)"
_LATENCY = re.compile(
    r"\b(p50|p90|p95|p99|median|average|avg|max(?:imum)?)\b[^.;]*?"
    + _LIMIT_WORDS
    + r"\s*"
    + _NUMBER
    + r"\s*(ms|milliseconds?|s|secs?|seconds?)\b"
)
_ERRORS = re.compile(
    r"\b(?:error rate|errors?|failures?|failed requests?)\b[^.;]*?" + _LIMIT_WORDS + r"\s*" + _NUMBER + r"\s*%"
)
_ZERO_ERRORS = re.compile(r"\b(?:no|zero|0)\s+(?:http\s+)?(?:errors?|failures?|failed requests?)\b")
_RETURNS = re.compile(
    r"\b(?:returns?|responds? with|includes?|gets?|receives?)\s+(?:an?\s+|the\s+|its\s+|a\s+valid\s+)?"
    r"([a-z][a-z0-9 _.-]{0,40}?)(?=\s+(?:at|with|under|and|within|for|in|when|while|during|on)\b|[.,;!]|$)"
)
_STATUS = re.compile(r"\b(?:returns?|responds? with|gets?)\s+(?:http\s+|status\s+|an?\s+)?([1-5]\d\d)\b")
_QUOTED = re.compile(r"\b(?:contains?|shows?|includes?)\s+[\"“']([^\"”']{1,80})[\"”']")
_METRICS = {
    "p50": "p50_ms",
    "median": "p50_ms",
    "p90": "p90_ms",
    "p95": "p95_ms",
    "p99": "p99_ms",
    "average": "avg_ms",
    "avg": "avg_ms",
    "max": "max_ms",
    "maximum": "max_ms",
}
_STOP = {
    "the",
    "a",
    "an",
    "and",
    "or",
    "to",
    "of",
    "for",
    "in",
    "on",
    "at",
    "with",
    "must",
    "should",
    "api",
    "request",
    "requests",
    "returns",
    "return",
    "under",
    "below",
    "http",
    "get",
    "post",
    "put",
    "patch",
    "delete",
}


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _words(text: str) -> set[str]:
    return {word for word in re.findall(r"[a-z0-9]+", text.lower()) if word not in _STOP and len(word) > 2}


def _number(text: str) -> float:
    return float(text.replace(",", ""))


def _steps(model: LoadModel):
    for scenario in model.scenarios:
        for step in scenario.steps:
            yield scenario, step


def _mentioned_step(model: LoadModel, statement: str):
    """The single request the statement names (by step name or path segment), if any."""
    words = _words(statement)
    scored = []
    for scenario, step in _steps(model):
        names = _words(step.name) | _words(step.path.replace("/", " ").replace("{", " ").replace("}", " "))
        score = len(names & words)
        if score:
            scored.append((score, scenario, step))
    if not scored:
        return None
    scored.sort(key=lambda item: -item[0])
    if len(scored) > 1 and scored[0][0] == scored[1][0]:
        return None
    return scored[0][1], scored[0][2]


def _link_threshold(
    model: LoadModel,
    metric: str,
    value: float,
    step_name: str,
    created: list[str],
    op: str = "<",
    tighten: bool = False,
) -> str | None:
    probe = {"metric": metric, "step": step_name, "journey": ""}
    ref = threshold_ref(probe)
    same_scope = [rule for rule in model.thresholds if threshold_ref(rule) == ref]
    if any(
        rule.op in {"<", "<="} and (rule.value < value or rule.value == value and (rule.op == "<" or op == "<="))
        for rule in same_scope
    ):
        return ref
    if same_scope and not tighten:
        return None  # The tester's own rule is looser than the statement; let them decide.
    for rule in same_scope:
        if rule.op in {"<", "<="}:
            created.append(f"Tightened pass rule {metric} {rule.op} {rule.value:g} to {op} {value:g}.")
            rule.op, rule.value = op, value
            return ref
    model.thresholds.append(Threshold(metric=metric, op=op, value=value, step=step_name))
    created.append(f"Added pass rule {metric} {op} {value:g}" + (f" for {step_name}" if step_name else "") + ".")
    return ref


def _field_matches(path: str, wanted: str) -> bool:
    last = _norm(path.split(".")[-1])
    return bool(wanted) and (last == wanted or (len(wanted) > 3 and wanted in _norm(path)))


def _link_response(model: LoadModel, statement: str, scope, fields_by_step, created) -> list[str]:
    links = []
    candidates = [scope] if scope else list(_steps(model))
    status = _STATUS.search(statement)
    if status and scope:
        code = status.group(1)
        _, step = scope
        match = next((a for a in step.assertions if a.kind == "status" and a.op == "eq" and a.value == code), None)
        if match is None:
            match = Assertion(kind="status", op="eq", value=code)
            step.assertions.append(match)
            created.append(f"Added check “{match.label}” to {step.name}.")
        links.append(check_ref(step.name, match.label))
    quoted = _QUOTED.search(statement)
    if quoted and scope:
        text = quoted.group(1)
        _, step = scope
        match = next((a for a in step.assertions if a.kind == "body_contains" and a.value == text), None)
        if match is None:
            match = Assertion(kind="body_contains", value=text)
            step.assertions.append(match)
            created.append(f"Added check “{match.label}” to {step.name}.")
        links.append(check_ref(step.name, match.label))
    for found in _RETURNS.finditer(statement):
        phrase = found.group(1).strip()
        if re.fullmatch(r"[1-5]\d\d|status.*|http.*|success(ful)?|ok|response|results?|data", phrase):
            continue
        wanted = _norm(phrase)
        hits = [
            (step, a)
            for _, step in candidates
            for a in step.assertions
            if a.kind == "json_path" and _field_matches(a.path, wanted)
        ]
        if not hits:
            known = [
                (step, field)
                for _, step in candidates
                for field in fields_by_step.get(id(step), [])
                if _field_matches(field, wanted)
            ]
            if len({id(step) for step, _ in known}) == 1:
                step, field = known[0]
                assertion = Assertion(kind="json_path", op="exists", path=field)
                step.assertions.append(assertion)
                created.append(f"Added check “{assertion.label}” to {step.name}.")
                hits = [(step, assertion)]
        links += [check_ref(step.name, a.label) for step, a in hits]
    return links


def link_success_criteria(
    model: LoadModel, statements: list[str], endpoints=(), *, tighten_rules: bool = True
) -> list[str]:
    """Attach statements to the plan; returns notes about rules and checks it added.

    tighten_rules lets an explicit statement replace a planner-chosen default limit.
    Pass False when the tester supplied the pass rules themselves.
    """
    fields_by_step = {}
    for endpoint in endpoints or ():
        for _, step in _steps(model):
            if step.method == endpoint.method and step.path == endpoint.path and endpoint.response_fields:
                fields_by_step[id(step)] = list(endpoint.response_fields)
    created: list[str] = []
    criteria = []
    for raw in statements:
        text = " ".join(raw.split())
        if not text:
            continue
        statement = text.lower()
        scope = _mentioned_step(model, statement)
        step_name = scope[1].name if scope else ""
        links: list[str] = []
        rate = _RATE.search(statement)
        if (
            rate
            and model.load_profile.target_request_rate
            and _number(rate.group(1)) == model.load_profile.target_request_rate
        ):
            links.append(TRAFFIC_REF)
        for match in _LATENCY.finditer(statement):
            limit = _number(match.group(2)) * (1000 if match.group(3).startswith("s") else 1)
            ref = _link_threshold(model, _METRICS[match.group(1)], limit, step_name, created, tighten=tighten_rules)
            if ref:
                links.append(ref)
        errors = _ERRORS.search(statement)
        if errors and _number(errors.group(1)) <= 100:
            ref = _link_threshold(
                model, "error_rate", _number(errors.group(1)) / 100, step_name, created, tighten=tighten_rules
            )
        elif _ZERO_ERRORS.search(statement):
            ref = _link_threshold(model, "error_rate", 0.0, step_name, created, op="<=", tighten=tighten_rules)
        else:
            ref = None
        if ref:
            links.append(ref)
        links += _link_response(model, statement, scope, fields_by_step, created)
        criteria.append(SuccessCriterion(text=text, links=list(dict.fromkeys(links))))
    model.success_criteria = criteria[:30]
    return created
