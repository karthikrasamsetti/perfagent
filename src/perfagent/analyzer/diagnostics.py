"""Deterministic diagnostics — turn a run snapshot into actionable insights.

Goes beyond PASS/FAIL: finds the slowest and most error-prone endpoints, judges
how much latency grew under load, and produces prioritized, plain-English findings
and recommendations. All computed in code (no LLM) so it's reproducible and
trustworthy — the AI narrator can then explain these findings, never invent them.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Finding:
    severity: str  # "high" | "medium" | "low" | "info"
    title: str
    detail: str
    recommendation: str = ""


@dataclass
class Diagnostics:
    findings: list[Finding] = field(default_factory=list)
    slowest_endpoint: str = ""
    most_errored_endpoint: str = ""
    headline: str = ""

    def to_dict(self) -> dict:
        return {
            "headline": self.headline,
            "slowest_endpoint": self.slowest_endpoint,
            "most_errored_endpoint": self.most_errored_endpoint,
            "findings": [
                {"severity": f.severity, "title": f.title, "detail": f.detail, "recommendation": f.recommendation}
                for f in self.findings
            ],
        }


_SEV_ORDER = {"high": 0, "medium": 1, "low": 2, "info": 3}


BOT_TITLE = "Blocked by bot protection"


def bot_finding(snapshot: dict) -> Finding | None:
    """Requests a WAF or CDN challenged or blocked, by vendor and request, as one finding."""
    rows = [row for row in snapshot.get("bot_blocked") or [] if isinstance(row, dict) and row.get("requests")]
    if not rows:
        return None
    from perfagent.generator.k6_bot import VENDOR_LABELS

    requests = {
        e.get("name"): e.get("requests") or 0 for e in snapshot.get("per_endpoint") or [] if isinstance(e, dict)
    }
    parts = []
    for row in rows[:3]:
        vendor = VENDOR_LABELS.get(row.get("vendor"), VENDOR_LABELS["unknown"])
        total = requests.get(row.get("name"))
        of = f" of {total:,}" if total else ""
        parts.append(f"{vendor} blocked {row['requests']:,}{of} requests on {row.get('name')}")
    return Finding(
        "high",
        BOT_TITLE,
        "; ".join(parts) + ". These results measure the block, not the site's speed.",
        "Ask the client for a bypass header (add it in Review under bot protection) or to allow-list the "
        "load machines' addresses, then run again.",
    )


def diagnose(snapshot: dict, peak_users: int | None = None) -> Diagnostics:
    """Analyze a run snapshot and return diagnostic findings (deterministic)."""
    d = Diagnostics()
    findings: list[Finding] = []

    overall_err = float(snapshot.get("error_rate", 0.0) or 0.0)
    lat = snapshot.get("latency", {}) or {}
    p95 = float(lat.get("p95_ms", 0) or 0)
    p99 = float(lat.get("p99_ms", 0) or 0)
    avg = float(lat.get("avg_ms", 0) or 0)
    mx = float(lat.get("max_ms", 0) or 0)
    eps = snapshot.get("per_endpoint", []) or []

    # ---- overall error finding ----
    if overall_err > 0:
        sev = "high" if overall_err >= 0.05 else "medium" if overall_err >= 0.01 else "low"
        findings.append(
            Finding(
                sev,
                "Requests are failing",
                f"The overall error rate is {overall_err * 100:.2f}%.",
                "Investigate the failing endpoint(s) below; check auth, payloads, and server logs.",
            )
        )

    # ---- a WAF or CDN answered instead of the site (F6) ----
    if bot := bot_finding(snapshot):
        findings.append(bot)

    # ---- the load machine itself was the limit (S2c) ----
    machine = snapshot.get("load_machine") or {}
    if machine.get("busy"):
        findings.append(
            Finding(
                "high",
                "The load machine was the bottleneck",
                f"During the run {machine.get('busy_reason') or 'the load machine was full'}. "
                f"k6 averaged {machine.get('avg_cpu_pct')}% of the machine's CPU and peaked at "
                f"{machine.get('peak_memory_mb')} MB of memory, so response times and throughput "
                "may describe the load machine rather than the site.",
                "Run again with fewer users on this machine, on a bigger machine, or split over several machines.",
            )
        )

    # ---- per-endpoint analysis: slowest + most errored ----
    if eps:
        # slowest by p95 (fall back to avg)
        def ep_p95(e):
            return float(e.get("p95_ms", e.get("avg_ms", 0)) or 0)

        def ep_err(e):
            reqs = float(e.get("requests", 0) or 0)
            failed = float(e.get("failed", 0) or 0)
            return (failed / reqs) if reqs else 0.0

        slowest = max(eps, key=ep_p95)
        d.slowest_endpoint = slowest.get("name", "")
        waiting = [(e, (e.get("timing_phases") or {}).get("waiting")) for e in eps]
        waiting = [(e, phase) for e, phase in waiting if phase and e.get("requests", 0)]
        if waiting:
            baseline = min(phase["p10_ms"] for _, phase in waiting)
            slow_wait, phase = max(waiting, key=lambda pair: pair[1]["p95_ms"])
            excess = max(0, phase["p95_ms"] - baseline)
            peers = [peer["p95_ms"] for e, peer in waiting if e is not slow_wait]
            findings.append(
                Finding(
                    "info",
                    "Client request timing",
                    f"Shared time-to-first-byte baseline: {baseline:.0f} ms. "
                    f"'{slow_wait['name']}' reached {phase['p95_ms']:.0f} ms at p95 "
                    f"({excess:.0f} ms above baseline). This timing includes both network transit "
                    "and time spent on the server.",
                )
            )
            phases = slow_wait["timing_phases"]
            transport = ", ".join(
                f"{label} {phases[key]['avg_ms']:.1f} ms"
                for key, label in (
                    ("blocked", "blocked"),
                    ("connecting", "TCP connect"),
                    ("tls_handshaking", "TLS handshake"),
                    ("receiving", "receive"),
                )
                if key in phases
            )
            if transport:
                findings.append(
                    Finding(
                        "info", "Connection and receive timing", f"Mean phases for '{slow_wait['name']}': {transport}."
                    )
                )
            if peers and excess >= 100 and phase["p95_ms"] >= 2 * (sum(peers) / len(peers)):
                findings.append(
                    Finding(
                        "medium",
                        "Elevated time to first byte",
                        f"'{slow_wait['name']}' waited substantially longer for its response than the other endpoints.",
                        "Compare server-side request timings to identify where the extra time was spent.",
                    )
                )
        elif ep_p95(slowest) > 0:
            # is it an outlier vs the others?
            others = [ep_p95(e) for e in eps if e is not slowest]
            avg_others = (sum(others) / len(others)) if others else ep_p95(slowest)
            ratio = (ep_p95(slowest) / avg_others) if avg_others else 1.0
            if ratio >= 2.0 and len(eps) > 1:
                findings.append(
                    Finding(
                        "medium",
                        "One endpoint is much slower than the rest",
                        f"'{d.slowest_endpoint}' has a p95 of {ep_p95(slowest):.0f} ms — "
                        f"about {ratio:.1f}x the average of the other endpoints.",
                        f"Profile '{d.slowest_endpoint}' — it's the main latency contributor "
                        "(check DB queries, external calls, or payload size).",
                    )
                )
            else:
                findings.append(
                    Finding(
                        "info",
                        "Slowest endpoint",
                        f"'{d.slowest_endpoint}' is the slowest at p95 {ep_p95(slowest):.0f} ms.",
                    )
                )

        # most error-prone endpoint
        errored = [e for e in eps if ep_err(e) > 0]
        if errored:
            worst = max(errored, key=ep_err)
            d.most_errored_endpoint = worst.get("name", "")
            er = ep_err(worst)
            sev = "high" if er >= 0.05 else "medium"
            findings.append(
                Finding(
                    sev,
                    "An endpoint is failing often",
                    f"'{d.most_errored_endpoint}' failed {er * 100:.1f}% of its requests "
                    f"({int(worst.get('failed', 0))}/{int(worst.get('requests', 0))}).",
                    f"Fix '{d.most_errored_endpoint}' first — it's the biggest source of errors "
                    "(often auth/token, missing data, or a server-side limit).",
                )
            )

    # ---- latency spread / tail analysis ----
    if p95 > 0 and p99 > 0:
        tail = p99 / p95 if p95 else 1.0
        if tail >= 3.0:
            findings.append(
                Finding(
                    "medium",
                    "Long latency tail",
                    f"p99 ({p99:.0f} ms) is {tail:.1f}x the p95 ({p95:.0f} ms) — a few requests "
                    "are far slower than typical.",
                    "Look for occasional slow paths: cold caches, lock contention, GC pauses, "
                    "or a slow dependency hit intermittently.",
                )
            )
    if mx > 0 and p95 > 0 and mx >= p95 * 5:
        findings.append(
            Finding(
                "low",
                "Occasional very slow requests",
                f"The slowest request ({mx:.0f} ms) is far above the p95 ({p95:.0f} ms).",
                "Usually a rare outlier; worth checking if it correlates with a specific endpoint.",
            )
        )

    # ---- concurrency-impact hint ----
    # We don't have per-stage history in the snapshot, but we can flag the shape:
    # high avg vs low p50 would indicate load-driven degradation; here we use a
    # simple heuristic on the latency spread relative to the user count.
    if peak_users and peak_users > 0 and avg > 0 and p95 > 0:
        if p95 >= avg * 3 and peak_users >= 10:
            findings.append(
                Finding(
                    "info",
                    "Latency spreads under load",
                    f"With up to {peak_users} concurrent users, p95 ({p95:.0f} ms) is well above "
                    f"the average ({avg:.0f} ms), suggesting response times spread as load rose.",
                    "Re-run with a higher peak to find where it degrades, or add a soak stage "
                    "to see if it worsens over time.",
                )
            )

    # ---- all-clear ----
    if not findings:
        findings.append(
            Finding(
                "info",
                "No problems detected",
                "No failing endpoints, no unusual latency spread, and no obvious bottleneck.",
                "Consider testing at a higher user count to find the system's limit.",
            )
        )

    findings.sort(key=lambda f: _SEV_ORDER.get(f.severity, 9))
    d.findings = findings

    # headline = the top finding
    top = findings[0]
    if top.severity in ("high", "medium"):
        d.headline = top.title
    elif d.slowest_endpoint:
        d.headline = f"No critical issues; slowest endpoint was '{d.slowest_endpoint}'"
    else:
        d.headline = "No critical issues detected"
    return d


# ---------------------------------------------------------------- server metrics (F1)
CLIENT_RISE = 0.30  # the client's worst minute is at least 30% slower than the start
CPU_FULL_PCT = 85.0
DB_RISE = 0.30


def _client_minutes(timeline: dict | None) -> dict[int, float]:
    """The client's p95 per minute from the run timeline (request-weighted over its buckets)."""
    weighted: dict[int, list[float]] = {}
    for point in (timeline or {}).get("points") or []:
        p95, requests = point.get("p95"), point.get("requests") or 0
        if p95 is None or not requests:
            continue
        sums = weighted.setdefault(int(point.get("t", 0) // 60), [0.0, 0.0])
        sums[0] += p95 * requests
        sums[1] += requests
    return {minute: total / count for minute, (total, count) in weighted.items() if count}


def _server_minutes(metric: dict | None) -> dict[int, float]:
    return {
        item["minute"]: item["value"]
        for item in (metric or {}).get("per_minute") or []
        if item.get("value") is not None
    }


def _early(minutes: dict[int, float]) -> float | None:
    """The mean of the first quarter of the run's minutes (at least the first one)."""
    if not minutes:
        return None
    ordered = sorted(minutes)
    first = ordered[: max(1, len(ordered) // 4)]
    return sum(minutes[m] for m in first) / len(first)


def _number(value: float, unit: str = "") -> str:
    text = f"{value:,.0f}" if abs(value) >= 100 else f"{value:.3g}"
    return text + (f" {unit}" if unit == "ms" else unit if unit == "%" else "")


def server_findings(server: dict | None, timeline: dict | None, load_machine: dict | None = None) -> list[Finding]:
    """Was the server the bottleneck? Compares the client's worst minute with the server's
    numbers for the same minute. Uses only the standard metric names (latency_p95_ms,
    cpu_pct, db_time_ms, error_rate_pct); other queries are shown but not judged."""
    if not server:
        return []
    metrics = {m.get("key"): m for m in server.get("metrics") or []}
    with_data = [m for m in metrics.values() if m.get("per_minute")]
    if not with_data:
        reasons = list(server.get("errors") or []) + [m["error"] for m in metrics.values() if m.get("error")]
        return [
            Finding(
                "info",
                "No server metrics for this run",
                "The monitoring returned no numbers for the run's time."
                + (" " + " ".join(dict.fromkeys(reasons)) if reasons else ""),
                "Check the connection in Integrations → Server metrics with Test connection.",
            )
        ]
    if (load_machine or {}).get("busy"):
        return [
            Finding(
                "info",
                "Server metrics are not conclusive",
                "The load machine was the bottleneck, so the server may not have received the planned load.",
            )
        ]
    findings: list[Finding] = []
    client = _client_minutes(timeline)
    client_early = _early(client)
    if client and client_early:
        worst = max(client, key=client.get)
        rise = client[worst] / client_early - 1
        if rise >= CLIENT_RISE:
            causes, evidence = [], []
            latency = _server_minutes(metrics.get("latency_p95_ms"))
            latency_early = _early(latency)
            server_follows = False
            if latency_early and worst in latency:
                server_rise = latency[worst] / latency_early - 1
                server_follows = server_rise >= rise / 2
                evidence.append(
                    f"server p95 went from {_number(latency_early, 'ms')} to {_number(latency[worst], 'ms')}"
                )
                if server_follows:
                    causes.append("its own response time rose with the client's")
            cpu = metrics.get("cpu_pct")
            cpu_now = _server_minutes(cpu).get(worst)
            cpu_mean = (cpu or {}).get("run_mean")
            if cpu_now is not None or cpu_mean is not None:
                evidence.append(f"CPU was {_number(cpu_now if cpu_now is not None else cpu_mean, '%')}")
                if max(v for v in (cpu_now, cpu_mean) if v is not None) >= CPU_FULL_PCT:
                    causes.append("its CPU was nearly full")
            database = _server_minutes(metrics.get("db_time_ms"))
            database_early = _early(database)
            if database_early and worst in database:
                evidence.append(
                    f"database time went from {_number(database_early, 'ms')} to {_number(database[worst], 'ms')}"
                )
                if database[worst] / database_early - 1 >= DB_RISE:
                    causes.append("its database time rose")
            client_text = (
                f"In minute {worst + 1} the client's p95 was {_number(client[worst], 'ms')}, "
                f"{rise * 100:.0f}% above the start of the run ({_number(client_early, 'ms')})"
            )
            if causes:
                findings.append(
                    Finding(
                        "high",
                        "The server was the bottleneck",
                        f"{client_text}; "
                        + "; ".join(evidence)
                        + ". The server slowed down: "
                        + ", ".join(causes)
                        + ".",
                        "Look at the server's slowest operations and its CPU and database for that minute, "
                        "then retest at the same load.",
                    )
                )
            elif latency_early and worst in latency:
                findings.append(
                    Finding(
                        "medium",
                        "The delay is outside the measured service",
                        f"{client_text}, while " + "; ".join(evidence) + ".",
                        "Check what sits between the load and the service: network, load balancer, gateway, "
                        "or a service the monitoring does not cover.",
                    )
                )
    errors = metrics.get("error_rate_pct")
    if errors and errors.get("run_peak") is not None:
        before = errors.get("baseline_mean") or 0.0
        if errors["run_peak"] >= max(1.0, before * 2):
            findings.append(
                Finding(
                    "medium",
                    "The server's own error rate rose",
                    f"The server reported up to {_number(errors['run_peak'], '%')} errors during the run, "
                    f"against {_number(before, '%')} before it.",
                    "Check the server's error logs for that time.",
                )
            )
    if server.get("pending"):
        findings.append(
            Finding(
                "info",
                "Server metrics may be incomplete",
                "The monitoring had not yet reported the run's last minute. Monitoring data often arrives "
                "a few minutes late.",
                "Refresh the server metrics in a few minutes.",
            )
        )
    return findings


# ---------------------------------------------------------------- load regions (F3)
REGION_MIN_REQUESTS = 100
REGION_SLOW_FACTOR = 1.5
REGION_SLOW_MS = 100
REGION_ERROR_RATE = 0.01
REGION_ERROR_FACTOR = 3
REGION_START_SPREAD_S = 30
REGION_CAUSE = "This can be the network or the load machine in that region, not the site."


def _median(values: list[float]) -> float:
    ordered = sorted(values)
    middle = len(ordered) // 2
    return ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2


def region_findings(snapshot: dict) -> list[Finding]:
    """A region clearly slower or failing more than the others, and regions that did not start together."""
    findings: list[Finding] = []
    regions = [r for r in snapshot.get("per_region") or [] if (r.get("requests") or 0) >= REGION_MIN_REQUESTS]
    for region in regions:
        others = [r for r in regions if r is not region]
        if not others:
            break
        p95, other_p95 = region.get("p95_ms"), [r["p95_ms"] for r in others if r.get("p95_ms") is not None]
        if p95 is not None and other_p95:
            typical = _median(other_p95)
            if p95 >= typical * REGION_SLOW_FACTOR and p95 - typical >= REGION_SLOW_MS:
                findings.append(
                    Finding(
                        "medium",
                        f"Slower from {region['name']}",
                        f"p95 from {region['name']} was {p95:.0f} ms, against {typical:.0f} ms from the other regions.",
                        REGION_CAUSE + " Compare with a run from a nearby region before blaming the site.",
                    )
                )
        rate = region.get("error_rate") or 0
        other_rate = max((r.get("error_rate") or 0) for r in others)
        if rate >= REGION_ERROR_RATE and rate >= other_rate * REGION_ERROR_FACTOR:
            findings.append(
                Finding(
                    "medium",
                    f"More errors from {region['name']}",
                    f"{rate:.1%} of requests from {region['name']} failed, against at most {other_rate:.1%} elsewhere.",
                    REGION_CAUSE + " Check that the site allows that region's runner addresses.",
                )
            )
    spread = snapshot.get("start_spread_s")
    if spread is not None and spread > REGION_START_SPREAD_S:
        findings.append(
            Finding(
                "low",
                "Regions did not start together",
                f"The first and last machines started {spread:.0f} s apart, so the regions overlapped for less "
                "of the test than planned.",
                "Runners waiting in a queue cause this. Make sure each region has a free runner before the run.",
            )
        )
    return findings
