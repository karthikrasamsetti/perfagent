"""Apply import evidence to a drafted plan — in code, the same way for AI and rules drafts.

Evidence (from OpenAPI, Postman or HAR) is optional on each EndpointSpec. When present:
  - a step whose endpoint documents or was seen returning one 2xx status gets a status
    check for it, plus a check that a known response field exists;
  - a value an endpoint sends that came from an earlier response gets a capture on the
    earlier step (and a header template when it travels in a header);
  - call counts can split very frequent read requests into their own weighted journey
    (rules drafts only; an AI draft weighs journeys itself, with the counts in its prompt).

Nothing here overrides what the user supplied: an endpoint with its own checks keeps them.
"""

from __future__ import annotations

import json
import re

from perfagent.contracts.load_model import Assertion, Extract, LoadModel, Scenario, Step
from perfagent.generator.generators import is_generator
from perfagent.planner.spec import EndpointSpec, PlanRequest


def _endpoint_map(request: PlanRequest) -> dict[tuple[str, str], EndpointSpec]:
    return {(ep.method.value, ep.path): ep for ep in request.endpoints}


def _producer(steps: list[Step], before: int, method: str, path: str) -> Step | None:
    for step in reversed(steps[:before]):
        if step.method.value == method and step.path == path:
            return step
    return None


def apply_correlations(model: LoadModel, request: PlanRequest) -> None:
    """Add the captures (and header templates) that detected correlations need."""
    endpoints = _endpoint_map(request)
    headers = dict(model.headers or {})
    for scenario in model.scenarios:
        for index, step in enumerate(scenario.steps):
            endpoint = endpoints.get((step.method.value, step.path))
            for link in (endpoint.correlations or []) if endpoint else []:
                if link.used_in == "header" and link.field and link.header_value:
                    if not any(name.lower() == link.field.lower() for name in headers):
                        headers[link.field] = link.header_value
                producer = _producer(scenario.steps, index, link.from_method.value, link.from_path)
                if producer is None:
                    continue
                if not any(extract.var == link.var for extract in producer.extract):
                    producer.extract.append(Extract(var=link.var, source=link.source, path=link.source_path))
    model.headers = headers


def apply_evidence_checks(model: LoadModel, request: PlanRequest) -> None:
    """Status and field checks from expected statuses and response fields."""
    endpoints = _endpoint_map(request)
    for scenario in model.scenarios:
        for step in scenario.steps:
            endpoint = endpoints.get((step.method.value, step.path))
            if endpoint is None or endpoint.assertions is not None:
                continue
            status = endpoint.success_status()
            if status and not any(a.kind == "status" for a in step.assertions):
                step.assertions.append(Assertion(kind="status", op="eq", value=str(status)))
            if status == 204 or any(a.kind == "json_path" for a in step.assertions):
                continue
            field = next((e.path for e in step.extract if e.source == "json"), None)
            if field is None and endpoint.response_fields:
                top = [name for name in endpoint.response_fields if "." not in name]
                field = "id" if "id" in top else (top or endpoint.response_fields)[0]
            if field:
                step.assertions.append(Assertion(kind="json_path", op="exists", path=field))


def apply_evidence(model: LoadModel, request: PlanRequest) -> None:
    apply_correlations(model, request)
    apply_evidence_checks(model, request)
    infer_captures(model, request)
    ensure_write_checks(model)


# ---------------------------------------------------------------- inferred captures
# A value a request sends as ${name} must come from somewhere. When nothing supplies it
# (no capture, data column or generator), find the earlier request that most likely
# returns it, from names alone: a sign-in for a token, a create for its new id, a list
# for an id to pick. A field confirmed by a sample response, the API description or the
# tester's own check is bound as is; a guess is marked ``inferred`` and Review asks the
# tester to confirm it before approval. Producer and consumer stay in the same journey.

_VAR = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")
_TOKEN_VARS = {"token", "access_token", "accesstoken", "jwt", "auth_token", "authtoken", "id_token", "bearer"}
_SIGN_IN = re.compile(r"log-?in|sign-?in|auth|token|session", re.I)
_TOKEN_FIELDS = ("access_token", "accessToken", "token", "jwt", "id_token", "auth_token")
_ID_SUFFIX = re.compile(r"(?:_id|Id|_uuid|_ref|_key|_code|_number)$")
_LIST_FIELDS = ("items", "data", "results", "content", "records")


def _base_noun(var: str) -> str | None:
    if not _ID_SUFFIX.search(var):
        return None
    base = _ID_SUFFIX.sub("", var)
    base = re.sub(r"(?<!^)(?=[A-Z])", "_", base).lower().rsplit("_", 1)[-1]
    return base or None


def _forms(base: str) -> set[str]:
    forms = {base, base + "s", base + "es"}
    if base.endswith("y"):
        forms.add(base[:-1] + "ies")
    return forms


def _segments(path: str) -> list[str]:
    return [seg.lower() for seg in path.split("?")[0].strip("/").split("/") if seg and "{" not in seg]


def _uses(step: Step) -> list[str]:
    text = step.path + json.dumps(step.body or {}) + (step.graphql_query or "")
    text += "".join(step.headers.values()) if getattr(step, "headers", None) else ""
    return _VAR.findall(text)


def _known_fields(step: Step, endpoint: EndpointSpec | None) -> list[str]:
    """Response fields with evidence: the API description or a sample, and json checks."""
    fields = list(endpoint.response_fields or []) if endpoint else []
    for check in list(step.assertions) + list((endpoint.assertions or []) if endpoint else []):
        if check.kind == "json_path" and check.path:
            fields.append(check.path)
    return fields


def _clean(field: str) -> str:
    return field.replace("[]", "[0]")


def _token_capture(var: str, fields: list[str]) -> Extract:
    for name in (var, *_TOKEN_FIELDS):
        for field in fields:
            if field == name or field.endswith("." + name):
                return Extract(var=var, path=_clean(field))
    return Extract(var=var, path=var if var.lower() in {"token", "access_token", "jwt"} else "token", inferred=True)


def _id_capture(var: str, base: str, step: Step, fields: list[str]) -> Extract:
    forms = _forms(base)
    names = (var, base + "Id", base + "_id", "id")
    for field in fields:  # exact field, top level or nested
        last = field.split(".")[-1]
        parent = field.split(".")[-2] if "." in field else ""
        if last in names[:3] or (last == "id" and (not parent or parent.split("[")[0] in forms | {"data", "result"})):
            return Extract(var=var, path=_clean(field))
    is_list = step.method.value == "GET"
    if is_list:
        for field in fields:  # a documented list of items with ids
            head = field.split("[")[0].split(".")[0]
            if head in forms | set(_LIST_FIELDS) and field.endswith(".id"):
                return Extract(var=var, path=head, pick="random", item_field="id")
        return Extract(var=var, path="", pick="random", item_field="id", inferred=True)
    return Extract(var=var, path="id", inferred=True)


def _producer_for(var: str, earlier: list[Step]) -> Step | None:
    if var.lower() in _TOKEN_VARS:
        sign_ins = [s for s in earlier if s.is_http and _SIGN_IN.search(s.path.split("?")[0])]
        return next((s for s in reversed(sign_ins) if s.method.value == "POST"), sign_ins[-1] if sign_ins else None)
    base = _base_noun(var)
    if not base:
        return None
    forms = _forms(base)
    for step in reversed(earlier):
        if not step.is_http:
            continue  # PerfAgent does not guess fields of WebSocket or gRPC replies
        if var in _uses(step):
            continue  # it consumes the value, so it cannot be the source
        if forms & set(_segments(step.path)):
            return step
    return None


def _keep_tester_flow(model: LoadModel, order: dict) -> None:
    """The tester's list of requests is one flow. A draft may add lighter journeys (browse
    only, say), but one journey must still run the whole list in the tester's order: the
    journey with the tester's last request gets any missing ones back, in order."""
    if len(order) < 2 or len(model.scenarios) < 2:
        return
    flow = sorted(order, key=order.get)

    def keys(sc):
        return [(st.method.value, st.path) for st in sc.steps]

    if any([k for k in keys(sc) if k in order] == flow for sc in model.scenarios):
        return
    found = {k: st for sc in model.scenarios for st, k in zip(sc.steps, keys(sc), strict=True)}
    if any(k not in found for k in flow):
        return  # the draft left a request out entirely
    target = next((sc for sc in model.scenarios if flow[-1] in keys(sc)), None)
    if target is None:
        return
    have = set(keys(target))
    target.steps += [found[k].model_copy(deep=True) for k in flow if k not in have]
    target.steps.sort(key=lambda st: order.get((st.method.value, st.path), len(order)))


def _restore_tester_order(scenario: Scenario, order: dict) -> None:
    """If a journey sends a value before the step that captures it, put its requests back
    in the order the tester gave them (requests the tester did not list keep their place
    after them). A journey that already works is left alone."""
    seen: set[str] = set()
    later = {e.var for st in scenario.steps for e in st.extract or []}
    broken = False
    for step in scenario.steps:
        if any(var in later and var not in seen for var in _uses(step)):
            broken = True
            break
        seen.update(e.var for e in step.extract or [])
    if broken:
        scenario.steps.sort(key=lambda st: order.get((st.method.value, st.path), len(order)))


def infer_captures(model: LoadModel, request: PlanRequest) -> None:
    """Capture each ${value} that nothing supplies, from the earlier request that returns it."""
    endpoints = _endpoint_map(request)
    columns = set(model.data_file.fields) if model.data_file else set()
    order = {(ep.method.value, ep.path): i for i, ep in enumerate(request.endpoints)}
    passes_values = any(
        not is_generator(var)
        for ep in request.endpoints
        for var in _VAR.findall(ep.path + json.dumps(ep.example_body or {}))
    )
    if passes_values:  # a chain of requests, not independent ones
        _keep_tester_flow(model, order)
    for scenario in model.scenarios:
        _restore_tester_order(scenario, order)
        available = set(columns)
        for index, step in enumerate(scenario.steps):
            for var in _uses(step):
                if var in available or is_generator(var):
                    continue
                producer = _producer_for(var, scenario.steps[:index])
                if producer is None:
                    continue  # Review reports it as a value with no source
                endpoint = endpoints.get((producer.method.value, producer.path))
                fields = _known_fields(producer, endpoint)
                capture = (
                    _token_capture(var, fields)
                    if var.lower() in _TOKEN_VARS
                    else _id_capture(var, _base_noun(var) or var, producer, fields)
                )
                producer.extract.append(capture)
                if (
                    capture.pick == "value"
                    and capture.source == "json"
                    and not any(a.kind == "json_path" and a.path == capture.path for a in producer.assertions)
                ):
                    producer.assertions.append(Assertion(kind="json_path", op="exists", path=capture.path))
                available.add(var)
            available.update(extract.var for extract in step.extract or [])
    _sign_in_token(model, endpoints)


def _sign_in_token(model: LoadModel, endpoints) -> None:
    """A sign-in followed by other requests usually returns a token they must send. Capture
    it when nothing else carries authentication; the planner then adds the Authorization
    header. Sites that use a session cookie instead can drop it in Review."""
    if any(name.lower() in {"authorization", "cookie"} for name in model.headers or {}):
        return
    captured = {e.var.lower() for sc in model.scenarios for st in sc.steps for e in st.extract or []}
    if captured & _TOKEN_VARS:
        return
    for scenario in model.scenarios:
        for step in scenario.steps[:-1]:
            if step.method.value == "POST" and _SIGN_IN.search(step.path.split("?")[0]):
                endpoint = endpoints.get((step.method.value, step.path))
                capture = _token_capture("token", _known_fields(step, endpoint))
                step.extract.append(capture)
                if not any(a.kind == "json_path" for a in step.assertions):
                    step.assertions.append(Assertion(kind="json_path", op="exists", path=capture.path))
                break


def ensure_write_checks(model: LoadModel) -> None:
    """A write with no response check at least fails on an error status."""
    for scenario in model.scenarios:
        for step in scenario.steps:
            if step.method.value in {"POST", "PUT", "PATCH", "DELETE"} and not step.assertions:
                step.assertions.append(Assertion(kind="status", op="lt", value="400"))


FREQUENT_JOURNEY = "Frequent requests"


def frequent_journey(request: PlanRequest, steps: list[Step], think_time) -> Scenario | None:
    """A second journey for read requests made far more often than the rest, or None.

    Uses call counts (HAR/Postman). A GET made at least twice as often as the least-used
    request (and at least 3 times) is repeated in its own journey, weighted by the extra
    calls; the requests that produce values it needs (a login token, an id) come first.
    """
    eps = request.endpoints
    if request.target_request_rate is not None or len(eps) < 2 or any(ep.call_count is None for ep in eps):
        return None
    base = min(ep.call_count for ep in eps)
    frequent = [i for i, ep in enumerate(eps) if ep.method.value == "GET" and ep.call_count >= max(3, 2 * base)]
    if not frequent or len(frequent) == len(eps):
        return None

    def producers(i: int, header_only: bool = False) -> list[int]:
        found = []
        for link in eps[i].correlations or []:
            if header_only and link.used_in != "header":
                continue
            for j in range(i - 1, -1, -1):
                if eps[j].method == link.from_method and eps[j].path == link.from_path:
                    found.append(j)
                    break
        return found

    needed = set(frequent)
    # Header values go with every request, so their producers belong in every journey.
    for i in range(len(eps)):
        needed.update(producers(i, header_only=True))
    stack = list(needed)
    while stack:
        for j in producers(stack.pop()):
            if j not in needed:
                needed.add(j)
                stack.append(j)
    extra = sum((eps[i].call_count - base) / base for i in frequent) / len(frequent)
    return Scenario(
        name=FREQUENT_JOURNEY,
        weight=max(1.0, round(extra, 1)),
        think_time=think_time.model_copy(),
        steps=[steps[i].model_copy(deep=True) for i in sorted(needed)],
    )


__all__ = [
    "FREQUENT_JOURNEY",
    "apply_correlations",
    "apply_evidence",
    "apply_evidence_checks",
    "ensure_write_checks",
    "frequent_journey",
    "infer_captures",
]
