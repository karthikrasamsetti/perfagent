"""Presentation evidence derived from saved run measurements."""

import re
from math import isfinite

from perfagent.analyzer.capacity import stage_findings, throttling
from perfagent.analyzer.intent import test_question
from perfagent.analyzer.requirements import criteria_results, criteria_summary, requirement_results
from perfagent.analyzer.verdict import (
    format_threshold_value,
    no_http_responses,
    threshold_label,
    withhold_unmeasured_latency,
)


def _first_dropped_sample(samples: list[dict]) -> dict | None:
    candidates = (
        sample
        for sample in samples
        if type(sample.get("t")) in (int, float)
        and isfinite(sample["t"])
        and sample["t"] >= 0
        and type(sample.get("dropped_iterations")) is int
        and sample["dropped_iterations"] > 0
    )
    return min(candidates, key=lambda item: item["t"], default=None)


def _measurement(value):
    return value if type(value) in (int, float) and isfinite(value) and value >= 0 else None


def steady_consistency(snapshot, hold, status):
    """Compare fixed windows within the hold using completed request counters."""
    duration = hold["end_s"] - hold["start_s"]
    target = hold["target_rps"]
    if status != "finished" or duration != int(duration):
        return None
    duration = int(duration)
    width = (duration + 29) // 30
    counts = snapshot.get("steady_buckets") or {}
    complete_counts = bool(counts) and sum(counts.values()) == snapshot.get("steady_requests")
    windows = []
    covered = met = streak = longest = 0
    for start in range(0, duration, width):
        seconds = min(width, duration - start)
        count = counts.get(str(start // width), 0 if complete_counts else None)
        if count is not None:
            covered += seconds
        below = count is not None and count < seconds * target
        if count is not None and not below:
            met += seconds
        streak = streak + seconds if below else 0
        longest = max(longest, streak)
        windows.append(
            {"start": start, "end": start + seconds, "rate": round(count / seconds, 3) if count is not None else None}
        )
    return {
        "duration": duration,
        "covered": covered,
        "met": met,
        "longest": longest,
        "width": width,
        "windows": windows,
        "target": target,
    }


def traffic_delivery(execution: dict, snapshot: dict, samples: list[dict], status: str | None) -> dict | None:
    """Separate delivered load from threshold verdicts. Rates are cumulative averages."""
    rates = []
    hold = next(
        (
            p
            for p in execution.get("planned_phases") or []
            if p.get("label") == "Steady state" and p.get("target_rps") and p["end_s"] > p["start_s"]
        ),
        None,
    )
    if (
        hold is None
        and _measurement(snapshot.get("steady_window_seconds"))
        and _measurement(snapshot.get("steady_target_rps"))
    ):
        hold = {"start_s": 0, "end_s": snapshot["steady_window_seconds"], "target_rps": snapshot["steady_target_rps"]}
    measured_rate = snapshot.get("rps")
    if hold:
        count = _measurement(snapshot.get("steady_requests"))
        measured_rate = (
            count / (hold["end_s"] - hold["start_s"]) if count is not None and status == "finished" else None
        )
    if (
        execution.get("mode") != "smoke"
        and not execution.get("script_edited")
        and execution.get("generated") is not False
    ):
        for label, unit, planned, actual in (
            (
                "Steady-state HTTP request rate" if hold else "HTTP request rate",
                "req/s",
                hold["target_rps"] if hold else execution.get("target_request_rate"),
                measured_rate,
            ),
            (
                "Journey rate",
                "journeys/s",
                execution.get("planned_iteration_rate", execution.get("arrival_rate")),
                snapshot.get("iterations_per_second"),
            ),
        ):
            target, achieved = _measurement(planned), _measurement(actual)
            if target:
                rates.append(
                    {
                        "label": label,
                        "unit": unit,
                        "target": target,
                        "achieved": achieved,
                        "shortfall": max(0, round(target - achieved, 4)) if achieved is not None else None,
                    }
                )
    objective = None
    target_met = None
    if rates and rates[0]["unit"] == "req/s":
        rate = rates[0]
        outcome = (
            "Insufficient evidence"
            if status != "finished" or rate["achieved"] is None
            else "Target met"
            if rate["achieved"] >= rate["target"]
            else "Below target"
        )
        # Multi-step journeys straddle the edges of the hold, so the pass mark allows one
        # journey's requests per virtual user in flight (see k6_renderer.journey_request_tolerance).
        allowance = _measurement(execution.get("steady_request_tolerance", snapshot.get("steady_request_tolerance")))
        if outcome == "Below target" and hold and allowance:
            seconds = hold["end_s"] - hold["start_s"]
            if rate["achieved"] * seconds + allowance >= rate["target"] * seconds - 1e-6:
                outcome = (
                    f"Target met within the allowance of {allowance:g} requests "
                    "for journeys in flight at the edges of the hold"
                )
        target_met = None if outcome == "Insufficient evidence" else outcome != "Below target"
        window = f" during the {hold['end_s'] - hold['start_s']} s steady state" if hold else " across the run"
        observed = f" · measured {rate['achieved']:.2f} req/s" if rate["achieved"] is not None else ""
        objective = f"{outcome} · goal {rate['target']} req/s{window}{observed}."
    first = _first_dropped_sample(samples)
    drops = _measurement(snapshot.get("dropped_iterations"))
    if not rates and not first and not drops:
        return None
    first_drop = None
    if first:
        elapsed = first["t"]
        phase = next(
            (
                item.get("label")
                for item in execution.get("planned_phases") or []
                if _measurement(item.get("start_s")) is not None
                and _measurement(item.get("end_s")) is not None
                and item["start_s"] <= elapsed < item["end_s"]
            ),
            None,
        )
        first_drop = {
            "elapsed_s": elapsed,
            "count": first["dropped_iterations"],
            "phase": phase,
            "active_vus": _measurement(first.get("active_vus")),
            "p95_ms": _measurement(first.get("p95")),
            "rps": _measurement(first.get("rps")),
        }
    journeys = []
    if hold and objective and status == "finished":
        by_journey = snapshot.get("journey_buckets") or {}
        observed_total = sum(sum(counts.values()) for counts in by_journey.values())
        complete = bool(by_journey) and observed_total == snapshot.get("steady_requests")
        targets = execution.get("journey_rate_targets") or snapshot.get("journey_rate_targets") or {}
        for journey, target in targets.items():
            counts = by_journey.get(journey, {})
            if complete:
                counts = {"0": 0, **counts}
            evidence = {"steady_buckets": counts, "steady_requests": sum(counts.values()) if complete else None}
            result = steady_consistency(evidence, {**hold, "target_rps": target}, status)
            if result:
                journeys.append({"journey": journey, **result})
    return {
        "journeys": journeys,
        "objective": objective,
        # The same pass mark as the k6 threshold: True also when within the in-flight allowance.
        "target_met": target_met,
        "consistency": steady_consistency(snapshot, hold, status) if hold and objective else None,
        "rates": rates,
        "first_drop": first_drop,
        "dropped_iterations": drops,
        "planned_vus": _measurement(execution.get("peak_users")) if not execution.get("script_edited") else None,
        "observed_vus": _measurement(snapshot.get("observed_peak_vus")),
        "p95_ms": _measurement((snapshot.get("latency") or {}).get("p95_ms")),
        "status": status,
    }


def status_breakdown(snapshot: dict) -> list[dict]:
    total = snapshot.get("requests") or 0
    counts = {}
    for endpoint in snapshot.get("per_endpoint") or []:
        for status, count in (endpoint.get("status_codes") or {}).items():
            if (
                len(str(status)) == 3
                and str(status).isascii()
                and str(status).isdigit()
                and 100 <= int(status) <= 599
                and type(count) is int
                and count >= 0
            ):
                counts[str(status)] = counts.get(str(status), 0) + count
    return [
        {"status": code, "count": count, "percent": round(100 * count / total, 2)}
        for code, count in sorted(counts.items(), reverse=True)
        if total > 0
    ]


def failure_groups(snapshot):
    rows = []
    for endpoint in snapshot.get("per_endpoint") or []:
        total = endpoint.get("requests")
        for code, count in (endpoint.get("status_codes") or {}).items():
            status = str(code)
            if not (
                status == "0"
                or status.isascii()
                and status.isdigit()
                and len(status) == 3
                and 400 <= int(status) <= 599
            ):
                continue
            if type(count) is not int or count <= 0:
                continue
            label = "No HTTP response" if status == "0" else f"HTTP {status}"
            share = (
                f"{round(100 * count / total, 2):g}% of endpoint requests" if total else "Endpoint total unavailable"
            )
            rows.append(
                {
                    "endpoint": endpoint.get("name") or "Unknown endpoint",
                    "signal": label,
                    "phase": "",
                    "count": count,
                    "share": share,
                    "example_ms": _measurement((endpoint.get("failure_example_ms") or {}).get(status)),
                }
            )
    for check in snapshot.get("failed_checks_by_scope") or []:
        rows.append(
            {
                "endpoint": check["endpoint"],
                "signal": check["check"],
                "phase": check["phase"],
                "count": check["count"],
                "share": "Failed check evaluations",
            }
        )
    return sorted(rows, key=lambda row: -row["count"])


def failure_follow_up(groups):
    """Choose one investigation from recorded endpoint HTTP outcomes."""
    for row in groups:
        if "example_ms" not in row:
            continue
        signal = row["signal"]
        if signal == "HTTP 404":
            action = "Verify the same request once with a known-existing resource. Check the route and resource ID before repeating the load."
        elif signal == "HTTP 429":
            action = "Repeat with a lower arrival rate and the same endpoint mix. Compare the share of requests receiving HTTP 429."
        elif signal.startswith("HTTP 5"):
            action = "Inspect server logs for this endpoint during the run. Correlate an error with a request before changing capacity."
        elif signal == "No HTTP response":
            action = "Verify connectivity from the same runner to the target with a single request."
        else:
            continue
        return {"endpoint": row["endpoint"], "signal": signal, "count": row["count"], "action": action}
    return None


def _requirement_headline(criteria, status, verdict_passed, blocked):
    """Lead with the tester's own requirements when the plan recorded them."""
    if not criteria or status not in (None, "finished"):
        return None
    failed = [row for row in criteria if row["result"] == "Not met"]
    total = len(criteria)
    if failed:
        headline = f"{len(failed)} of {total} requirements not met" + (" · release blocked" if blocked else "")

        def proof(row):
            item = next((e for e in row["evidence"] if e["result"] == "Breached"), None)
            return f" ({item['description']} · {item['measured']})" if item else ""

        return headline, "fail", [f"Not met: “{row['text']}”{proof(row)}" for row in failed[:3]]
    if all(row["result"] == "Met" for row in criteria) and verdict_passed is not False and not blocked:
        return f"All {total} requirements met", "pass", []
    open_rows = [row for row in criteria if row["result"] != "Met"]
    return None, None, [f"{row['result']}: “{row['text']}”" for row in open_rows[:3]]


def stakeholder_summary(payload, criteria=None, delivery=None):
    verdict = payload.get("verdict") or {}
    snapshot = payload.get("snapshot") or {}
    release = payload.get("release_readiness") or {}
    status = payload.get("status")
    passed = verdict.get("overall_passed")
    blocked = release.get("status") == "blocked"
    if status and status != "finished":
        headline, tone = f"Run {status} · partial results", "na"
    elif passed is False:
        headline, tone = ("Test failed · release blocked" if blocked else "Test failed"), "fail"
    elif blocked:
        headline, tone = "Release blocked", "fail"
    elif passed is True:
        headline, tone = "Test passed", "pass"
    else:
        headline, tone = "Test result inconclusive", "na"

    reasons = []
    if delivery and delivery["objective"]:
        reasons.append(delivery["objective"])
        hold = delivery.get("consistency")
        if hold and hold["covered"]:
            reasons.append(
                f"{hold['met']} of {hold['duration']} hold seconds were in windows that met the target "
                f"({hold['covered']} s measured). Longest observed shortfall {hold['longest']} s."
            )
        elif hold:
            reasons.append("Insufficient evidence to judge whether the target was sustained throughout the hold.")
    failed, total = snapshot.get("failed"), snapshot.get("requests")
    failed_checks = [check for check in snapshot.get("checks") or [] if check.get("failed")]
    limited = (throttling(snapshot) or {}).get("count") or 0
    if failed and total:
        # HTTP 429 means the service rate limited the request, which is not a generic failure.
        expected = (
            " (expected for a rate-limit test)"
            if (payload.get("execution") or {}).get("test_intent") == "rate_limit"
            else ""
        )
        if limited:
            reasons.append(
                f"{failed:,} of {total:,} requests failed, including {min(limited, failed):,} rate limited (HTTP 429){expected}."
            )
        elif failed_checks:
            reasons.append(f"{failed:,} of {total:,} requests failed an HTTP or response validation check.")
        else:
            reasons.append(f"{failed:,} of {total:,} requests failed.")
    outcomes = sorted(
        (row for row in status_breakdown(snapshot) if int(row["status"]) >= 400), key=lambda row: -row["count"]
    )
    if outcomes:
        reasons.append(
            " · ".join(
                f"HTTP {r['status']}{' rate limited' if r['status'] == '429' else ''} × {r['count']:,}"
                for r in outcomes[:3]
            )
        )
    if failed_checks:
        endpoints = snapshot.get("per_endpoint") or []
        if (
            total
            and sum(endpoint.get("requests") or 0 for endpoint in endpoints) == total
            and all(type(endpoint.get("failed")) is int for endpoint in endpoints)
        ):
            http_failed = sum(endpoint["failed"] for endpoint in endpoints)
            reasons.append(f"{http_failed:,} of {total:,} requests had HTTP or transport failures.")
        check = max(failed_checks, key=lambda item: item["failed"])
        evaluated = check["failed"] + (check.get("passed") or 0)
        reasons.append(f"“{check['name']}” failed in {check['failed']:,} of {evaluated:,} evaluations.")
    for check in verdict.get("checks") or []:
        if check.get("passed") is False:
            metric = check["metric"]
            reasons.append(
                f"{threshold_label(check)} measured {format_threshold_value(metric, check.get('actual'))} "
                f"(required {check.get('op', '')} {format_threshold_value(metric, check.get('target'))})."
            )
            break
    if blocked:
        reasons.append(release.get("explanation") or release.get("reason") or "Release budget breached.")
        for rule in release.get("rules") or []:
            if rule.get("passed") is False:
                reasons.append(
                    f"{rule['name']}: {rule['actual']:.4g} {rule['unit']} "
                    f"(allowed {rule['op']} {rule['limit']:.4g} {rule['unit']})."
                )
    leading = _requirement_headline(criteria or [], status, passed, blocked)
    if leading:
        lead_headline, lead_tone, lead_reasons = leading
        if lead_headline:
            headline, tone = lead_headline, lead_tone
        reasons = lead_reasons + reasons
    if passed is False and status in (None, "finished") and outcomes and total and outcomes[0]["count"] == total:
        code = outcomes[0]["status"]
        headline += f" · {total:,} of {total:,} requests returned HTTP {code}"
    return {"headline": headline, "tone": tone, "reasons": reasons}


_FAILURE_LINE = re.compile(
    r"\[FAIL\]\[VU (\d{1,9})\] ([^\r\n]{1,256}?) — (GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS) "
    r"status (0|[45][0-9]{2}) · ([0-9]{1,12}(?:\.[0-9]{1,12})?) ms · error code (\d{1,8})"
)


def attach_failure_logs(groups, logs):
    by_scope = {(row["endpoint"], row["signal"]): row for row in groups if "example_ms" in row}
    for index, line in enumerate(logs):
        match = _FAILURE_LINE.search(line) if isinstance(line, str) else None
        if match:
            vu, endpoint, method, status, duration, code = match.groups()
            signal = "No HTTP response" if status == "0" else f"HTTP {status}"
            row = by_scope.pop((endpoint, signal), None)
            if row is not None:
                row["log_example"] = {
                    "line": index + 1,
                    "detail": f"VU {vu} · {method} · status {status} · {duration} ms · error code {code}",
                }
        if not by_scope:
            break


def report_evidence(payload: dict) -> dict:
    snapshot = payload.get("snapshot") or {}
    verdict = withhold_unmeasured_latency(payload.get("verdict") or {}, snapshot)
    checks = list(verdict.get("checks") or [])
    ordered = sorted(
        checks, key=lambda check: 0 if check.get("passed") is False else 1 if check.get("passed") is None else 2
    )
    execution = payload.get("execution") or {}
    no_response = no_http_responses(snapshot)
    measured = {} if no_response else snapshot.get("latency") or {}
    status = payload.get("status")
    samples = payload.get("samples") or []
    delivery = traffic_delivery(execution, snapshot, samples, status)
    first_drop = delivery["first_drop"] if delivery else None
    groups = failure_groups(snapshot)
    attach_failure_logs(groups, payload.get("logs") or snapshot.get("logs") or [])
    requirements = requirement_results(execution, checks, status, snapshot, delivery)
    criteria = criteria_results(execution, requirements)
    capacity = stage_findings(execution, snapshot, samples, verdict, status)
    evidence = {
        "capacity": capacity,
        "throttling": throttling(
            snapshot,
            samples,
            [
                {"index": s["index"], "start_s": s["start_s"], "end_s": s["end_s"]}
                for s in (capacity or {}).get("stages", [])
            ],
        ),
        "stakeholder_summary": stakeholder_summary({**payload, "verdict": verdict}, criteria, delivery),
        "question": test_question(execution),
        "thresholds": ordered,
        # A run that did not finish judges no pass rule, so none counts as met.
        "passed_count": sum(check.get("passed") is True for check in checks) if status in (None, "finished") else 0,
        "pass_rules_judged": status in (None, "finished"),
        "no_http_response": no_response,
        "failed_count": sum(check.get("passed") is False for check in checks),
        "total_thresholds": len(checks),
        "requirements": requirements,
        "success_criteria": criteria,
        "success_criteria_summary": criteria_summary(criteria),
        "http_statuses": status_breakdown(snapshot),
        "failure_groups": groups,
        "failure_follow_up": failure_follow_up(groups),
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
    from perfagent.analyzer.next_experiment import propose

    evidence["next_experiment"] = propose(evidence, status, snapshot)
    return evidence
