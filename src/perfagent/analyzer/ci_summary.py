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
        "requests": int(requests), "rps": number("http_reqs", "rate", required=True),
        "error_rate": error_rate,
        "latency": {label: number("http_req_duration", key, required=key == "p(95)") for label, key in (
            ("avg_ms", "avg"), ("p50_ms", "med"), ("p90_ms", "p(90)"), ("p95_ms", "p(95)"),
            ("p99_ms", "p(99)"), ("max_ms", "max"),
        )},
    }
    for field, metric, aggregation in (
        ("iterations", "iterations", "count"), ("dropped_iterations", "dropped_iterations", "count"),
        ("observed_peak_vus", "vus", "max"),
    ):
        if (value := number(metric, aggregation)) is not None:
            snapshot[field] = value
    verdict = evaluate_k6_summary(metrics)
    # Validate numeric data before a report can reach JSON rendering or a database.
    json.dumps(verdict, allow_nan=False)
    return snapshot, verdict, metrics


def ci_report_narrative(snapshot, verdict, provider=None, *, decision=None):
    """Explain only aggregate evidence available in an external summary."""
    from perfagent.analyzer.narrator import narrate

    checks = [check for check in verdict["checks"]
              if check["metric"] in {"error_rate", "p50_ms", "p90_ms", "p95_ms", "p99_ms",
                                     "avg_ms", "max_ms", "checks_rate", "HTTP requests", "Dropped iterations"}
              and check["op"] in {"<", ">", "<=", ">=", "==", "!="}
              and all(value is None or type(value) in (int, float)
                      for value in (check["actual"], check["target"]))]
    latency = {key: round(value, 2) if value is not None else None
               for key, value in snapshot["latency"].items()}
    measured = {key: snapshot[key] for key in ("requests", "error_rate", "rps")}
    if provider is None:
        passed = sum(check["passed"] is True for check in verdict["checks"])
        p95 = f"{latency['p95_ms']:.2f} ms" if latency.get("p95_ms") is not None else "unavailable"
        return {
            "headline": "Imported k6 CI result",
            "summary": (
                f"k6 recorded {measured['requests']:,} requests at {measured['rps']:.2f} req/s. "
                f"The request error rate was {measured['error_rate']:.2%} and p95 latency "
                f"was {p95}. {passed} of {len(verdict['checks'])} thresholds passed."
            ),
        }
    measured["release_decision"] = decision
    measured["per_endpoint"] = snapshot.get("per_endpoint", [])
    measured["evidence_scope"] = (
        "Endpoint timings are sampled client measurements. Server-side causes require service evidence."
        if measured["per_endpoint"] else "Only aggregate evidence is available; no endpoint attribution."
    )
    measured["latency"] = latency
    return narrate(
        "the configured CI target", measured, {**verdict, "checks": checks}, provider,
        fallback_on_error=False,
    ).model_dump()
