# ruff: noqa: E501
"""Render a finished run into a self-contained HTML report for stakeholders.

Pure templating over the deterministic verdict + metrics + the narrative. The
result is a single HTML file that opens in any browser and can be emailed.
"""

from __future__ import annotations

import html
import re
from datetime import datetime, timezone
from math import isfinite
from urllib.parse import urlsplit

from perfagent.analyzer.branding import ReportBranding, logo_data_url
from perfagent.analyzer.branding import accent as brand_accent
from perfagent.analyzer.capacity import capacity_html
from perfagent.analyzer.narrator import Narrative
from perfagent.analyzer.report_evidence import report_evidence
from perfagent.analyzer.run_charts import CSS as RUN_CHART_CSS
from perfagent.analyzer.run_charts import run_charts_html
from perfagent.analyzer.trace import trace_html
from perfagent.analyzer.verdict import format_threshold_value, threshold_label


def _badge(passed) -> str:
    if passed is True:
        return '<span class="badge pass">PASS</span>'
    if passed is False:
        return '<span class="badge fail">FAIL</span>'
    return '<span class="badge na">INCONCLUSIVE</span>'


def _timeline_charts(
    samples: list[dict], phases: list[dict], dropped: dict | None = None, baseline_samples: list[dict] | None = None
) -> str:
    def finite(value):
        return type(value) in (int, float) and isfinite(value) and value >= 0

    recorded = [sample for sample in samples if finite(sample.get("t"))]
    baseline = [sample for sample in baseline_samples or [] if finite(sample.get("t"))]
    if not recorded and not baseline:
        return ""
    end = max(sample["t"] for sample in recorded + baseline)
    duration = end or 1
    boundaries = "".join(
        f'<i class="phase-line" style="left:{phase["end_s"] / duration * 100:.4f}%"></i>'
        for phase in phases
        if finite(phase.get("end_s")) and 0 < phase["end_s"] < end
    )
    if dropped:
        position = dropped["elapsed_s"] / duration * 100
        boundaries += f'<i class="phase-line drop-line" style="left:{position:.4f}%"></i>'
    charts = []
    for label, key in (("Throughput (requests/s)", "rps"), ("p95 latency (ms)", "p95"), ("Error rate (%)", "err")):
        points = [(sample["t"], sample[key]) for sample in recorded if finite(sample.get(key))]
        reference = [(sample["t"], sample[key]) for sample in baseline if finite(sample.get(key))]
        if not points and not reference:
            charts.append(f"<figure><figcaption>{label}</figcaption><p>No measurements recorded.</p></figure>")
            continue
        maximum = max(value for _, value in points + reference) or 1
        dots = "".join(
            f'<i style="left:{time / duration * 100:.4f}%;bottom:{value / maximum * 100:.4f}%"></i>'
            for time, value in points
        )
        dots += "".join(
            f'<i class="reference-point" style="left:{time / duration * 100:.4f}%;bottom:{value / maximum * 100:.4f}%"></i>'
            for time, value in reference
        )
        charts.append(
            f'<figure><figcaption>{label}</figcaption><div class="chart-scale" aria-hidden="true">'
            f'{maximum:.4g}<div class="timeline-chart">{boundaries}{dots}</div>'
            f"<span>0 seconds</span><span>{end:.4g} seconds</span></div></figure>"
        )
    return '<div class="timeline-charts">' + "".join(charts) + "</div>"


def _server_chart(server_metrics: dict | None, timeline: dict | None) -> str:
    """Client p95 beside server p95 (ms, left scale) and CPU (%, right scale), minute by minute."""
    from perfagent.analyzer.diagnostics import _client_minutes, _server_minutes

    metrics = {m.get("key"): m for m in (server_metrics or {}).get("metrics") or []}
    client = _client_minutes(timeline)
    server = _server_minutes(metrics.get("latency_p95_ms"))
    cpu = _server_minutes(metrics.get("cpu_pct"))
    if not (server or cpu):
        return ""
    minutes = sorted(set(client) | set(server) | set(cpu))
    first, last = minutes[0], max(minutes[-1], minutes[0] + 1)
    width, height, left, right, top, bottom = 640, 180, 48, 40, 10, 24
    ms_top = max([*client.values(), *server.values(), 1.0]) * 1.1

    def x(minute: int) -> float:
        return left + (minute - first) / (last - first) * (width - left - right)

    def line(values: dict[int, float], scale: float, colour: str, dash: str = "") -> str:
        points = " ".join(
            f"{x(m):.1f},{top + (1 - v / scale) * (height - top - bottom):.1f}" for m, v in sorted(values.items())
        )
        extra = f' stroke-dasharray="{dash}"' if dash else ""
        return f'<polyline fill="none" stroke="{colour}" stroke-width="2"{extra} points="{points}"/>' if points else ""

    lines = line(client, ms_top, "#5545bb") + line(server, ms_top, "#0f6e56") + line(cpu, 100.0, "#a35f12", "5 4")
    axis = (
        f'<line x1="{left}" y1="{height - bottom}" x2="{width - right}" y2="{height - bottom}" stroke="#777"/>'
        f'<text x="{left - 6}" y="{top + 8}" text-anchor="end">{ms_top:.4g} ms</text>'
        f'<text x="{left - 6}" y="{height - bottom}" text-anchor="end">0</text>'
        + (f'<text x="{width - right + 6}" y="{top + 8}">100%</text>' if cpu else "")
        + f'<text x="{left}" y="{height - 6}">minute {first + 1}</text>'
        f'<text x="{width - right}" y="{height - 6}" text-anchor="end">minute {last + 1}</text>'
    )
    keys = [("#5545bb", "", "Client p95")] if client else []
    keys += [("#0f6e56", "", "Server p95")] if server else []
    keys += [("#a35f12", "dashed", "CPU (right scale)")] if cpu else []
    legend = "".join(
        f'<span class="server-key {style}" style="border-color:{colour}">{label}</span>'
        for colour, style, label in keys
    )
    summary = "Client and server response times by minute" + (", with the server's CPU" if cpu else "") + "."
    return (
        f'<figure class="server-chart"><figcaption>{summary}</figcaption>'
        f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{summary}" font-size="11" fill="#54606e">'
        f"{axis}{lines}</svg><div>{legend}</div></figure>"
    )


def _release_section(decision: dict | None) -> str:
    if not decision:
        return ""
    escape = html.escape

    def number(value, unit):
        return f"{value:.6g} {escape(unit)}" if value is not None else "Unavailable"

    label = {"ready": "Ready", "blocked": "Blocked", "needs_evidence": "Needs evidence"}[decision["status"]]
    rules = "".join(
        f"<tr><th scope='row'>{escape(rule['name'])}</th><td>{number(rule['actual'], rule['unit'])}</td>"
        f"<td>{escape(rule['op'])} {number(rule['limit'], rule['unit'])}</td>"
        f"<td>{'Met' if rule['passed'] is True else 'Breached' if rule['passed'] is False else 'Unavailable'}</td></tr>"
        for rule in decision.get("rules", [])
    )
    table = (
        "<div class='table-scroll'><table aria-label='Release budget results'><thead><tr>"
        "<th scope='col'>Budget</th><th scope='col'>Measured</th><th scope='col'>Limit</th>"
        "<th scope='col'>Result</th></tr></thead><tbody>" + rules + "</tbody></table></div>"
        if rules
        else ""
    )
    scope = ""
    if decision.get("baseline_id"):
        baseline = decision.get("baseline_release") or decision["baseline_id"][:8]
        candidate = decision.get("candidate_release") or decision["candidate_id"][:8]
        scope = f"<p>Environment {escape(decision['environment'] or 'Unlabeled')} · Baseline {escape(baseline)}"
        if decision["candidate_id"] != decision["baseline_id"]:
            scope += f" · Candidate {escape(candidate)}"
        scope += f" · Baseline run {escape(decision['baseline_id'])}</p>"
    comparison = decision.get("comparison") or {}
    endpoints = "".join(
        f"<tr><th scope='row'>{escape(item['name'])}</th><td>{number(item['baseline_ms'], 'ms')}</td>"
        f"<td>{number(item['candidate_ms'], 'ms')}</td>"
        f"<td>{number(item['candidate_ms'] - item['baseline_ms'], 'ms')}</td></tr>"
        for item in comparison.get("endpoints", [])
    )
    endpoint_table = (
        "<div class='table-scroll'><table aria-label='Endpoint p95 changes'><thead><tr>"
        "<th scope='col'>Endpoint</th><th scope='col'>Baseline p95</th><th scope='col'>Candidate p95</th>"
        "<th scope='col'>Change</th></tr></thead><tbody>" + endpoints + "</tbody></table></div>"
        if endpoints
        else ""
    )
    load = ""
    if decision.get("candidate_rps") is not None:
        load = f"<p>Average load {number(decision['candidate_rps'], 'req/s')}"
        if decision.get("target_rps") is not None:
            load += f" · Planned {number(decision['target_rps'], 'req/s')}"
        load += "</p>"
    overlay = _timeline_charts(
        comparison.get("candidate", []), comparison.get("phases", []), baseline_samples=comparison.get("baseline")
    )
    if overlay:
        overlay = (
            "<h3>Baseline versus candidate</h3>"
            "<p>Gray squares mark the approved baseline. Purple circles mark the candidate.</p>" + overlay
        )
    summary = f"<p>{escape(decision['summary'])}</p>" if decision.get("summary") else ""
    return (
        f"<section class='release-readiness'><h2>Release readiness · {label}</h2>"
        f"<p class='release-headline'>{escape(decision['reason'])}</p>{summary}{scope}{load}{table}{overlay}{endpoint_table}</section>"
    )


def _brand_parts(branding: ReportBranding | None) -> tuple[str, str, str, str]:
    """Header bar, CSS, footer line and image policy for a branded report; all empty without branding."""
    if branding is None or branding.is_empty():
        return "", "", "", ""
    esc = html.escape
    colour = brand_accent(branding)
    logo = logo_data_url(branding)
    names = [f"<strong>{esc(branding.company_name)}</strong>" if branding.company_name else ""]
    if branding.client_name:
        names.append(f"<span>Prepared for {esc(branding.client_name)}</span>")
    if branding.prepared_by:
        names.append(f"<span>Prepared by {esc(branding.prepared_by)}</span>")
    head = (
        '<header class="brand">'
        + (f"<img src='{logo}' alt='{esc(branding.company_name or 'Logo')}'/>" if logo else "")
        + f"<div>{''.join(names)}</div></header>\n"
    )
    css = (
        f"\n  .brand {{ display:flex; align-items:center; gap:14px; padding-bottom:12px; border-bottom:3px solid {colour}; }}"
        "\n  .brand img { max-height:48px; max-width:180px; }"
        "\n  .brand div { display:flex; flex-direction:column; font-size:13px; color:#4b4a45; }"
        "\n  .brand strong { font-size:16px; color:#1f2421; }"
        f"\n  th {{ background:{colour}; }} h2 {{ color:{colour}; }}"
    )
    footer = f"\n<footer>{esc(branding.footer)}</footer>" if branding.footer else ""
    return head, css, footer, " img-src data:;" if logo else ""


def render_report_html(
    *,
    target: str,
    tool: str,
    snapshot: dict,
    verdict: dict,
    narrative: Narrative,
    plan_id: str = "",
    run_id: str = "",
    execution: dict | None = None,
    status: str | None = None,
    samples: list[dict] | None = None,
    logs: list[str] | None = None,
    release_readiness: dict | None = None,
    server_metrics: dict | None = None,
    branding: ReportBranding | None = None,
) -> str:
    release_explanation = (release_readiness or {}).get("explanation")
    report_summary = release_explanation or narrative.summary
    if (execution or {}).get("source") == "ci_summary" and release_explanation:
        report_summary += " " + narrative.summary
    lat = snapshot.get("latency", {})
    execution = execution or {}
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    esc = html.escape
    evidence = report_evidence(
        {
            "execution": execution,
            "snapshot": snapshot,
            "verdict": verdict,
            "status": status,
            "logs": logs,
            "samples": samples,
            "release_readiness": release_readiness,
        }
    )
    threshold_count = evidence["total_thresholds"]
    threshold_note = (
        "Thresholds not judged: the run did not finish."
        if threshold_count and not evidence["pass_rules_judged"]
        else f"{evidence['passed_count']} of {threshold_count} thresholds passed"
        if threshold_count
        else "No threshold outcomes were recorded."
    )
    partial_note = "<p>The run ended early. Measurements are partial.</p>" if evidence["partial"] else ""

    def measurement(value: float | None) -> str:
        return f"{value:.4g}" if value is not None else "Unavailable"

    def with_unit(metric: dict) -> str:
        unit = metric.get("unit") or ""
        return esc(metric["name"]) + (f" ({esc(unit)})" if unit else "")

    service_rows = "".join(
        f'<tr><th scope="row">{with_unit(metric)}</th>'
        f"<td>{measurement(metric.get('baseline_mean'))}</td>"
        f"<td>{measurement(metric.get('run_mean'))}</td>"
        f"<td>{measurement(metric.get('run_peak'))}</td></tr>"
        for metric in (server_metrics or {}).get("metrics", [])
    )
    baseline_minutes = round((server_metrics or {}).get("baseline_seconds", 120) / 60)
    service_section = (
        "<h2>Service metrics</h2><table><thead><tr><th>Metric</th>"
        f"<th>Before run ({baseline_minutes} min)</th><th>During run</th><th>Peak</th></tr></thead>"
        f"<tbody>{service_rows}</tbody></table>" + _server_chart(server_metrics, snapshot.get("timeline"))
        if service_rows
        else ""
    )
    checks_rows = "".join(
        f"<tr><td>{esc(threshold_label(c) if c.get('step') or c.get('journey') else c['metric'])}</td><td>{esc(c['op'])} "
        f"{esc(format_threshold_value(c['metric'], c['target']))}</td>"
        f"<td>{esc(format_threshold_value(c['metric'], c['actual']))}</td>"
        f"<td>{_badge(c['passed'])}</td></tr>"
        for c in evidence["thresholds"]
    )

    def cell(value) -> str:
        return esc(str(value)) if value is not None else "Unavailable"

    def rate(value) -> str:
        return f"{value * 100:.2f}%" if value is not None else "Unavailable"

    def latency(value) -> str:
        return f"{value} ms" if value is not None else "Unavailable"

    def delivery_value(value, unit: str) -> str:
        return f"{value:.4f}".rstrip("0").rstrip(".") + f" {unit}" if value is not None else "Unavailable"

    delivery_section = ""
    delivery = evidence["traffic_delivery"]
    if delivery:
        delivery_rows = "".join(
            f'<tr><th scope="row">{esc(rate["label"])}</th>'
            + "".join(
                f"<td>{delivery_value(rate[key], rate['unit'])}</td>" for key in ("target", "achieved", "shortfall")
            )
            + "</tr>"
            for rate in delivery["rates"]
        )
        delivery_table = (
            "<table><thead><tr><th>Traffic</th><th>Planned</th><th>Achieved</th>"
            f"<th>Shortfall</th></tr></thead><tbody>{delivery_rows}</tbody></table>"
            if delivery_rows
            else ""
        )
        context = (
            "Partial run averages. The full workload was not completed."
            if evidence["partial"]
            else "Measured averages across the run."
        )
        if not evidence["partial"] and any(
            rate["label"] == "Steady-state HTTP request rate" for rate in delivery["rates"]
        ):
            context = "Steady-state HTTP throughput is measured during the hold."
        details = " · ".join(
            f"{label} {delivery_value(delivery[key], unit)}"
            for label, key, unit in (
                ("Observed peak", "observed_vus", "VUs"),
                ("Planned", "planned_vus", "VUs"),
                ("Run p95", "p95_ms", "ms"),
                ("Dropped iterations", "dropped_iterations", "iterations"),
            )
            if delivery[key] is not None
        )
        first = delivery["first_drop"]
        sample_note = "First drop timing unavailable." if delivery["dropped_iterations"] and not first else ""
        if first:
            sample_note = " · ".join(
                filter(
                    None,
                    (
                        f'<a href="#run-timeline">First recorded drop at {delivery_value(first["elapsed_s"], "s")}</a>',
                        esc(first["phase"]) if first["phase"] else "",
                        delivery_value(first["active_vus"], "active VUs") if first["active_vus"] is not None else "",
                        delivery_value(first["rps"], "req/s") + " so far" if first["rps"] is not None else "",
                        "p95 " + delivery_value(first["p95_ms"], "ms") + " so far"
                        if first["p95_ms"] is not None
                        else "",
                    ),
                )
            )

        def window_evidence(consistency, heading):
            section = heading
            if consistency["covered"]:
                window_rows = "".join(
                    f"<tr><td>{w['start']}–{w['end']} s</td><td>{delivery_value(w['rate'], 'req/s')}</td></tr>"
                    for w in consistency["windows"]
                )
                section += (
                    f"<p>{consistency['met']} of {consistency['duration']} s in windows meeting "
                    f"{consistency['target']} req/s. Measured coverage {consistency['covered']} s. "
                    f"Longest observed shortfall {consistency['longest']} s.</p>"
                    "<details><summary>Inspect steady-state windows</summary><table><thead>"
                    "<tr><th>Time into hold</th><th>Average rate</th></tr></thead>"
                    f"<tbody>{window_rows}</tbody></table></details>"
                )
            else:
                section += "<p>Insufficient evidence. This run has no measured steady-state windows.</p>"
            return section

        consistency = delivery.get("consistency")
        window_section = window_evidence(consistency, "<h3>Was the target sustained?</h3>") if consistency else ""
        if delivery.get("journeys"):
            window_section += (
                "<details><summary>Traffic delivery by journey</summary>"
                + "".join(window_evidence(row, f"<h4>{esc(row['journey'])}</h4>") for row in delivery["journeys"])
                + "</details>"
            )
        delivery_section = (
            f'<h2 id="traffic-delivery">Traffic delivery</h2><p>{context}</p>{delivery_table}{window_section}'
            + (f"<p>{details}</p>" if details else "")
            + (f"<p>{sample_note}</p>" if sample_note else "")
        )

    if delivery and delivery.get("objective"):
        delivery_section = f"<p><strong>{esc(delivery['objective'])}</strong></p>" + delivery_section
    failures = evidence["failure_groups"]
    if failures or (snapshot.get("error_rate") or 0) > 0:
        delivery_section += "<h2>Investigate failures</h2>"
        if failures:
            delivery_section += (
                "<p>One request can trigger multiple signals. Percentages use requests to the affected endpoint.</p>"
                "<table><thead><tr><th>Endpoint</th><th>Signal</th><th>Phase</th>"
                "<th>Count</th><th>Measure</th><th>Request example</th></tr></thead><tbody>"
            )
            for row in failures:
                cells = (row["endpoint"], row["signal"], row["phase"] or "Unavailable", row["count"], row["share"])
                example = row.get("example_ms")
                detail = (
                    (
                        "<details><summary>View example</summary><p>One observed request took "
                        f"{example} ms.</p></details>"
                    )
                    if example is not None
                    else "Unavailable"
                )
                if log := row.get("log_example"):
                    detail += f"<p>Run log line {log['line']} · {esc(log['detail'])}</p>"
                delivery_section += (
                    "<tr>" + "".join(f"<td>{esc(str(value))}</td>" for value in cells) + f"<td>{detail}</td></tr>"
                )
            delivery_section += "</tbody></table>"
        else:
            delivery_section += "<p>This run recorded errors. Endpoint-level failure details are unavailable.</p>"
    if evidence["http_statuses"]:
        delivery_section += (
            "<h3>HTTP outcomes</h3><ul>"
            + "".join(
                f"<li>HTTP {row['status']} · {row['count']} requests ({row['percent']}% of all requests)</li>"
                for row in evidence["http_statuses"]
            )
            + "</ul>"
        )

    if evidence["requirements"]:
        requirement_rows = "".join(
            "<tr>"
            + "".join(
                f"<td>{esc(str(row.get(key, '')))}</td>"
                for key in ("scope", "requirement", "limit", "measured", "result")
            )
            + "</tr>"
            for row in evidence["requirements"]
        )
        delivery_section = (
            "<h2>Approved requirements</h2><table><thead><tr><th>Scope</th><th>Requirement</th>"
            "<th>Limit</th><th>Measured</th><th>Outcome</th></tr></thead><tbody>"
            + requirement_rows
            + "</tbody></table>"
            + delivery_section
        )
    delivery_section += capacity_html(evidence["capacity"], evidence["throttling"])
    criteria_section = ""
    if evidence.get("success_criteria"):
        tone = {"Met": "pass", "Not met": "fail"}
        cards = "".join(
            f'<li class="req-card {tone.get(row["result"], "na")}"><span class="badge {tone.get(row["result"], "na")}">'
            f"{esc(row['result'])}</span><strong>{esc(row['text'])}</strong>"
            + (
                "<ul>"
                + "".join(
                    f"<li>{esc(item['description'])} · {esc(item['measured'])} · {esc(item['result'])}</li>"
                    for item in row["evidence"]
                )
                + "</ul>"
                if row["evidence"]
                else "<p>No linked check, pass rule or rate.</p>"
            )
            + "</li>"
            for row in evidence["success_criteria"]
        )
        criteria_section = (
            '<section class="scorecard" aria-labelledby="release-requirements"><h2 id="release-requirements">Release requirements</h2>'
            f"<p>{esc(evidence['success_criteria_summary'])}. Each statement from the test description "
            "is judged only by the checks, pass rules and rate linked to it at approval.</p>"
            f'<ul class="req-cards">{cards}</ul></section>'
        )

    def rows(records, keys):
        return "".join(
            "<tr>" + "".join(f"<td>{cell(record.get(key))}</td>" for key in keys) + "</tr>" for record in records
        )

    throughput = cell(evidence["metrics"]["rps"])
    planned_rate = execution.get("planned_iteration_rate")
    rate_note = ""
    if not execution.get("script_edited") and planned_rate is not None:
        rate_note = f"<p>Planned journey starts/s {cell(round(planned_rate, 4))}"
        if execution.get("requests_per_iteration"):
            rate_note += f" · HTTP requests per journey {cell(execution['requests_per_iteration'])}"
        rate_note += "</p>"

    ep_rows = "".join(
        f"<tr><td>{cell(e.get('name'))}</td><td>{cell(e.get('requests'))}</td><td>{cell(e.get('failed'))}</td>"
        f"<td>{latency(e.get('avg_ms'))}</td><td>{latency(e.get('p95_ms'))}</td><td>{cell(e.get('checks_failed'))}</td>"
        f"<td>{cell(', '.join(f'{code}: {count}' for code, count in sorted((e.get('status_codes') or {}).items())) or None)}</td></tr>"
        for e in snapshot.get("per_endpoint", [])
    )

    def cls(value) -> str:
        return f"{value:.3f}" if value is not None else "Unavailable"

    page_rows = "".join(
        f"<tr><td>{cell(p.get('name') or p.get('page'))}</td><td>{cell(p.get('visits'))}</td>"
        f"<td>{latency(p.get('lcp_p75_ms'))}</td><td>{latency(p.get('fcp_p75_ms'))}</td>"
        f"<td>{latency(p.get('ttfb_p75_ms'))}</td><td>{cls(p.get('cls_p75'))}</td><td>{cell(p.get('failed'))}</td></tr>"
        for p in snapshot.get("per_page") or []
    )
    page_section = (
        '<h2 id="page-speed">Page speed</h2>'
        "<p>Pages opened in a real browser while the load ran (75th percentile of the visits).</p>"
        "<table><thead><tr><th>Page</th><th>Visits</th><th>LCP p75</th><th>FCP p75</th><th>TTFB p75</th>"
        f"<th>CLS p75</th><th>Failed visits</th></tr></thead><tbody>{page_rows}</tbody></table>"
        if page_rows
        else ""
    )
    flow_rows = ""
    for flow in snapshot.get("per_flow") or []:
        runs = flow.get("runs") or 0
        failed = f"{cell(flow.get('failed'))} of {cell(runs)}" if runs else "Unavailable"
        flow_rows += (
            f'<tr class="flow"><th scope="row">{cell(flow.get("name") or flow.get("journey"))}</th>'
            f"<td>{failed}</td><td>{latency(flow.get('p75_ms'))}</td><td>{latency(flow.get('p95_ms'))}</td>"
            f"<td>{latency(flow.get('lcp_p75_ms'))}</td></tr>"
        )
        flow_rows += "".join(
            f'<tr class="flow-step"><td>&nbsp;&nbsp;{cell(step.get("name") or step.get("step"))}</td>'
            f"<td>{cell(step.get('count'))} done</td><td>{latency(step.get('p75_ms'))}</td>"
            f"<td>{latency(step.get('p95_ms'))}</td><td></td></tr>"
            for step in flow.get("steps") or []
        )
    flow_section = (
        '<h2 id="browser-journeys">Browser journeys</h2>'
        "<p>Journeys walked in a real browser while the load ran. Journey time leaves out the pauses between "
        "steps; a step that failed is not timed.</p>"
        "<table><thead><tr><th>Journey and steps</th><th>Failed</th><th>p75</th><th>p95</th><th>LCP p75</th>"
        f"</tr></thead><tbody>{flow_rows}</tbody></table>"
        if flow_rows
        else ""
    )
    region_rows = "".join(
        f"<tr><th scope='row'>{cell(r.get('name'))}</th><td>{cell(r.get('parts'))}</td>"
        f"<td>{rate(r.get('share'))}</td><td>{cell(r.get('requests'))}</td><td>{rate(r.get('error_rate'))}</td>"
        f"<td>{latency(r.get('p50_ms'))}</td><td>{latency(r.get('p95_ms'))}</td><td>{latency(r.get('p99_ms'))}</td>"
        f"<td>{'Missing ' + str(r.get('missing_parts')) + ' machine(s)' if r.get('missing_parts') else ''}</td></tr>"
        for r in snapshot.get("per_region") or []
    )
    spread = snapshot.get("start_spread_s")
    spread_note = (
        f"<p><strong>Regions did not start together</strong>: the first and last machines started {spread:.0f} s apart.</p>"
        if isinstance(spread, (int, float)) and spread > 30
        else ""
    )
    region_section = (
        '<h2 id="regions">By region</h2>'
        "<p>Load came from several regions at once. Share is the part of all requests each region sent.</p>"
        "<table><thead><tr><th>Region</th><th>Machines</th><th>Share</th><th>Requests</th><th>Error rate</th>"
        f"<th>p50</th><th>p95</th><th>p99</th><th>Notes</th></tr></thead><tbody>{region_rows}</tbody></table>{spread_note}"
        if region_rows
        else f"<p>Load came from {cell(snapshot['load_region'])}.</p>"
        if snapshot.get("load_region")
        else ""
    )
    ws_rows = "".join(
        f"<tr><td>{cell(w.get('step'))}</td><td>{cell(w.get('sessions'))}</td><td>{rate(w.get('error_rate'))}</td>"
        f"<td>{latency(w.get('connect_p95_ms'))}</td><td>{latency(w.get('connect_p99_ms'))}</td>"
        f"<td>{latency(w.get('reply_p95_ms'))}</td><td>{cell(w.get('msgs_sent'))}</td><td>{cell(w.get('msgs_received'))}</td></tr>"
        for w in snapshot.get("per_websocket") or []
    )
    ws_section = (
        '<h2 id="websocket">WebSocket sessions</h2>'
        "<p>Each session counts once in the error rate, beside the HTTP requests.</p>"
        "<table><thead><tr><th>Step</th><th>Sessions</th><th>Failed</th><th>Connect p95</th><th>Connect p99</th>"
        f"<th>Reply p95</th><th>Messages sent</th><th>Messages received</th></tr></thead><tbody>{ws_rows}</tbody></table>"
        if ws_rows
        else ""
    )
    grpc_rows = "".join(
        f"<tr><td>{cell(g.get('step'))}</td><td>{cell(g.get('calls'))}</td><td>{rate(g.get('error_rate'))}</td>"
        f"<td>{latency(g.get('p50_ms'))}</td><td>{latency(g.get('p95_ms'))}</td><td>{latency(g.get('p99_ms'))}</td></tr>"
        for g in snapshot.get("per_grpc") or []
    )
    grpc_section = (
        '<h2 id="grpc">gRPC calls</h2>'
        "<p>Each call counts once in the error rate, beside the HTTP requests.</p>"
        "<table><thead><tr><th>Step</th><th>Calls</th><th>Failed</th><th>p50</th><th>p95</th><th>p99</th>"
        f"</tr></thead><tbody>{grpc_rows}</tbody></table>"
        if grpc_rows
        else ""
    )
    journey_rows = rows(
        snapshot.get("per_journey", []),
        ("name", "requests", "failed", "iterations", "dropped_iterations", "checks_failed"),
    )
    response_checks = rows(snapshot.get("checks", []), ("name", "passed", "failed"))
    sample_rows = rows(samples or [], ("t", "rps", "p95", "err", "dropped_iterations"))
    dropped = evidence["first_dropped_sample"]
    drop_note = (
        f"First recorded dropped iterations at {dropped['elapsed_s']} s ({dropped['count']} cumulative)."
        if dropped
        else "Timing is unavailable for the dropped iterations recorded in this run."
        if snapshot.get("dropped_iterations")
        else ""
    )
    phases = execution.get("planned_phases") or []
    phase_note = " · ".join(
        f"{cell(phase.get('label'))} {cell(phase.get('start_s'))}–{cell(phase.get('end_s'))} s" for phase in phases
    )
    timeline_charts = _timeline_charts(samples or [], phases, dropped)
    timing_rows = rows(
        (
            {"endpoint": endpoint.get("name"), "phase": name.replace("_", " "), **values}
            for endpoint in snapshot.get("per_endpoint", [])
            for name, values in (endpoint.get("timing_phases") or {}).items()
        ),
        ("endpoint", "phase", "avg_ms", "p95_ms"),
    )
    metadata = " &nbsp;|&nbsp; ".join(
        f"{label} {cell(execution[key])}"
        for key, label in (
            ("test_name", "Test"),
            ("environment", "Environment"),
            ("release_label", "Release"),
            ("mode", "Mode"),
        )
        if execution.get(key)
    )
    execution_source = ""
    if execution.get("source") == "ci_summary":
        runner = "External CI"
        try:
            pipeline = urlsplit(execution.get("pipeline_url") or "")
            if pipeline.hostname == "github.com" and re.search(r"/actions/runs/\d+", pipeline.path):
                runner = "GitHub Actions"
        except ValueError:
            pass
        imported = esc(execution.get("imported_tool") or "k6")
        what = "k6 summary" if imported == "k6" else f"{imported} result"
        execution_source = f"<p><strong>Run on {runner}</strong> · {what} imported</p>"
    obs = "".join(f"<li>{esc(o)}</li>" for o in narrative.observations)
    recs = "".join(f"<li>{esc(r)}</li>" for r in narrative.recommendations)
    recs_block = f"<h2>Recommendations</h2><ul>{recs}</ul>" if recs else ""

    follow = evidence.get("failure_follow_up")
    follow_html = (
        "<section><h3>Investigate first</h3><p>"
        + f"{esc(follow['endpoint'])} · {esc(follow['signal'])} × {esc(str(follow['count']))}</p>"
        + f"<p>{esc(follow['action'])}</p></section>"
        if follow
        else ""
    )
    brand_head, brand_css, brand_footer, image_policy = _brand_parts(branding)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline';{image_policy} base-uri 'none'; form-action 'none'"/>
<title>Performance Test Report</title>
<style>
  body {{ font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
          color:#1f2421; max-width:820px; margin:32px auto; padding:0 20px; line-height:1.55; }}
  h1 {{ font-size:34px; letter-spacing:-.035em; margin-bottom:4px; }}
  h2 {{ font-size:16px; color:#0a4f3e; margin-top:28px; border-bottom:1px solid #e2e0d8; padding-bottom:4px; }}
  .meta {{ color:#6b6a64; font-size:13px; }}
  .headline {{ font-size:17px; margin:16px 0; padding:14px 16px; border-radius:8px;
               background:#f1efe8; border-left:5px solid #0f6e56; }}
  .badge {{ display:inline-block; padding:2px 10px; border-radius:999px; font-size:12px; font-weight:600; }}
  .badge.pass {{ background:#e1f5ee; color:#0a4f3e; }}
  .badge.fail {{ background:#faeaea; color:#a32d2d; }}
  .badge.na {{ background:#f1efe8; color:#6b6a64; }}
  table {{ width:100%; border-collapse:collapse; font-size:13px; margin-top:8px; }}
  th, td {{ text-align:left; padding:7px 10px; border-bottom:1px solid #e9e7df; }}
  th {{ background:#0f6e56; color:#fff; font-weight:500; }}
  .table-scroll {{ overflow-x:auto; }}
  .release-readiness {{ padding:16px; margin-block:16px; border:1px solid #dce2eb; border-radius:14px; background:#f4f6fc; }}
  .release-readiness h2 {{ margin-top:0; }}
  .trace {{ margin:20px 0; }} .trace svg {{ width:100%; max-width:720px; height:auto; display:block; }}
  .trace-title {{ font-weight:600; margin-bottom:6px; }} .trace-summary {{ color:#54606e; margin:6px 0 0; }}
  .release-headline {{ font-size:1.55rem; line-height:1.22; letter-spacing:-.03em; font-weight:680; }}
  .grid {{ display:flex; gap:28px; flex-wrap:wrap; margin:12px 0; }}
  .kpi .v {{ font-size:22px; font-weight:700; color:#0a4f3e; }}
  .kpi .l {{ font-size:12px; color:#6b6a64; }}
  ul {{ margin:8px 0; }}
  .server-chart {{ margin:12px 0 0; }} .server-chart svg {{ width:100%; height:auto; display:block; }}
  .server-chart figcaption {{ font-weight:650; font-size:13px; }}
  .server-key {{ display:inline-block; margin-right:14px; font-size:12px; padding-left:22px; position:relative; }}
  .server-key::before {{ content:""; position:absolute; left:0; top:50%; width:16px; border-top:2px solid; border-color:inherit; }}
  .server-key.dashed::before {{ border-top-style:dashed; }}
  .timeline-charts {{ display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:12px; }}
  .timeline-charts figure {{ margin:0; padding:12px; border:1px solid #e2e0d8; break-inside:avoid; }}
  .timeline-charts figcaption {{ font-weight:650; font-size:13px; }}
  .chart-scale {{ font-size:11px; }}
  .chart-scale span:last-child {{ float:right; }}
  .timeline-chart {{ position:relative; height:80px; margin:4px 3px; border-bottom:1px solid #777; }}
  .timeline-chart i {{ position:absolute; width:4px; height:4px; color:#5545bb; background:currentColor; border-radius:50%; transform:translate(-50%,50%); }}
  .timeline-chart .reference-point {{ color:#566174; border-radius:0; }}
  .timeline-chart .phase-line {{ top:0; bottom:0; height:auto; width:0; border-left:1px dashed #777; border-radius:0; transform:none; }}
  .timeline-chart .drop-line {{ border-left:2px solid #a32d2d; }}
  @media (max-width:540px) {{ .timeline-charts {{ grid-template-columns:1fr; }} }}
  .question {{ margin:18px 0 -12px; font-size:13px; font-weight:650; color:#3d3b8e; text-transform:none; }}
  .req-cards {{ list-style:none; padding:0; display:grid; grid-template-columns:repeat(auto-fit,minmax(230px,1fr)); gap:10px; }}
  .req-card {{ border:1px solid #e2e0d8; border-left:5px solid #b9b6aa; border-radius:10px; padding:10px 12px; break-inside:avoid; }}
  .req-card.pass {{ border-left-color:#0f6e56; }} .req-card.fail {{ border-left-color:#a32d2d; }}
  .req-card strong {{ display:block; margin:6px 0 4px; }}
  .req-card ul {{ padding-left:18px; font-size:12.5px; color:#4b4a45; }}
  {RUN_CHART_CSS}
  footer {{ margin-top:36px; color:#9a988f; font-size:11px; }}{brand_css}
</style></head><body>
{brand_head}
<h1>Performance Test Report</h1>
<div class="meta">{metadata}</div>
{execution_source}
<div class="meta">Target: {esc(target)} &nbsp;|&nbsp; Tool: {esc(tool)} &nbsp;|&nbsp; Generated: {now}
{f"&nbsp;|&nbsp; Plan: {esc(plan_id[:8])}" if plan_id else ""}</div>

{f'<p class="question">{esc(evidence["question"]["label"])} · {esc(evidence["question"]["question"])}</p>' if evidence.get("question") else ""}
<h2>{esc(evidence["stakeholder_summary"]["headline"])}</h2>
{f'<p class="headline">{esc(evidence["capacity"]["answer"])}</p>' if (evidence.get("capacity") or {}).get("answer") else ""}
{"".join(f"<p>{esc(reason)}</p>" for reason in evidence["stakeholder_summary"]["reasons"])}
{trace_html(evidence.get("capacity"))}
{follow_html}
{criteria_section}
{_release_section(release_readiness)}
<p>k6 thresholds {_badge(verdict.get("overall_passed"))}</p>
{f'<div class="headline">{esc(narrative.headline)}</div>' if not release_explanation else ""}

<p>{threshold_note}</p>{partial_note}
<h2>What happened</h2>
<p>{esc(report_summary)}</p>
{f'<p><a href="#run-timeline">{esc(drop_note)}</a></p>' if drop_note else ""}
{delivery_section}

<nav aria-label="Report evidence"><a href="#threshold-results">Threshold results</a> ·
<a href="#run-charts-title">Run charts</a> · <a href="#run-timeline">Run timeline</a> · <a href="#endpoints">Endpoints</a> ·
<a href="#response-checks">Response checks</a></nav>

<h2>Key metrics</h2>
<div class="grid">
  <div class="kpi"><div class="v">{cell(snapshot.get("requests"))}</div><div class="l">Requests</div></div>
  <div class="kpi"><div class="v">{throughput}</div><div class="l">Requests/sec</div></div>
  <div class="kpi"><div class="v">{rate(snapshot.get("error_rate"))}</div><div class="l">Error rate</div></div>
  <div class="kpi"><div class="v">{latency(lat.get("p95_ms"))}</div><div class="l">p95 latency</div></div>
  <div class="kpi"><div class="v">{latency(lat.get("p99_ms"))}</div><div class="l">p99 latency</div></div>
  <div class="kpi"><div class="v">{latency(lat.get("max_ms"))}</div><div class="l">max latency</div></div>
</div>

<h2 id="threshold-results">Threshold results</h2>
<table><thead><tr><th>Metric</th><th>Target</th><th>Actual</th><th>Result</th></tr></thead>
<tbody>{checks_rows or '<tr><td colspan="4">No thresholds were defined.</td></tr>'}</tbody></table>

<h2>Workload and latency</h2>
{rate_note}
{f"<p>Planned executor {cell(execution['executor'])}</p>" if execution.get("executor") and execution.get("generated") and not execution.get("script_edited") else ""}
<p>Observed peak VUs {cell(snapshot.get("observed_peak_vus"))} · Iterations {cell(snapshot.get("iterations"))}
{f" completed / {cell(execution['planned_iterations'])} planned" if execution.get("planned_iterations") is not None and not execution.get("script_edited") else ""}
· Dropped iterations {cell(snapshot.get("dropped_iterations"))}</p>
<p>Bytes sent {cell(snapshot.get("bytes_sent"))} · Bytes received {cell(snapshot.get("bytes_received"))}</p>
<p>Average {latency(lat.get("avg_ms"))} · p50 {latency(lat.get("p50_ms"))} · p90 {latency(lat.get("p90_ms"))}</p>

{run_charts_html(snapshot, phases)}

<h2 id="run-timeline">Run timeline</h2>
<p>Values summarize traffic observed up to each sample.</p>
{f"<p>Planned phases · {phase_note}</p>" if phase_note else ""}
{f"<p>{esc(drop_note)} The solid red line marks this sample.</p>" if dropped else ""}
{timeline_charts}
<table><thead><tr><th>Elapsed (s)</th><th>Requests/s</th><th>p95 (ms)</th><th>Errors (%)</th><th>Dropped iterations (cumulative)</th></tr></thead>
<tbody>{sample_rows or '<tr><td colspan="5">Timeline samples are unavailable for this run.</td></tr>'}</tbody></table>

<h2 id="endpoints">Per-endpoint</h2>
<table><thead><tr><th>Endpoint</th><th>Requests</th><th>HTTP failures</th><th>Avg</th><th>p95</th><th>Failed response checks</th><th>Status counts</th></tr></thead>
<tbody>{ep_rows or '<tr><td colspan="7">No per-endpoint data was recorded.</td></tr>'}</tbody></table>

{region_section}
{page_section}
{flow_section}
{ws_section}
{grpc_section}

<h2>Journeys</h2>
<table><thead><tr><th>Journey</th><th>Requests</th><th>HTTP failures</th><th>Iterations</th><th>Dropped</th><th>Failed checks</th></tr></thead>
<tbody>{journey_rows or '<tr><td colspan="6">No journey data was recorded.</td></tr>'}</tbody></table>

<h2 id="response-checks">Response checks</h2>
<table><thead><tr><th>Check</th><th>Passed</th><th>Failed</th></tr></thead>
<tbody>{response_checks or '<tr><td colspan="3">No response checks were recorded.</td></tr>'}</tbody></table>

{service_section}
<h2>HTTP timing phases</h2>
<table><thead><tr><th>Endpoint</th><th>Phase</th><th>Avg (ms)</th><th>p95 (ms)</th></tr></thead>
<tbody>{timing_rows or '<tr><td colspan="4">No timing phases were recorded.</td></tr>'}</tbody></table>

<h2>Run observations</h2>
<ul>{obs or "<li>None.</li>"}</ul>
{recs_block}

<footer>Generated by AI Performance Testing Agent. Metrics and pass/fail are computed
deterministically; the written summary is AI-generated from those figures.</footer>{brand_footer}
</body></html>"""
