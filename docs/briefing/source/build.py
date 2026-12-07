"""Build the PerfAgent team briefing: one self-contained HTML file and a PDF.

usage: python build.py <repo> <shots-dir> <out-dir> [cleanup.md]
"""

import base64
import html
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import data  # noqa: E402

repo, shots, out = (Path(arg).resolve() for arg in sys.argv[1:4])
cleanup_md = Path(sys.argv[4]) if len(sys.argv) > 4 else None
here = Path(__file__).parent
esc = html.escape


def inline(text):
    text = esc(text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)  # repo-relative links don't resolve in the briefing
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    return text


def md(source):
    """Small Markdown subset: headings, tables, bullet and numbered lists, paragraphs."""
    out_lines, lines, i = [], source.strip().splitlines(), 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append([cell.strip() for cell in lines[i].strip().strip("|").split("|")])
                i += 1
            head, body = rows[0], [r for r in rows[2:]]
            out_lines.append(
                '<div class="table-wrap"><table><thead><tr>'
                + "".join(f"<th>{inline(c)}</th>" for c in head)
                + "</tr></thead><tbody>"
                + "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in body)
                + "</tbody></table></div>"
            )
            continue
        heading = re.match(r"^(#{2,4}) (.*)", line)
        if heading:
            level = len(heading.group(1)) + 1
            out_lines.append(f"<h{level}>{inline(heading.group(2))}</h{level}>")
        elif re.match(r"^\s*([-*]|\d+\.) ", line):
            ordered = bool(re.match(r"^\s*\d+\.", line))
            items = []
            while i < len(lines) and re.match(r"^\s*([-*]|\d+\.) ", lines[i]):
                items.append(re.sub(r"^\s*([-*]|\d+\.) ", "", lines[i]))
                i += 1
            tag = "ol" if ordered else "ul"
            out_lines.append(f"<{tag}>" + "".join(f"<li>{inline(item)}</li>" for item in items) + f"</{tag}>")
            continue
        elif line.strip():
            out_lines.append(f"<p>{inline(line)}</p>")
        i += 1
    return "\n".join(out_lines)


def image(name, alt):
    path = shots / name
    if not path.exists():
        return f'<div class="missing">Screenshot {esc(name)} unavailable</div>'
    with tempfile.TemporaryDirectory() as tmp:
        jpg = Path(tmp) / "shot.jpg"
        subprocess.run(
            [
                "sips",
                "-s",
                "format",
                "jpeg",
                "-s",
                "formatOptions",
                "72",
                "--resampleWidth",
                "1100",
                str(path),
                "--out",
                str(jpg),
            ],
            check=True,
            capture_output=True,
        )
        encoded = base64.b64encode(jpg.read_bytes()).decode()
    return f'<img src="data:image/jpeg;base64,{encoded}" alt="{esc(alt)}" loading="lazy">'


def pill(status):
    label, tone = data.STATUS[status]
    return f'<span class="pill {tone}">{label}</span>'


counts = {}
for _, items in data.FEATURES:
    for item in items:
        counts[item[2]] = counts.get(item[2], 0) + 1

features_html = ""
for group, items in data.FEATURES:
    rows = "".join(
        f"<tr><td class='num'>{no}</td><td><strong>{esc(name)}</strong><br>{pill(status)}</td>"
        f"<td>{esc(what)}</td><td class='use'>{inline(use)}</td></tr>"
        for no, name, status, what, use in items
    )
    features_html += (
        f"<h3>{esc(group)}</h3><div class='table-wrap'><table class='features'><thead><tr><th>#</th>"
        f"<th>Feature</th><th>What it does</th><th>How to use it</th></tr></thead><tbody>{rows}</tbody></table></div>"
    )

screens_html = "".join(
    f"<figure class='screen'><div class='shot'>{image(file, title)}</div><figcaption><h3>{esc(title)}</h3>"
    f"<p>{esc(purpose)}</p><p class='actions'><span>You can</span> {esc(actions)}</p></figcaption></figure>"
    for title, file, purpose, actions in data.SCREENS
)

summary = f"{counts.get('live', 0)} in use · {counts.get('new', 0)} new this week · {counts.get('partial', 0)} partial · {counts.get('dependency', 0)} need infrastructure · {counts.get('planned', 0)} planned"
data.NUMBERS[0] = (str(sum(counts.values())), "tracked features", summary)
numbers_html = "".join(
    f"<div class='stat'><b>{n}</b><span>{esc(label)}</span><small>{esc(note)}</small></div>"
    for n, label, note in data.NUMBERS
)

status_html = "".join(f"<div class='legend-item'>{pill(key)}<b>{counts.get(key, 0)}</b></div>" for key in data.STATUS)

next_html = "".join(
    f"<tr><td><span class='pill {'danger' if p == 'P0' else 'brand' if p == 'Now' else 'warn' if p == 'P1' else 'muted'}'>{p}</span></td>"
    f"<td><strong>{esc(t)}</strong></td><td>{inline(d)}</td></tr>"
    for p, t, d in data.NEXT
)

codemap_html = md((here / "codemap.md").read_text())
cleanup_html = md(cleanup_md.read_text()) if cleanup_md and cleanup_md.exists() else "<p>Cleanup audit pending.</p>"

flow_svg = (
    """<svg class="flow" viewBox="0 0 1000 150" role="img" aria-labelledby="flowTitle">
<title id="flowTitle">Describe, Review plan, Verify, Run and Report, with approval before load</title>
<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
<path d="M0 0 10 5 0 10z" fill="var(--muted)"/></marker></defs>"""
    + "".join(
        f"""<g transform="translate({20 + i * 196},20)"><rect width="168" height="92" rx="16" fill="var(--{tone}-l)" stroke="var(--{tone})" stroke-width="1.5"/>
<text x="84" y="38" text-anchor="middle" class="step-title">{i + 1} · {title}</text>
<text x="84" y="64" text-anchor="middle" class="step-sub">{sub}</text></g>"""
        + (
            f'<line x1="{190 + i * 196}" y1="66" x2="{214 + i * 196}" y2="66" stroke="var(--muted)" stroke-width="2" marker-end="url(#arrow)"/>'
            if i < 4
            else ""
        )
        for i, (title, sub, tone) in enumerate(
            [
                ("Describe", "purpose, requests, needs", "brand"),
                ("Review plan", "edit · approve", "brand"),
                ("Verify", "no load yet", "info"),
                ("Run", "live metrics", "warn"),
                ("Report", "answer + evidence", "ok"),
            ]
        )
    )
    + """
<text x="500" y="140" text-anchor="middle" class="step-sub">AI proposes · code decides · you approve before any load is sent</text></svg>"""
)

page = (here / "template.html").read_text()
replacements = {
    "AS_OF": data.AS_OF,
    "COMMIT": data.COMMIT,
    "NUMBERS": numbers_html,
    "STATUS_LEGEND": status_html,
    "FEATURES": features_html,
    "SCREENS": screens_html,
    "CODEMAP": codemap_html,
    "CLEANUP": cleanup_html,
    "NEXT": next_html,
    "FLOW": flow_svg,
    "HERO_SHOT": image(
        "release-report.png", "A PerfAgent report leading with the question, the answer and the requirement scorecard"
    ),
}
for key, value in replacements.items():
    page = page.replace("{{" + key + "}}", value)
out.mkdir(parents=True, exist_ok=True)
html_path = out / "PerfAgent-Briefing.html"
html_path.write_text(page)
pdf_path = out / "PerfAgent-Briefing.pdf"
chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
with tempfile.TemporaryDirectory() as profile:
    subprocess.run(
        [
            chrome,
            "--headless=new",
            "--disable-gpu",
            f"--user-data-dir={profile}",
            "--no-pdf-header-footer",
            f"--print-to-pdf={pdf_path}",
            html_path.as_uri(),
        ],
        check=True,
        capture_output=True,
        timeout=180,
    )
print(html_path, html_path.stat().st_size // 1024, "KB")
print(pdf_path, pdf_path.stat().st_size // 1024, "KB")
