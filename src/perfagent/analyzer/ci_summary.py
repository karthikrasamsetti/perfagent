"""Normalize an external k6 HTTP summary without inventing measurements."""

import json
from math import isfinite

from perfagent.analyzer.k6_summary import metric_values
from perfagent.analyzer.verdict import evaluate_k6_summary


def parse_ci_summary(raw: bytes) -> tuple[dict, dict, dict]:
    artifact = json.loads(raw)
    metrics = artifact.get("metrics") if isinstance(artifact, dict) else None
    if not isinstance(metrics, dict) or not metrics or len(metrics) > 1000:
        raise ValueError("Expected a k6 JSON summary containing a metrics object.")
    for name, data in metrics.items():
        if len(name) > 512 or not isinstance(data, dict):
            raise ValueError("Unexpected k6 metric or threshold format.")
        thresholds = data.get("thresholds", {})
        if not isinstance(thresholds, dict) or len(thresholds) > 100 or any(len(key) > 256 for key in thresholds):
            raise ValueError("Unexpected k6 metric or threshold format.")

    def number(metric: str, key: str, *, required: bool = False):
        value = metric_values(metrics.get(metric, {})).get(key)
        if value is None and not required:
            return None
        if type(value) not in (int, float) or not isfinite(value) or value < 0:
            raise ValueError(f"Missing or invalid {metric} {key}.")
        return value

    requests = number("http_reqs", "count", required=True)
    error_rate = number("http_req_failed", "rate")
    if error_rate is None:
        error_rate = number("http_req_failed", "value", required=True)
    if not 0 < requests <= 2_147_483_647 or int(requests) != requests or error_rate > 1:
        raise ValueError("Expected a positive HTTP request count and an error rate from 0 to 1.")
    snapshot = {
        "requests": int(requests),
        "rps": number("http_reqs", "rate", required=True),
        "error_rate": error_rate,
        "latency": {
            label: number("http_req_duration", key, required=key == "p(95)")
            for label, key in (
                ("avg_ms", "avg"),
                ("p50_ms", "med"),
                ("p90_ms", "p(90)"),
                ("p95_ms", "p(95)"),
                ("p99_ms", "p(99)"),
                ("max_ms", "max"),
            )
        },
    }
    state = artifact.get("state")
    duration_ms = state.get("testRunDurationMs") if isinstance(state, dict) else None
    if type(duration_ms) in (int, float) and isfinite(duration_ms) and duration_ms >= 0:
        snapshot["elapsed_s"] = duration_ms / 1000
    # k6 Rate "passes" counts truthy samples. For http_req_failed that is a
    # failed request. Only request-wide counters can support a request count.
    failed_counts = []
    for metric in ("http_req_failed", "errors"):
        positives = number(metric, "passes")
        negatives = number(metric, "fails")
        if (
            positives is not None
            and negatives is not None
            and int(positives) == positives
            and int(negatives) == negatives
            and positives + negatives == requests
        ):
            failed_counts.append(int(positives))
    if failed_counts:
        snapshot["failed"] = max(failed_counts)
        snapshot["error_rate"] = max(error_rate, snapshot["failed"] / requests)
    check_rate = number("checks", "rate")
    if check_rate is None:
        check_rate = number("checks", "value")
    if check_rate is not None:
        if check_rate > 1:
            raise ValueError("Expected a check pass rate from 0 to 1.")
        if number("checks", "passes") or number("checks", "fails"):
            snapshot["error_rate"] = max(snapshot["error_rate"], 1 - check_rate)
    for field, metric, aggregation in (
        ("steady_requests", "steady_http_requests", "count"),
        ("iterations", "iterations", "count"),
        ("dropped_iterations", "dropped_iterations", "count"),
        ("observed_peak_vus", "vus", "max"),
    ):
        if (value := number(metric, aggregation)) is not None:
            snapshot[field] = value
    verdict = evaluate_k6_summary(metrics)
    seconds = number("steady_window_seconds", "value")
    steady = next(
        (
            rule
            for rule in verdict["checks"]
            if rule["metric"] == "Steady-state requests"
            and not rule.get("journey")
            and rule["op"] == ">="
            and rule["target"] > 0
        ),
        None,
    )
    if steady and seconds and "steady_requests" in snapshot:
        snapshot["steady_window_seconds"] = seconds
        journey_rules = [
            rule
            for rule in verdict["checks"]
            if rule["metric"] == "Steady-state requests"
            and rule.get("journey")
            and rule["op"] == ">="
            and rule["target"] > 0
        ]
        # Newer scripts record the planned rate in a gauge, because the pass mark allows a
        # few requests of multi-step journeys to fall outside the hold. Older ones did not.
        planned = {
            rule["journey"]: number(f"steady_target_rps{{scenario:{rule['journey']}}}", "value")
            for rule in journey_rules
        }
        snapshot["journey_rate_targets"] = {
            rule["journey"]: planned[rule["journey"]] or rule["target"] / seconds for rule in journey_rules
        }
        target = (
            sum(snapshot["journey_rate_targets"].values()) if journey_rules else number("steady_target_rps", "value")
        ) or steady["target"] / seconds
        snapshot["steady_target_rps"] = target
        allowance = round(target * seconds - steady["target"])
        if allowance > 0:
            snapshot["steady_request_tolerance"] = allowance
        buckets = {}
        for index in range(30):
            count = number(f"steady_http_requests{{hold_bucket:{index}}}", "count")
            if count is not None:
                buckets[str(index)] = count
        if buckets:
            snapshot["steady_buckets"] = buckets
    # Validate numeric data before a report can reach JSON rendering or a database.
    json.dumps(verdict, allow_nan=False)
    return snapshot, verdict, metrics


def ci_report_narrative(snapshot, verdict, provider=None, *, decision=None, status="finished"):
    """Explain only aggregate evidence available in an external summary."""
    from perfagent.analyzer.narrator import narrate

    checks = [
        check
        for check in verdict["checks"]
        if check["metric"]
        in {
            "error_rate",
            "p50_ms",
            "p90_ms",
            "p95_ms",
            "p99_ms",
            "avg_ms",
            "max_ms",
            "checks_rate",
            "HTTP requests",
            "Dropped iterations",
        }
        and check["op"] in {"<", ">", "<=", ">=", "==", "!="}
        and all(value is None or type(value) in (int, float) for value in (check["actual"], check["target"]))
    ]
    latency = {key: round(value, 2) if value is not None else None for key, value in snapshot["latency"].items()}
    measured = {key: snapshot[key] for key in ("requests", "error_rate", "rps")}
    from perfagent.analyzer.report_evidence import traffic_delivery

    delivery = traffic_delivery({}, snapshot, [], status) or {}
    if provider is None:
        passed = sum(check["passed"] is True for check in verdict["checks"])
        p95 = f"{latency['p95_ms']:.2f} ms" if latency.get("p95_ms") is not None else "unavailable"
        return {
            "headline": "Imported k6 CI result",
            "summary": (
                ("The pipeline stopped before the workload finished. " if status == "stopped" else "")
                + f"k6 recorded {measured['requests']:,} requests at {measured['rps']:.2f} req/s. "
                f"The reported error rate was {measured['error_rate']:.2%} and p95 latency "
                f"was {p95}. {passed} of {len(verdict['checks'])} thresholds passed."
                + (" " + delivery["objective"] if delivery.get("objective") else "")
            ),
        }
    measured["run_status"] = status
    measured["traffic_objective"] = delivery.get("objective")
    measured["release_decision"] = decision
    measured["per_endpoint"] = snapshot.get("per_endpoint", [])
    measured["evidence_scope"] = (
        "Endpoint timings are sampled client measurements. Server-side causes require service evidence."
        if measured["per_endpoint"]
        else "Only aggregate evidence is available; no endpoint attribution."
    )
    measured["latency"] = latency
    return narrate(
        "the configured CI target",
        measured,
        {**verdict, "checks": checks},
        provider,
        fallback_on_error=False,
    ).model_dump()
