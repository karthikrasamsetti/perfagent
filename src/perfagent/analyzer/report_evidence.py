"""Presentation evidence derived from saved run measurements."""

from math import isfinite


def _first_dropped_sample(samples: list[dict]) -> dict | None:
    candidates = (sample for sample in samples
                  if type(sample.get("t")) in (int, float) and isfinite(sample["t"]) and sample["t"] >= 0
                  and type(sample.get("dropped_iterations")) is int and sample["dropped_iterations"] > 0)
    return min(candidates, key=lambda item: item["t"], default=None)


def _measurement(value):
    return value if type(value) in (int, float) and isfinite(value) and value >= 0 else None


def traffic_delivery(execution: dict, snapshot: dict, samples: list[dict], status: str | None) -> dict | None:
    """Separate delivered load from threshold verdicts. Rates are cumulative averages."""
    rates = []
    if execution.get("mode") != "smoke" and not execution.get("script_edited") and execution.get("generated") is not False:
        for label, unit, planned, actual in (
            ("HTTP request rate", "req/s", execution.get("target_request_rate"), snapshot.get("rps")),
            ("Journey rate", "journeys/s", execution.get("planned_iteration_rate", execution.get("arrival_rate")),
             snapshot.get("iterations_per_second")),
        ):
            target, achieved = _measurement(planned), _measurement(actual)
            if target:
                rates.append({"label": label, "unit": unit, "target": target, "achieved": achieved,
                              "shortfall": max(0, round(target - achieved, 4)) if achieved is not None else None})
    first = _first_dropped_sample(samples)
    drops = _measurement(snapshot.get("dropped_iterations"))
    if not rates and not first and not drops:
        return None
    first_drop = None
    if first:
        elapsed = first["t"]
        phase = next((item.get("label") for item in execution.get("planned_phases") or []
                      if _measurement(item.get("start_s")) is not None
                      and _measurement(item.get("end_s")) is not None
                      and item["start_s"] <= elapsed < item["end_s"]), None)
        first_drop = {"elapsed_s": elapsed, "count": first["dropped_iterations"], "phase": phase,
                      "active_vus": _measurement(first.get("active_vus")), "p95_ms": _measurement(first.get("p95")),
                      "rps": _measurement(first.get("rps"))}
    return {"rates": rates, "first_drop": first_drop, "dropped_iterations": drops,
            "planned_vus": _measurement(execution.get("peak_users")) if not execution.get("script_edited") else None,
            "observed_vus": _measurement(snapshot.get("observed_peak_vus")),
            "p95_ms": _measurement((snapshot.get("latency") or {}).get("p95_ms")),
            "status": status}


def report_evidence(payload: dict) -> dict:
    verdict = payload.get("verdict") or {}
    checks = list(verdict.get("checks") or [])
    ordered = sorted(checks, key=lambda check: (
        0 if check.get("passed") is False else 1 if check.get("passed") is None else 2
    ))
    execution = payload.get("execution") or {}
    snapshot = payload.get("snapshot") or {}
    measured = snapshot.get("latency") or {}
    status = payload.get("status")
    samples = payload.get("samples") or []
    delivery = traffic_delivery(execution, snapshot, samples, status)
    first_drop = delivery["first_drop"] if delivery else None
    return {
        "thresholds": ordered,
        "passed_count": sum(check.get("passed") is True for check in checks),
        "failed_count": sum(check.get("passed") is False for check in checks),
        "total_thresholds": len(checks),
        "partial": bool(status and status != "finished"),
        "first_dropped_sample": {key: first_drop[key] for key in ("elapsed_s", "count")} if first_drop else None,
        "traffic_delivery": delivery,
        "metrics": {
            "requests": snapshot.get("requests"),
            "rps": snapshot.get("rps"),
            "target_rps": execution.get("target_request_rate") if not execution.get("script_edited") else None,
            "p95_ms": measured.get("p95_ms"),
            "error_rate": snapshot.get("error_rate"),
            "dropped_iterations": snapshot.get("dropped_iterations"),
        },
    }
