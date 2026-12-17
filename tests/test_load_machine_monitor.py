"""The report says when the load machine, not the site, was the limit (S2c)."""

from __future__ import annotations

import os

import pytest

from perfagent.analyzer.diagnostics import diagnose
from perfagent.runner.load_machine import LoadMachineMonitor, _cpu_seconds, read_process


@pytest.mark.parametrize(
    ("text", "seconds"),
    [("0:01.84", 1.84), ("01:02:03", 3723.0), ("2-01:02:03", 2 * 86_400 + 3723.0), ("12:30.5", 750.5)],
)
def test_ps_cpu_time_forms(text, seconds):
    assert _cpu_seconds(text) == pytest.approx(seconds)


def _monitor(readings, loads=None, memory_mb=16_384):
    clock = iter(range(0, 1000, 5))
    readings = iter(readings)
    loads = iter(loads or [0.5] * 50)
    return LoadMachineMonitor(
        1,
        cores=4,
        memory_mb=memory_mb,
        reader=lambda _pid: next(readings),
        load_average=lambda: next(loads),
        clock=lambda: next(clock),
    )


def test_a_quiet_machine_is_not_called_the_bottleneck():
    monitor = _monitor([(0, 200), (1, 210), (2, 220), (3, 230)])  # 1 CPU second per 5 s on 4 cores = 5%
    for _ in range(4):
        monitor.sample()
    summary = monitor.summary()
    assert summary["avg_cpu_pct"] == pytest.approx(5.0) and summary["busy"] is False
    assert summary["peak_memory_mb"] == 230


def test_one_spike_is_not_enough_but_a_sustained_full_machine_is():
    spike = _monitor([(0, 200), (19, 200), (20, 200), (21, 200)])  # one 95% reading
    for _ in range(4):
        spike.sample()
    assert spike.summary()["busy"] is False
    full = _monitor([(0, 200), (19, 200), (38, 200), (57, 200)])  # 95% three times
    for _ in range(4):
        full.sample()
    summary = full.summary()
    assert summary["busy"] and "95% of this machine's 4 cores" in summary["busy_reason"]


def test_machine_load_and_memory_also_count():
    loaded = _monitor([(0, 1), (1, 1), (2, 1)], loads=[1, 5, 5])
    for _ in range(3):
        loaded.sample()
    assert "fully loaded" in loaded.summary()["busy_reason"]
    memory = _monitor([(0, 1), (1, 900), (2, 950)], memory_mb=1_000)
    for _ in range(3):
        memory.sample()
    assert "memory" in memory.summary()["busy_reason"]


def test_no_readings_gives_no_summary():
    monitor = LoadMachineMonitor(1, reader=lambda _pid: None, load_average=lambda: None)
    monitor.sample()
    assert monitor.summary() is None


def test_reads_a_real_process():
    reading = read_process(os.getpid())
    if reading is None:
        pytest.skip("ps is not available here")
    cpu, memory = reading
    assert cpu >= 0 and memory > 0


def test_the_report_names_a_full_load_machine():
    snapshot = {
        "error_rate": 0.0,
        "latency": {"p95_ms": 900},
        "load_machine": {
            "busy": True,
            "busy_reason": "k6 used 95% of this machine's 4 cores",
            "avg_cpu_pct": 91.0,
            "peak_memory_mb": 2048,
        },
    }
    titles = [finding.title for finding in diagnose(snapshot).findings]
    assert "The load machine was the bottleneck" in titles
    quiet = {**snapshot, "load_machine": {**snapshot["load_machine"], "busy": False}}
    assert "The load machine was the bottleneck" not in [finding.title for finding in diagnose(quiet).findings]
