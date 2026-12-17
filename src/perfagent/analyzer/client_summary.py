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
    text = re.sub(r"\bp95\b", "95% of responses", text)
    text = re.sub(r"\biterations/s\b", "journeys per second", text)
    text = re.sub(r"\breq/s\b", "requests per second", text)
    return re.sub(r" \(stage \d+\)", "", text)


def _number(value, digits: int = 0) -> str:
    if not isinstance(value, (int, float)):
        return "—"
    return f"{value:,.{digits}f}"


def render_client_summary(payload: dict, evidence: dict, *, prepared_for: str, run_id: str) -> str:
    esc = html.escape
    summary = evidence.get("stakeholder_summary") or {}
    tone = summary.get("tone") or ("pass" if (payload.get("verdict") or {}).get("overall_passed") else "fail")
    mark = {"pass": "✓", "fail": "✕"}.get(tone, "!")
    snapshot = payload.get("snapshot") or {}
    latency = snapshot.get("latency") or {}
    execution = payload.get("execution") or {}
    question = evidence.get("question") or {}
    intent = question.get("intent") or execution.get("test_intent") or ""
    asked = INTENT_QUESTIONS.get(intent, question.get("text") or "How did the site perform under load?")
    site = urlsplit(payload.get("target") or "").netloc or payload.get("target", "")
    when = datetime.now(timezone.utc).strftime("%d %B %Y")
    capacity = evidence.get("capacity") or {}
    duration = execution.get("duration_seconds")
    criteria = evidence.get("success_criteria") or []
    endpoints = sorted(snapshot.get("per_endpoint") or [], key=lambda e: -(e.get("p95_ms") or 0))[:8]
    nxt = evidence.get("next_experiment") or {}
    reasons = "".join(f"<li>{esc(plain(r))}</li>" for r in summary.get("reasons") or [])
    numbers = [
        ("Requests sent", _number(snapshot.get("requests"))),
        ("95% of responses within", f"{_number(latency.get('p95_ms'))} ms"),
        ("Requests that failed", f"{_number((snapshot.get('error_rate') or 0) * 100, 2)}%"),
        (
            "Test length",
            f"{_number(duration / 60, 1)} min" if isinstance(duration, (int, float)) else "—",
        ),
    ]
    rows = "".join(
        f"<tr><th scope=row>{esc(e.get('name', ''))}</th><td>{_number(e.get('requests'))}</td>"
        f"<td class='{'bad' if e.get('failed') else ''}'>{_number(e.get('failed'))}</td>"
        f"<td>{_number(e.get('p95_ms'))} ms</td></tr>"
        for e in endpoints
    )
    outcomes = "".join(
        f"<li class='{'met' if c.get('result') == 'Met' else 'open'}'><b>{esc(c.get('result', ''))}</b>"
        f"<span>{esc(plain(c.get('text', '')))}</span></li>"
        for c in criteria
    )
    figure = trace_html(capacity) if capacity else ""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{SUMMARY_POLICY}">
<title>Performance summary · {esc(site)}</title>
<style>
:root {{ --ink:#172330; --muted:#54606e; --rule:#d8dfe6; --navy:#11192b; --violet:#5b45e0;
  --pass:#0f5f37; --pass-tint:#e5f3eb; --fail:#9c2522; --fail-tint:#fbe9e8; --warn:#734208; --warn-tint:#fbf1e3; }}
* {{ box-sizing:border-box }}
body {{ margin:0; background:#eef1f6; color:var(--ink); font:14px/1.5 "IBM Plex Sans",system-ui,-apple-system,"Segoe UI",sans-serif; }}
.page {{ width:210mm; min-height:297mm; margin:24px auto; background:#fff; padding:16mm 16mm 12mm; box-shadow:0 10px 40px rgb(17 25 43/.15); display:flex; flex-direction:column; gap:12px; }}
header {{ display:flex; justify-content:space-between; gap:16px; border-bottom:3px solid var(--navy); padding-bottom:10px; }}
header h1 {{ margin:0; font:600 26px/1.1 "IBM Plex Sans Condensed","IBM Plex Sans",sans-serif; }}
header p {{ margin:2px 0 0; color:var(--muted); }}
header .for {{ text-align:right; }}
header .for b {{ display:block; font-size:16px; color:var(--ink); }}
.question {{ margin:0; font-size:15px; }}
.answer {{ display:grid; grid-template-columns:40px 1fr; gap:4px 12px; padding:12px 14px; border-radius:10px; border-left:5px solid; }}
.answer.pass {{ background:var(--pass-tint); border-color:var(--pass); }}
.answer.fail {{ background:var(--fail-tint); border-color:var(--fail); }}
.answer.warn, .answer.caution {{ background:var(--warn-tint); border-color:var(--warn); }}
.answer .mark {{ grid-row:span 3; width:34px; height:34px; border-radius:50%; display:grid; place-items:center; color:#fff; font-weight:700; font-size:18px; background:var(--pass); }}
.answer.fail .mark {{ background:var(--fail); }} .answer.warn .mark, .answer.caution .mark {{ background:var(--warn); }}
.answer h2 {{ margin:0; font:600 21px/1.2 "IBM Plex Sans Condensed","IBM Plex Sans",sans-serif; }}
.answer ul {{ margin:2px 0 0; padding-left:18px; }}
.answer .held {{ margin:4px 0 0; }}
.numbers {{ display:grid; grid-template-columns:repeat(4,1fr); border:1px solid var(--rule); border-radius:10px; overflow:hidden; }}
.numbers div {{ padding:8px 12px; }} .numbers div + div {{ border-left:1px solid var(--rule); }}
.numbers span {{ display:block; color:var(--muted); font-size:12px; }}
.numbers b {{ font:600 20px "IBM Plex Sans Condensed","IBM Plex Sans",sans-serif; }}
figure {{ margin:0; }} figure svg {{ width:100%; height:auto; max-height:200px; }} figcaption {{ color:var(--muted); font-size:12px; }}
h3 {{ margin:4px 0 6px; font-size:14px; }}
.two {{ display:grid; grid-template-columns:1.25fr 1fr; gap:16px; }}
table {{ width:100%; border-collapse:collapse; font-size:12.5px; }}
th, td {{ text-align:left; padding:4px 6px; border-bottom:1px solid var(--rule); }}
thead th {{ color:var(--muted); font-weight:600; }}
tbody th {{ font:12px ui-monospace,"IBM Plex Mono",monospace; font-weight:400; overflow-wrap:anywhere; }}
td.bad {{ color:var(--fail); font-weight:600; }}
.outcomes {{ list-style:none; margin:0; padding:0; display:grid; gap:6px; }}
.outcomes li {{ display:grid; grid-template-columns:96px 1fr; gap:8px; font-size:13px; }}
.outcomes b {{ white-space:nowrap; font-size:12px; border-radius:999px; padding:1px 8px; justify-self:start; align-self:start; background:var(--warn-tint); color:var(--warn); }}
.outcomes .met b {{ background:var(--pass-tint); color:var(--pass); }}
.next {{ padding:10px 12px; border-radius:10px; background:#efedfd; border-left:3px solid var(--violet); }}
.next p {{ margin:0; }}
footer {{ margin-top:auto; padding-top:8px; border-top:1px solid var(--rule); color:var(--muted); font-size:11.5px; display:flex; justify-content:space-between; gap:12px; }}
.print {{ position:fixed; right:20px; bottom:20px; padding:10px 16px; border:0; border-radius:10px; background:var(--violet); color:#fff; font:600 14px inherit; cursor:pointer; box-shadow:0 8px 24px rgb(91 69 224/.35); }}
@media print {{ @page {{ size:A4; margin:0; }} body {{ background:#fff; }} .page {{ margin:0; box-shadow:none; }} .print {{ display:none; }} }}
@media (max-width:820px) {{ .page {{ width:auto; min-height:0; margin:0; padding:20px 16px; }} .numbers {{ grid-template-columns:repeat(2,1fr); }}
  .numbers div:nth-child(3) {{ border-left:0; }} .numbers div:nth-child(n+3) {{ border-top:1px solid var(--rule); }} .two {{ grid-template-columns:1fr; }} header {{ flex-direction:column; }} header .for {{ text-align:left; }} }}
</style></head>
<body><main class="page">
<header><div><h1>Performance summary</h1><p>{esc(site)} · {esc(when)}</p></div>
<div class="for"><p>Prepared for<b>{esc(prepared_for)}</b></p></div></header>
<p class="question"><strong>The question:</strong> {esc(asked)}</p>
<section class="answer {esc(tone)}" aria-label="Answer"><span class="mark" aria-hidden="true">{mark}</span>
<h2>{esc(plain(summary.get("headline") or ("Met every requirement" if tone == "pass" else "Did not meet every requirement")))}</h2>
{f"<ul>{reasons}</ul>" if reasons else ""}
{f"<p class='held'><strong>Under load:</strong> {esc(plain(capacity.get('answer', '')))}</p>" if capacity.get("answer") else ""}
</section>
<section class="numbers" aria-label="Key numbers">{"".join(f"<div><span>{esc(k)}</span><b>{esc(v)}</b></div>" for k, v in numbers)}</section>
{figure}
<div class="two">
<section><h3>Slowest requests</h3><table><thead><tr><th>Request</th><th>Sent</th><th>Failed</th><th>95% within</th></tr></thead><tbody>{rows}</tbody></table></section>
<section><h3>Requirements</h3>{f"<ul class='outcomes'>{outcomes}</ul>" if outcomes else "<p>No written requirements were set; the pass rules were applied.</p>"}</section>
</div>
{f"<section class='next'><h3>What to test next</h3><p><strong>{esc(plain(nxt.get('title', '')))}</strong> {esc(plain(nxt.get('why', '')))}</p></section>" if nxt.get("title") else ""}
<footer><span>Measured with k6 by PerfAgent. Pass or fail comes from fixed rules on measured numbers, not from AI.</span><span title="Run {esc(run_id)}">{esc(execution.get("test_name") or "Performance test")} · {esc(when)}</span></footer>
</main>
<button class="print" type="button">Print or save as PDF</button>
<script>{PRINT_SCRIPT}</script>
</body></html>"""
