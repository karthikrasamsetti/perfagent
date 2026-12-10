"""The measurement trace for the HTML export.

Mirrors frontend/src/workspace/reportTrace.tsx and frontend/src/design/traceGeometry.ts so the
downloaded report shows the same chart and the same sentence as the web report: load stages on
the x axis, sampled p95 on the y axis, the approved p95 requirement dashed, and the first stage
over it marked. Only measured values are plotted; every string is escaped.
"""

from __future__ import annotations

import html
import math

WIDTH, HEIGHT = 640, 260
PAD = {"left": 48, "right": 16, "top": 30, "bottom": 40}


def _finite(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _fmt(value: float) -> str:
    if abs(value) >= 100 or float(value).is_integer():
        return str(round(value))
    return f"{value:.1f}".removesuffix(".0")


def nice_max(value: float) -> float:
    """Round up to 1, 2, 2.5 or 5 times a power of ten."""
    if not value > 0:
        return 1
    power = 10 ** math.floor(math.log10(value))
    for step in (1, 2, 2.5, 5, 10):
        if step * power >= value:
            return step * power
    return 10 * power


def trace_stages(capacity: dict | None) -> tuple[list[dict], float | None]:
    """Stages worth plotting: measured and not ramping down; steady stages only when there are several."""
    stages = [
        s
        for s in (capacity or {}).get("stages") or []
        if isinstance(s, dict)
        and s.get("covered")
        and _finite(s.get("p95_ms"))
        and not (_finite(s.get("start_load")) and _finite(s.get("target_load")) and s["target_load"] < s["start_load"])
    ]
    holds = [s for s in stages if s.get("kind") == "hold"]
    chosen = holds if len(holds) >= 2 else stages
    points = [
        {
            "load": round(s["rps"], 1)
            if _finite(s.get("rps"))
            else s["target_load"]
            if _finite(s.get("target_load"))
            else s.get("index", 0),
            "value": round(s["p95_ms"]),
            "label": str(s.get("planned_load") or f"Stage {s.get('index')}"),
        }
        for s in chosen
    ]
    rule = next(
        (
            r
            for r in (capacity or {}).get("rules") or []
            if isinstance(r, dict)
            and r.get("metric") == "p95_ms"
            and r.get("op") in ("<", "<=")
            and _finite(r.get("limit"))
        ),
        None,
    )
    return (points if len(points) >= 2 else []), (rule["limit"] if rule else None)


def trace_summary(stages: list[dict], limit: float | None, load_unit: str = "req/s") -> str:
    """One sentence that says what the chart shows (same wording as the web report)."""
    measured = [s for s in stages if _finite(s.get("value"))]
    if not measured:
        return "No measurements yet."
    at = lambda s: f"{_fmt(s['load'])} {load_unit}"  # noqa: E731
    val = lambda v: f"{_fmt(v)} ms"  # noqa: E731
    first, last = measured[0], measured[-1]
    if limit is None:
        if len(measured) == 1:
            return f"p95 was {val(first['value'])} at {at(first)}."
        return f"p95 went from {val(first['value'])} at {at(first)} to {val(last['value'])} at {at(last)}."
    breach = next((i for i, s in enumerate(stages) if _finite(s.get("value")) and s["value"] > limit), -1)
    if breach < 0:
        return f"p95 stayed under {val(limit)} at every stage up to {at(last)}."
    before = [s for s in stages[:breach] if _finite(s.get("value"))]
    if not before:
        return f"p95 was already over {val(limit)} at {at(stages[breach])}, reaching {val(stages[breach]['value'])}."
    return (
        f"p95 stayed under {val(limit)} up to {at(before[-1])} "
        f"and reached {val(stages[breach]['value'])} at {at(stages[breach])}."
    )


def trace_html(capacity: dict | None) -> str:
    """A <figure> with the trace as inline SVG and its summary as the caption, or "" when nothing to plot."""
    stages, limit = trace_stages(capacity)
    if not stages:
        return ""
    esc = html.escape
    left, right = PAD["left"], WIDTH - PAD["right"]
    top, bottom = PAD["top"], HEIGHT - PAD["bottom"]
    y_max = nice_max(max([limit * 1.2 if limit is not None else 0] + [s["value"] * 1.1 for s in stages] + [1]))
    slot = (right - left) / (len(stages) - 1)
    x_at = lambda i: left + i * slot  # noqa: E731
    y_at = lambda v: bottom - (v / y_max) * (bottom - top)  # noqa: E731
    breach = next((i for i, s in enumerate(stages) if limit is not None and s["value"] > limit), -1)

    grid = "".join(
        f'<line x1="{left}" x2="{right}" y1="{y_at(y_max * f):.1f}" y2="{y_at(y_max * f):.1f}" class="g"/>'
        f'<text x="{left - 10}" y="{y_at(y_max * f) + 4:.1f}" text-anchor="end" class="t">{_fmt(y_max * f)}</text>'
        for f in (0, 0.25, 0.5, 0.75, 1)
    )
    anchor_at = lambda i: "start" if i == 0 else "end" if i == len(stages) - 1 else "middle"  # noqa: E731
    ticks = "".join(
        f'<text x="{x_at(i):.1f}" y="{bottom + 22}" text-anchor="{anchor_at(i)}" class="t">{esc(s["label"])}</text>'
        for i, s in enumerate(stages)
    )
    held = [(x_at(i), y_at(s["value"])) for i, s in enumerate(stages) if breach < 0 or i < breach]
    over = [(x_at(i), y_at(s["value"])) for i, s in enumerate(stages) if 0 <= breach <= i]
    path = lambda pts: " ".join(f"{'L' if i else 'M'}{x:.1f} {y:.1f}" for i, (x, y) in enumerate(pts))  # noqa: E731
    lines = f'<path d="{path(held)}" class="held"/>' if len(held) >= 2 else ""
    if over:
        lines += f'<path d="{path(held[-1:] + over)}" class="over"/>'
    dots = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" class="held-dot"/>' for x, y in held)
    dots += "".join(
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{6 if i == 0 else 3.5}" class="over-dot"/>'
        for i, (x, y) in enumerate(over)
    )
    requirement = (
        f'<line x1="{left}" x2="{right}" y1="{y_at(limit):.1f}" y2="{y_at(limit):.1f}" class="limit"/>'
        f'<text x="{left + 6}" y="{y_at(limit) - 7:.1f}" class="lt">Requirement: under {_fmt(limit)} ms</text>'
        if limit is not None
        else ""
    )
    marker = ""
    if over:
        x, y = over[0]
        anchor = "end" if x - left > 150 else "start"
        marker = (
            f'<text x="{x - 12 if anchor == "end" else x + 12:.1f}" y="{max(y - 12, top + 12):.1f}" text-anchor="{anchor}" '
            f'class="mk">Broke at {esc(stages[breach]["label"])}</text>'
        )
    summary = esc(trace_summary(stages, limit))
    return (
        '<figure class="trace"><figcaption class="trace-title">p95 latency by load stage</figcaption>'
        f'<svg viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-label="{summary}">'
        "<style>.g{stroke:#d8dfe6}.t{fill:#54606e;font:12px sans-serif}.limit{stroke:#172330;stroke-width:1.5;stroke-dasharray:6 5}"
        ".lt{fill:#172330;font:500 12px sans-serif}.held{fill:none;stroke:#5b45e0;stroke-width:2.5}"
        ".over{fill:none;stroke:#c2312f;stroke-width:2.5}.held-dot{fill:#fff;stroke:#5b45e0;stroke-width:2}"
        ".over-dot{fill:#c2312f}.mk{fill:#962220;font:600 13px sans-serif}</style>"
        f"{grid}{ticks}"
        f'<text x="{left - 10}" y="{top - 16}" text-anchor="end" class="t">ms</text>'
        f"{requirement}{lines}{dots}{marker}</svg>"
        f'<p class="trace-summary">{summary}</p></figure>'
    )
