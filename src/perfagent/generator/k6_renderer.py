"""Deterministic k6 renderer: LoadModel -> runnable k6 script.

k6 is the primary tool. No LLM. Supports:
  - data-file parameterization (${field} -> row.field + SharedArray)
  - global headers (static or with ${var} references)
  - correlation: a step can extract a value from its response into vars.X, and later
    steps reference it as ${X}

The per-step request JS is generated in Python (not Jinja) because correlation needs
sequential logic (capture into vars, reuse later) that's clearer in code.
"""

from __future__ import annotations

import json
import math
import re

from jinja2 import Environment, PackageLoader, StrictUndefined

from perfagent.contracts.load_model import (
    GRPC_STATUSES,
    BrowserCaptureAuth,
    LoadModel,
    SignInAuth,
    fill_source,
    page_key,
    tag_key,
    value_column,
)
from perfagent.contracts.script_files import embed_lines, proto_filename
from perfagent.contracts.secret_refs import whole_reference
from perfagent.generator.generators import FAKER_HELPERS, UUID_IMPORT, needs_faker, needs_uuid_import
from perfagent.generator.k6_bot import BOT_HELPER
from perfagent.generator.k6_corr import (
    RESPONSE_SHAPE_HELPER,
    assertion_checks,
    body_expr,
    captured_vars,
    extract_code,
    headers_dynamic,
    headers_expr,
    headers_from_env,
    path_expr,
    raw_body_expr,
    uses_correlation,
    wait_condition_js,
)
from perfagent.generator.k6_data import (
    EXEC_IMPORT,
    k6_data_loader,
    k6_row_pick,
    k6_user_row,
    needs_exec_import,
    uses_data,
)
from perfagent.generator.k6_signin import (
    TOTP_HELPER,
    capture_helper_js,
    pooled,
    setup_timeout_seconds,
    sign_in_helper_js,
    uses_totp,
)

# Renders JavaScript, not HTML; each value is escaped as JS.
_env = Environment(  # nosec B701
    loader=PackageLoader("perfagent.generator", "templates"),
    undefined=StrictUndefined,
    keep_trailing_newline=True,
    trim_blocks=True,
    lstrip_blocks=True,
)

_LATENCY_AGG = {
    "p95_ms": "p(95)",
    "p99_ms": "p(99)",
    "p90_ms": "p(90)",
    "max_ms": "max",
    "p50_ms": "p(50)",
    "median_ms": "med",
    "avg_ms": "avg",
}
_METRIC_MAP = {
    **{metric: ("http_req_duration", agg) for metric, agg in _LATENCY_AGG.items()},
    "error_rate": ("errors", "rate"),
    "checks_rate": ("checks", "rate"),
}

# Page speed rules: k6 browser metric and aggregation for each page metric.
PAGE_METRIC_MAP = {
    "lcp_p75_ms": ("browser_web_vital_lcp", "p(75)"),
    "lcp_p95_ms": ("browser_web_vital_lcp", "p(95)"),
    "fcp_p75_ms": ("browser_web_vital_fcp", "p(75)"),
    "ttfb_p75_ms": ("browser_web_vital_ttfb", "p(75)"),
    "cls_p75": ("browser_web_vital_cls", "p(75)"),
    "page_error_rate": ("page_visit_failed", "rate"),
}
PAGE_SUMMARY_METRICS = (
    "browser_web_vital_lcp",
    "browser_web_vital_fcp",
    "browser_web_vital_ttfb",
    "browser_web_vital_cls",
    "page_visit_failed",
)

# WebSocket rules: k6 metric and aggregation (k6/ws metrics plus PerfAgent's own).
WS_METRIC_MAP = {
    "ws_connect_p95_ms": ("ws_connecting", "p(95)"),
    "ws_connect_p99_ms": ("ws_connecting", "p(99)"),
    "ws_reply_p95_ms": ("ws_reply_time", "p(95)"),
    "ws_session_error_rate": ("ws_session_failed", "rate"),
}
WS_SUMMARY_METRICS = ("ws_connecting", "ws_reply_time", "ws_session_failed", "ws_session_duration")
GRPC_METRIC_MAP = {
    "grpc_p95_ms": ("grpc_req_duration", "p(95)"),
    "grpc_p99_ms": ("grpc_req_duration", "p(99)"),
    "grpc_error_rate": ("grpc_failed", "rate"),
}
GRPC_SUMMARY_METRICS = ("grpc_req_duration", "grpc_failed")

# Default per-request timeout. Matches k6's own default, but stated explicitly so it
# is visible in the script and can be changed per test or per run.
DEFAULT_REQUEST_TIMEOUT_SECONDS = 60

# Names k6 gives a meaning to; a journey function must never take one of them.
_RESERVED_FUNCS = {"setup", "teardown", "handleSummary", "options", "default"}


def _identifier(text: str, fallback: str) -> str:
    cleaned = re.sub(r"\W+", "_", text.strip()).strip("_")
    if not cleaned:
        cleaned = fallback
    if cleaned[0].isdigit():
        cleaned = f"_{cleaned}"
    return cleaned


def _func_name(name: str, index: int) -> str:
    ident = _identifier(name, f"scenario_{index}")
    parts = ident.split("_")
    camel = parts[0].lower() + "".join(p.capitalize() for p in parts[1:])
    camel = camel or f"scenario{index}"
    return camel + "Journey" if camel in _RESERVED_FUNCS else camel


def scenario_key(sc, index: int) -> str:
    return _identifier(sc.name, f"scenario_{index}").lower()


def _allocate_users(total: int, fractions: list[float]) -> list[int]:
    values = [int(total * fraction) for fraction in fractions]
    highest = max(range(len(fractions)), key=fractions.__getitem__)
    values[highest] += total - sum(values)
    # Keep every journey active when the requested total can accommodate it.
    if total >= len(values):
        for i, value in enumerate(values):
            if value == 0:
                donor = max(range(len(values)), key=values.__getitem__)
                values[donor] -= 1
                values[i] = 1
    return values


def _allocate(total: int, fractions: list[float]) -> list[int]:
    """Give every journey a slot, then distribute the rest by weight."""
    if total < len(fractions):
        raise ValueError("Iteration rate and preallocated users must each be at least the number of journeys.")
    remainder = total - len(fractions)
    values = [1 + int(remainder * fraction) for fraction in fractions]
    order = sorted(
        range(len(fractions)), key=lambda i: remainder * fractions[i] - int(remainder * fractions[i]), reverse=True
    )
    for i in order[: total - sum(values)]:
        values[i] += 1
    return values


JOURNEY_METRIC_MAP = {
    "journey_p95_ms": ("browser_journey_duration", "p(95)"),
    "journey_error_rate": ("browser_journey_failed", "rate"),
    "step_p75_ms": ("browser_step_duration", "p(75)"),
    "step_p95_ms": ("browser_step_duration", "p(95)"),
}
JOURNEY_SUMMARY_METRICS = (
    "browser_journey_duration",
    "browser_journey_failed",
    "browser_web_vital_lcp",
    "browser_web_vital_fcp",
    "browser_web_vital_ttfb",
    "browser_web_vital_cls",
)


def _threshold_metric(model: LoadModel, th) -> tuple[str, str] | None:
    """The k6 metric key (with tag filter) and aggregation for one pass rule."""
    if getattr(th, "browser_journey", ""):
        flow = page_key(th.browser_journey)
        if th.metric in JOURNEY_METRIC_MAP:
            metric, agg = JOURNEY_METRIC_MAP[th.metric]
        elif th.metric in PAGE_METRIC_MAP and th.metric != "page_error_rate":
            metric, agg = PAGE_METRIC_MAP[th.metric]
        else:
            return None
        if th.browser_step:
            return f"{metric}{{pa_flow:{flow},pa_step:{page_key(th.browser_step)}}}", agg
        return f"{metric}{{pa_flow:{flow}}}", agg
    if getattr(th, "page", ""):
        if th.metric not in PAGE_METRIC_MAP:
            return None
        metric, agg = PAGE_METRIC_MAP[th.metric]
        return f"{metric}{{pa_page:{page_key(th.page)}}}", agg
    if th.metric in WS_METRIC_MAP or th.metric in GRPC_METRIC_MAP:
        metric, agg = WS_METRIC_MAP.get(th.metric) or GRPC_METRIC_MAP[th.metric]
        return (f"{metric}{{name:{th.step}}}" if th.step else metric), agg
    if th.metric not in _METRIC_MAP:
        return None
    metric, agg = _METRIC_MAP[th.metric]
    if th.step:
        tag = {"checks": "perfagent_endpoint"}.get(metric, "name")
        return f"{metric}{{{tag}:{th.step}}}", agg
    if getattr(th, "tag", ""):
        return f"{metric}{{{tag_key(th.tag)}:1}}", agg
    if th.journey:
        if metric == "http_req_duration":
            return f"journey_duration{{journey:{th.journey}}}", agg
        key = next(
            (scenario_key(sc, i) for i, sc in enumerate(model.scenarios) if sc.name == th.journey),
            _identifier(th.journey, "journey").lower(),
        )
        return f"{metric}{{scenario:{key}}}", agg
    return metric, agg


def _js_threshold_key(metric: str) -> str:
    # Plain metric names keep their long-standing single-quoted form.
    return f"'{metric}'" if "{" not in metric else json.dumps(metric)


def journey_request_tolerance(model: LoadModel, scenario) -> int:
    """Requests of one journey that may fall just outside the steady-state hold.

    Requests are counted when their response arrives inside the hold window. A journey
    with several requests and think time straddles both edges of the window: journeys
    still in flight when it closes send their later requests after it, and those that
    started during the slower ramp-up send fewer into it. Allow one journey's requests
    for every virtual user expected to be in flight (journey rate x think time per journey).
    Single-request journeys and journeys without think time get no allowance.
    """
    steps = scenario.iteration_steps
    requests = scenario.iteration_requests
    rate = scenario.target_request_rate or model.load_profile.target_request_rate
    if requests < 2 or not rate:
        return 0
    think = 0.0
    for index, step in enumerate(steps):
        pause = step.think_time or scenario.think_time
        # One pause after each step (a repeated step pauses once, after its last request);
        # arrival-rate journeys skip the pause after their last step.
        if index < len(steps) - 1:
            think += (pause.min_seconds + pause.max_seconds) / 2
    in_flight = math.ceil(rate / requests * think - 1e-9)
    return in_flight * requests


def steady_request_tolerance(model: LoadModel) -> int:
    return sum(journey_request_tolerance(model, scenario) for scenario in model.scenarios)


def steady_request_minimum(expected: int, tolerance: int) -> int:
    """The steady-state pass mark: the planned count less the allowance, never below half."""
    return max(expected - tolerance, math.ceil(expected / 2))


def _thresholds(model: LoadModel) -> list[dict]:
    rules: dict[str, list] = {}
    for th in model.thresholds:
        mapped = _threshold_metric(model, th)
        if not mapped:
            continue
        metric, agg = mapped
        expression = f"{agg}{th.op}{str(th.value).removesuffix('.0')}"
        if th.abort_on_fail:
            # Stop early when the rule is clearly broken; wait 10s so a slow first
            # request alone cannot end the test.
            rules.setdefault(metric, []).append({"threshold": expression, "abortOnFail": True, "delayAbortEval": "10s"})
        else:
            rules.setdefault(metric, []).append(expression)
    if model.load_profile.target_request_rate is not None:
        hold = model.load_profile.request_hold
        expected = model.load_profile.target_request_rate * (hold[1] if hold else model.load_profile.total_seconds)
        if hold:
            expected = steady_request_minimum(expected, steady_request_tolerance(model))
        rules["steady_http_requests" if hold else "http_reqs"] = [f"count>={expected}"]
        for index, scenario in enumerate(model.scenarios):
            if scenario.target_request_rate:
                metric = "steady_http_requests" if hold else "http_reqs"
                key = scenario_key(scenario, index)
                seconds = hold[1] if hold else model.load_profile.total_seconds
                count = scenario.target_request_rate * seconds
                if hold:
                    count = steady_request_minimum(count, journey_request_tolerance(model, scenario))
                    # The planned journey rate, so a CI report can show the goal itself
                    # rather than the slightly lower pass mark.
                    rules.setdefault(f"steady_target_rps{{scenario:{key}}}", [])
                rules[f"{metric}{{scenario:{key}}}"] = [f"count>={count}"]
        if hold:
            width = (hold[1] + 29) // 30
            for index in range((hold[1] + width - 1) // width):
                rules.setdefault(f"steady_http_requests{{hold_bucket:{index}}}", [])
        rules["dropped_iterations"] = ["count<1"]
    # An empty rule list still makes k6 report each journey's timing in its summary.
    for sc in model.scenarios:
        rules.setdefault(f"journey_duration{{journey:{sc.name}}}", [])
    for step in websocket_steps(model):
        for metric in WS_SUMMARY_METRICS:
            rules.setdefault(f"{metric}{{name:{step.name}}}", [])
    for step in grpc_steps(model):
        for metric in GRPC_SUMMARY_METRICS:
            rules.setdefault(f"{metric}{{name:{step.name}}}", [])
    for page in model.browser.pages if model.browser else []:
        for metric in PAGE_SUMMARY_METRICS:
            rules.setdefault(f"{metric}{{pa_page:{page_key(page.name)}}}", [])
    for journey in model.browser.journeys if model.browser else []:
        flow = page_key(journey.name)
        for metric in JOURNEY_SUMMARY_METRICS:
            rules.setdefault(f"{metric}{{pa_flow:{flow}}}", [])
        for name in journey.step_names():
            rules.setdefault(f"browser_step_duration{{pa_flow:{flow},pa_step:{page_key(name)}}}", [])
    out = []
    for metric, expressions in rules.items():
        if all(isinstance(item, str) for item in expressions):
            values = repr(expressions)
        else:
            values = (
                "["
                + ", ".join(
                    repr(item)
                    if isinstance(item, str)
                    else f"{{ threshold: {item['threshold']!r}, abortOnFail: true, "
                    f"delayAbortEval: {item['delayAbortEval']!r} }}"
                    for item in expressions
                )
                + "]"
            )
        out.append({"expr": f"{_js_threshold_key(metric)}: {values},"})
    return out


def _step_js(
    step,
    cap,
    dynamic,
    has_headers,
    has_data,
    static_headers_ref="HEADERS",
    indent: str = "    ",
    measure_hold=False,
    auth_var: str | None = None,
) -> str:
    """Generate the k6 request block for one step (handles vars, row, extract, headers).

    measure_hold is False or the requests/s target of the step's journey, recorded with
    each response during the steady-state hold. A wait-until step sends its request
    again until the condition holds; a repeated step runs the whole block N times.
    """
    name = step.name
    wait = step.wait_until
    assign = "res =" if wait else "const res ="
    method = step.method.value
    ml = method.lower()
    p = path_expr(step.path, cap, has_data)
    url = f"`${{BASE_URL}}{p}`"

    if step.query_params:
        query = body_expr(step.query_params, cap, has_data)
        separator = "&" if "?" in step.path else "?"
        url += f" + '{separator}' + Object.entries({query}).map(([key,value]) => encodeURIComponent(key) + '=' + encodeURIComponent(value)).join('&')"

    # headers param
    if has_headers and dynamic:
        hdr = "DYN_HEADERS(vars, typeof row !== 'undefined' ? row : {})"
    elif has_headers:
        hdr = static_headers_ref
    else:
        hdr = None

    if step.headers:
        local_headers = headers_expr(step.headers, cap, has_data)
        hdr = f"Object.assign({{}}, {hdr}, {local_headers})" if hdr else local_headers
    # Step tags go out as their own k6 tags, so a tag pass rule can filter on them.
    tag_fields = "".join(f", {tag_key(tag)}: '1'" for tag in step.tags)
    tags = f"tags: {{ name: {json.dumps(name)}{tag_fields} }}, timeout: REQUEST_TIMEOUT"
    capture = extract_code(step, indent="      ")

    lines = ["    {"]
    if method in ("GET", "HEAD", "OPTIONS", "DELETE"):
        params_obj = "{ " + (f"headers: {hdr}, " if hdr else "") + tags + " }"
        if method in ("HEAD", "OPTIONS"):
            lines.append(f"      {assign} http.request({json.dumps(method)}, {url}, null, {params_obj});")
        elif method == "GET":
            lines.append(f"      {assign} http.get({url}, {params_obj});")
        else:
            lines.append(f"      {assign} http.del({url}, null, {params_obj});")
    else:
        gql = getattr(step, "graphql_query", "") or ""
        body_format = getattr(step, "body_format", "json")
        form = body_format == "form"
        content_type = "application/x-www-form-urlencoded" if form else "application/json"
        if body_format == "multipart" and not gql:
            # multipart/form-data: text fields plus files; k6 writes the boundary itself,
            # so no Content-Type is set here.
            be = body_expr(step.body, cap, has_data, refs=True)
            files = (
                "["
                + ", ".join(
                    f"[{json.dumps(part.field)}, http.file(perfagentFileData({json.dumps(part.content)}, "
                    f"{json.dumps(part.encoding)}), {json.dumps(part.filename)}, {json.dumps(part.content_type)})]"
                    for part in step.files
                )
                + "]"
            )
            lines.append(f"      const payload = perfagentMultipart({be}, {files});")
            content_type = None
        elif body_format == "raw" and not gql:
            raw = raw_body_expr(step.raw_body or "", cap, has_data)
            lines.append(f"      const payload = `{raw}`;")
            content_type = step.content_type or "text/plain"
        elif gql:
            # GraphQL: body is {query, variables} — variables come from step.body
            vars_expr = body_expr(step.body, cap, has_data, refs=True) if step.body else "{}"
            lines.append(
                f"      const payload = JSON.stringify({{ query: {json.dumps(gql)}, variables: {vars_expr} }});"
            )
        elif form:
            be = body_expr(step.body, cap, has_data, refs=True)
            lines.append(f"      const payload = perfagentForm({be});")
        else:
            be = body_expr(step.body, cap, has_data, refs=True)
            lines.append(f"      const payload = JSON.stringify({be});")
        base_hdr = f"{{ 'Content-Type': {json.dumps(content_type)} }}" if content_type else "{}"
        if content_type in ("application/json", "application/x-www-form-urlencoded"):
            base_hdr = f"{{ 'Content-Type': '{content_type}' }}"  # long-standing exact form
        merged = base_hdr if not hdr else f"Object.assign({base_hdr}, {hdr})"
        if content_type is None:
            # A Content-Type from the test's headers would break the multipart boundary.
            merged = f"perfagentNoContentType({merged})"
        lines.append(f"      const params = {{ headers: {merged}, {tags} }};")
        lines.append(f"      {assign} http.{ml}({url}, payload, params);")

    hold_rate = _rate_literal(measure_hold)
    base_check = f"{json.dumps(name + ' status ok')}: (r) => r.status >= 200 && r.status < 400"
    extra = assertion_checks(step)
    if wait:
        # Send the request until the condition holds or the attempts run out.
        request = ["    " + line for line in lines[1:]]
        lines = ["    {", "      let res;"]
        if measure_hold:
            lines.append("      let responsePhase;")
        lines += [
            "      let waitMet = false;",
            f"      for (let attempt = 1; attempt <= {wait.max_attempts}; attempt++) {{",
            "        {",
            *request,
            "        }",
        ]
        if measure_hold:
            lines.append(f"        responsePhase = recordSteadyResponse({hold_rate});")
        lines += [
            f"        try {{ waitMet = Boolean(({wait_condition_js(wait)})(res)); }} catch (e) {{ waitMet = false; }}",
            f"        if (waitMet || attempt === {wait.max_attempts}) break;",
            f"        sleep({_rate_literal(wait.interval_seconds)});",
            "      }",
        ]
        base_check += f", {json.dumps(name + ' waited until ' + wait.label)}: () => waitMet"
    elif measure_hold:
        lines.append(f"      const responsePhase = recordSteadyResponse({hold_rate});")
    if auth_var:
        # Get a token, or a fresh one shortly before the current one expires.
        lines.insert(1, f"      vars.{auth_var} = perfagentAuthToken();")
    all_checks = base_check + (", " + extra if extra else "")
    phase_tag = ", perfagent_phase: responsePhase" if measure_hold else ""
    lines.append(
        f"      const ok = check(res, {{ {all_checks} }}, {{ perfagent_endpoint: {json.dumps(name)}{phase_tag} }});"
    )
    lines.append(f"      errorRate.add(res.status >= 400 || !ok, {{ name: {json.dumps(name)}{tag_fields} }});")
    lines.append(f"      perfagentBotCheck(res, {json.dumps(name)});")
    # Response bodies may contain credentials or user data.
    sname = json.dumps(step.name)
    lines.append(
        "      if (res.status >= 400 || !ok) {\n"
        f"        console.error(`[FAIL][VU ${{__VU}}] ${{{sname}}} — {method} status ${{res.status}} · ${{res.timings.duration}} ms · error code ${{res.error_code || 0}}`);\n"
        # Verify only: the start of the failed reply, so Verify can say why. PerfAgent masks it
        # before showing it, and a load run never logs it.
        f"        if (__ENV.PERFAGENT_VERIFY === '1') perfagentFailedReply({json.dumps(name)}, res);\n"
        "      }"
    )
    if capture:
        lines.append(capture)
        for extract in step.extract:
            label = json.dumps(f"{step.name} captured {extract.var}")
            value = f"vars.{extract.var}"
            lines.append(
                f"      if (__ENV.PERFAGENT_VERIFY === '1') check({value}, "
                f"{{ {label}: (v) => v !== undefined && v !== null && v !== '' }});"
            )
    lines.append("    }")
    if step.repeat > 1:
        # A simple loop: the whole request, its checks and captures, N times in a row.
        lines = (
            [f"    for (let repeat = 0; repeat < {step.repeat}; repeat++) {{"]
            + ["  " + line for line in lines]
            + ["    }"]
        )
    block = "\n".join(lines)
    if indent != "    ":
        extra_indent = indent[4:]
        block = "\n".join(extra_indent + line for line in block.split("\n"))
    return block


def _rate_literal(value) -> str:
    return str(value).removesuffix(".0")


def websocket_steps(model: LoadModel) -> list:
    return [step for sc in model.scenarios for step in sc.steps if step.kind == "websocket"]


WS_DECLS = """import k6ws from 'k6/ws';
const wsReplyTime = new Trend('ws_reply_time', true);
const wsSessionFailed = new Rate('ws_session_failed');
const WS_BASE_URL = BASE_URL.replace(/^http(s?):\\/\\//i, 'ws$1://');
// Verify and smoke runs shorten how long WebSocket connections stay open.
const WS_HOLD_MAX = __ENV.PERFAGENT_WS_HOLD_MAX_MS ? Number(__ENV.PERFAGENT_WS_HOLD_MAX_MS) : Infinity;
function perfagentWsMatch(data, kind, path, value) {
  const text = String(data);
  if (kind === 'contains') return text.indexOf(value) >= 0;
  try {
    let found = JSON.parse(text);
    for (const part of path.split('.')) {
      if (found === null || found === undefined) return false;
      found = found[part];
    }
    return found !== null && found !== undefined && String(found) === value;
  } catch (err) {
    return false;
  }
}"""


def websocket_step_js(step, cap, dynamic, has_headers, has_data, indent: str = "    ") -> str:
    """One WebSocket session (k6/ws blocks until it closes): connect, send, wait for the reply, hold, close.

    Message bodies are never logged. The hold counts as think time, not journey time."""
    ws = step.ws
    name = json.dumps(step.name)
    if has_headers and dynamic:
        hdr = "DYN_HEADERS(vars, typeof row !== 'undefined' ? row : {})"
    elif has_headers:
        hdr = "HEADERS"
    else:
        hdr = None
    if step.headers:
        local = headers_expr(step.headers, cap, has_data)
        hdr = f"Object.assign({{}}, {hdr}, {local})" if hdr else local
    tag_fields = "".join(f", {tag_key(tag)}: '1'" for tag in step.tags)
    params = "{ " + (f"headers: {hdr}, " if hdr else "") + "tags: wsTags }"
    last_send = max(0, len(ws.messages) - 1) * ws.send_interval_ms
    i = indent
    lines = [
        f"{i}{{",
        f"{i}  let wsMatched = {'false' if ws.expect else 'true'};",
        f"{i}  let wsError = '';",
        f"{i}  const wsTags = {{ name: {name}, pa_ws: '1'{tag_fields} }};",
        f"{i}  const wsHold = Math.min({ws.hold_seconds * 1000}, WS_HOLD_MAX);",
        f"{i}  const wsRes = k6ws.connect(`${{WS_BASE_URL}}{path_expr(step.path, cap, has_data)}`, {params}, "
        "function (socket) {",
        f"{i}    let sentAt = Date.now();",
        f"{i}    socket.on('open', function () {{",
        f"{i}      sentAt = Date.now();",
    ]
    for index, message in enumerate(ws.messages):
        text = f"`{path_expr(message.text, cap, has_data)}`"
        if index and ws.send_interval_ms:
            lines.append(
                f"{i}      socket.setTimeout(function () {{ socket.send({text}); }}, {index * ws.send_interval_ms});"
            )
        else:
            lines.append(f"{i}      socket.send({text});")
    if not ws.expect:
        lines.append(f"{i}      socket.setTimeout(function () {{ socket.close(); }}, {last_send} + wsHold);")
    lines.append(f"{i}    }});")
    if ws.expect:
        e = ws.expect
        lines += [
            f"{i}    socket.on('message', function (data) {{",
            f"{i}      if (!wsMatched && perfagentWsMatch(data, {json.dumps(e.kind)}, {json.dumps(e.path)}, "
            f"{json.dumps(e.value)})) {{",
            f"{i}        wsMatched = true;",
            f"{i}        wsReplyTime.add(Date.now() - sentAt, wsTags);",
            *reply_capture_js(step, "perfagentReply(undefined, data)", i + "        "),
            f"{i}        socket.setTimeout(function () {{ socket.close(); }}, wsHold);",
            f"{i}      }}",
            f"{i}    }});",
            f"{i}    socket.setTimeout(function () {{ if (!wsMatched) socket.close(); }}, "
            f"{last_send + ws.reply_timeout_seconds * 1000});",
        ]
    lines += [
        f"{i}    socket.on('error', function (e) {{ wsError = String(e && e.error ? e.error() : e); }});",
        f"{i}  }});",
        f"{i}  const wsChecks = {{ {json.dumps(step.name + ' connected')}: (r) => !!r && r.status === 101 }};",
    ]
    if ws.expect:
        lines.append(f"{i}  wsChecks[{json.dumps(step.name + ' ' + ws.expect.label)}] = () => wsMatched;")
    lines += [
        f"{i}  const wsOk = check(wsRes, wsChecks, {{ perfagent_endpoint: {name} }});",
        f"{i}  wsSessionFailed.add(!wsOk, wsTags);",
        f"{i}  errorRate.add(!wsOk, wsTags);",
        f"{i}  if (!wsOk) console.error(`[FAIL][VU ${{__VU}}] WebSocket {_js_template_safe(step.name)} "
        "status ${wsRes ? wsRes.status : 'none'} ${wsError}`);",
        f"{i}  thinkMs += {last_send} + wsHold;",
        f"{i}}}",
    ]
    return "\n".join(lines)


def grpc_steps(model: LoadModel) -> list:
    return [step for sc in model.scenarios for step in sc.steps if step.kind == "grpc"]


GRPC_DECLS = """import grpc from 'k6/net/grpc';
const grpcFailed = new Rate('grpc_failed');
// gRPC calls go to the target's host; TLS when the target is https.
const GRPC_TLS = /^https:/i.test(BASE_URL);
function perfagentGrpcAddress(port) {
  const m = BASE_URL.match(/^[a-z]+:\\/\\/(\\[[^\\]]+\\]|[^\\/:?#]+)(?::(\\d+))?/i);
  const host = m ? m[1] : 'localhost';
  return `${host}:${port || (m && m[2]) || (GRPC_TLS ? 443 : 80)}`;
}
function perfagentGrpcMatch(message, path, value) {
  let found = message;
  for (const part of path.split('.')) {
    if (found === null || found === undefined) return false;
    found = found[part];
  }
  return found !== null && found !== undefined && String(found) === value;
}"""


# A gRPC stream as one awaited call. It resolves with the number of replies, the last reply, whether any
# reply matched the step's reply check, and the status as a number (stream errors carry plain codes).
# k6 ends the stream at the timeout; when the step only listens for a while (`listening`), reaching that
# time is how a live stream is meant to end, so it counts as OK.
GRPC_STREAM_DECLS = """const GRPC_LISTEN_MAX = __ENV.PERFAGENT_GRPC_LISTEN_MAX_MS ? Number(__ENV.PERFAGENT_GRPC_LISTEN_MAX_MS) : Infinity;
function perfagentGrpcStream(client, method, messages, params, listening, expect) {
  return new Promise((resolve) => {
    const out = { status: 0, message: undefined, count: 0, matched: false, error: '' };
    let stream;
    try {
      stream = new grpc.Stream(client, method, params);
    } catch (e) {
      out.status = null;
      out.error = String(e);
      resolve(out);
      return;
    }
    stream.on('data', (message) => {
      out.count += 1;
      out.message = message;
      if (expect && perfagentGrpcMatch(message, expect.path, expect.value)) out.matched = true;
    });
    stream.on('error', (e) => {
      const code = e && e.code !== undefined ? Number(e.code) : null;
      if (listening && code === 4) return;  // DEADLINE_EXCEEDED: the listening time is over
      out.status = code;
      out.error = (e && e.message) || String(e);
    });
    stream.on('end', () => resolve(out));
    for (const message of messages) stream.write(message);
    stream.end();
  });
}"""


# A WebSocket or gRPC reply wrapped like an HTTP response, so the usual capture code
# (res.json(path), res.body) can read it.
REPLY_DECLS = """function perfagentReply(message, text) {
  return {
    body: text === undefined ? JSON.stringify(message) : String(text),
    json(path) {
      let node = message;
      if (text !== undefined) {
        try { node = JSON.parse(text); } catch (e) { return undefined; }
      }
      for (const part of path ? String(path).split('.') : []) {
        if (node === null || node === undefined) return undefined;
        node = node[part];
      }
      return node;
    },
  };
}"""


def reply_capture_js(step, reply: str, indent: str) -> list[str]:
    """Save a WebSocket or gRPC step's captures from `reply` (an expression), like an HTTP step's."""
    if not step.extract:
        return []
    lines = [f"{indent}{{", f"{indent}  const res = {reply};", extract_code(step, indent=indent + "  ")]
    for capture in step.extract:
        label = json.dumps(f"{step.name} captured {capture.var}")
        lines.append(
            f"{indent}  if (__ENV.PERFAGENT_VERIFY === '1') check(vars.{capture.var}, "
            f"{{ {label}: (v) => v !== undefined && v !== null && v !== '' }});"
        )
    lines.append(f"{indent}}}")
    return lines


def grpc_status_js(status: str) -> str:
    """OK -> grpc.StatusOK, NOT_FOUND -> grpc.StatusNotFound."""
    if status == "OK":
        return "grpc.StatusOK"
    return "grpc.Status" + "".join(part.capitalize() for part in status.split("_"))


def grpc_client_decls(model: LoadModel) -> str:
    """One client per gRPC step, made in the init context (so one per user); each connects on first use.
    A step with a .proto file loads it here (k6 reads files only in the init context)."""
    lines = []
    for index, step in enumerate(grpc_steps(model)):
        lines.append(f"const grpcClient{index} = new grpc.Client();")
        if step.grpc.proto:
            lines.append(f"grpcClient{index}.load(null, {json.dumps(proto_filename(step.grpc.proto))});")
        lines.append(f"let grpcReady{index} = false;")
    return "\n".join(lines)


def proto_files(model: LoadModel) -> dict[str, str]:
    """The .proto files the plan's gRPC steps load, by file name."""
    return {proto_filename(step.grpc.proto): step.grpc.proto for step in grpc_steps(model) if step.grpc.proto}


def grpc_step_js(step, index: int, cap, has_data, indent: str = "    ") -> str:
    """One unary gRPC call, found through server reflection or the step's .proto file. Reply bodies are never logged."""
    call = step.grpc
    name = json.dumps(step.name)
    tag_fields = "".join(f", {tag_key(tag)}: '1'" for tag in step.tags)
    client, ready = f"grpcClient{index}", f"grpcReady{index}"
    timeout = json.dumps(f"{call.timeout_seconds}s")
    params = f"tags: grpcTags, timeout: {timeout}"
    if call.metadata:
        params = f"metadata: {headers_expr(call.metadata, cap, has_data)}, " + params
    i = indent
    lines = [
        f"{i}{{",
        f"{i}  const grpcTags = {{ name: {name}, pa_grpc: '1'{tag_fields} }};",
        f"{i}  let grpcRes = null;",
        f"{i}  let grpcError = '';",
        f"{i}  if (!{ready}) {{",
        f"{i}    try {{",
        f"{i}      {client}.connect(perfagentGrpcAddress({call.port or 0}), "
        f"{{ plaintext: !GRPC_TLS, reflect: {'false' if call.proto else 'true'}, timeout: {timeout} }});",
        f"{i}      {ready} = true;",
        f"{i}    }} catch (e) {{",
        f"{i}      grpcError = String(e);",
        f"{i}    }}",
        f"{i}  }}",
    ]
    method = json.dumps(step.path.lstrip("/"))
    if call.streaming == "none":
        lines += [
            f"{i}  if ({ready}) {{",
            f"{i}    try {{",
            f"{i}      grpcRes = {client}.invoke({method}, {body_expr(call.message, cap, has_data)}, {{ {params} }});",
            f"{i}    }} catch (e) {{",
            f"{i}      grpcError = String(e);",
            f"{i}    }}",
            f"{i}  }}",
        ]
    else:
        sent = call.messages if call.streaming in ("client", "both") else [call.message]
        messages = "[" + ", ".join(body_expr(message, cap, has_data) for message in sent) + "]"
        expect = (
            f"{{ path: {json.dumps(call.expect.path)}, value: {json.dumps(call.expect.value)} }}"
            if call.expect
            else "null"
        )
        if call.listen_seconds:
            stream_params = params.replace(
                f"timeout: {timeout}", f"timeout: `${{Math.min({call.listen_seconds * 1000}, GRPC_LISTEN_MAX)}}ms`"
            )
        else:
            stream_params = params
        lines += [
            f"{i}  if ({ready}) {{",
            f"{i}    grpcRes = await perfagentGrpcStream({client}, {method}, {messages}, {{ {stream_params} }}, "
            f"{'true' if call.listen_seconds else 'false'}, {expect});",
            f"{i}    grpcError = grpcRes.error;",
            f"{i}  }}",
        ]
    status = (
        grpc_status_js(call.expect_status) if call.streaming == "none" else str(GRPC_STATUSES.index(call.expect_status))
    )
    lines.append(
        f"{i}  const grpcChecks = {{ {json.dumps(step.name + ' status ' + call.expect_status)}: "
        f"(r) => !!r && r.status === {status} }};"
    )
    if call.expect:
        e = call.expect
        matched = (
            "r.matched"
            if call.streaming != "none"
            else f"perfagentGrpcMatch(r.message, {json.dumps(e.path)}, {json.dumps(e.value)})"
        )
        label = e.label if call.streaming in ("none", "client") else "some " + e.label
        lines.append(f"{i}  grpcChecks[{json.dumps(step.name + ' ' + label)}] = (r) => !!r && {matched};")
    if call.min_replies:
        lines.append(
            f"{i}  grpcChecks[{json.dumps(f'{step.name} at least {call.min_replies} replies')}] = "
            f"(r) => !!r && r.count >= {call.min_replies};"
        )
    lines += [
        f"{i}  const grpcOk = check(grpcRes, grpcChecks, {{ perfagent_endpoint: {name} }});",
        f"{i}  grpcFailed.add(!grpcOk, grpcTags);",
        f"{i}  errorRate.add(!grpcOk, grpcTags);",
        f"{i}  if (!grpcOk) console.error(`[FAIL][VU ${{__VU}}] gRPC {_js_template_safe(step.name)} "
        "status ${grpcRes ? grpcRes.status : 'none'} ${grpcError}`);",
        *reply_capture_js(step, "perfagentReply(grpcRes ? grpcRes.message : undefined)", i + "  "),
        f"{i}}}",
    ]
    return "\n".join(lines)


def _js_template_safe(text: str) -> str:
    return " ".join(text.splitlines()).replace("\\", "\\\\").replace("`", "\\`").replace("${", "\\${")


def _scenario_js(
    sc,
    si,
    cap,
    data_on,
    needs_vars,
    has_headers,
    dynamic,
    row_mode="random",
    scenario_count=1,
    arrival=False,
    measure_hold=False,
    auth_var: str | None = None,
    grpc_index: dict[str, int] | None = None,
    auth_model=None,
) -> str:
    fn = _func_name(sc.name, si)
    key = scenario_key(sc, si)
    once = sc.setup_steps
    pool = pooled(auth_model)
    # A gRPC stream is awaited, so its journey is async. k6's group() does not take async functions,
    # so such a journey runs its steps in an awaited inner function instead (Verify tags it itself).
    streams = any(step.kind == "grpc" and step.grpc.streaming != "none" for step in sc.steps)
    out = [f"export {'async ' if streams else ''}function {fn}({'data' if once or pool else ''}) {{"]
    if pool:
        out.append("  perfagentSessionFrom(data);")
    if needs_vars:
        out.append("  let vars = {};")
    if data_on:
        out.append(k6_row_pick(row_mode, si, scenario_count))
    out.append("  const journeyStart = Date.now();")
    out.append("  let thinkMs = 0;")
    out.append("  await (async function () {" if streams else f"  group({json.dumps(sc.name)}, function () {{")

    def emit(index, step, indent="    "):
        repeats = not step.run_once and not step.once_per_user
        if step.kind in ("websocket", "grpc"):
            if step.kind == "grpc":
                out.append(grpc_step_js(step, (grpc_index or {})[step.name], cap, data_on, indent=indent))
            else:
                out.append(websocket_step_js(step, cap, dynamic, has_headers, data_on, indent=indent))
            pause = step.think_time or sc.think_time
            think, lo = round(pause.max_seconds - pause.min_seconds, 3), pause.min_seconds
            if not arrival or index < len(sc.steps) - 1:
                out.append(f"{indent}thinkMs += perfagentThink({think}, {lo});")
            return
        out.append(
            _step_js(
                step,
                cap,
                dynamic,
                has_headers,
                data_on,
                indent=indent,
                measure_hold=measure_hold if repeats else False,
                auth_var=auth_var,
            )
        )
        pause = step.think_time or sc.think_time
        think, lo = round(pause.max_seconds - pause.min_seconds, 3), pause.min_seconds
        if not arrival or index < len(sc.steps) - 1:
            out.append(f"{indent}thinkMs += perfagentThink({think}, {lo});")

    if once:
        # Values from steps that ran once in setup() are shared with every iteration.
        # Without them (for example during Verify) the steps run here instead.
        out.append(f"    if (data && data[{json.dumps(key)}]) {{")
        out.append(f"      Object.assign(vars, data[{json.dumps(key)}]);")
        out.append("    } else {")
        for index, step in enumerate(once):
            emit(index, step, indent="      ")
        out.append("    }")
    per_user = sc.user_steps
    if per_user:
        # Once per virtual user: the first iteration runs these steps (a sign-in, say)
        # and keeps what they capture; later iterations of the same user reuse it. k6
        # runs a separate copy of the script per virtual user, so PERFAGENT_USER is per user.
        # Nothing is kept while a capture is empty, so a failed sign-in is retried.
        captures = [ex.var for step in per_user for ex in step.extract]
        out.append(f"    if (PERFAGENT_USER[{json.dumps(key)}]) {{")
        out.append(f"      Object.assign(vars, PERFAGENT_USER[{json.dumps(key)}]);")
        out.append("    } else {")
        out.append("      {")
        if data_on:
            out.append("        // Each virtual user uses its own row, numbered across every machine.")
            for line in k6_user_row(row_mode).splitlines():
                out.append("        " + line)
        for index, step in enumerate(per_user):
            emit(index, step, indent="        ")
        out.append("      }")
        kept = ", ".join(f"{json.dumps(name)}: vars[{json.dumps(name)}]" for name in captures)
        if captures:
            ready = " && ".join(f"perfagentKept(vars[{json.dumps(name)}])" for name in captures)
            out.append(f"      if ({ready}) PERFAGENT_USER[{json.dumps(key)}] = {{ {kept} }};")
        else:
            out.append(f"      PERFAGENT_USER[{json.dumps(key)}] = {{}};")
        out.append("    }")
    for index, step in enumerate(sc.steps):
        if step.run_once or step.once_per_user:
            continue
        emit(index, step)
    out.append("  })();" if streams else "  });")
    out.append(f"  journeyDuration.add(Date.now() - journeyStart - thinkMs, {{ journey: {json.dumps(sc.name)} }});")
    out.append("}")
    return "\n".join(out)


def _setup_js(model, cap, data_on, has_headers, dynamic, auth_var: str | None = None) -> str:
    """setup(): run each journey's run-once steps (such as a login) a single time."""
    out = [
        "export function setup() {",
        "  // Verify runs every step inside its journey, so nothing is shared here.",
        "  if (__ENV.PERFAGENT_VERIFY === '1') return {};",
        "  const shared = {};",
    ]
    if pooled(model.auth):
        out.append("  shared.perfagentSessions = perfagentSignInPool();  // the session pool (F6)")
    for si, sc in enumerate(model.scenarios):
        if not sc.setup_steps:
            continue
        out.append(f"  shared[{json.dumps(scenario_key(sc, si))}] = (function () {{")
        out.append("    let vars = {};")
        if data_on:
            out.append("    const row = DATA.length ? DATA[0] : {};")
        for step in sc.setup_steps:
            out.append(_step_js(step, cap, dynamic, has_headers, data_on, auth_var=auth_var))
        out.append("    return vars;")
        out.append("  })();")
    out.append("  return shared;")
    out.append("}")
    return "\n".join(out)


PER_USER_DECLS = """// Values each virtual user keeps between its iterations (steps run once per user).
const PERFAGENT_USER = {};
function perfagentKept(value) {
  return value !== undefined && value !== null && value !== '';
}"""


FORM_HELPER = """function perfagentForm(fields) {
  // application/x-www-form-urlencoded body, e.g. username=ada&password=secret
  return Object.keys(fields).map(function (key) {
    const value = fields[key];
    return encodeURIComponent(key) + '=' + encodeURIComponent(value === undefined || value === null ? '' : String(value));
  }).join('&');
}"""


MULTIPART_HELPER = """function perfagentFileData(content, encoding) {
  // Inline file content from the plan: text, or base64 for binary files.
  return encoding === 'base64' ? perfagentEncoding.b64decode(content, 'std') : content;
}
function perfagentMultipart(fields, files) {
  // multipart/form-data body: text fields as strings, then each file.
  const body = {};
  Object.keys(fields).forEach(function (key) {
    const value = fields[key];
    body[key] = value === undefined || value === null ? '' : String(value);
  });
  files.forEach(function (part) { body[part[0]] = part[1]; });
  return body;
}
function perfagentNoContentType(headers) {
  const out = {};
  Object.keys(headers).forEach(function (key) {
    if (key.toLowerCase() !== 'content-type') out[key] = headers[key];
  });
  return out;
}"""


FAILED_REPLY_HELPER = """function perfagentFailedReply(name, res) {
  // Verify only: the start of a failed reply. PerfAgent masks it before anyone sees it.
  const body = typeof res.body === 'string' ? res.body : '';
  const headers = res.headers || {};
  console.error('[PA_REPLY] ' + encodeURIComponent(JSON.stringify({
    name: name, status: res.status, type: String(headers['Content-Type'] || headers['content-type'] || ''),
    body: body.slice(0, 2048), size: body.length, blocked_by: perfagentBotVendor(res),
  })));
}"""


def _sends_body(step) -> bool:
    return step.method.value not in ("GET", "HEAD", "OPTIONS", "DELETE") and not step.graphql_query


AUTH_TOKEN_STEP = "Get access token"


def auth_helper_js(auth) -> str:
    """OAuth2 client credentials: one token per virtual user, fetched again shortly
    before it expires. k6 runs a separate copy of the script per virtual user, so the
    cached token below belongs to one user."""
    if auth.token_url.startswith(("http://", "https://")):
        url = json.dumps(auth.token_url)
    else:
        url = "BASE_URL + " + json.dumps(auth.token_url)
    fields = {"grant_type": "client_credentials"}
    if auth.scope:
        fields["scope"] = auth.scope
    if auth.send_credentials == "body":
        body = (
            f"perfagentAuthForm(Object.assign({json.dumps(fields)}, "
            "{ client_id: PERFAGENT_CLIENT_ID, client_secret: PERFAGENT_CLIENT_SECRET }))"
        )
        headers = "{ 'Content-Type': 'application/x-www-form-urlencoded' }"
    else:
        body = f"perfagentAuthForm({json.dumps(fields)})"
        headers = (
            "{ 'Content-Type': 'application/x-www-form-urlencoded', Authorization: 'Basic ' + "
            "encoding.b64encode(encodeURIComponent(PERFAGENT_CLIENT_ID) + ':' + "
            "encodeURIComponent(PERFAGENT_CLIENT_SECRET)) }"
        )
    token_path = json.dumps(auth.token_field.replace("[", ".").replace("]", ""))
    expires_path = json.dumps(auth.expires_field.replace("[", ".").replace("]", ""))
    name = json.dumps(AUTH_TOKEN_STEP)
    expires = f"Number(res.json({expires_path})) || 0" if auth.expires_field else "0"
    # A secret reference (F8) reads its own PERF_FILL_ name; a plain value saved in older plans
    # is passed by the runner as PERF_OAUTH_CLIENT_SECRET.
    secret_env = whole_reference(auth.client_secret) or "PERF_OAUTH_CLIENT_SECRET"
    return f"""// Sign-in helper: OAuth2 client credentials, refreshed before the token expires.
const PERFAGENT_CLIENT_ID = {json.dumps(auth.client_id)};
const PERFAGENT_CLIENT_SECRET = (__ENV.{secret_env} || '');
const PERFAGENT_AUTH = {{ token: '', refreshAt: 0 }};
function perfagentAuthForm(fields) {{
  return Object.keys(fields).map((key) => encodeURIComponent(key) + '=' + encodeURIComponent(fields[key])).join('&');
}}
function perfagentAuthToken() {{
  if (PERFAGENT_AUTH.token && Date.now() < PERFAGENT_AUTH.refreshAt) return PERFAGENT_AUTH.token;
  if (!PERFAGENT_CLIENT_SECRET) throw new Error('Set {secret_env} before running this script.');
  const started = Date.now();
  const res = http.post({url}, {body}, {{ headers: {headers}, tags: {{ name: {name} }}, timeout: REQUEST_TIMEOUT, redirects: 0 }});
  let token = '';
  let lifetime = 0;
  try {{ token = res.json({token_path}) || ''; lifetime = {expires}; }} catch (e) {{ token = ''; }}
  const ok = check(res, {{ {json.dumps(AUTH_TOKEN_STEP + " status ok")}: (r) => r.status >= 200 && r.status < 300 && token !== '' }}, {{ perfagent_endpoint: {name} }});
  errorRate.add(!ok, {{ name: {name} }});
  if (!ok) {{
    console.error(`[FAIL][VU ${{__VU}}] ${{{name}}} — POST status ${{res.status}} · no token in the response`);
    return PERFAGENT_AUTH.token;  // keep the old token (if any); try again on the next request
  }}
  const seconds = lifetime > 0 ? lifetime : {auth.default_lifetime_seconds};
  // Refresh early, but never sooner than halfway through the token's life.
  const early = Math.min({auth.refresh_before_seconds}, seconds / 2);
  PERFAGENT_AUTH.token = String(token);
  PERFAGENT_AUTH.refreshAt = started + (seconds - early) * 1000;
  return PERFAGENT_AUTH.token;
}}"""


def browser_pages(model: LoadModel, taken: set[str]) -> list[dict]:
    """One k6 browser scenario per page; the pa_page scenario tag labels its metrics."""
    out = []
    for index, page in enumerate(model.browser.pages if model.browser else []):
        key = f"pa_page_{index}"
        while key in taken:
            key += "_"
        out.append(
            {
                "key": key,
                "func_name": f"paPage{index}",
                "tag": page_key(page.name),
                "vus": model.browser.vus_per_page,
            }
        )
    return out


def browser_page_js(model: LoadModel, page, meta: dict) -> str:
    """Open one page in the browser, time it, and count a failed visit."""
    plan = model.browser
    timeout = plan.timeout_seconds * 1000
    lines = [
        f"// Page speed: {' '.join(page.name.splitlines())}",
        f"export async function {meta['func_name']}() {{",
        "  const page = await browser.newPage();",
        "  let failed = true;",
        "  try {",
        "    await perfagentSameOriginOnly(page);",
        f"    const res = await page.goto(BASE_URL + {json.dumps(page.path)}, "
        f"{{ waitUntil: 'load', timeout: {timeout} }});",
    ]
    if page.wait_for:
        lines.append(
            f"    await page.locator({json.dumps(page.wait_for)}).waitFor({{ state: 'visible', timeout: {timeout} }});"
        )
    lines += [
        "    failed = !res || res.status() >= 400;",
        "    // A small page can finish loading before its first paint; wait for the paint so the",
        "    // browser reports First paint and Largest paint before the page closes.",
        "    await perfagentAwaitPaint(page);",
        "  } catch (err) {",
        "    failed = true;",
        "  } finally {",
        "    pageVisitFailed.add(failed ? 1 : 0);",
        "    await page.close();",
        "  }",
    ]
    if plan.think_seconds:
        lines.append(f"  sleep({str(plan.think_seconds).removesuffix('.0')});")
    lines.append("}")
    return "\n".join(lines)


def browser_journeys(model: LoadModel, taken: set[str]) -> list[dict]:
    """One k6 browser scenario per journey; the pa_flow scenario tag labels its metrics."""
    out = []
    for index, journey in enumerate(model.browser.journeys if model.browser else []):
        key = f"pa_flow_{index}"
        while key in taken:
            key += "_"
        out.append({"key": key, "func_name": f"paFlow{index}", "tag": page_key(journey.name), "vus": journey.vus})
    return out


def _fill_value_js(value: str) -> str:
    source, name = fill_source(value)
    if source == "column":
        return f"String(row[{json.dumps(name)}] ?? '')"
    if source == "env":
        return f"perfagentFillEnv({json.dumps(name)})"
    if source == "totp":
        seed = (
            f"perfagentFillEnv({json.dumps(name)})"
            if name.startswith("PERF_FILL_")
            else f"String(row[{json.dumps(name)}] ?? '')"
        )
        return f"perfagentTotp({seed})"
    return json.dumps(value)


def _journey_step_js(step, timeout: int) -> list[str]:
    """The body of one step's action. Every value enters the script through json.dumps."""
    locator = f"page.locator({json.dumps(step.selector)})"
    if step.kind == "goto":
        return [
            f"const res = await page.goto(BASE_URL + {json.dumps(step.path)}, {{ waitUntil: 'load', timeout: {timeout} }});",
            "if (!res || res.status() >= 400) throw new Error('The page answered ' + (res ? 'HTTP ' + res.status() : 'nothing'));",
            "await perfagentAwaitPaint(page);",
        ]
    if step.kind == "click" and step.navigates:
        return [
            "await Promise.all([",
            f"  page.waitForNavigation({{ waitUntil: 'load', timeout: {timeout} }}),",
            f"  {locator}.click({{ timeout: {timeout} }}),",
            "]);",
            "await perfagentAwaitPaint(page);",
        ]
    if step.kind == "click":
        return [f"await {locator}.click({{ timeout: {timeout} }});"]
    if step.kind == "fill":
        lines = []
        if fill_source(step.value)[0] == "text":
            lines.append(f"await perfagentNoPlainPassword(page, {json.dumps(step.selector)}, {timeout});")
        return lines + [f"await {locator}.fill({_fill_value_js(step.value)}, {{ timeout: {timeout} }});"]
    if step.kind == "press":
        return [f"await {locator}.press({json.dumps(step.key)}, {{ timeout: {timeout} }});"]
    if step.kind == "wait_for":
        return [f"await {locator}.waitFor({{ state: 'visible', timeout: {timeout} }});"]
    return [f"await perfagentExpectText(page, {json.dumps(step.selector)}, {json.dumps(step.text)}, {timeout});"]


def browser_journey_js(model: LoadModel, journey, meta: dict) -> str:
    """Walk one journey in the browser: time each step, check the page stayed on the site."""
    timeout = model.browser.timeout_seconds * 1000
    pause = int(journey.think_seconds * 1000)
    uses_row = any(step.kind == "fill" and value_column(step.value) for step in journey.steps)
    lines = [
        f"// Browser journey: {journey.name}",
        f"export async function {meta['func_name']}() {{",
        "  const page = await browser.newPage();",
        "  let timed = 0;",
        "  let failed = true;",
    ]
    if uses_row:
        lines.append("  const row = DATA[(exec.vu.idInTest - 1) % DATA.length];  // one row per browser user")
    lines += ["  try {", "    await perfagentSameOriginStrict(page);"]
    for index, (name, step) in enumerate(zip(journey.step_names(), journey.steps, strict=True)):
        if index and pause:
            lines.append(f"    await page.waitForTimeout({pause});")
        lines.append(f"    // Step {index + 1}: {name} ({step.kind})")
        lines.append(
            f"    timed += await perfagentStep(page, {meta['index']}, {index}, {json.dumps(name)}, "
            f"{json.dumps(page_key(name))}, async () => {{"
        )
        lines += ["      " + line for line in _journey_step_js(step, timeout)]
        lines.append("    });")
    lines += [
        "    failed = false;",
        "  } catch (err) {",
        "    failed = true;",
        "  } finally {",
        "    browserJourneyFailed.add(failed ? 1 : 0);",
        "    if (!failed) browserJourneyDuration.add(timed);",
        "    await page.close();",
        "  }",
        "}",
    ]
    return "\n".join(lines)


JOURNEY_DECLS = """const browserStepDuration = new Trend('browser_step_duration', true);
const browserJourneyDuration = new Trend('browser_journey_duration', true);
const browserJourneyFailed = new Rate('browser_journey_failed');
// Journeys type into the site, so they never run without the same-origin block.
async function perfagentSameOriginStrict(page) {
  if (typeof page.route !== 'function') {
    throw new Error('This k6 cannot keep the browser on the site under test. Update k6 to run browser journeys.');
  }
  await perfagentSameOriginOnly(page);
}
function perfagentOnSite(url) {
  const lower = String(url || '').toLowerCase();
  return lower === PAGE_ORIGIN || lower.indexOf(PAGE_ORIGIN + '/') === 0 || lower.indexOf(PAGE_ORIGIN + '?') === 0;
}
function perfagentFillEnv(name) {
  const value = __ENV[name];
  if (value === undefined || value === '') throw new Error(name + ' is not set where PerfAgent runs.');
  return value;
}
async function perfagentNoPlainPassword(page, selector, timeout) {
  const type = await page.locator(selector).getAttribute('type', { timeout: timeout });
  if (String(type || '').toLowerCase() === 'password') {
    throw new Error('A password field needs a data column or an environment variable, not typed text.');
  }
}
async function perfagentExpectText(page, selector, text, timeout) {
  const element = page.locator(selector);
  await element.waitFor({ state: 'visible', timeout: timeout });
  const until = Date.now() + timeout;
  for (;;) {
    if (String((await element.textContent()) || '').indexOf(text) !== -1) return;
    if (Date.now() > until) throw new Error('Text ' + JSON.stringify(text) + ' is not on the page.');
    await page.waitForTimeout(250);
  }
}
// Times one step; in a try run (PERFAGENT_VERIFY=1) it also prints one line per step.
async function perfagentStep(page, journey, step, name, tag, action) {
  const started = Date.now();
  let error = '';
  try {
    await action();
    if (!perfagentOnSite(page.url())) throw new Error('Left the site under test.');
  } catch (err) {
    error = String((err && err.message) || err).split('\\n')[0].slice(0, 300);
  }
  const ms = Date.now() - started;
  if (!error) browserStepDuration.add(ms, { pa_step: tag });
  if (__ENV.PERFAGENT_VERIFY === '1') {
    console.log('PERFAGENT_STEP ' + JSON.stringify({ j: journey, s: step, ok: !error, ms: ms, error: error }));
    // Try in browser shows the page as it was when the step failed.
    if (error) await page.screenshot({ path: 'perfagent-try-' + journey + '.png' }).catch(() => {});
  }
  if (error) throw new Error('Step ' + (step + 1) + ' ' + JSON.stringify(name) + ': ' + error);
  return ms;
}"""


BROWSER_DECLS = """import { browser } from 'k6/browser';
const pageVisitFailed = new Rate('page_visit_failed');
const PAGE_ORIGIN = (BASE_URL.match(/^https?:\\/\\/[^/]+/i) || [BASE_URL])[0].toLowerCase();
// Pages load only from the site under test: other sites (CDNs, analytics) are blocked.
async function perfagentAwaitPaint(page) {
  try {
    await page.waitForFunction(
      () => performance.getEntriesByType('paint').some((e) => e.name === 'first-contentful-paint'),
      { polling: 'raf', timeout: 5000 },
    );
  } catch (err) {
    // A page that never paints content is still a visit; its paint timings stay empty.
  }
  await page.waitForTimeout(250);
}
async function perfagentSameOriginOnly(page) {
  if (typeof page.route !== 'function') return;
  await page.route(/.*/, async (route) => {
    const url = route.request().url();
    const lower = url.toLowerCase();
    const same = lower === PAGE_ORIGIN || lower.indexOf(PAGE_ORIGIN + '/') === 0 || lower.indexOf(PAGE_ORIGIN + '?') === 0;
    if (same || lower.indexOf('data:') === 0 || lower.indexOf('blob:') === 0) await route.continue();
    else await route.abort();
  });
}"""


def render_k6(model: LoadModel, filename: str = "loadtest.js") -> str:
    data_on = uses_data(model)
    corr_on = uses_correlation(model)
    cap = captured_vars(model)
    headers = dict(getattr(model, "headers", {}) or {})
    auth = model.auth
    auth_var = auth.var if auth else None
    if isinstance(auth, BrowserCaptureAuth) and auth.send_as == "cookie":
        # A captured cookie goes back as a cookie (F6); a Cookie header the plan sets wins.
        if auth.add_header and not any(name.lower() == "cookie" for name in headers):
            headers["Cookie"] = auth.key + "=${" + auth.var + "}"
    elif auth and auth.add_header and not any(name.lower() == "authorization" for name in headers):
        headers["Authorization"] = "Bearer ${" + auth.var + "}"
    bypass = model.access.bypass_header if model.access else None
    if bypass:
        # Every plan request goes to BASE_URL, so the header reaches only the target, never a token URL.
        headers = {key: value for key, value in headers.items() if key.lower() != bypass.name.lower()}
        headers[bypass.name] = "${env:" + bypass.env + "}"
    has_headers = bool(headers)
    dynamic = has_headers and headers_dynamic(headers)
    run_once = any(sc.setup_steps for sc in model.scenarios)
    per_user = any(sc.user_steps for sc in model.scenarios)
    # `vars` holds captured values; dynamic headers and shared setup values read it too.
    needs_vars = corr_on or dynamic or run_once or per_user

    request_rate = model.load_profile.target_request_rate
    if request_rate is not None and (
        (len(model.scenarios) != 1 and not all(sc.target_request_rate for sc in model.scenarios))
        or (not model.load_profile.request_hold and model.load_profile.arrival_rate != request_rate)
    ):
        raise ValueError("Set a matching HTTP request rate and specify a target for each independent journey.")

    fractions = model.normalised_weights()
    rates = (
        _allocate(model.load_profile.arrival_rate, fractions)
        if model.load_profile.arrival_rate
        else [0] * len(fractions)
    )
    vus = (
        _allocate(model.load_profile.pre_allocated_vus, fractions)
        if model.load_profile.arrival_rate
        else [0] * len(fractions)
    )
    scenarios_meta = []
    scenario_funcs = []
    profile = model.load_profile
    executor = profile.executor
    options = profile.executor_options
    open_model = executor in {"constant-arrival-rate", "ramping-arrival-rate"}
    if not profile.arrival_rate and max(profile.peak_users, profile.start_users) < len(fractions):
        raise ValueError("Peak users must be at least the number of journeys. Increase users or combine journeys.")
    targets = [_allocate_users(stage.target_users, fractions) for stage in profile.stages]
    starts = _allocate_users(profile.start_users, fractions)
    rate_starts = [0] * len(fractions)
    rate_targets = []
    iterations = [options.iterations if options else None] * len(fractions)
    if executor == "ramping-arrival-rate":
        vus = targets[0]
        rate_starts = _allocate(options.start_rate, fractions) if options.start_rate else rate_starts
        rate_targets = [
            _allocate(stage.target_rate, fractions) if stage.target_rate else [0] * len(fractions)
            for stage in options.rate_stages
        ]
    journey_rates = [sc.target_request_rate for sc in model.scenarios]
    if all(journey_rates):
        if sum(journey_rates) != request_rate:
            raise ValueError("Journey request rates must add up to the workload target.")
        rates = journey_rates
        if profile.request_hold:
            rate_targets = [
                journey_rates if stage.target_rate else [0] * len(fractions) for stage in options.rate_stages
            ]
    if executor == "shared-iterations":
        spare = _allocate_users(options.iterations - profile.peak_users, fractions)
        iterations = [users + extra for users, extra in zip(targets[0], spare, strict=True)]
    for i, sc in enumerate(model.scenarios):
        scenarios_meta.append(
            {
                "key": scenario_key(sc, i),
                "func_name": _func_name(sc.name, i),
                "stages": [
                    {"duration": stage.duration_seconds, "target": allocation[i]}
                    for stage, allocation in zip(profile.stages, targets, strict=True)
                ],
                "rate": rates[i],
                "time_unit": sc.iteration_requests if request_rate else 1,
                "vus": vus[i],
                "start_vus": starts[i],
                "fixed_vus": targets[0][i],
                "iterations": iterations[i],
                "start_rate": rate_starts[i],
                "rate_stages": [
                    {"duration": stage.duration_seconds, "target": allocation[i]}
                    for stage, allocation in zip(options.rate_stages if options else [], rate_targets, strict=True)
                ],
            }
        )
        scenario_funcs.append(
            _scenario_js(
                sc,
                i,
                cap,
                data_on,
                needs_vars,
                has_headers,
                dynamic,
                row_mode=model.data_file.row_mode if data_on else "random",
                scenario_count=len(model.scenarios),
                arrival=open_model,
                measure_hold=(sc.target_request_rate or request_rate) if profile.request_hold else False,
                auth_var=auth_var,
                grpc_index={step.name: n for n, step in enumerate(grpc_steps(model))},
                auth_model=model.auth,
            )
        )

    # extra imports (uuid generator) + headers declarations.
    # Build as a list and join, so the uuid import is never overwritten by the
    # header declaration (that was a bug: a reassignment wiped the import).
    decl_parts = []
    journey_rows = any(
        step.kind == "fill" and value_column(step.value)
        for journey in (model.browser.journeys if model.browser else [])
        for step in journey.steps
    )
    if needs_exec_import(model) or profile.request_hold or journey_rows:
        decl_parts.append(EXEC_IMPORT)
    if needs_uuid_import(model) and UUID_IMPORT:
        decl_parts.append(UUID_IMPORT)
    if needs_faker(model):
        decl_parts.append(FAKER_HELPERS)
    if has_headers and dynamic:
        # DYN_HEADERS builds headers per request, substituting ${var}/${row} refs
        decl_parts.append("function DYN_HEADERS(vars, row) {\n  return " + headers_expr(headers, cap, data_on) + ";\n}")
    elif has_headers and headers_from_env(headers):
        decl_parts.append("const HEADERS = " + headers_expr(headers, cap, data_on) + ";")
    elif has_headers:
        decl_parts.append("const HEADERS = " + json.dumps(headers) + ";")
    if per_user:
        decl_parts.append(PER_USER_DECLS)
    if isinstance(auth, SignInAuth):
        decl_parts.append(sign_in_helper_js(auth))
    elif isinstance(auth, BrowserCaptureAuth):
        decl_parts.append(capture_helper_js(auth))
    elif auth:
        decl_parts.append(auth_helper_js(auth))
    if uses_totp(model):
        decl_parts.append(TOTP_HELPER)
    if any(
        step.body_format == "form"
        for sc in model.scenarios
        for step in sc.steps
        if step.method.value not in ("GET", "DELETE") and not step.graphql_query
    ):
        decl_parts.append(FORM_HELPER)
    if any(step.body_format == "multipart" and _sends_body(step) for sc in model.scenarios for step in sc.steps):
        decl_parts.append("import perfagentEncoding from 'k6/encoding';")
        decl_parts.append(MULTIPART_HELPER)
    if any(
        check.kind == "json_shape" for journey in model.scenarios for step in journey.steps for check in step.assertions
    ):
        decl_parts.append(RESPONSE_SHAPE_HELPER)
    if any(step.kind == "http" for sc in model.scenarios for step in sc.steps):
        decl_parts.append(FAILED_REPLY_HELPER)
    if any(step.kind == "http" for sc in model.scenarios for step in sc.steps) or isinstance(
        auth, SignInAuth | BrowserCaptureAuth
    ):
        decl_parts.append(BOT_HELPER)  # also imports k6/execution for the sign-in helper
    if websocket_steps(model):
        decl_parts.append(WS_DECLS)
    if grpc_steps(model):
        decl_parts.append(GRPC_DECLS)
        decl_parts.append(grpc_client_decls(model))
    if any(step.grpc.streaming != "none" for step in grpc_steps(model)):
        decl_parts.append(GRPC_STREAM_DECLS)
    if any(step.extract for step in websocket_steps(model) + grpc_steps(model)):
        decl_parts.append(REPLY_DECLS)
    header_decls = ("\n".join(decl_parts) + "\n") if decl_parts else ""
    pages = browser_pages(model, {meta["key"] for meta in scenarios_meta})
    if pages:
        scenario_funcs += [
            browser_page_js(model, page, meta) for page, meta in zip(model.browser.pages, pages, strict=True)
        ]
    flows = browser_journeys(model, {meta["key"] for meta in scenarios_meta} | {page["key"] for page in pages})
    for index, (journey, meta) in enumerate(zip(model.browser.journeys if flows else [], flows, strict=True)):
        scenario_funcs.append(browser_journey_js(model, journey, {**meta, "index": index}))

    template = _env.get_template("k6.js.j2")
    script = template.render(
        target_base_url=" ".join(model.target_base_url.splitlines()),
        target_js=json.dumps(model.target_base_url),
        filename=" ".join(filename.splitlines()),
        profile_type=model.load_profile.type.value,
        peak_users=model.load_profile.peak_users,
        total_seconds=model.load_profile.total_seconds,
        executor=executor,
        iteration_time_unit_seconds=model.iteration_time_unit_seconds,
        request_rate=request_rate,
        hold=profile.request_hold,
        graceful_stop_seconds=model.load_profile.graceful_stop_seconds,
        scenarios=scenarios_meta,
        thresholds=_thresholds(model),
        data_on=data_on,
        data_loader=k6_data_loader(model) if data_on else "",
        header_decls=header_decls,
        scenario_funcs="\n\n".join(scenario_funcs),
        setup_func=_setup_js(model, cap, data_on, has_headers, dynamic, auth_var)
        if run_once or pooled(model.auth)
        else "",
        setup_timeout=setup_timeout_seconds(model.auth),
        request_timeout=f"{model.request_timeout_seconds or DEFAULT_REQUEST_TIMEOUT_SECONDS}s",
        insecure_tls=getattr(model, "insecure_tls", False),
        keep_cookies=per_user,
        basic_auth=bool(auth and getattr(auth, "send_credentials", "") == "basic"),
        browser_pages=pages,
        browser_journeys=flows,
        browser_decls=(BROWSER_DECLS if pages or flows else "") + ("\n" + JOURNEY_DECLS if flows else ""),
    )
    files = proto_files(model)
    if not files:
        return script
    # The .proto files travel inside the script; runners write them beside it (contracts/script_files.py).
    return script.rstrip("\n") + "\n\n" + embed_lines(files)
