"""Small, deterministic summaries shown next to an AI-drafted plan.

Shared by the plan routes (api/app.py) and the conversational chat (perfagent.chat),
so both describe a plan, its guardrail activity and its token usage the same way.
Nothing here calls the LLM.
"""

from __future__ import annotations

REDACTION_LABELS = {
    "EMAIL": "email",
    "JWT": "auth token",
    "APIKEY": "API key",
    "CARD": "card number",
    "SSN": "SSN",
    "HOST": "internal host",
    "PRIVATE_IP": "private IP",
    "INLINE_SECRET": "secret",
    "FIELD": "secret field",
    "URL_HOST": "URL host",
    "QUERY_SECRET": "URL secret",
}


def usage_summary(provider) -> dict:
    """Token usage of the provider's last call, for the UI + audit."""
    u = getattr(provider, "last_usage", None)
    try:
        return u.summary() if u else {}
    except Exception:  # noqa: BLE001
        return {}


def summarize_redactions(counts: dict) -> dict:
    """Turn raw redaction counts into a UI-friendly summary. No raw values, ever."""
    total = sum(counts.values()) if counts else 0
    parts = []
    for key, n in sorted((counts or {}).items()):
        label = REDACTION_LABELS.get(key, key.lower())
        parts.append(f"{n} {label}{'s' if n != 1 else ''}")
    return {"total": total, "detail": ", ".join(parts)}


def guardrail_summary(provider) -> dict:
    """The redaction summary plus what the guardrails flagged or blocked on this request."""
    summary = summarize_redactions(getattr(provider, "last_redaction_counts", {}) or {})
    report = getattr(provider, "guard_report", None)
    try:
        extra = report() if callable(report) else {}
    except Exception:  # noqa: BLE001
        extra = {}
    flagged = extra.get("flagged") or []
    hosts = extra.get("blocked_hosts") or []
    summary["flagged"] = len(flagged)
    summary["blocked_hosts"] = hosts
    notes = []
    if flagged:
        notes.append(
            f"{len(flagged)} passage{'s' if len(flagged) != 1 else ''} in your files or pages tried to give the AI "
            "instructions; they were passed to it as quoted data"
        )
    if hosts:
        notes.append(f"links to hosts you have not given were removed from the reply ({', '.join(hosts[:5])})")
    summary["warning"] = "; ".join(notes)
    return summary


def duration_text(seconds: int) -> str:
    """45 -> '45s', 90 -> '1m 30s', 3900 -> '1h 5m'."""
    seconds = int(seconds)
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    parts = [f"{hours}h" if hours else "", f"{minutes}m" if minutes else "", f"{secs}s" if secs and not hours else ""]
    return " ".join(part for part in parts if part) or "0s"


def _users(n: int) -> str:
    return f"{n} virtual user{'s' if n != 1 else ''}"


def seconds_text(value: float) -> str:
    return f"{value:g}"


_OPS = {"<=": "≤", ">=": "≥", "<": "<", ">": ">"}
_LATENCY_LABELS = {"avg_ms": "average", "median_ms": "median", "max_ms": "maximum"}


def threshold_text(threshold) -> str:
    """'p95 latency ≤ 500 ms', 'error rate < 5%'."""
    op = _OPS.get(threshold.op, threshold.op)
    if threshold.metric == "error_rate":
        return f"error rate {op} {threshold.value * 100:g}%"
    label = _LATENCY_LABELS.get(threshold.metric, threshold.metric.removesuffix("_ms"))
    return f"{label} latency {op} {threshold.value:g} ms"


def load_text(profile) -> str:
    """One or two sentences describing exactly how the load profile applies traffic."""
    total = duration_text(profile.total_seconds)
    options = profile.executor_options
    peak = profile.peak_users
    if profile.request_hold:
        ramp, hold = profile.request_hold
        return f"Ramp up for {ramp} s, hold {profile.target_request_rate} HTTP requests/s for {hold} s, then ramp down over {profile.total_seconds - ramp - hold} s."
    if options is not None:
        if options.executor == "constant-vus":
            return f"{_users(peak)} run the journeys back to back for {total}."
        if options.executor == "shared-iterations":
            return (
                f"{_users(peak)} share {options.iterations} journey runs between them; the test stops "
                f"when they are done or after {total}, whichever comes first."
            )
        if options.executor == "per-vu-iterations":
            return (
                f"Each of {_users(peak)} runs the journey {options.iterations} time"
                f"{'s' if options.iterations != 1 else ''} ({profile.planned_iterations} runs in all); "
                f"the test stops after {total} at most."
            )
        rates = [stage.target_rate for stage in options.rate_stages]
        return (
            f"New journeys start at {options.start_rate} per second and move through "
            f"{len(rates)} stage{'s' if len(rates) != 1 else ''} to {rates[-1]} per second "
            f"(peak {max([options.start_rate, *rates])} per second) over {total}, with up to "
            f"{_users(peak)} to run them."
        )
    if profile.arrival_rate:
        if profile.target_request_rate:
            return (
                f"k6 aims for {profile.target_request_rate} requests per second for {total} by starting "
                f"journeys at a constant rate, with {_users(profile.pre_allocated_vus)} allocated to run them."
            )
        return (
            f"k6 starts {profile.arrival_rate} journeys per second for {total}, whatever the response "
            f"times, with {_users(profile.pre_allocated_vus)} allocated to run them."
        )

    phrases = []
    previous = profile.start_users
    for stage in profile.stages:
        span = duration_text(stage.duration_seconds)
        if stage.target_users > previous:
            verb = "rise" if phrases else "ramp up"
            phrases.append(f"{verb} to {stage.target_users} over {span}")
        elif stage.target_users < previous:
            phrases.append(
                f"ramp down to 0 over {span}"
                if stage.target_users == 0
                else f"drop to {stage.target_users} over {span}"
            )
        else:
            phrases.append(f"hold at {stage.target_users} for {span}")
        previous = stage.target_users
    text = f"Virtual users {', then '.join(phrases)} ({total} in total, peak {peak})."
    kind = getattr(profile.type, "value", profile.type)
    purpose = {
        "spike": "This spike test checks how the system copes with a sudden jump in users and whether it recovers.",
        "soak": "This soak test holds a steady load for most of the run to surface slow leaks and degradation.",
        "stress": "This stress test steps past the target to find where the system starts to degrade.",
    }.get(kind)
    return f"{text} {purpose}" if purpose else text


def plan_rationale(model) -> str:
    """A short explanation of the plan's main choices, derived from the plan itself."""
    scs = model.scenarios or []
    if not scs:
        return ""
    sentences = []
    if len(scs) == 1:
        n = len(scs[0].steps)
        sentences.append(f"One journey, “{scs[0].name}”, runs {n} request{'s' if n != 1 else ''} in order.")
    else:
        weights = model.normalised_weights()
        order = sorted(range(len(scs)), key=lambda i: -weights[i])
        shares = [f"“{scs[i].name}” {round(weights[i] * 100)}%" for i in order[:4]]
        more = f" and {len(scs) - 4} more" if len(scs) > 4 else ""
        sentences.append(f"Journeys are split by weight: {', '.join(shares)}{more}.")

    captured: list[str] = []
    for sc in scs:
        for st in sc.steps:
            for ex in st.extract or []:
                if ex.var not in captured:
                    captured.append(ex.var)
    if captured:
        names = ", ".join("${" + name + "}" for name in captured[:5])
        sentences.append(
            f"It saves {names} from earlier responses and sends "
            f"{'it' if len(captured) == 1 else 'them'} in later requests."
        )
    auth = next((v for k, v in (model.headers or {}).items() if k.lower() == "authorization"), None)
    if auth and "${" in auth:
        sentences.append(f"Requests send the Authorization header “{auth}”.")

    pauses = {(sc.think_time.min_seconds, sc.think_time.max_seconds) for sc in scs}
    if len(pauses) == 1:
        low, high = next(iter(pauses))
        if high == 0:
            sentences.append("There is no pause between requests.")
        elif low == high:
            sentences.append(f"Each virtual user pauses {seconds_text(low)} s between requests.")
        else:
            sentences.append(f"Each virtual user pauses {seconds_text(low)}–{seconds_text(high)} s between requests.")

    sentences.append(load_text(model.load_profile))
    if model.thresholds:
        sentences.append(f"The run passes if {' and '.join(threshold_text(th) for th in model.thresholds)}.")
    return " ".join(sentences)


__all__ = [
    "REDACTION_LABELS",
    "usage_summary",
    "guardrail_summary",
    "summarize_redactions",
    "plan_rationale",
    "load_text",
    "duration_text",
    "seconds_text",
    "threshold_text",
]
