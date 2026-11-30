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

from perfagent.contracts.load_model import Assertion, Extract, LoadModel, Scenario, Step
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
    frequent = [i for i, ep in enumerate(eps)
                if ep.method.value == "GET" and ep.call_count >= max(3, 2 * base)]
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
        name=FREQUENT_JOURNEY, weight=max(1.0, round(extra, 1)), think_time=think_time.model_copy(),
        steps=[steps[i].model_copy(deep=True) for i in sorted(needed)],
    )


__all__ = ["FREQUENT_JOURNEY", "apply_correlations", "apply_evidence", "apply_evidence_checks", "frequent_journey"]
