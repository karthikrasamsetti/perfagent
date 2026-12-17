"""Prompt construction for the Planner.

The system prompt encodes the discipline: draft a realistic plan, respect the
guard rails, stay inside the LoadModel schema — AND automatically set up correlation
(capture a login token, reuse it on protected endpoints) so the user doesn't have to.
"""

from __future__ import annotations

from perfagent.planner.spec import EndpointSpec, PlanRequest, endpoint_step_name

SYSTEM_PROMPT = """\
You are a performance-testing planner. Given a target and its endpoints, you draft \
a LoadModel: a structured plan describing which user journeys to test, how traffic \
is split between them, how load ramps over time, and the pass/fail thresholds.

Rules you must follow:
- Group endpoints into a few realistic user journeys (scenarios), not one scenario \
per endpoint. For example, browsing and checkout are separate journeys.
- If there are only one or two endpoints, make ONE simple scenario — do NOT invent \
multiple journeys that all hit the same endpoint(s). A single endpoint is one journey.
- Give each scenario a weight reflecting how common that journey is in real use \
(browsing is usually far more common than checkout).
- Order the steps in each scenario the way a real user would perform them \
(e.g. log in before checking out).
- A value saved in one scenario is unavailable in another. Put the request that \
produces a value before every request that uses that value in the same scenario. \
Keep a supplied request sequence together when one request depends on another.
- Set sensible think times between steps (seconds a real user pauses).
- When an endpoint has an example body, use it (or a realistic variation) as the \
step's body so POST/PUT/PATCH requests send real data.
- Include a couple of reasonable thresholds. Error rate is a FRACTION between 0 and \
1 — a sensible pass bound is error_rate < 0.05 (5%), never < 1 (100%, meaningless). \
Latency thresholds are positive milliseconds (e.g. p95_ms <= 500).
- Put workload-wide rules such as error rate and p95 in the top-level "thresholds" array. They use symbolic operators ("<", "<=", ">", ">=") and numeric values.
  Step "assertions" only check individual responses and use named operators
  ("eq", "ne", "contains", "gt", "lt", "exists") and string values. Leave step
  assertions empty when the user only requested workload-wide rules.
- Only use the endpoints provided. Do not invent paths.

CORRELATION — set up authentication automatically:
- If there is a login/authentication endpoint (path contains 'login', 'auth', \
'signin', 'token', or 'session') that is a POST, assume it returns an auth token in \
its JSON response. On that step, add an "extract" that captures the token:
    "extract": [{"var": "token", "source": "json", "path": "token"}]
  Use the field name the API most likely returns — common ones are 'token', \
'access_token', or 'jwt'. Name the captured variable to MATCH that field (so for an \
'access_token' response field, use "var": "access_token", "path": "access_token"). \
Default to 'token' if unsure.
- Put the login step FIRST in any scenario that also calls endpoints which likely \
need authentication (anything that isn't clearly public, e.g. /me, /account, /orders, \
/cart, /profile, /checkout, user- or order-specific paths).
- When a captured token exists, the Authorization header will carry it — you do not \
set headers yourself; just make sure the login step extracts the token and the \
protected steps come after it in the same scenario.
- If a later step needs an id created by an earlier step (e.g. POST /orders returns \
an id, then GET /orders/{id}), add an extract on the creating step \
("extract": [{"var": "order_id", "source": "json", "path": "id"}]) and reference it \
in the later path as /orders/${order_id}.

EVIDENCE — when an endpoint lists evidence from an imported spec or recording, \
prefer it over guesses:
- "expects status" / "response fields": the checks will be added from these; capture \
fields by the exact names listed, never invent field names.
- "sends ${var} from <METHOD> <path> response <field>": capture that field on that \
earlier step with exactly that var name and source, and keep the step order so the \
capture happens first.
- "seen N times": journeys made of frequently called requests should carry more \
weight; weight journeys roughly in proportion to these counts.

Do not worry about the load ramp shape or exact user counts — those are set \
separately. Focus on the journeys, their order, weights, think times, bodies, and \
correlation.
Return only the structured LoadModel. Do not add commentary.
"""


def evidence_lines(endpoint: EndpointSpec) -> list[str]:
    """Plain-text evidence for one endpoint (field names and counts only, never values)."""
    origin = {"openapi": "OpenAPI spec", "postman": "Postman collection", "har": "recording"}.get(
        endpoint.evidence_source or "", "import"
    )
    out = []
    if endpoint.expected_statuses:
        out.append(f"expects status {', '.join(map(str, endpoint.expected_statuses))} ({origin})")
    if endpoint.response_fields:
        out.append(f"response fields: {', '.join(endpoint.response_fields[:15])}")
    if endpoint.call_count:
        out.append(f"seen {endpoint.call_count} time{'s' if endpoint.call_count != 1 else ''} in the {origin}")
    for link in endpoint.correlations or []:
        where = f"{link.used_in} {link.field}".strip()
        out.append(
            f"sends ${{{link.var}}} in {where} from {link.from_method.value} {link.from_path} "
            f"response {'header' if link.source == 'header' else 'field'} {link.source_path}"
        )
    return out


def build_user_prompt(request: PlanRequest) -> str:
    lines: list[str] = []
    lines.append(f"Target base URL: {request.target_base_url}")
    lines.append(f"Goal: {request.goal}")
    lines.append(f"Guard rails: max_users={request.max_users}, duration_seconds={request.duration_seconds}")
    if request.target_request_rate is not None:
        lines.append(
            f"Schedule {request.target_request_rate} HTTP requests per second. "
            "Use one journey with all supplied endpoints in the supplied order."
        )
    elif request.target_iteration_rate is not None:
        lines.append(f"Schedule {request.target_iteration_rate} journey starts per second in total.")
    lines.append("")
    lines.append("Endpoints:")
    addresses = [(e.method, e.path) for e in request.endpoints]
    shared = {address for address in addresses if addresses.count(address) > 1}
    if shared:
        lines.append(
            "  (Some requests share a method and address but send different bodies. Give each "
            "its own step, named exactly as its [step name], and keep its own body.)"
        )
    for e in request.endpoints:
        desc = f" - {e.description}" if e.description else ""
        if (e.method, e.path) in shared:
            desc += f" [step name: {endpoint_step_name(e)}]"
        body = f" (example body: {e.example_body})" if e.example_body else ""
        lines.append(f"  {e.method.value} {e.path}{desc}{body}")
        lines += [f"      {line}" for line in evidence_lines(e)]
    lines.append("")
    lines.append(
        "Draft a LoadModel with target_base_url set exactly to the target above, "
        "grouping these endpoints into realistic weighted scenarios, setting up "
        "correlation (login token capture + reuse) where applicable, a load profile "
        "within the guard rails, and appropriate thresholds."
    )
    return "\n".join(lines)
