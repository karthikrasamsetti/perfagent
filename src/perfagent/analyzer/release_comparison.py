"""A release comparison written for the client (F7): how each recent release did, per test.

Built from the release timeline (``release_timeline.build_timeline``) for one environment: the
latest releases, newest first, each with its release decision and, for every test, the 95% time,
the change from the previous release, the error rate and the throughput. Tests that should have
run and did not are listed. It never shows plan, run or project ids, addresses, headers, bodies,
data or logs. Same look, print styles and security policy as the client report. Deterministic.
"""

from __future__ import annotations

import html
from datetime import datetime, timezone

from perfagent.analyzer.client_summary import PRINT_SCRIPT, SHARE_HEAD, SUMMARY_POLICY, _cut, _number

MAX_SHOWN = 6
DECISIONS = {
    "ready": ("pass", "Ready to release"),
    "blocked": ("fail", "Not ready"),
    "needs_evidence": ("warn", "Needs more testing"),
}
TEST_RESULTS = {"ready": "Met the rules", "blocked": "Did not meet the rules", "needs_evidence": "Not judged"}


def releases_for(timeline: dict, environment: str) -> list[dict]:
    """The latest releases of one environment (the timeline is newest first)."""
    wanted = (environment or "").strip().casefold()
    return [r for r in timeline.get("releases") or [] if r.get("environment", "").casefold() == wanted][:MAX_SHOWN]


def environments(timeline: dict) -> list[str]:
    return sorted({r.get("environment", "") for r in timeline.get("releases") or [] if r.get("environment")})


def _change(value) -> str:
    if not isinstance(value, (int, float)):
        return "—"
    if abs(value) < 0.005:
        return "No change"
    return f"{'Slower' if value > 0 else 'Faster'} by {abs(value) * 100:.0f}%"


def _date(text: str) -> str:
    try:
        return datetime.fromisoformat(text).strftime("%d %B %Y")
    except (TypeError, ValueError):
        return ""


def render_release_comparison(
    timeline: dict,
    *,
    environment: str,
    prepared_for: str,
    branding=None,
    generated_at: datetime | None = None,
    print_button: bool = True,
    share: bool = True,
) -> str:
    from perfagent.analyzer.branding import accent, logo_data_url

    esc = html.escape
    shown = releases_for(timeline, environment)
    made = (generated_at or datetime.now(timezone.utc)).strftime("%d %B %Y")
    colour = accent(branding)
    logo = logo_data_url(branding)
    company = branding.company_name if branding else ""
    prepared_by = branding.prepared_by if branding else ""
    footer_note = branding.footer if branding else ""
    brand = (f"<img class='logo' src='{logo}' alt='{esc(company or 'Logo')}'>" if logo else "") + (
        f"<span class='company'>{esc(company)}</span>" if company else ""
    )
    who = f"<p>Prepared for<b>{esc(prepared_for)}</b></p>" + (
        f"<p class='by'>Prepared by {esc(prepared_by)}</p>" if prepared_by else ""
    )
    sections = []
    for release in shown:
        tone, label = DECISIONS.get(release.get("decision") or "", ("warn", "Not decided"))
        rows = "".join(
            f"<tr><th scope=row>{esc(_cut(t.get('test_name', ''), 80))}</th>"
            f"<td class='{DECISIONS.get(t.get('release_status') or '', ('', ''))[0]}'>"
            f"{esc(TEST_RESULTS.get(t.get('release_status') or '', 'Not judged'))}</td>"
            f"<td>{_number(t.get('p95_ms'))} ms</td><td>{esc(_change(t.get('p95_change')))}</td>"
            f"<td>{_number((t.get('error_rate') or 0) * 100, 2)}%</td><td>{_number(t.get('rps'), 1)}</td></tr>"
            for t in release.get("tests") or []
        )
        missing = release.get("missing") or []
        missing_note = (
            "<p class='missing'><strong>Not run for this release:</strong> "
            + esc(", ".join(_cut(m.get("test_name", ""), 60) for m in missing))
            + "</p>"
            if missing
            else ""
        )
        sections.append(
            f"<section class='release'><div class='head'><h2>{esc(_cut(release.get('release', ''), 100))}</h2>"
            f"<span class='date'>{esc(_date(release.get('date', '')))}</span>"
            f"<span class='badge {tone}'>{esc(label)}</span></div>"
            "<table><thead><tr><th>Test</th><th>Result</th><th>95% within</th><th>Change</th>"
            f"<th>Errors</th><th>Requests per second</th></tr></thead><tbody>{rows}</tbody></table>"
            f"{missing_note}</section>"
        )
    body = (
        "".join(sections)
        if sections
        else "<p class='empty'>No release in this environment has a finished full run yet.</p>"
    )
    foot = (f"<p class='confidential'>{esc(footer_note)}</p>" if footer_note else "") + (
        "<div><span>Measured with k6 by PerfAgent. Each release decision comes from fixed rules on measured "
        f"numbers, not from AI.</span><span class='when'>{esc(made)}</span></div>"
    )
    script = (
        f'<button class="print" type="button">Print or save as PDF</button>\n<script>{PRINT_SCRIPT}</script>\n'
        if print_button
        else ""
    )
    title = "Performance report" if share else f"Release comparison · {esc(environment)}"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{SUMMARY_POLICY}">
{SHARE_HEAD if share else ""}<title>{title}</title>
<style>
:root {{ --ink:#172330; --muted:#54606e; --rule:#d8dfe6; --navy:{colour}; --violet:#5b45e0;
  --pass:#0f5f37; --pass-tint:#e5f3eb; --fail:#9c2522; --fail-tint:#fbe9e8; --warn:#734208; --warn-tint:#fbf1e3; }}
* {{ box-sizing:border-box }}
body {{ margin:0; background:#eef1f6; color:var(--ink); font:14px/1.5 "IBM Plex Sans",system-ui,-apple-system,"Segoe UI",sans-serif; }}
.page {{ width:210mm; min-height:297mm; margin:24px auto; background:#fff; padding:16mm 16mm 12mm; box-shadow:0 10px 40px rgb(17 25 43/.15); display:flex; flex-direction:column; gap:14px; }}
header {{ display:flex; justify-content:space-between; align-items:flex-end; gap:16px; border-bottom:3px solid var(--navy); padding-bottom:10px; }}
header .brand {{ display:flex; align-items:center; gap:10px; margin-bottom:6px; }}
header .logo {{ max-height:14mm; max-width:60mm; object-fit:contain; }}
header .company {{ font-weight:600; color:var(--navy); }}
header h1 {{ margin:0; font:600 26px/1.1 "IBM Plex Sans Condensed","IBM Plex Sans",sans-serif; color:var(--navy); }}
header p {{ margin:2px 0 0; color:var(--muted); }}
header .for {{ text-align:right; }} header .for b {{ display:block; font-size:16px; color:var(--ink); }} header .by {{ font-size:12.5px; }}
.intro {{ margin:0; }}
.release {{ break-inside:avoid; border:1px solid var(--rule); border-radius:10px; padding:10px 14px; }}
.release .head {{ display:flex; align-items:baseline; gap:12px; margin-bottom:6px; }}
.release h2 {{ margin:0; font:600 18px/1.2 "IBM Plex Sans Condensed","IBM Plex Sans",sans-serif; }}
.release .date {{ color:var(--muted); font-size:12.5px; }}
.badge {{ margin-left:auto; font-size:12px; font-weight:600; border-radius:999px; padding:2px 10px; }}
.badge.pass {{ background:var(--pass-tint); color:var(--pass); }} .badge.fail {{ background:var(--fail-tint); color:var(--fail); }} .badge.warn {{ background:var(--warn-tint); color:var(--warn); }}
table {{ width:100%; border-collapse:collapse; font-size:12.5px; }}
th, td {{ text-align:left; padding:4px 6px; border-bottom:1px solid var(--rule); }}
thead th {{ color:var(--muted); font-weight:600; }} tbody th {{ font-weight:600; overflow-wrap:anywhere; }}
td.pass {{ color:var(--pass); }} td.fail {{ color:var(--fail); font-weight:600; }} td.warn {{ color:var(--warn); }}
.missing {{ margin:6px 0 0; font-size:12.5px; color:var(--warn); }}
.empty {{ color:var(--muted); }}
footer {{ margin-top:auto; padding-top:8px; border-top:1px solid var(--rule); color:var(--muted); font-size:11.5px; }}
footer div {{ display:flex; justify-content:space-between; gap:12px; }} footer .when {{ white-space:nowrap; }} footer .confidential {{ margin:0 0 4px; font-weight:600; color:var(--ink); }}
.print {{ position:fixed; right:20px; bottom:20px; padding:10px 16px; border:0; border-radius:10px; background:var(--violet); color:#fff; font:600 14px inherit; cursor:pointer; box-shadow:0 8px 24px rgb(91 69 224/.35); }}
@media print {{ @page {{ size:A4; margin:0; }} body {{ background:#fff; }} .page {{ margin:0; box-shadow:none; padding:12mm 15mm 9mm; }} .print {{ display:none; }} }}
@media screen and (max-width:820px) {{ .page {{ width:auto; min-height:0; margin:0; padding:20px 16px; }} header {{ flex-direction:column; align-items:flex-start; }} header .for {{ text-align:left; }}
  .release {{ overflow-x:auto; }} }}
</style></head>
<body><main class="page">
<header><div>{f"<div class='brand'>{brand}</div>" if brand else ""}<h1>Release comparison</h1><p>{esc(environment)} · {esc(made)}</p></div>
<div class="for">{who}</div></header>
<p class="intro">The latest releases tested in {esc(environment)}, newest first. "95% within" is the time 95% of responses took or less; the change is from the previous release of the same test.</p>
{body}
<footer>{foot}</footer>
</main>
{script}</body></html>"""


__all__ = ["environments", "releases_for", "render_release_comparison"]
