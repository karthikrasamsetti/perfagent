"""A one-page performance summary written for the client (G5).

Answer first, in plain words, from the same evidence as the full report: the headline
and reasons, the key numbers, how much load the site held, the slowest requests, each
requirement's outcome, and what to do next. It prints on one A4 page, so "Save as PDF"
in any browser gives the client a PDF without extra software. Deterministic: no AI.
"""

from __future__ import annotations

import base64
import hashlib
import html
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit

from perfagent.analyzer.trace import trace_html

# The page's only script: the Print button. The security policy allows exactly this script
# (by its hash) and nothing else, like the full report, which allows no script at all.
PRINT_SCRIPT = "document.querySelector('.print').addEventListener('click', function () { window.print(); });"
PRINT_HASH = "sha256-" + base64.b64encode(hashlib.sha256(PRINT_SCRIPT.encode()).digest()).decode()
# Client links (F7): kept out of search engines; the title says nothing about the client.
SHARE_HEAD = '<meta name="robots" content="noindex, nofollow, noarchive">\n'

SUMMARY_POLICY = (
    f"default-src 'none'; style-src 'unsafe-inline'; img-src data:; script-src '{PRINT_HASH}'; "
    "base-uri 'none'; form-action 'none'"
)

INTENT_QUESTIONS = {
    "peak": "Can the site handle its busiest time?",
    "breaking_point": "Where does the site start to slow down?",
    "smoke": "Does everything work under a little load?",
    "release": "Is this release ready at normal traffic?",
    "spike": "Does the site survive a sudden rush?",
    "endurance": "Does the site stay fast over a long period?",
    "rate_limit": "Does throttling start where expected?",
}


def plain(text: str) -> str:
    """Tester shorthand in plain words."""
    text = re.sub(r"\bAll 2 requirements\b", "Both requirements", text)
    text = re.sub(r"(\w) sampled p95 (\d[\d.,]*) ms", r"\1, 95% of responses took \2 ms or less", text)
    text = re.sub(r"\bsampled p95 (\d[\d.,]*) ms", r"95% of responses took \1 ms or less", text)
    text = re.sub(r"\bp95 response time\b", "95% of responses", text, flags=re.I)
    # Release budget names ("p95 latency", "p95 change from baseline") read as sentences of their own.
    text = re.sub(r"(^|[.!?]\s+)p95 latency\b", r"\1Response time for 95% of requests", text)
    text = re.sub(r"\bp95 latency\b", "response time for 95% of requests", text)
    text = re.sub(r"(^|[.!?]\s+)p95 change\b", r"\1The change in response time for 95% of requests", text)
    text = re.sub(r"\bp95 change\b", "the change in response time for 95% of requests", text)
    text = re.sub(r"\bp95\b", "95% of responses", text)
    text = re.sub(r"\biterations/s\b", "journeys per second", text)
    text = re.sub(r"\breq/s\b", "requests per second", text)
    return re.sub(r" \(stage \d+\)", "", text)


def _number(value, digits: int = 0) -> str:
    if not isinstance(value, (int, float)):
        return "—"
    return f"{value:,.{digits}f}"


SCOPE_KEYS = ("endpoint", "scenario", "journey", "page", "browser_journey", "browser_step", "step", "tag", "tags")
OPS = {"<": "under", "<=": "at most", ">": "over", ">=": "at least", "==": "exactly", "!=": "not"}
SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}
INTENT_WORDS = {
    "peak": "busiest-time test",
    "breaking_point": "step-up test to find the limit",
    "smoke": "light check",
    "release": "release check at normal traffic",
    "spike": "sudden-rush test",
    "endurance": "long-running test",
    "rate_limit": "throttling check",
}


def _cut(text, limit: int) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _rule(evidence: dict, metric: str):
    """The test-wide pass rule on this metric, if there is one."""
    for check in evidence.get("thresholds") or []:
        if check.get("metric") == metric and not any(check.get(key) for key in SCOPE_KEYS):
            return check
    return None


def _rule_text(check, unit: str) -> str:
    if not check or check.get("target") is None:
        return ""
    target = check["target"]
    shown = f"{_number(target * 100, 2)}%" if unit == "%" else f"{_number(target)}{unit}"
    result = {True: "Met", False: "Not met"}.get(check.get("passed"), "Not measured")
    return f"Rule: {OPS.get(check.get('op'), check.get('op', ''))} {shown} · {result}"


def _findings(payload: dict) -> list[dict]:
    found = [
        f
        for f in ((payload.get("diagnostics") or {}).get("findings") or [])
        if f.get("severity") in SEVERITY_ORDER and f.get("title") != "No problems detected"
    ]
    return sorted(found, key=lambda f: SEVERITY_ORDER[f["severity"]])


def render_client_summary(
    payload: dict,
    evidence: dict,
    *,
    prepared_for: str,
    run_id: str,
    branding=None,
    release_readiness: dict | None = None,
    generated_at: datetime | None = None,
    run_date: datetime | None = None,
    print_button: bool = True,
    share: bool = False,
) -> str:
    """Page 1: the executive summary. Page 2: the supporting details. Deterministic: no AI.

    ``share`` renders the page for a client link (F7): a neutral title, no ids and noindex.
    """
    from perfagent.analyzer.branding import accent, logo_data_url

    esc = html.escape
    summary = dict(evidence.get("stakeholder_summary") or {})
    tone = summary.get("tone") or ("pass" if (payload.get("verdict") or {}).get("overall_passed") else "fail")
    if (release_readiness or {}).get("status") == "blocked" and tone == "pass":
        # Never lead with a green "met" above a blocked release decision.
        summary["headline"], tone = "Release blocked", "fail"
    mark = {"pass": "✓", "fail": "✕"}.get(tone, "!")
    snapshot = payload.get("snapshot") or {}
    latency = snapshot.get("latency") or {}
    execution = payload.get("execution") or {}
    question = evidence.get("question") or {}
    intent = question.get("intent") or execution.get("test_intent") or ""
    asked = INTENT_QUESTIONS.get(intent, question.get("text") or "How did the site perform under load?")
    site = urlsplit(payload.get("target") or "").hostname or ""
    made = (generated_at or datetime.now(timezone.utc)).strftime("%d %B %Y")
    tested = (run_date or generated_at or datetime.now(timezone.utc)).strftime("%d %B %Y")
    capacity = evidence.get("capacity") or {}
    duration = execution.get("duration_seconds")
    criteria = evidence.get("success_criteria") or []
    endpoints = sorted(snapshot.get("per_endpoint") or [], key=lambda e: -(e.get("p95_ms") or 0))[:8]
    nxt = evidence.get("next_experiment") or {}
    findings = _findings(payload)
    regions = snapshot.get("per_region") or []
    colour = accent(branding)
    logo = logo_data_url(branding)
    company = branding.company_name if branding else ""
    prepared_by = branding.prepared_by if branding else ""
    footer_note = branding.footer if branding else ""

    reasons = "".join(f"<li>{esc(_cut(plain(r), 200))}</li>" for r in (summary.get("reasons") or [])[:3])
    extra = []
    status = (release_readiness or {}).get("status")
    if status == "ready":
        extra.append("<p class='held'><strong>Release decision:</strong> ready. Every release budget was met.</p>")
    elif status == "blocked":
        reason = _cut(plain((release_readiness or {}).get("explanation") or ""), 200)
        extra.append(f"<p class='held'><strong>Release decision:</strong> blocked. {esc(reason)}</p>")
    if any(f.get("title") == "Blocked by bot protection" for f in findings):
        extra.append(
            "<p class='held caution-line'><strong>Note:</strong> your site's bot protection blocked part of "
            "the test traffic, so this result is not about the site's speed.</p>"
        )
    if any(f.get("title") == "The load machine was the bottleneck" for f in findings):
        extra.append(
            "<p class='held caution-line'><strong>Note:</strong> part of the slowness may come from our "
            "test machine, not your site.</p>"
        )

    peak = snapshot.get("observed_peak_vus") or execution.get("peak_users")
    error_rate = snapshot.get("error_rate")
    tiles = [
        (
            "95% of responses within",
            f"{_number(latency.get('p95_ms'))} ms",
            _rule_text(_rule(evidence, "p95_ms"), " ms"),
        ),
        (
            "Requests that failed",
            f"{_number((error_rate or 0) * 100, 2)}%",
            _rule_text(_rule(evidence, "error_rate"), "%"),
        ),
        ("Requests per second", _number(snapshot.get("rps"), 1), _rule_text(_rule(evidence, "rps"), "")),
        ("Peak users", _number(peak), ""),
        ("Test length", f"{_number(duration / 60, 1)} min" if isinstance(duration, (int, float)) else "—", ""),
    ]
    numbers = "".join(
        f"<div><span>{esc(label)}</span><b>{esc(value)}</b>"
        + (
            f"<small class='{'met' if rule.endswith('Met') and 'Not' not in rule else 'open'}'>{esc(rule)}</small>"
            if rule
            else ""
        )
        + "</div>"
        for label, value, rule in tiles
    )
    found = "".join(
        f"<li class='{esc(f['severity'])}'><b>{esc(_cut(plain(f.get('title', '')), 120))}</b>"
        + (f"<span>{esc(_cut(plain(f.get('recommendation') or f.get('detail') or ''), 240))}</span>")
        + "</li>"
        for f in findings[:3]
    )
    load_words = []
    if isinstance(peak, (int, float)):
        load_words.append(f"up to {_number(peak)} users")
    if isinstance(duration, (int, float)):
        load_words.append(f"for {_number(duration / 60, 1)} minutes")
    if INTENT_WORDS.get(intent):
        load_words.append(f"({INTENT_WORDS[intent]})")
    what = [
        ("Site", site or "—"),
        ("Environment", execution.get("environment") or "—"),
        ("Release", execution.get("release_label") or "—"),
        ("Tested on", tested),
        ("Load", " ".join(load_words) or "—"),
    ]
    if regions:
        names = [r.get("name", "") for r in regions]
        what.append(("Load came from", ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else names[0]))
    elif snapshot.get("load_region"):
        what.append(("Load came from", snapshot["load_region"]))
    tested_rows = "".join(f"<div><dt>{esc(k)}</dt><dd>{esc(str(v))}</dd></div>" for k, v in what)
    if nxt.get("title"):
        recommendation = f"<strong>{esc(_cut(plain(nxt.get('title', '')), 120))}</strong> {esc(_cut(plain(nxt.get('why', '')), 240))}"
    elif findings and findings[0].get("recommendation"):
        recommendation = esc(_cut(plain(findings[0]["recommendation"]), 240))
    else:
        recommendation = ""

    rows = "".join(
        f"<tr><th scope=row>{esc(str(e.get('name', '')).split('?')[0])}</th><td>{_number(e.get('requests'))}</td>"
        f"<td class='{'bad' if e.get('failed') else ''}'>{_number(e.get('failed'))}</td>"
        f"<td>{_number(e.get('p95_ms'))} ms</td></tr>"
        for e in endpoints
    )
    outcomes = "".join(
        f"<li class='{'met' if c.get('result') == 'Met' else 'open'}'><b>{esc(c.get('result', ''))}</b>"
        f"<span>{esc(plain(c.get('text', '')))}</span></li>"
        for c in criteria
    )
    region_rows = "".join(
        f"<tr><th scope=row>{esc(r.get('name', ''))}</th><td>{_number((r.get('share') or 0) * 100)}%</td>"
        f"<td>{_number(r.get('requests'))}</td><td>{_number((r.get('error_rate') or 0) * 100, 2)}%</td>"
        f"<td>{_number(r.get('p95_ms'))} ms</td></tr>"
        for r in regions
    )
    figure = trace_html(capacity) if capacity else ""
    brand = (f"<img class='logo' src='{logo}' alt='{esc(company or 'Logo')}'>" if logo else "") + (
        f"<span class='company'>{esc(company)}</span>" if company else ""
    )
    who = f"<p>Prepared for<b>{esc(prepared_for)}</b></p>" + (
        f"<p class='by'>Prepared by {esc(prepared_by)}</p>" if prepared_by else ""
    )
    page_title = "Performance report" if share else f"Performance report · {esc(site)}"
    run_title = "" if share else f" title='Run {esc(run_id)}'"
    foot = (
        (f"<p class='confidential'>{esc(footer_note)}</p>" if footer_note else "")
        + "<div><span>Measured with k6 by PerfAgent. Pass or fail comes from fixed rules on measured numbers, not from AI.</span>"
        + f"<span{run_title}>{esc(execution.get('test_name') or 'Performance test')} · <span class='when'>{esc(made)}</span></span></div>"
    )
    script = (
        f'<button class="print" type="button">Print or save as PDF</button>\n<script>{PRINT_SCRIPT}</script>\n'
        if print_button
        else ""
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{SUMMARY_POLICY}">
{SHARE_HEAD if share else ""}<title>{page_title}</title>
<style>
:root {{ --ink:#172330; --muted:#54606e; --rule:#d8dfe6; --navy:{colour}; --violet:#5b45e0;
  --pass:#0f5f37; --pass-tint:#e5f3eb; --fail:#9c2522; --fail-tint:#fbe9e8; --warn:#734208; --warn-tint:#fbf1e3; }}
* {{ box-sizing:border-box }}
body {{ margin:0; background:#eef1f6; color:var(--ink); font:14px/1.5 "IBM Plex Sans",system-ui,-apple-system,"Segoe UI",sans-serif; }}
.page {{ width:210mm; min-height:297mm; margin:24px auto; background:#fff; padding:16mm 16mm 12mm; box-shadow:0 10px 40px rgb(17 25 43/.15); display:flex; flex-direction:column; gap:12px; }}
header {{ display:flex; justify-content:space-between; align-items:flex-end; gap:16px; border-bottom:3px solid var(--navy); padding-bottom:10px; }}
header .brand {{ display:flex; align-items:center; gap:10px; margin-bottom:6px; }}
header .logo {{ max-height:14mm; max-width:60mm; object-fit:contain; }}
header .company {{ font-weight:600; color:var(--navy); }}
header h1 {{ margin:0; font:600 26px/1.1 "IBM Plex Sans Condensed","IBM Plex Sans",sans-serif; color:var(--navy); }}
header p {{ margin:2px 0 0; color:var(--muted); }}
header .for {{ text-align:right; }}
header .for b {{ display:block; font-size:16px; color:var(--ink); }}
header .by {{ font-size:12.5px; }}
.question {{ margin:0; font-size:15px; }}
.answer {{ display:grid; grid-template-columns:40px 1fr; gap:4px 12px; padding:12px 14px; border-radius:10px; border-left:5px solid; }}
.answer.pass {{ background:var(--pass-tint); border-color:var(--pass); }}
.answer.fail {{ background:var(--fail-tint); border-color:var(--fail); }}
.answer.warn, .answer.caution {{ background:var(--warn-tint); border-color:var(--warn); }}
.answer .mark {{ grid-row:span 5; width:34px; height:34px; border-radius:50%; display:grid; place-items:center; color:#fff; font-weight:700; font-size:18px; background:var(--pass); }}
.answer.fail .mark {{ background:var(--fail); }} .answer.warn .mark, .answer.caution .mark {{ background:var(--warn); }}
.answer h2 {{ margin:0; font:600 21px/1.2 "IBM Plex Sans Condensed","IBM Plex Sans",sans-serif; }}
.answer ul {{ margin:2px 0 0; padding-left:18px; }}
.answer .held {{ margin:4px 0 0; }}
.numbers {{ display:grid; grid-template-columns:repeat(5,1fr); border:1px solid var(--rule); border-radius:10px; overflow:hidden; }}
.numbers div {{ padding:8px 12px; }} .numbers div + div {{ border-left:1px solid var(--rule); }}
.numbers span {{ display:block; color:var(--muted); font-size:12px; }}
.numbers b {{ font:600 20px "IBM Plex Sans Condensed","IBM Plex Sans",sans-serif; }}
.numbers small {{ display:block; font-size:11.5px; color:var(--warn); }} .numbers small.met {{ color:var(--pass); }}
figure {{ margin:0; }} figure svg {{ width:100%; height:auto; max-height:200px; }} figcaption {{ color:var(--muted); font-size:12px; }}
h3 {{ margin:4px 0 6px; font-size:14px; color:var(--navy); }}
.found {{ list-style:none; margin:0; padding:0; display:grid; gap:6px; }}
.found li {{ display:grid; gap:2px; padding:8px 12px; border-radius:8px; background:#f5f7fa; border-left:3px solid var(--warn); }}
.found li.high {{ border-color:var(--fail); }} .found span {{ color:var(--muted); font-size:13px; }}
.tested {{ display:grid; grid-template-columns:repeat(3,1fr); gap:6px 16px; margin:0; }}
.tested dt {{ color:var(--muted); font-size:12px; }} .tested dd {{ margin:0; font-weight:600; overflow-wrap:anywhere; }}
.two {{ display:grid; grid-template-columns:1.25fr 1fr; gap:16px; }}
table {{ width:100%; border-collapse:collapse; font-size:12.5px; }}
th, td {{ text-align:left; padding:4px 6px; border-bottom:1px solid var(--rule); }}
thead th {{ color:var(--muted); font-weight:600; }}
tbody th {{ font:12px ui-monospace,"IBM Plex Mono",monospace; font-weight:400; overflow-wrap:anywhere; }}
td.bad {{ color:var(--fail); font-weight:600; }}
.outcomes {{ list-style:none; margin:0; padding:0; display:grid; gap:6px; }}
.outcomes li {{ display:grid; grid-template-columns:auto 1fr; gap:8px; font-size:13px; }}
.outcomes b {{ white-space:nowrap; font-size:12px; border-radius:999px; padding:1px 8px; justify-self:start; align-self:start; background:var(--warn-tint); color:var(--warn); }}
.outcomes .met b {{ background:var(--pass-tint); color:var(--pass); }}
.next {{ padding:10px 12px; border-radius:10px; background:#efedfd; border-left:3px solid var(--violet); }}
.next p {{ margin:0; }}
footer {{ margin-top:auto; padding-top:8px; border-top:1px solid var(--rule); color:var(--muted); font-size:11.5px; }}
footer div {{ display:flex; justify-content:space-between; gap:12px; }} footer div > span:last-child {{ text-align:right; }} footer .when {{ white-space:nowrap; }} footer .confidential {{ margin:0 0 4px; font-weight:600; color:var(--ink); }}
.print {{ position:fixed; right:20px; bottom:20px; padding:10px 16px; border:0; border-radius:10px; background:var(--violet); color:#fff; font:600 14px inherit; cursor:pointer; box-shadow:0 8px 24px rgb(91 69 224/.35); }}
@media print {{ @page {{ size:A4; margin:0; }} body {{ background:#fff; }} .page {{ margin:0; box-shadow:none; }} .page + .page {{ break-before:page; }} .print {{ display:none; }}
  .page {{ padding:12mm 15mm 9mm; gap:9px; }} .found li {{ padding:6px 12px; }} .answer {{ padding:10px 14px; }} .answer .held {{ margin-top:2px; }} }}
@media screen and (max-width:820px) {{ .page {{ width:auto; min-height:0; margin:0; padding:20px 16px; }} .numbers {{ grid-template-columns:repeat(2,1fr); }}
  .numbers div {{ border-left:0 !important; border-top:1px solid var(--rule); }} .two, .tested {{ grid-template-columns:1fr; }} header {{ flex-direction:column; align-items:flex-start; }} header .for {{ text-align:left; }} }}
</style></head>
<body><main class="page">
<header><div>{f"<div class='brand'>{brand}</div>" if brand else ""}<h1>Performance test report</h1><p>{esc(site)} · {esc(tested)}</p></div>
<div class="for">{who}</div></header>
<p class="question"><strong>The question:</strong> {esc(asked)}</p>
<section class="answer {esc(tone)}" aria-label="Answer"><span class="mark" aria-hidden="true">{mark}</span>
<h2>{esc(_cut(plain(summary.get("headline") or ("Met every requirement" if tone == "pass" else "Did not meet every requirement")), 120))}</h2>
{f"<ul>{reasons}</ul>" if reasons else ""}
{f"<p class='held'><strong>Under load:</strong> {esc(_cut(plain(capacity.get('answer', '')), 240))}</p>" if capacity.get("answer") else ""}
{"".join(extra)}
</section>
<section class="numbers" aria-label="Key numbers">{numbers}</section>
<section><h3>What we found</h3>{f"<ul class='found'>{found}</ul>" if found else "<p>No problems stood out.</p>"}</section>
<section><h3>What was tested</h3><dl class="tested">{tested_rows}</dl></section>
{f"<section class='next'><h3>What we recommend</h3><p>{recommendation}</p></section>" if recommendation else ""}
<footer>{foot}</footer>
</main>
<main class="page details">
<header><div><h1>Details</h1><p>{esc(site)} · {esc(tested)}</p></div><div class="for">{"<div class='brand'>" + brand + "</div>" if brand else ""}</div></header>
{figure}
<div class="two">
<section><h3>Slowest requests</h3><table><thead><tr><th>Request</th><th>Sent</th><th>Failed</th><th>95% within</th></tr></thead><tbody>{rows}</tbody></table>
<p class="sent">Requests sent: {_number(snapshot.get("requests"))}</p></section>
<section><h3>Requirements</h3>{f"<ul class='outcomes'>{outcomes}</ul>" if outcomes else "<p>No written requirements were set; the pass rules were applied.</p>"}</section>
</div>
{f"<section><h3>By region</h3><table><thead><tr><th>Region</th><th>Share</th><th>Requests</th><th>Failed</th><th>95% within</th></tr></thead><tbody>{region_rows}</tbody></table></section>" if region_rows else ""}
<section><h3>How pass or fail was decided</h3><p>PerfAgent compared the measured numbers with the pass rules set before the test. A rule is met only when the measurement is within its limit. Written requirements are checked the same way. No AI decides the result.</p></section>
<footer>{foot}</footer>
</main>
{script}</body></html>"""
