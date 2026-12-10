"""Stage-by-stage capacity findings and throttling evidence. Explanatory only.

Generated runs record bounded time-series samples. Each sample's `rps`, `p95` and
`err` are running values since the start of the run, so they cannot describe one
stage on their own. Newer samples also carry running totals (`requests`, `failed`,
`throttled`) and a `window` with the p95 of the requests completed since the
previous latency window. Stage throughput and error rate are differences of the
running totals between the samples nearest each stage boundary. Stage p95 is the
request-weighted average of the latency windows inside the stage, which is a
sampled estimate, never an exact stage percentile. Older samples without totals
fall back to totals derived from the running averages, and their stage p95 is
unavailable.

Nothing here changes the deterministic verdict. Findings never extrapolate beyond
the highest tested load.
"""

from __future__ import annotations

import html
import operator
from math import isfinite

from perfagent.analyzer.verdict import format_threshold_value

_OPS = {"<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge}
_JUDGED = ("p95_ms", "error_rate")
P95_RECOVERY_TOLERANCE = 0.20  # recovered p95 may sit up to 20% above the baseline
ERROR_RECOVERY_TOLERANCE = 0.01  # and the error rate up to 1 percentage point above it
INSUFFICIENT = "Insufficient evidence"

SAMPLED_NOTE = (
    "Stage values are sampled. Throughput and error rate are differences of running totals "
    "between the samples nearest each stage boundary; p95 is the request-weighted average of "
    "sampled latency windows inside the stage, not an exact stage percentile. Stage times are approximate."
)
DERIVED_NOTE = (
    "These samples predate running totals, so stage throughput and error rate are derived from "
    "running averages and stage p95 is unavailable."
)


def _num(value):
    return value if type(value) in (int, float) and isfinite(value) and value >= 0 else None


def _fmt(value: float) -> str:
    return f"{value:,.4g}" if value < 10_000 else f"{value:,.0f}"


def _stage_rows(execution: dict) -> list[dict]:
    """Planned stages from run metadata, or from older rate phases when that is all there is."""
    stages = []
    for item in execution.get("planned_stages") or []:
        if not isinstance(item, dict):
            return []
        start, end = _num(item.get("start_s")), _num(item.get("end_s"))
        before, target = _num(item.get("start_load")), _num(item.get("target_load"))
        unit = item.get("unit") if item.get("unit") in ("VUs", "req/s", "iterations/s") else None
        if None in (start, end, before, target, unit) or end <= start:
            return []
        stages.append({"start_s": start, "end_s": end, "unit": unit, "start_load": before, "target_load": target})
    if not stages:
        previous = 0
        for phase in execution.get("planned_phases") or []:
            start, end, target = _num(phase.get("start_s")), _num(phase.get("end_s")), _num(phase.get("target_rps"))
            if None in (start, end, target) or end <= start:
                return []
            stages.append(
                {"start_s": start, "end_s": end, "unit": "req/s", "start_load": previous, "target_load": target}
            )
            previous = target
    for index, stage in enumerate(stages, 1):
        kind = (
            "ramp_up"
            if stage["target_load"] > stage["start_load"]
            else "ramp_down"
            if stage["target_load"] < stage["start_load"]
            else "hold"
        )
        stage.update(index=index, kind=kind, planned_load=_planned_load(stage, kind))
    return stages


def _planned_load(stage, kind):
    unit = stage["unit"]
    if kind == "hold":
        return f"{_fmt(stage['target_load'])} {unit}"
    return f"{_fmt(stage['start_load'])} → {_fmt(stage['target_load'])} {unit}"


def _points(samples: list[dict]) -> tuple[list[dict], bool]:
    """Samples as running totals, sorted by time. The flag says totals were derived."""
    points, derived = [], False
    for sample in samples or []:
        if not isinstance(sample, dict) or _num(sample.get("t")) is None:
            continue
        t = sample["t"]
        requests, failed = _num(sample.get("requests")), _num(sample.get("failed"))
        if requests is None:
            rps, err = _num(sample.get("rps")), _num(sample.get("err"))
            if rps is None:
                continue
            derived = True
            requests = rps * t
            failed = requests * min(err, 100) / 100 if err is not None else None
        window = sample.get("window") if isinstance(sample.get("window"), dict) else {}
        points.append(
            {
                "t": t,
                "requests": requests,
                "failed": failed,
                "throttled": _num(sample.get("throttled")),
                "active_vus": _num(sample.get("active_vus")),
                "window": window
                if _num(window.get("seconds")) is not None
                and _num(window.get("requests"))
                and _num(window.get("p95")) is not None
                else None,
            }
        )
    points.sort(key=lambda point: point["t"])
    return points, derived


_ORIGIN = {"t": 0, "requests": 0, "failed": 0, "throttled": 0, "active_vus": None, "window": None}


def _measure(points: list[dict], start: float, end: float) -> dict | None:
    """Measured values between two moments, or None when samples do not cover them."""
    duration = end - start
    base = _ORIGIN if start <= 0 else next((p for p in reversed(points) if p["t"] <= start), None)
    last = next((p for p in reversed(points) if p["t"] <= end), None)
    if base is None or last is None or last["t"] <= base["t"]:
        return None
    if start - base["t"] > duration / 2 or last["t"] - base["t"] < duration / 2:
        return None
    span = last["t"] - base["t"]
    requests = last["requests"] - base["requests"]
    if requests < 0:
        return None
    failed = last["failed"] - base["failed"] if last["failed"] is not None and base["failed"] is not None else None
    throttled = (
        last["throttled"] - base["throttled"]
        if last["throttled"] is not None and base["throttled"] is not None
        else None
    )
    inside = [p for p in points if base["t"] < p["t"] <= last["t"]]
    windows = [p["window"] for p in inside if p["window"] and p["t"] - p["window"]["seconds"] >= base["t"] - 1]
    weight = sum(window["requests"] for window in windows)
    vus = [p["active_vus"] for p in inside if p["active_vus"] is not None]
    error_rate = max(0.0, min(1.0, failed / requests)) if failed is not None and requests > 0 else None
    unexpected = (
        max(0.0, min(1.0, (failed - throttled) / requests))
        if error_rate is not None and throttled is not None
        else None
    )
    return {
        "measured_from_s": round(base["t"], 2),
        "measured_to_s": round(last["t"], 2),
        "requests": round(requests),
        "rps": round(requests / span, 3),
        "error_rate": round(error_rate, 5) if error_rate is not None else None,
        "unexpected_error_rate": round(unexpected, 5) if unexpected is not None else None,
        "throttled": round(throttled) if throttled is not None else None,
        "p95_ms": round(sum(w["p95"] * w["requests"] for w in windows) / weight, 2) if weight else None,
        "p95_windows": len(windows),
        "active_vus": max(vus) if vus else None,
    }


def _only_request(execution: dict, snapshot: dict) -> str | None:
    """The single request a plan sends, when there is exactly one; its scoped rules are whole-test rules."""
    names = execution.get("step_names")
    if isinstance(names, list):
        return names[0] if len(set(names)) == 1 else None
    endpoints = [item.get("name") for item in (snapshot or {}).get("per_endpoint") or [] if isinstance(item, dict)]
    return endpoints[0] if len(endpoints) == 1 else None


def _rules(execution: dict, verdict: dict, only_request: str | None = None) -> tuple[list[dict], list[str]]:
    """Whole-test p95 and error-rate pass rules; anything else is listed as not judged per stage.

    A rule scoped to the plan's only request measures the same traffic as a whole-test rule.
    """
    approved = execution.get("approved_requirements")
    source = (
        [row for row in approved if isinstance(row, dict) and row.get("kind") == "threshold"]
        if isinstance(approved, list)
        else list((verdict or {}).get("checks") or [])
    )
    rules, unjudged = [], []
    for row in source:
        metric, op, limit = row.get("metric"), row.get("op"), _num(row.get("target"))
        if op not in _OPS or limit is None or not isinstance(metric, str):
            continue
        label = f"{'p95' if metric == 'p95_ms' else metric.removesuffix('_ms').replace('_', ' ')} {op} {format_threshold_value(metric, limit)}"
        scope = (
            row.get("step")
            or row.get("journey")
            or (f"tag {row['tag']}" if row.get("tag") else "")
            or (f"page {row['page']}" if row.get("page") else "")
        )
        if scope and not (row.get("step") and row["step"] == only_request):
            unjudged.append(f"{label} ({scope})")
            continue
        if metric in _JUDGED:
            rules.append({"metric": metric, "op": op, "limit": limit, "label": label})
        else:
            unjudged.append(label)
    return rules, unjudged


def _judge(stage: dict, rules: list[dict], rate_limit: bool) -> None:
    if not rules or not stage["covered"]:
        stage.update(within_rules=None, breaches=[])
        return
    breaches, unknown = [], False
    for rule in rules:
        if rule["metric"] == "p95_ms":
            value = stage["p95_ms"]
        else:
            value = (
                stage["unexpected_error_rate"]
                if rate_limit and stage["unexpected_error_rate"] is not None
                else stage["error_rate"]
            )
        if value is None:
            unknown = True
        elif not _OPS[rule["op"]](value, rule["limit"]):
            breaches.append(
                {
                    "metric": rule["metric"],
                    "rule": rule["label"],
                    "value": value,
                    "measured": format_threshold_value(rule["metric"], round(value, 6)),
                }
            )
    stage.update(within_rules=False if breaches else None if unknown else True, breaches=breaches)


def throttling(snapshot: dict, samples: list[dict] | None = None, stages: list[dict] | None = None) -> dict | None:
    """HTTP 429 counted apart from other failures. None when no status codes were recorded."""
    endpoints = [e for e in (snapshot or {}).get("per_endpoint") or [] if isinstance(e.get("status_codes"), dict)]
    if not endpoints:
        return None
    count = other = 0
    for endpoint in endpoints:
        for status, value in endpoint["status_codes"].items():
            if type(value) is not int or value < 0:
                continue
            status = str(status)
            if status == "429":
                count += value
            elif status == "0" or status.isascii() and status.isdigit() and len(status) == 3 and int(status) >= 400:
                other += value
    total = _num((snapshot or {}).get("requests"))
    first = next(
        (
            s
            for s in sorted(
                (s for s in samples or [] if isinstance(s, dict) and _num(s.get("t")) is not None), key=lambda s: s["t"]
            )
            if (_num(s.get("throttled")) or 0) > 0
        ),
        None,
    )
    first_seen = first["t"] if first else None
    stage = next(
        (s["index"] for s in stages or [] if first_seen is not None and s["start_s"] <= first_seen < s["end_s"]), None
    )
    if stage is None and first_seen is not None and stages and first_seen >= stages[-1]["end_s"]:
        stage = stages[-1]["index"]
    return {
        "count": count,
        "share": round(count / total, 5) if total else None,
        "other_http_failures": other,
        "first_seen_s": first_seen,
        "stage": stage,
    }


def _pct(rate):
    return f"{rate * 100:.2f}%" if rate is not None else "unavailable"


def _ms(value):
    return f"{value:,.0f} ms" if value is not None else "unavailable"


def _describe_breach(stage):
    breach = stage["breaches"][0]
    return f"stage {stage['index']} ({stage['planned_load']}), where {breach['rule']} measured {breach['measured']}"


def _peak(stage):
    """The highest load a stage reached, for sentences."""
    return f"{_fmt(stage['target_load'])} {stage['unit']}"


def _top_load(stages, candidates):
    return max(candidates, key=lambda s: (s["target_load"], -s["index"])) if candidates else None


def _load_stages(stages):
    """Stages that represent tested load: holds, plus ramps up to a load that is never held."""
    holds = [s for s in stages if s["kind"] == "hold" and s["target_load"] > 0]
    held = {s["target_load"] for s in holds}
    ramps = [s for s in stages if s["kind"] == "ramp_up" and s["target_load"] not in held]
    return sorted(holds + ramps, key=lambda s: s["index"]) or stages


def _answer_breaking_point(stages, rules, highest, breach):
    if not rules:
        return "No whole-test p95 or error-rate pass rule was approved, so no stage can be judged against your requirements."
    if highest and breach:
        return (
            f"Highest tested load meeting your requirements: {_peak(highest)} (stage {highest['index']}); "
            f"requirements were first breached at {_describe_breach(breach)}."
        )
    if breach:
        return f"No tested stage met your requirements; they were first breached at {_describe_breach(breach)}."
    tested = _top_load(stages, [s for s in _load_stages(stages)])
    unjudged = [s["index"] for s in _load_stages(stages) if s["within_rules"] is None]
    if unjudged:
        return f"{INSUFFICIENT}: stage {', '.join(map(str, unjudged))} could not be judged from the recorded samples."
    return (
        f"Every tested stage met your requirements up to the highest tested load of {_peak(tested)} "
        f"(stage {tested['index']}); the breaking point was not reached within the tested range."
    )


def _answer_target(stages, rules):
    target = _top_load(stages, _load_stages(stages))
    if not target or not target["covered"]:
        return f"{INSUFFICIENT}: the samples do not cover the target stage."
    measured = f"sampled p95 {_ms(target['p95_ms'])} and error rate {_pct(target['error_rate'])}"
    if not rules:
        return (
            f"At the target load of {target['planned_load']} (stage {target['index']}) {measured}; "
            "no whole-test p95 or error-rate pass rule was approved to judge it."
        )
    if target["within_rules"] is None:
        return f"{INSUFFICIENT}: the target stage {target['index']} could not be judged from the recorded samples."
    if target["within_rules"]:
        return f"At the target load of {target['planned_load']} (stage {target['index']}) {measured} stayed within your requirements."
    return f"At the target load the requirements were breached: {_describe_breach(target)}."


def _answer_spike(stages, rules):
    peak = _top_load(stages, stages)
    rise = next((s for s in stages if s["target_load"] == peak["target_load"]), peak)
    end = rise["index"]
    while end < len(stages) and stages[end]["target_load"] == peak["target_load"] and stages[end]["kind"] == "hold":
        end += 1
    after = stages[end:]
    recovery = next((s for s in after if s["kind"] == "hold"), after[0] if after else None)
    before = [s for s in stages[: rise["index"] - 1] if s["target_load"] < peak["target_load"]]
    baseline = next(
        (s for s in reversed(before) if s["kind"] == "hold" and s["covered"]),
        next((s for s in reversed(before) if s["covered"]), None),
    )
    if recovery is None:
        return f"{INSUFFICIENT}: the plan has no stage after the spike in which to measure recovery."
    if not recovery["covered"]:
        return f"{INSUFFICIENT}: the samples do not cover the stage after the spike (stage {recovery['index']})."
    spike = f"After the spike to {_peak(peak)} (stage {peak['index']})"
    if baseline:
        p95_ok = (
            None
            if recovery["p95_ms"] is None or baseline["p95_ms"] is None
            else recovery["p95_ms"] <= baseline["p95_ms"] * (1 + P95_RECOVERY_TOLERANCE)
        )
        err_ok = (
            None
            if recovery["error_rate"] is None or baseline["error_rate"] is None
            else recovery["error_rate"] <= baseline["error_rate"] + ERROR_RECOVERY_TOLERANCE
        )
        compared = (
            f"sampled p95 {_ms(recovery['p95_ms'])} vs {_ms(baseline['p95_ms'])} before it and error rate "
            f"{_pct(recovery['error_rate'])} vs {_pct(baseline['error_rate'])} "
            f"(stage {recovery['index']} vs stage {baseline['index']})"
        )
        if p95_ok is None or err_ok is None:
            return f"{INSUFFICIENT}: {spike.lower()}, recovery could not be compared: {compared}."
        verdict = (
            "the system recovered" if p95_ok and err_ok else "the system did not recover to its pre-spike baseline"
        )
        return (
            f"{spike} {verdict}: {compared}; recovery allows {P95_RECOVERY_TOLERANCE:.0%} above baseline p95 "
            f"and {ERROR_RECOVERY_TOLERANCE * 100:g} percentage point of error rate."
        )
    if not rules or recovery["within_rules"] is None:
        return (
            f"{INSUFFICIENT}: no pre-spike baseline stage was measured and the recovery stage "
            f"{recovery['index']} could not be judged against requirements."
        )
    state = "met" if recovery["within_rules"] else "breached"
    return (
        f"{spike} no pre-spike baseline was measured; the recovery stage {recovery['index']} {state} your requirements "
        f"(sampled p95 {_ms(recovery['p95_ms'])}, error rate {_pct(recovery['error_rate'])})."
    )


def _answer_endurance(stages, points):
    holds = [s for s in stages if s["kind"] == "hold" and s["target_load"] > 0]
    if not holds:
        return f"{INSUFFICIENT}: the plan has no steady hold to compare over time.", None
    hold = max(holds, key=lambda s: (s["end_s"] - s["start_s"], -s["index"]))
    third = (hold["end_s"] - hold["start_s"]) / 3
    first = _measure(points, hold["start_s"], hold["start_s"] + third)
    last = _measure(points, hold["end_s"] - third, hold["end_s"])
    if not first or not last or first["p95_ms"] is None or last["p95_ms"] is None or first["p95_ms"] <= 0:
        return (
            f"{INSUFFICIENT}: the samples do not cover both the first and last thirds of the hold (stage {hold['index']}).",
            None,
        )
    p95_change = (last["p95_ms"] - first["p95_ms"]) / first["p95_ms"]
    err_change = (
        (last["error_rate"] or 0) - (first["error_rate"] or 0)
        if first["error_rate"] is not None and last["error_rate"] is not None
        else None
    )
    drift = {
        "stage": hold["index"],
        "first_third": first,
        "last_third": last,
        "p95_change": round(p95_change, 4),
        "error_rate_change": round(err_change, 5) if err_change is not None else None,
    }
    stable = p95_change <= P95_RECOVERY_TOLERANCE and (err_change is None or err_change <= ERROR_RECOVERY_TOLERANCE)
    return (
        f"{'Stable' if stable else 'Drift detected'}: over the {hold['end_s'] - hold['start_s']:g} s hold at "
        f"{hold['planned_load']} (stage {hold['index']}), sampled p95 moved from {_ms(first['p95_ms'])} in the first third "
        f"to {_ms(last['p95_ms'])} in the last ({p95_change:+.0%}), error rate from {_pct(first['error_rate'])} "
        f"to {_pct(last['error_rate'])} and throughput from {first['rps']:.1f} to {last['rps']:.1f} req/s."
    ), drift


def _answer_rate_limit(stages, throttle):
    if throttle is None:
        return f"{INSUFFICIENT}: no HTTP status codes were recorded, so throttling cannot be separated from failures."
    others = throttle["other_http_failures"]
    tail = (
        "no other failures" if not others else f"{others:,} unexpected failure{'s' if others != 1 else ''} besides 429"
    )
    tested = _top_load(stages, _load_stages(stages))
    if not throttle["count"]:
        return (
            f"No HTTP 429 responses up to the highest tested load of {_peak(tested)}: throttling did not "
            f"start within the tested range; {tail}."
        )
    stage = next(
        (s for s in stages if s["covered"] and (s["throttled"] or 0) > 0),
        next((s for s in stages if s["index"] == throttle["stage"] and s["covered"]), None),
    )
    if stage:
        rate = f" (~{stage['rps']:.1f} req/s measured, planned {stage['planned_load']})"
        return f"Throttling began at stage {stage['index']}{rate}; {tail}."
    return (
        f"{throttle['count']:,} requests ({_pct(throttle['share'])}) were rate limited (HTTP 429), but the samples "
        f"do not show the stage where throttling began; {tail}."
    )


def stage_findings(
    execution: dict, snapshot: dict, samples: list[dict] | None, verdict: dict | None, status: str | None
) -> dict | None:
    """Per-stage sampled measurements and the plain-language answer to the test's question."""
    execution = execution or {}
    if (
        execution.get("mode") == "smoke"
        or execution.get("test_intent") == "smoke"
        or execution.get("script_edited")
        or execution.get("generated") is False
    ):
        return None
    stages = _stage_rows(execution)
    if not stages:
        return None
    intent = execution.get("test_intent")
    points, derived = _points(samples or [])
    rules, unjudged = _rules(execution, verdict or {}, _only_request(execution, snapshot))
    for stage in stages:
        measured = _measure(points, stage["start_s"], stage["end_s"]) if points else None
        stage["covered"] = measured is not None
        stage.update(
            measured
            or {
                "rps": None,
                "error_rate": None,
                "unexpected_error_rate": None,
                "throttled": None,
                "p95_ms": None,
                "p95_windows": 0,
                "active_vus": None,
                "requests": None,
            }
        )
        _judge(stage, rules, intent == "rate_limit")
    breach = next((s for s in stages if s["within_rules"] is False), None)
    passing = [
        s for s in _load_stages(stages) if s["within_rules"] and (breach is None or s["index"] < breach["index"])
    ]
    highest = _top_load(stages, passing)
    throttle = throttling(snapshot, samples, stages)
    drift = None
    if status != "finished":
        answer = f"{INSUFFICIENT}: the run did not finish, so stage results are partial."
    elif not points:
        answer = f"{INSUFFICIENT}: no time-series samples were recorded for the planned stages."
    elif not any(s["covered"] for s in stages):
        answer = f"{INSUFFICIENT}: the recorded samples do not cover any planned stage."
    elif intent == "rate_limit":
        answer = _answer_rate_limit(stages, throttle)
    elif intent == "spike":
        answer = _answer_spike(stages, rules)
    elif intent == "endurance":
        answer, drift = _answer_endurance(stages, points)
    elif intent == "breaking_point" or (intent is None and len({s["target_load"] for s in _load_stages(stages)}) > 1):
        answer = _answer_breaking_point(stages, rules, highest, breach)
    else:
        answer = _answer_target(stages, rules)
    finished = status == "finished"
    if unjudged and rules and not answer.startswith(INSUFFICIENT):
        # Say which rules the stage verdicts used, so "met" never implies an unjudged rule held.
        answer += (
            f" Judged per stage on {', '.join(rule['label'] for rule in rules)} only; "
            f"{', '.join(unjudged)} applied to the whole run, see Release requirements."
        )
    return {
        "intent": intent,
        "sampled": True,
        "note": SAMPLED_NOTE + (" " + DERIVED_NOTE if derived else ""),
        "rules": rules,
        "unjudged_rules": unjudged,
        "rules_note": None
        if rules
        else "No whole-test p95 or error-rate pass rule was approved, so stages are not judged.",
        "stages": [
            {
                key: stage[key]
                for key in (
                    "index",
                    "kind",
                    "start_s",
                    "end_s",
                    "unit",
                    "start_load",
                    "target_load",
                    "planned_load",
                    "covered",
                    "rps",
                    "p95_ms",
                    "p95_windows",
                    "error_rate",
                    "unexpected_error_rate",
                    "throttled",
                    "active_vus",
                    "requests",
                    "within_rules",
                    "breaches",
                )
            }
            for stage in stages
        ],
        "highest_passing_stage": (
            {key: highest[key] for key in ("index", "planned_load", "target_load", "unit")}
            if highest and finished
            else None
        ),
        "first_breach": (
            {"index": breach["index"], "planned_load": breach["planned_load"], **breach["breaches"][0]}
            if breach and finished
            else None
        ),
        "drift": drift,
        "answer": answer,
        "conclusive": finished and bool(points) and not answer.startswith(INSUFFICIENT),
    }


def capacity_html(capacity: dict | None, throttle: dict | None = None) -> str:
    """The HTML export's "Capacity by stage" section. Every value is escaped."""
    if not capacity:
        return ""
    esc = html.escape

    def within(stage):
        if stage["within_rules"] is True:
            return '<span class="badge pass">Yes</span>'
        if stage["within_rules"] is False:
            detail = "; ".join(f"{b['rule']} · {b['measured']}" for b in stage["breaches"])
            return f'<span class="badge fail">No</span> {esc(detail)}'
        return '<span class="badge na">Not judged</span>'

    def value(number, unit=""):
        return esc(f"{number:,.4g}{unit}") if number is not None else "Unavailable"

    rows = "".join(
        f'<tr><th scope="row">{stage["index"]}</th><td>{esc(stage["planned_load"])}</td>'
        f"<td>{value(stage['rps'], ' req/s')}</td><td>{value(stage['p95_ms'], ' ms')}</td>"
        f"<td>{esc(_pct(stage['error_rate'])) if stage['error_rate'] is not None else 'Unavailable'}</td>"
        f"<td>{value(stage['active_vus'])}</td><td>{within(stage)}</td></tr>"
        for stage in capacity["stages"]
    )
    throttled = ""
    if throttle and (throttle.get("count") or capacity.get("intent") == "rate_limit"):
        where = f" · first seen near {throttle['first_seen_s']:g} s" if throttle.get("first_seen_s") is not None else ""
        where += f" (stage {throttle['stage']})" if throttle.get("stage") else ""
        throttled = (
            f"<p>Rate limited (HTTP 429): {throttle['count']:,} requests"
            f"{' · ' + esc(_pct(throttle['share'])) + ' of all requests' if throttle.get('share') is not None else ''}"
            f"{esc(where)}. Other HTTP failures: {throttle.get('other_http_failures', 0):,}.</p>"
        )
    rules = capacity.get("rules_note") or (
        "Judged against " + ", ".join(rule["label"] for rule in capacity["rules"]) + "."
    )
    if capacity.get("unjudged_rules"):
        rules += " Not judged per stage: " + ", ".join(capacity["unjudged_rules"]) + "."
    return (
        '<h2 id="capacity-by-stage">Capacity by stage</h2>'
        f"<p><strong>{esc(capacity['answer'])}</strong></p>{throttled}"
        f"<p>{esc(rules)} {esc(capacity['note'])}</p>"
        '<div class="table-scroll"><table><thead><tr><th>Stage</th><th>Planned load</th><th>Measured rps</th>'
        "<th>p95 (sampled)</th><th>Error rate</th><th>Peak VUs (sampled)</th><th>Within rules?</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></div>"
    )
