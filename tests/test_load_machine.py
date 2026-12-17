"""This machine can drive the planned load, or says why not (S2)."""

from __future__ import annotations

import types

from perfagent.runner import load_machine
from perfagent.runner.load_machine import load_machine_check, raise_open_file_limit
from tests.test_run_reliability import setup  # noqa: F401  (fixture)


def test_a_thousand_users_fit_a_16_gb_machine_with_a_raised_limit():
    check = load_machine_check(1_000, open_files=65_536, memory_mb=16_384)
    assert check["ok"] and check["key"] == "machine"
    assert "1,000 users fit this machine" in check["detail"]


def test_too_few_open_files_is_named_with_the_fix():
    check = load_machine_check(1_000, open_files=256, memory_mb=16_384)
    assert not check["ok"]
    assert "1,200 open connections" in check["detail"] and "ulimit -n 65536" in check["detail"]


def test_too_little_memory_suggests_more_machines():
    check = load_machine_check(5_000, open_files=65_536, memory_mb=8_192)
    assert not check["ok"]
    assert "14.9 GB" in check["detail"] and "more machines" in check["detail"]


def test_browser_users_count_much_more_than_api_users():
    assert load_machine_check(10, 10, open_files=None, memory_mb=4_096)["ok"] is False


def _fake_resource(soft, hard, refuse=()):
    state = {"limit": (soft, hard)}

    def setrlimit(_which, limits):
        if limits[0] in refuse:
            raise ValueError("refused")
        state["limit"] = limits

    return state, types.SimpleNamespace(
        RLIMIT_NOFILE=8,
        RLIM_INFINITY=-1,
        getrlimit=lambda _which: state["limit"],
        setrlimit=setrlimit,
    )


def test_the_open_files_limit_is_raised_for_k6(monkeypatch):
    state, fake = _fake_resource(256, -1)
    monkeypatch.setitem(__import__("sys").modules, "resource", fake)
    assert raise_open_file_limit() == 65_536
    assert state["limit"] == (65_536, -1)


def test_a_refused_raise_falls_back_and_a_low_hard_limit_is_respected(monkeypatch):
    state, fake = _fake_resource(256, -1, refuse={65_536})
    monkeypatch.setitem(__import__("sys").modules, "resource", fake)
    assert raise_open_file_limit() == 10_240
    state, fake = _fake_resource(256, 4_096)
    monkeypatch.setitem(__import__("sys").modules, "resource", fake)
    assert raise_open_file_limit() == 4_096


def test_readiness_shows_the_machine_row(setup, monkeypatch):  # noqa: F811
    client, _, _, script_id, _ = setup
    monkeypatch.setattr("perfagent.api.app.raise_open_file_limit", lambda: 256)
    monkeypatch.setattr("perfagent.api.app.total_memory_mb", lambda: 16_384)
    checks = client.get("/api/scripts/" + script_id + "/readiness").json()["checks"]
    machine = next(check for check in checks if check["key"] == "machine")
    assert machine["name"] == "This machine"
    assert isinstance(machine["ok"], bool) and machine["detail"]


def test_module_constants_stay_sensible():
    assert load_machine.WANTED_OPEN_FILES >= 10_240
