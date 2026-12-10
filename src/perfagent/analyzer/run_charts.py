# ruff: noqa: E501
"""Run charts for the HTML export (R5): inline SVG, no script, CSP-safe.

Mirrors frontend/src/design/RunCharts.tsx so the downloaded report shows the same charts as
the web report, drawn from the per-interval series the aggregator records
(``snapshot["timeline"]``, see perfagent/stats/timeline.py) and the latency histogram.

Every chart is a <figure> with a caption, an SVG with role="img" and a <title>, a one-line
text summary, and a legend whenever there is more than one series. Series are also told
apart without colour: percentile lines carry direct labels, error classes are listed with
their counts, check rows print their pass rate. Marks carry <title> elements, which browsers
show on hover without any script. Every string is escaped.
"""

from __future__ import annotations

import html
import math

from perfagent.analyzer.trace import nice_max

WIDTH = 640
PAD_LEFT, PAD_RIGHT, PAD_TOP = 56, 44, 28
esc = html.escape

# Light theme values; RunCharts.tsx uses the same ones (with dark variants) as CSS variables.
COLORS = {
    "p50": "#9a8cf0",
    "p95": "#5b45e0",
    "p99": "#2a1b7d",
    "users": "#8794a3",
    "users_fill": "#e6eaef",
    "rps": "#5b45e0",
    "sent": "#178f80",
    "received": "#5b45e0",
    "5xx": "#c2312f",
    "4xx": "#2f6fb5",
    "0": "#b98a00",
    "pass": "#17804b",
    "fail": "#c2312f",
    "grid": "#d8dfe6",
    "text": "#54606e",
    "ink": "#172330",
}
DASH, DASH_SHORT = ' stroke-dasharray="5 4"', ' stroke-dasharray="4 3"'
ERROR_CLASSES = (("5xx", "Server errors (5xx)"), ("4xx", "Client errors (4xx)"), ("0", "No response"))

STYLE = (
    "<style>.rc-g{stroke:#d8dfe6}.rc-a{stroke:#8794a3}.rc-t{fill:#54606e;font:11px sans-serif}"
    ".rc-l{fill:#172330;font:600 11px sans-serif}.rc-line{fill:none;stroke-width:2;stroke-linejoin:round;stroke-linecap:round}"
    "</style>"
)


def _finite(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def fmt_num(value: float) -> str:
    if not _finite(value):
        return "-"
    if abs(value) >= 1000:
        return f"{value:,.0f}"
    if abs(value) >= 100 or float(value).is_integer():
        return str(round(value))
    if abs(value) >= 10:
        return f"{value:.1f}".removesuffix(".0")
    return f"{value:.2f}".rstrip("0").rstrip(".")


def fmt_time(seconds: float) -> str:
    seconds = int(round(seconds))
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        minutes, rest = divmod(seconds, 60)
        return f"{minutes}m" + (f" {rest}s" if rest else "")
    hours, rest = divmod(seconds, 3600)
    return f"{hours}h" + (f" {rest // 60}m" if rest // 60 else "")


def fmt_bytes_rate(value: float) -> str:
    for unit, size in (("MB/s", 1e6), ("KB/s", 1e3)):
        if value >= size:
            return f"{fmt_num(value / size)} {unit}"
    return f"{fmt_num(value)} B/s"


def time_ticks(end: float) -> list[float]:
    for step in (1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200):
        if end / step <= 6:
            return [step * i for i in range(int(end // step) + 1)]
    return [0, end]


def value_ticks(maximum: float, count: int = 4) -> tuple[list[float], float]:
    top = nice_max(maximum) if maximum > 0 else 1
    return [top * i / count for i in range(count + 1)], top


def integer_ticks(end: float) -> list[float]:
    """Whole-number ticks (for counts such as virtual users), at most about six."""
    step = max(1, math.ceil(nice_max(end / 5))) if end > 0 else 1
    return [step * i for i in range(int(end // step) + 1)]


class _Plot:
    """One plotting area with a time (or value) x axis and a linear y axis from zero."""

    def __init__(
        self,
        x_max: float,
        y_max: float,
        top: float,
        height: float,
        *,
        time_axis: bool = True,
        y_unit: str = "",
        x_labels: bool = True,
        y_ticks: int = 4,
    ):
        self.x_max = x_max or 1
        self.ticks, self.y_top = value_ticks(y_max, y_ticks)
        self.top, self.bottom = top, top + height
        self.left, self.right = PAD_LEFT, WIDTH - PAD_RIGHT
        self.time_axis, self.y_unit, self.x_labels = time_axis, y_unit, x_labels

    def x(self, value: float) -> float:
        return self.left + value / self.x_max * (self.right - self.left)

    def y(self, value: float) -> float:
        return self.bottom - value / self.y_top * (self.bottom - self.top)

    def axes(self) -> str:
        out = []
        for tick in self.ticks:
            y = self.y(tick)
            out.append(
                f'<line x1="{self.left}" x2="{self.right}" y1="{y:.1f}" y2="{y:.1f}" class="rc-g"/>'
                f'<text x="{self.left - 8}" y="{y + 4:.1f}" text-anchor="end" class="rc-t">{fmt_num(tick)}</text>'
            )
        out.append(
            f'<text x="{self.left - 8}" y="{self.top - 12:.1f}" text-anchor="end" class="rc-t">{esc(self.y_unit)}</text>'
            if self.y_unit
            else ""
        )
        out.append(f'<line x1="{self.left}" x2="{self.right}" y1="{self.bottom}" y2="{self.bottom}" class="rc-a"/>')
        if self.x_labels:
            ticks = time_ticks(self.x_max) if self.time_axis else integer_ticks(self.x_max)
            for tick in ticks:
                if tick > self.x_max * 1.001:
                    continue
                anchor = "start" if tick == 0 else "end" if tick >= self.x_max * 0.97 else "middle"
                label = fmt_time(tick) if self.time_axis else fmt_num(tick)
                out.append(
                    f'<text x="{self.x(tick):.1f}" y="{self.bottom + 16}" text-anchor="{anchor}" class="rc-t">{label}</text>'
                )
        return "".join(out)


def _paths(coords: list[tuple[float, float] | None]) -> str:
    """An SVG path that breaks at missing values."""
    parts, pen = [], False
    for point in coords:
        if point is None:
            pen = False
            continue
        parts.append(f"{'L' if pen else 'M'}{point[0]:.1f} {point[1]:.1f}")
        pen = True
    return " ".join(parts)


def _legend(items: list[tuple[str, str, str]]) -> str:
    """items: (label, colour, kind) where kind is line, dash or box."""
    if len(items) < 2:
        return ""
    cells = []
    for label, color, kind in items:
        mark = (
            f'<svg width="18" height="10" aria-hidden="true"><line x1="1" x2="17" y1="5" y2="5" stroke="{color}" '
            f'stroke-width="{3 if kind == "bold" else 2}"{DASH_SHORT if kind == "dash" else ""}/></svg>'
            if kind != "box"
            else f'<svg width="12" height="12" aria-hidden="true"><rect width="12" height="12" rx="3" fill="{color}"/></svg>'
        )
        cells.append(f"<li>{mark} {esc(label)}</li>")
    return f'<ul class="rc-legend">{"".join(cells)}</ul>'


def _figure(key: str, title: str, summary: str, body: str, height: float, legend: str = "") -> str:
    return (
        f'<figure class="rc" aria-labelledby="rc-{key}-t">'
        f'<figcaption id="rc-{key}-t">{esc(title)}</figcaption>{legend}'
        f'<svg viewBox="0 0 {WIDTH} {height:.0f}" role="img" aria-labelledby="rc-{key}-t rc-{key}-s">'
        f"<title>{esc(title)}</title>{STYLE}{body}</svg>"
        f'<p class="rc-summary" id="rc-{key}-s">{esc(summary)}</p></figure>'
    )


def _span(points: list[dict]) -> float:
    last = points[-1]
    return last["t"] + last.get("seconds", 1)


def _mid(point: dict) -> float:
    return point["t"] + point.get("seconds", 1) / 2


def _direct_labels(entries: list[tuple[str, float, str]], x: float) -> str:
    """Right-edge labels for lines, nudged apart so they never overlap."""
    ordered = sorted(entries, key=lambda e: e[1])
    placed: list[float] = []
    for _, y, _ in ordered:
        placed.append(max(y, placed[-1] + LABEL_GAP) if placed else y)
    if placed:  # keep the group centred on the lines it names
        shift = sum(e[1] for e in ordered) / len(ordered) - sum(placed) / len(placed)
        placed = [y + shift for y in placed]
    return "".join(
        f'<text x="{x + 6:.1f}" y="{y + 4:.1f}" class="rc-l" fill="{color}">{esc(label)}</text>'
        for (label, _, color), y in zip(ordered, placed, strict=False)
    )


LABEL_GAP = 15  # px between line labels at the right edge; 12 px text needs the room


def latency_chart(points: list[dict], phases: list[dict] | None = None) -> str:
    measured = [p for p in points if _finite(p.get("p95"))]
    if not measured:
        return ""
    end = _span(points)
    peak = max(p.get("p99") or p["p95"] for p in measured)
    top = _Plot(end, peak * 1.08, PAD_TOP + 8, 170, y_unit="ms", x_labels=False)
    users = [p.get("vus") for p in points if _finite(p.get("vus"))]
    strip = _Plot(end, max(users or [1]), top.bottom + 40, 56, y_unit="users", y_ticks=2)
    body = [top.axes(), strip.axes()]
    for phase in phases or []:
        if _finite(phase.get("end_s")) and 0 < phase["end_s"] < end:
            x = top.x(phase["end_s"])
            body.append(
                f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{top.top}" y2="{strip.bottom}" stroke="#8794a3" stroke-dasharray="3 4"/>'
            )
    labels = []
    for key, width in (("p50", 1.75), ("p95", 2.5), ("p99", 1.75)):
        coords = [(top.x(_mid(p)), top.y(p[key])) if _finite(p.get(key)) else None for p in points]
        body.append(
            f'<path d="{_paths(coords)}" class="rc-line" stroke="{COLORS[key]}" stroke-width="{width}"'
            f"{DASH if key == 'p99' else ''}/>"
        )
        last = next((c for c in reversed(coords) if c), None)
        if last:
            labels.append((key, last[1], COLORS[key]))
    body.append(_direct_labels(labels, top.right))
    # Users: a stepped area in its own strip below, on its own axis (never a second y-scale on one plot).
    steps, area = [], []
    for p in points:
        if _finite(p.get("vus")):
            x0, x1, y = strip.x(p["t"]), strip.x(p["t"] + p.get("seconds", 1)), strip.y(p["vus"])
            steps += [(x0, y), (x1, y)]
            area.append(
                f'<rect x="{x0:.1f}" y="{y:.1f}" width="{max(0.5, x1 - x0):.1f}" height="{strip.bottom - y:.1f}" '
                f'fill="{COLORS["users_fill"]}"><title>{fmt_time(p["t"])}: {fmt_num(p["vus"])} users</title></rect>'
            )
        else:
            steps.append(None)
    body += area
    body.append(f'<path d="{_paths(steps)}" class="rc-line" stroke="{COLORS["users"]}" stroke-width="1.5"/>')
    for p in measured:
        body.append(
            f'<rect x="{top.x(p["t"]):.1f}" y="{top.top}" width="{max(1, top.x(p["t"] + p.get("seconds", 1)) - top.x(p["t"])):.1f}" '
            f'height="{top.bottom - top.top}" fill="transparent"><title>{fmt_time(p["t"])}: p50 {fmt_num(p.get("p50"))} ms, '
            f"p95 {fmt_num(p['p95'])} ms, p99 {fmt_num(p.get('p99'))} ms"
            f"{', ' + fmt_num(p['vus']) + ' users' if _finite(p.get('vus')) else ''}</title></rect>"
        )
    worst = max(measured, key=lambda p: p["p95"])
    summary = (
        f"p95 ranged from {fmt_num(min(p['p95'] for p in measured))} to {fmt_num(worst['p95'])} ms "
        f"(highest at {fmt_time(worst['t'])}); p99 peaked at {fmt_num(peak)} ms."
    )
    if users:
        summary += f" Virtual users peaked at {fmt_num(max(users))}."
    legend = _legend(
        [
            ("p50", COLORS["p50"], "line"),
            ("p95", COLORS["p95"], "bold"),
            ("p99", COLORS["p99"], "dash"),
            ("Virtual users (lower panel)", COLORS["users"], "line"),
        ]
    )
    return _figure(
        "latency", "Response time over time, with virtual users", summary, "".join(body), strip.bottom + 26, legend
    )


def throughput_users_chart(points: list[dict]) -> str:
    pairs = [
        (p["vus"], p["rps"], p["t"])
        for p in points[:-1] or points
        if _finite(p.get("vus")) and p["vus"] > 0 and _finite(p.get("rps"))
    ]
    if len(pairs) < 2:
        return ""
    plot = _Plot(
        max(u for u, _, _ in pairs) * 1.05,
        max(r for _, r, _ in pairs) * 1.08,
        PAD_TOP + 8,
        170,
        time_axis=False,
        y_unit="req/s",
    )
    body = [
        plot.axes(),
        f'<text x="{plot.right}" y="{plot.bottom + 32}" text-anchor="end" class="rc-t">virtual users</text>',
    ]
    for users, rps, t in pairs:
        body.append(
            f'<circle cx="{plot.x(users):.1f}" cy="{plot.y(rps):.1f}" r="4" fill="{COLORS["rps"]}" fill-opacity=".55" '
            f'stroke="#fff" stroke-width="1"><title>{fmt_time(t)}: {fmt_num(users)} users, {fmt_num(rps)} req/s</title></circle>'
        )
    by_users: dict[float, list[float]] = {}
    for users, rps, _ in pairs:
        by_users.setdefault(users, []).append(rps)
    low, high = min(by_users), max(by_users)
    mean = lambda values: sum(values) / len(values)  # noqa: E731
    users = lambda n: f"{fmt_num(n)} {'user' if n == 1 else 'users'}"  # noqa: E731
    summary = (
        f"Each dot is one {fmt_time(points[0].get('seconds', 1))} interval. At {users(low)} the run averaged "
        f"{fmt_num(mean(by_users[low]))} req/s; at {users(high)}, {fmt_num(mean(by_users[high]))} req/s."
    )
    return _figure("throughput", "Throughput against virtual users", summary, "".join(body), plot.bottom + 40)


def _error_class(status: str) -> str:
    return "0" if status == "0" else "5xx" if status.startswith("5") else "4xx"


def errors_chart(points: list[dict]) -> str:
    totals: dict[str, dict[str, int]] = {}
    for p in points:
        for status, count in (p.get("errors") or {}).items():
            totals.setdefault(_error_class(status), {}).setdefault(status, 0)
            totals[_error_class(status)][status] += count
    if not totals:
        return ""
    stacks = []
    for p in points:
        by_class = {}
        for status, count in (p.get("errors") or {}).items():
            by_class[_error_class(status)] = by_class.get(_error_class(status), 0) + count
        stacks.append(by_class)
    end = _span(points)
    plot = _Plot(end, max(sum(s.values()) for s in stacks), PAD_TOP + 8, 170, y_unit="responses")
    body = [plot.axes()]
    for p, stack in zip(points, stacks, strict=True):
        x0, x1 = plot.x(p["t"]), plot.x(p["t"] + p.get("seconds", 1))
        width = max(1.0, x1 - x0 - (2 if x1 - x0 > 4 else 0.5))
        base = 0
        for key, label in ERROR_CLASSES:
            count = stack.get(key)
            if not count:
                continue
            y_top, y_base = plot.y(base + count), plot.y(base)
            body.append(
                f'<rect x="{x0:.1f}" y="{y_top:.1f}" width="{width:.1f}" height="{max(0.5, y_base - y_top - 1):.1f}" '
                f'fill="{COLORS[key]}"><title>{fmt_time(p["t"])}: {count} {esc(label.lower())}</title></rect>'
            )
            base += count
    legend_items, parts = [], []
    for key, label in ERROR_CLASSES:
        if key in totals:
            codes = ", ".join(f"{code} × {count}" for code, count in sorted(totals[key].items()))
            legend_items.append((f"{label}: {codes}", COLORS[key], "box"))
            parts.append(f"{label.lower()} {sum(totals[key].values())} ({codes})")
    legend = (
        _legend(legend_items)
        if len(legend_items) > 1
        else f'<ul class="rc-legend"><li>{esc(legend_items[0][0])}</li></ul>'
    )
    summary = "Error responses by interval: " + "; ".join(parts) + "."
    return _figure("errors", "Errors over time by status code", summary, "".join(body), plot.bottom + 26, legend)


def histogram_chart(histogram: dict | None, latency: dict | None) -> str:
    if not histogram or not histogram.get("counts"):
        return ""
    counts, start, step = histogram["counts"], histogram["start_ms"], histogram["bin_ms"]
    over = histogram.get("over") or 0
    slots = len(counts) + (1 if over else 0)
    end = start + len(counts) * step
    plot = _Plot(
        slots, max(counts + [over]) * 1.1, PAD_TOP + 16, 160, time_axis=False, y_unit="requests", x_labels=False
    )
    slot = (plot.right - plot.left) / slots
    body = [plot.axes()]
    for index, count in enumerate(counts):
        low = start + index * step
        x = plot.left + index * slot
        body.append(
            f'<rect x="{x + 1:.1f}" y="{plot.y(count):.1f}" width="{max(1, slot - 2):.1f}" height="{plot.bottom - plot.y(count):.1f}" '
            f'rx="{min(3, slot / 4):.1f}" fill="{COLORS["p95"]}" fill-opacity=".75"><title>{fmt_num(low)}–{fmt_num(low + step)} ms: '
            f"{count} requests</title></rect>"
        )
    if over:
        x = plot.left + len(counts) * slot
        body.append(
            f'<rect x="{x + 1:.1f}" y="{plot.y(over):.1f}" width="{max(1, slot - 2):.1f}" height="{plot.bottom - plot.y(over):.1f}" '
            f'fill="{COLORS["p99"]}" fill-opacity=".35" stroke="{COLORS["p99"]}" stroke-dasharray="3 2"><title>Slower than {fmt_num(end)} ms: '
            f"{over} requests (slowest {fmt_num(histogram.get('max_ms'))} ms)</title></rect>"
        )
    every = max(1, math.ceil(len(counts) / 6))
    for index in range(0, len(counts) + 1, every):
        body.append(
            f'<text x="{plot.left + index * slot:.1f}" y="{plot.bottom + 16}" text-anchor="middle" class="rc-t">'
            f"{fmt_num(start + index * step)}</text>"
        )
    if over:
        body.append(f'<text x="{plot.right:.1f}" y="{plot.bottom + 16}" text-anchor="end" class="rc-t">slower</text>')
    body.append(
        f'<text x="{plot.right}" y="{plot.bottom + 32}" text-anchor="end" class="rc-t">response time (ms)</text>'
    )
    marks = []
    for key in ("p50", "p95", "p99"):
        value = (latency or {}).get(f"{key}_ms")
        if _finite(value) and start <= value <= end:
            x = plot.left + (value - start) / step * slot
            marks.append((key, x, value))
    last_x = -100.0
    for key, x, value in marks:
        y = plot.top - 4 if x - last_x > 46 else plot.top + 8
        body.append(
            f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{plot.top}" y2="{plot.bottom}" stroke="{COLORS["ink"]}" stroke-dasharray="4 3"/>'
            f'<text x="{x + 3:.1f}" y="{y:.1f}" class="rc-l">{key} {fmt_num(value)}</text>'
        )
        last_x = x
    total = histogram.get("total") or sum(counts) + over
    summary = f"{total} requests in {fmt_num(step)} ms bins from {fmt_num(start)} ms." + (
        f" {over} were slower than {fmt_num(end)} ms (slowest {fmt_num(histogram.get('max_ms'))} ms)." if over else ""
    )
    if latency and _finite(latency.get("p50_ms")):
        summary += f" p50 {fmt_num(latency['p50_ms'])} ms, p95 {fmt_num(latency.get('p95_ms'))} ms, p99 {fmt_num(latency.get('p99_ms'))} ms."
    return _figure("histogram", "Latency distribution", summary, "".join(body), plot.bottom + 40)


def data_chart(points: list[dict]) -> str:
    if not any(p.get("sent") or p.get("received") for p in points):
        return ""
    end = _span(points)
    rates = {key: [p.get(key, 0) / max(p.get("seconds", 1), 1) for p in points] for key in ("sent", "received")}
    peak = max(rates["sent"] + rates["received"])
    unit, size = next(((u, s) for u, s in (("MB/s", 1e6), ("KB/s", 1e3)) if peak >= s), ("B/s", 1))
    plot = _Plot(end, peak / size * 1.08, PAD_TOP + 8, 150, y_unit=unit)
    body = [plot.axes()]
    labels = []
    for key, dash in (("received", False), ("sent", True)):
        coords = [(plot.x(_mid(p)), plot.y(value / size)) for p, value in zip(points, rates[key], strict=True)]
        body.append(f'<path d="{_paths(coords)}" class="rc-line" stroke="{COLORS[key]}"{DASH if dash else ""}/>')
        labels.append((key, coords[-1][1], COLORS[key]))
    body.append(_direct_labels(labels, plot.right))
    seconds = sum(p.get("seconds", 1) for p in points) or 1
    total = {key: sum(p.get(key, 0) for p in points) for key in ("sent", "received")}
    summary = (
        f"Received {fmt_bytes_rate(total['received'] / seconds)} and sent {fmt_bytes_rate(total['sent'] / seconds)} on average; "
        f"received peaked at {fmt_bytes_rate(max(rates['received']))}."
    )
    legend = _legend([("Received", COLORS["received"], "line"), ("Sent", COLORS["sent"], "dash")])
    return _figure("data", "Data sent and received", summary, "".join(body), plot.bottom + 26, legend)


def checks_chart(checks: list[dict] | None) -> str:
    rows = [c for c in checks or [] if isinstance(c, dict) and (c.get("total") or 0) > 0]
    if not rows:
        return ""
    rows = sorted(rows, key=lambda c: (c.get("passed", 0) / c["total"], str(c.get("name"))))[:20]
    row_h, label_w, bar_w = 26, 230, 250
    body = []
    for index, check in enumerate(rows):
        y = 10 + index * row_h
        rate = check.get("passed", 0) / check["total"]
        name = str(check.get("name") or "(unnamed check)")
        shown = name if len(name) <= 34 else name[:33] + "…"
        passed_w = bar_w * rate
        body.append(
            f'<text x="0" y="{y + 13}" class="rc-t" fill="#172330">{esc(shown)}<title>{esc(name)}</title></text>'
            f'<rect x="{label_w}" y="{y + 3}" width="{bar_w}" height="12" rx="4" fill="{COLORS["fail"]}" fill-opacity="{0.85 if rate < 1 else 0}"/>'
            f'<rect x="{label_w}" y="{y + 3}" width="{passed_w:.1f}" height="12" rx="4" fill="{COLORS["pass"]}"/>'
            f'<text x="{label_w + bar_w + 10}" y="{y + 13}" class="rc-l">{"✓" if rate == 1 else "✕"} {fmt_num(rate * 100)}% '
            f'<tspan class="rc-t">({check.get("passed", 0)} of {check["total"]})</tspan></text>'
        )
    failing = [c for c in rows if c.get("failed")]
    summary = (
        "1 check; it passed every time."
        if not failing and len(rows) == 1
        else f"{len(rows)} checks; all passed every time."
        if not failing
        else f"{len(failing)} of {len(rows)} checks failed at least once; lowest pass rate "
        f"{fmt_num(rows[0].get('passed', 0) / rows[0]['total'] * 100)}% ({rows[0].get('name')})."
    )
    legend = _legend([("Passed", COLORS["pass"], "box"), ("Failed", COLORS["fail"], "box")])
    return _figure("checks", "Check pass rate per check", summary, "".join(body), 16 + len(rows) * row_h, legend)


def sparkline(values: list, width: int = 120, height: int = 28, label: str = "") -> str:
    known = [(i, v) for i, v in enumerate(values) if _finite(v)]
    if len(known) < 2:
        return '<span class="rc-t">-</span>'
    top = max(v for _, v in known) or 1
    count = max(1, len(values) - 1)
    coords = [
        (2 + i / count * (width - 4), height - 3 - (v / top) * (height - 6)) if _finite(v) else None
        for i, v in enumerate(values)
    ]
    last = known[-1]
    lx, ly = 2 + last[0] / count * (width - 4), height - 3 - (last[1] / top) * (height - 6)
    return (
        f'<svg class="rc-spark" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{esc(label)}">'
        f'<path d="{_paths(coords)}" fill="none" stroke="{COLORS["p95"]}" stroke-width="1.5" stroke-linejoin="round"/>'
        f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="2.5" fill="{COLORS["p95"]}"/></svg>'
    )


def endpoint_table(timeline: dict | None, per_endpoint: list[dict] | None) -> str:
    series = {e.get("name"): e for e in (timeline or {}).get("endpoints") or []}
    rows = []
    for endpoint in sorted(per_endpoint or [], key=lambda e: -(e.get("p95_ms") or 0)):
        name = str(endpoint.get("name"))
        p95_series = (series.get(name) or {}).get("p95") or []
        known = [v for v in p95_series if _finite(v)]
        label = (
            f"{name}: p95 over time from {fmt_num(known[0])} to {fmt_num(known[-1])} ms, highest {fmt_num(max(known))} ms"
            if len(known) >= 2
            else f"{name}: not enough intervals for a trend"
        )
        errors = (
            ", ".join(
                f"{code} × {count}"
                for code, count in sorted((endpoint.get("status_codes") or {}).items())
                if code == "0" or code >= "400"
            )
            or "none"
        )
        rows.append(
            f"<tr><th scope='row'>{esc(name)}</th><td>{fmt_num(endpoint.get('requests') or 0)}</td>"
            f"<td>{fmt_num(endpoint.get('p95_ms'))} ms</td><td>{esc(errors)}</td><td>{sparkline(p95_series, label=label)}</td></tr>"
        )
    if not rows:
        return ""
    return (
        "<figure class='rc rc-table'><figcaption>Endpoints, slowest first, with p95 over time</figcaption>"
        "<div class='table-scroll'><table><thead><tr><th scope='col'>Endpoint</th><th scope='col'>Requests</th>"
        "<th scope='col'>p95</th><th scope='col'>Error responses</th><th scope='col'>p95 over time</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></div></figure>"
    )


CSS = (
    ".run-charts{display:grid;gap:14px}.rc{margin:0;padding:12px 14px;border:1px solid #d8dfe6;border-radius:12px;background:#fff;break-inside:avoid}"
    ".rc figcaption{font-weight:650;font-size:14px}.rc svg{display:block;width:100%;height:auto;max-width:720px}"
    ".rc .rc-spark{width:120px;display:inline-block}.rc-summary{color:#54606e;font-size:13px;margin:6px 0 0}"
    ".rc-legend{list-style:none;display:flex;flex-wrap:wrap;gap:4px 14px;padding:0;margin:6px 0;font-size:12px;color:#172330}"
    ".rc-legend li{display:flex;align-items:center;gap:5px}.rc-legend svg{width:auto;display:inline}"
    ".rc-table td,.rc-table th{vertical-align:middle}.rc-table tbody th{background:none;color:#172330;font-weight:600}"
)


def run_charts_html(snapshot: dict | None, phases: list[dict] | None = None) -> str:
    """The run charts section, or "" when the run recorded no per-interval series."""
    snapshot = snapshot or {}
    timeline = snapshot.get("timeline") or {}
    points = [p for p in timeline.get("points") or [] if isinstance(p, dict) and _finite(p.get("t"))]
    charts = []
    if points:
        charts += [latency_chart(points, phases), throughput_users_chart(points), errors_chart(points)]
    charts.append(histogram_chart(snapshot.get("latency_histogram"), snapshot.get("latency")))
    if points:
        charts.append(endpoint_table(timeline, snapshot.get("per_endpoint")))
    charts.append(checks_chart(snapshot.get("checks")))
    if points:
        charts.append(data_chart(points))
    charts = [chart for chart in charts if chart]
    if not charts:
        return ""
    interval = f"{timeline.get('bucket_seconds', 1)}-second intervals" if points else "the whole run"
    return (
        f'<section class="run-charts" aria-labelledby="run-charts-title"><h2 id="run-charts-title">Run charts</h2>'
        f'<p class="rc-summary">Measured in {esc(interval)}, from the time each request finished. Hover a mark for its value.</p>'
        + "".join(charts)
        + "</section>"
    )
