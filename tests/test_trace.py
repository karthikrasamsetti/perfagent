"""The HTML export's measurement trace matches the web report's stages and wording."""

from perfagent.analyzer.trace import nice_max, trace_html, trace_stages, trace_summary


def _stage(index, kind, start, target, rps, p95, covered=True):
    planned = f"{target} req/s" if kind == "hold" else f"{start} → {target} req/s"
    return {
        "index": index,
        "kind": kind,
        "start_load": start,
        "target_load": target,
        "unit": "req/s",
        "planned_load": planned,
        "covered": covered,
        "rps": rps,
        "p95_ms": p95,
    }


BREAKING = {
    "rules": [{"metric": "p95_ms", "op": "<", "limit": 200, "label": "p95 < 200 ms"}],
    "stages": [
        _stage(1, "hold", 5, 5, 5, 82),
        _stage(2, "hold", 10, 10, 10, 96),
        _stage(3, "hold", 15, 15, 15, 141),
        _stage(4, "hold", 20, 20, 20, 255),
    ],
}


def test_nice_max_matches_the_web_axis():
    assert [nice_max(v) for v in (0, 87, 240, 451, 1200)] == [1, 100, 250, 500, 2000]


def test_stage_selection_matches_the_web_report():
    stages, limit = trace_stages(
        {
            "stages": [
                _stage(1, "ramp", 0, 20, 9.83, 96.4),
                _stage(2, "hold", 20, 20, 20.1, 121),
                _stage(3, "ramp", 20, 0, 8.7, 88),
            ]
        }
    )
    assert limit is None
    assert [s["load"] for s in stages] == [9.8, 20.1]
    assert [s["value"] for s in stages] == [96, 121]
    assert trace_stages(None) == ([], None)


def test_summary_uses_the_web_wording():
    stages, limit = trace_stages(BREAKING)
    assert trace_summary(stages, limit) == "p95 stayed under 200 ms up to 15 req/s and reached 255 ms at 20 req/s."
    assert trace_summary(stages[:3], limit) == "p95 stayed under 200 ms at every stage up to 15 req/s."
    assert trace_summary(stages[:2], None) == "p95 went from 82 ms at 5 req/s to 96 ms at 10 req/s."


def test_html_draws_the_breach_and_escapes_labels():
    section = trace_html(BREAKING)
    assert section.startswith('<figure class="trace">')
    assert "Requirement: under 200 ms" in section and "Broke at 20 req/s" in section
    assert 'class="over"' in section and section.count('class="over-dot"') == 1
    hostile = {
        "stages": [
            _stage(1, "hold", 5, 5, 5, 80),
            {**_stage(2, "hold", 10, 10, 10, 90), "planned_load": "<script>x</script>"},
        ]
    }
    assert "<script>x" not in trace_html(hostile) and "&lt;script&gt;" in trace_html(hostile)
    assert trace_html({"stages": [_stage(1, "hold", 5, 5, 5, 80)]}) == ""
