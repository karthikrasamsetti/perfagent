"""Deterministic verdict — code decides pass/fail, never the LLM.

Compares a run's actual metrics (from the aggregator snapshot) against the plan's
thresholds and returns a structured verdict. Every number and every pass/fail here
is computed in code.

FAIL-CLOSED RULE: if a threshold cannot be evaluated (unknown metric, or the metric
is missing from the run snapshot), the overall verdict is never PASS. It becomes
INCONCLUSIVE. A performance test must never report green when it could not actually
check the criterion.
"""

from __future__ import annotations

import re
from decimal import Decimal

from perfagent.analyzer.k6_summary import metric_values, threshold_result
from perfagent.contracts.load_model import (
    GRPC_METRICS,
    JOURNEY_METRICS,
    PAGE_METRICS,
    WS_METRICS,
    LoadModel,
    page_key,
)

# The metrics the verdict knows how to read from a snapshot.
_KNOWN_METRICS = {
    "p50_ms",
    "p90_ms",
    "p95_ms",
    "p99_ms",
    "avg_ms",
    "median_ms",
    "max_ms",
    "error_rate",
    "checks_rate",
    *PAGE_METRICS,
    *JOURNEY_METRICS,
    *WS_METRICS,
    *GRPC_METRICS,
}
# k6 WebSocket metric + aggregation -> rule name.
_WS_RULES = {
    ("ws_connecting", "p(95)"): "ws_connect_p95_ms",
    ("ws_connecting", "p(99)"): "ws_connect_p99_ms",
    ("ws_reply_time", "p(95)"): "ws_reply_p95_ms",
    ("ws_session_failed", "rate"): "ws_session_error_rate",
    ("grpc_req_duration", "p(95)"): "grpc_p95_ms",
    ("grpc_req_duration", "p(99)"): "grpc_p99_ms",
    ("grpc_failed", "rate"): "grpc_error_rate",
}
_WS_BASES = {
    "ws_connecting",
    "ws_reply_time",
    "ws_session_failed",
    "ws_session_duration",
    "grpc_req_duration",
    "grpc_failed",
}
# k6 browser metric -> page rule name prefix (the aggregation adds _p75 or _p95).
_PAGE_BASES = {
    "browser_web_vital_lcp": "lcp",
    "browser_web_vital_fcp": "fcp",
    "browser_web_vital_ttfb": "ttfb",
    "browser_web_vital_cls": "cls",
}
_LATENCY_LABELS = {
    "med": "p50_ms",
    "p(50)": "p50_ms",
    "p(90)": "p90_ms",
    "p(95)": "p95_ms",
    "p(99)": "p99_ms",
    "avg": "avg_ms",
    "max": "max_ms",
}


def _metric_value(snapshot: dict, metric: str) -> float | None:
    lat = snapshot.get("latency", {})
    mapping = {
        "p50_ms": lat.get("p50_ms"),
        "p90_ms": lat.get("p90_ms"),
        "p95_ms": lat.get("p95_ms"),
        "p99_ms": lat.get("p99_ms"),
        "avg_ms": lat.get("avg_ms"),
        "median_ms": lat.get("p50_ms"),
        "max_ms": lat.get("max_ms"),
        "error_rate": snapshot.get("error_rate"),
        "checks_rate": (
            snapshot["checks_passed"] / snapshot["checks_total"]
            if snapshot.get("checks_total") and snapshot.get("checks_passed") is not None
            else None
        ),
    }
    return mapping.get(metric)


def _step_value(snapshot: dict, step: str, metric: str) -> float | None:
    """A request-level value from the live per-endpoint breakdown, when it has one."""
    entry = next((item for item in snapshot.get("per_endpoint") or [] if item.get("name") == step), None)
    if not entry:
        return None
    if metric in ("p95_ms", "avg_ms"):
        return entry.get(metric)
    if metric == "error_rate" and entry.get("requests"):
        failed = max(entry.get("failed") or 0, entry.get("checks_failed") or 0)
        return min(1.0, failed / entry["requests"])
    return None


def _tag_value(snapshot: dict, tag: str, metric: str) -> float | None:
    """A value over every request with a step tag, from the run's per-tag breakdown."""
    from perfagent.contracts.load_model import tag_key

    entry = next((item for item in snapshot.get("per_tag") or [] if item.get("tag") == tag_key(tag)), None)
    if not entry or not entry.get("requests"):
        return None
    if metric == "error_rate":
        return min(1.0, (entry.get("failed") or 0) / entry["requests"])
    return entry.get({"median_ms": "p50_ms"}.get(metric, metric))


def _page_value(snapshot: dict, page: str, metric: str) -> float | None:
    """A page speed value from the run's per-page breakdown (browser users)."""
    entry = next((item for item in snapshot.get("per_page") or [] if item.get("page") == page_key(page)), None)
    if not entry:
        return None
    if metric == "page_error_rate":
        return min(1.0, (entry.get("failed") or 0) / entry["visits"]) if entry.get("visits") else None
    return entry.get(metric)


def _flow_value(snapshot: dict, journey: str, step: str, metric: str) -> float | None:
    """A browser journey value from the run's per-journey breakdown."""
    entry = next((item for item in snapshot.get("per_flow") or [] if item.get("journey") == page_key(journey)), None)
    if not entry:
        return None
    if metric == "journey_error_rate":
        return min(1.0, (entry.get("failed") or 0) / entry["runs"]) if entry.get("runs") else None
    if metric == "journey_p95_ms":
        return entry.get("p95_ms")
    if metric in ("step_p75_ms", "step_p95_ms"):
        row = next((item for item in entry.get("steps") or [] if item.get("step") == page_key(step)), None)
        return row.get(metric.removeprefix("step_")) if row else None
    return entry.get(metric)


# k6 metric and aggregation -> browser journey rule.
_FLOW_RULES = {
    ("browser_journey_duration", "p(95)"): "journey_p95_ms",
    ("browser_journey_failed", "rate"): "journey_error_rate",
    ("browser_step_duration", "p(75)"): "step_p75_ms",
    ("browser_step_duration", "p(95)"): "step_p95_ms",
    ("browser_web_vital_lcp", "p(75)"): "lcp_p75_ms",
    ("browser_web_vital_lcp", "p(95)"): "lcp_p95_ms",
    ("browser_web_vital_fcp", "p(75)"): "fcp_p75_ms",
    ("browser_web_vital_ttfb", "p(75)"): "ttfb_p75_ms",
    ("browser_web_vital_cls", "p(75)"): "cls_p75",
}
_FLOW_SUBMETRIC = re.compile(r"([A-Za-z0-9_]+)\{pa_flow:([^,{}]+)(?:,pa_step:([^,{}]+))?\}")


def _ws_value(snapshot: dict, step: str, metric: str) -> float | None:
    """A WebSocket value for one step, or over every WebSocket session when step is empty."""
    rows = snapshot.get("per_websocket") or []
    if step:
        rows = [row for row in rows if row.get("step") == step]
    if not rows:
        return None
    if metric == "ws_session_error_rate":
        sessions = sum(row.get("sessions") or 0 for row in rows)
        return sum(row.get("failed") or 0 for row in rows) / sessions if sessions else None
    key = {"ws_connect_p95_ms": "connect_p95_ms", "ws_connect_p99_ms": "connect_p99_ms"}.get(metric, "reply_p95_ms")
    values = [row.get(key) for row in rows if row.get(key) is not None]
    # Across several steps the snapshot has no combined percentile; use the worst step.
    return max(values) if values else None


def _grpc_value(snapshot: dict, step: str, metric: str) -> float | None:
    """A gRPC value for one step, or over every gRPC call when step is empty."""
    rows = snapshot.get("per_grpc") or []
    if step:
        rows = [row for row in rows if row.get("step") == step]
    if not rows:
        return None
    if metric == "grpc_error_rate":
        calls = sum(row.get("calls") or 0 for row in rows)
        return sum(row.get("failed") or 0 for row in rows) / calls if calls else None
    key = "p99_ms" if metric == "grpc_p99_ms" else "p95_ms"
    values = [row.get(key) for row in rows if row.get(key) is not None]
    # Across several steps the snapshot has no combined percentile; use the worst step.
    return max(values) if values else None


def _scope(th) -> dict:
    scope = {}
    if getattr(th, "page", ""):
        scope["page"] = th.page
    if getattr(th, "tag", ""):
        scope["tag"] = th.tag
    if getattr(th, "step", ""):
        scope["step"] = th.step
    if getattr(th, "journey", ""):
        scope["journey"] = th.journey
    if getattr(th, "browser_journey", ""):
        scope["browser_journey"] = th.browser_journey
    if getattr(th, "browser_step", ""):
        scope["browser_step"] = th.browser_step
    return scope


def _compare(actual: float, op: str, target: float) -> bool:
    if op == "<":
        return actual < target
    if op == "<=":
        return actual <= target
    if op == ">":
        return actual > target
    if op == ">=":
        return actual >= target
    return False


def evaluate(model: LoadModel, snapshot: dict) -> dict:
    """Return a structured verdict: each threshold checked, plus overall pass/fail.

    overall_passed is:
      True   — there were thresholds, all were evaluable, and all passed
      False  — at least one evaluable threshold failed
      None   — no thresholds, OR at least one threshold could not be evaluated
               (unknown metric / missing from the run). Fail-closed: never PASS.
    """
    checks = []
    had_unevaluable = False

    for th in model.thresholds:
        known = th.metric in _KNOWN_METRICS
        scope = _scope(th)
        if not known:
            actual = None
        elif getattr(th, "browser_journey", ""):
            actual = _flow_value(snapshot, th.browser_journey, th.browser_step, th.metric)
        elif th.metric in WS_METRICS:
            actual = _ws_value(snapshot, th.step, th.metric)
        elif th.metric in GRPC_METRICS:
            actual = _grpc_value(snapshot, th.step, th.metric)
        elif th.step:
            actual = _step_value(snapshot, th.step, th.metric)
        elif th.journey:
            actual = None  # journey timings are only in k6's own summary
        elif getattr(th, "tag", ""):
            actual = _tag_value(snapshot, th.tag, th.metric)
        elif getattr(th, "page", ""):
            actual = _page_value(snapshot, th.page, th.metric)
        else:
            actual = _metric_value(snapshot, th.metric)

        if not known:
            # unknown metric name — we cannot check this criterion
            had_unevaluable = True
            checks.append(
                {
                    "metric": th.metric,
                    "op": th.op,
                    "target": th.value,
                    "actual": None,
                    "passed": None,
                    "reason": "unknown metric — cannot evaluate",
                    **scope,
                }
            )
            continue

        if actual is None:
            # known metric but not present in the run snapshot
            had_unevaluable = True
            checks.append(
                {
                    "metric": th.metric,
                    "op": th.op,
                    "target": th.value,
                    "actual": None,
                    "passed": None,
                    "reason": "metric missing from run — cannot evaluate",
                    **scope,
                }
            )
            continue

        passed = _compare(actual, th.op, th.value)
        checks.append(
            {
                "metric": th.metric,
                "op": th.op,
                "target": th.value,
                "actual": round(actual, 4),
                "passed": passed,
                "reason": "",
                **scope,
            }
        )

    passed_checks = [c for c in checks if c["passed"] is not None]

    if not model.thresholds:
        overall = None  # nothing to check
    elif had_unevaluable:
        overall = None  # FAIL-CLOSED: cannot certify PASS
    elif all(c["passed"] for c in passed_checks):
        overall = True
    else:
        overall = False

    return {
        "overall_passed": overall,
        "has_unevaluable": had_unevaluable,
        "checks": checks,
    }


HTTP_LATENCY_METRICS = frozenset({"p50_ms", "p90_ms", "p95_ms", "p99_ms", "avg_ms", "median_ms", "max_ms"})
NO_RESPONSE_REASON = "No HTTP response was received, so latency could not be measured."


def _responses_received(endpoints: list) -> int | None:
    """Requests that got an HTTP response (status 100-599), or None when the run has no status counts."""
    counted, received = False, 0
    for endpoint in endpoints:
        for status, count in (endpoint.get("status_codes") or {}).items():
            if type(count) is not int:
                continue
            counted = True
            code = str(status)
            if code.isascii() and code.isdigit() and 100 <= int(code) <= 599:
                received += count
    return received if counted else None


def no_http_responses(snapshot: dict, step: str = "") -> bool:
    """True when requests were sent but not one got a response (for one step, or the whole test).

    k6 times a refused or timed-out request as about 0 ms, so a latency figure from such a run
    measures nothing and must never count as a met rule."""
    endpoints = snapshot.get("per_endpoint") or []
    if step:
        endpoints = [item for item in endpoints if item.get("name") == step] or endpoints
    return bool(snapshot.get("requests")) and _responses_received(endpoints) == 0


def withhold_unmeasured_latency(verdict: dict, snapshot: dict) -> dict:
    """Mark HTTP latency rules unjudged when no response arrived in their scope."""
    changed, checks = False, []
    for check in verdict.get("checks") or []:
        if (
            check.get("metric") in HTTP_LATENCY_METRICS
            and not check.get("page")
            and not check.get("browser_journey")
            and (check.get("actual") is not None or check.get("passed") is not None)
            and no_http_responses(snapshot or {}, check.get("step") or "")
        ):
            check = {**check, "actual": None, "passed": None, "reason": NO_RESPONSE_REASON}
            changed = True
        checks.append(check)
    if not changed:
        return verdict
    overall = verdict.get("overall_passed")
    return {**verdict, "checks": checks, "has_unevaluable": True, "overall_passed": None if overall else overall}


def _no_samples(base: str, values: dict) -> bool:
    """True when k6 recorded no value for this metric (it still prints zeros)."""
    if "count" in values and "avg" in values:
        return not values.get("count")
    if "passes" in values and "fails" in values:
        return not (values.get("passes") or 0) and not (values.get("fails") or 0)
    # Older page scripts did not ask for a count; a real browser timing is never exactly 0 everywhere.
    return (
        base in _PAGE_BASES
        and base != "browser_web_vital_cls"
        and not any(values.get(key) for key in ("avg", "min", "max", "p(75)", "p(95)"))
    )


def evaluate_k6_summary(
    metrics: dict,
    page_names: dict[str, str] | None = None,
    journey_names: dict[str, tuple[str, dict[str, str]]] | None = None,
) -> dict:
    """Read the exact threshold expressions and outcomes from k6's summary export.

    page_names maps a page's k6 tag value to its name in the plan, and journey_names a
    browser journey's tag value to its name and step names, so rules carry the names the
    tester gave them."""
    checks = []
    for metric, summary in metrics.items():
        values = metric_values(summary)
        flow = _FLOW_SUBMETRIC.fullmatch(metric)
        if flow:
            base = flow.group(1)
            journey, steps = (journey_names or {}).get(flow.group(2), (flow.group(2), {}))
            scope = {"browser_journey": journey}
            if flow.group(3):
                scope["browser_step"] = steps.get(flow.group(3), flow.group(3))
        else:
            base, scope = _split_submetric(metric)
        if scope and "page" in scope:
            scope = {"page": (page_names or {}).get(scope["page"], scope["page"])}
        for expression, outcome in (summary.get("thresholds") or {}).items():
            passed = threshold_result(outcome)
            reason = "k6 did not provide the threshold outcome" if passed is None else ""
            match = re.fullmatch(r"(.+?)\s*(<=|>=|==|!=|<|>)\s*([-+0-9.eE]+)", expression)
            if not match:
                checks.append(
                    {
                        "metric": f"{metric}: {expression}",
                        "op": "",
                        "target": None,
                        "actual": None,
                        "passed": passed,
                        "reason": reason,
                    }
                )
                continue
            aggregation, op, value = match.groups()
            aggregation = aggregation.strip()
            raw = f"{metric} {aggregation}"
            label = raw
            if scope is None:
                pass  # a tag filter PerfAgent did not write: keep k6's own wording
            elif base == "http_req_duration" or (base == "journey_duration" and scope):
                label = _LATENCY_LABELS.get(aggregation, raw)
            elif base in {"errors", "http_req_failed"} and aggregation == "rate":
                label = "error_rate"
            elif base == "checks" and aggregation == "rate":
                label = "checks_rate"
            elif scope and "browser_journey" in scope and (base, aggregation) in _FLOW_RULES:
                label = _FLOW_RULES[(base, aggregation)]
            elif scope and "page" in scope and base in _PAGE_BASES and aggregation in ("p(75)", "p(95)"):
                suffix = "_p75" if aggregation == "p(75)" else "_p95"
                label = _PAGE_BASES[base] + suffix + ("" if base == "browser_web_vital_cls" else "_ms")
            elif scope and "page" in scope and base == "page_visit_failed" and aggregation == "rate":
                label = "page_error_rate"
            elif (base, aggregation) in _WS_RULES and scope is not None and "page" not in scope:
                label = _WS_RULES[(base, aggregation)]
            elif aggregation == "count" and base in {"http_reqs", "dropped_iterations", "steady_http_requests"}:
                label = {
                    "steady_http_requests": "Steady-state requests",
                    "http_reqs": "HTTP requests",
                    "dropped_iterations": "Dropped iterations",
                }[base]
            actual = values.get(aggregation)
            if actual is None and aggregation == "rate" and "passes" in values:
                actual = values.get("value")
            if aggregation != "count" and _no_samples(base, values):
                # k6 reports an empty metric as 0 and passes its threshold; nothing was measured.
                actual, passed = None, None
                reason = "No values were recorded, so this rule could not be judged."
            checks.append(
                {
                    "metric": label,
                    "op": op,
                    "target": float(value),
                    "actual": actual,
                    "passed": passed,
                    "reason": reason,
                    **(scope if scope and label != raw else {}),
                }
            )
    unevaluable = any(check["passed"] is None for check in checks)
    overall = (
        False if any(check["passed"] is False for check in checks) else (True if checks and not unevaluable else None)
    )
    return {"checks": checks, "has_unevaluable": unevaluable, "overall_passed": overall}


_SCOPE_TAGS = {
    "name": "step",
    "perfagent_endpoint": "step",
    "journey": "journey",
    "scenario": "journey",
    "pa_page": "page",
}


def _split_submetric(metric: str) -> tuple[str, dict | None]:
    """'http_req_duration{name:login}' -> ('http_req_duration', {'step': 'login'}).

    Returns (metric, {}) for a plain metric and (metric, None) for a tag filter
    PerfAgent did not write, so its raw expression is kept as the label."""
    match = re.fullmatch(r"([A-Za-z0-9_]+)\{([A-Za-z0-9_]+):([^,{}]+)\}", metric)
    if not match:
        return metric, ({} if "{" not in metric else None)
    base, tag, value = match.groups()
    if tag not in _SCOPE_TAGS:
        return base, None
    if base == "http_req_duration" and tag in ("scenario", "journey"):
        return base, None  # HTTP timings in a scenario measure requests, not journey durations.
    if base == "journey_duration" and tag != "journey":
        return base, None
    if (tag == "pa_page") != (base in _PAGE_BASES or base == "page_visit_failed"):
        return base, None
    if base in _WS_BASES and tag != "name":
        return base, None
    return base, {_SCOPE_TAGS[tag]: value}


_WS_LABELS = {
    "ws_connect_p95_ms": "WebSocket connect p95",
    "ws_connect_p99_ms": "WebSocket connect p99",
    "ws_reply_p95_ms": "WebSocket reply p95",
    "ws_session_error_rate": "Failed WebSocket sessions",
    "grpc_p95_ms": "gRPC call p95",
    "grpc_p99_ms": "gRPC call p99",
    "grpc_error_rate": "Failed gRPC calls",
}
_PAGE_LABELS = {
    "lcp_p75_ms": "LCP p75",
    "lcp_p95_ms": "LCP p95",
    "fcp_p75_ms": "FCP p75",
    "ttfb_p75_ms": "TTFB p75",
    "cls_p75": "CLS p75",
    "page_error_rate": "Page error rate",
    "journey_p95_ms": "Journey p95",
    "journey_error_rate": "Failed journeys",
    "step_p75_ms": "Step p75",
    "step_p95_ms": "Step p95",
}


def threshold_label(check: dict) -> str:
    """Plain-language name of a pass rule, including the request or journey it covers."""
    metric = check.get("metric", "")
    label = (
        _PAGE_LABELS.get(metric)
        or _WS_LABELS.get(metric)
        or (
            "Error rate"
            if metric == "error_rate"
            else ("Check pass rate" if metric == "checks_rate" else metric.removesuffix("_ms"))
        )
    )
    if check.get("browser_step"):
        return f"{label} for step {check['browser_step']!r} of browser journey {check.get('browser_journey')!r}"
    if check.get("browser_journey"):
        return f"{label} for browser journey {check['browser_journey']!r}"
    if check.get("page"):
        return f"{label} for page {check['page']!r}"
    if check.get("tag"):
        return f"{label} for requests tagged {check['tag']!r}"
    if check.get("step"):
        kind = "WebSocket step" if metric in WS_METRICS else "gRPC step" if metric in GRPC_METRICS else "request"
        return f"{label} for {kind} {check['step']!r}"
    if check.get("journey"):
        return f"{label} for journey {check['journey']!r}"
    return label


def format_threshold_value(metric: str, value: float | None) -> str:
    if value is None:
        return "Unavailable"
    if metric in (
        "error_rate",
        "checks_rate",
        "page_error_rate",
        "ws_session_error_rate",
        "grpc_error_rate",
        "journey_error_rate",
    ):
        return f"{(Decimal(str(value)) * 100).normalize():f}%"
    number = f"{value:.8g}"
    return f"{number} ms" if metric.endswith("_ms") else number
