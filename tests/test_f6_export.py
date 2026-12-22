"""F6 batch 5: CI export of plans with a bypass header, account sign-in and browser sign-in."""

from __future__ import annotations

import json
import sys

import pytest

from perfagent.contracts.load_model import LoadModel
from perfagent.gitexport import browser_sign_in
from perfagent.gitexport.framework import ExportError, build_framework

BYPASS_VALUE = "bypass-value-1234"
PASSWORD = "Shop-Password-77"


def _model(**extra) -> LoadModel:
    return LoadModel.model_validate(
        {
            "test_name": "Shop",
            "target_base_url": "https://shop.example.com",
            "scenarios": [{"name": "Shop", "steps": [{"name": "Products", "path": "/products"}]}],
            "load_profile": {"stages": [{"duration_seconds": 60, "target_users": 5}]},
            "access": {"bypass_header": {"name": "X-Load-Test", "env": "PERF_FILL_BOT_BYPASS"}},
            **extra,
        }
    )


SIGN_IN = {
    "kind": "sign_in",
    "url": "/auth/login",
    "fields": {"email": "${email}", "password": "${env:PERF_FILL_SHOP_PASSWORD}"},
    "mfa": {"url": "/auth/mfa", "seed": "${env:PERF_FILL_TOTP_SEED}"},
}
CAPTURE = {
    "kind": "browser_capture",
    "steps": [
        {"kind": "goto", "path": "/login"},
        {"kind": "fill", "selector": "#email", "value": "${email}"},
        {"kind": "fill", "selector": "#password", "value": "${env:PERF_FILL_SSO_PASSWORD}"},
        {"kind": "click", "selector": "button", "navigates": True},
    ],
    "idp_origins": ["https://login.example.com"],
    "key": "access_token",
    "pool_size": 50,
}
DATA = {"filename": "users.csv", "fields": ["email"], "row_count": 20}


def _export(tmp_path, model, **kwargs):
    return build_framework(
        tmp_path,
        framework_name="perf",
        test_name="shop",
        model=model,
        plan_id="plan1",
        script_id="script1",
        data_file=("users.csv", "email\na@example.com\n"),
        **kwargs,
    )


def test_hidden_values_become_ci_secrets_and_never_files(tmp_path, monkeypatch):
    monkeypatch.setenv("PERF_FILL_BOT_BYPASS", BYPASS_VALUE)
    monkeypatch.setenv("PERF_FILL_SHOP_PASSWORD", PASSWORD)
    result = _export(tmp_path, _model(auth=SIGN_IN, data_file=DATA), ci=["github", "gitlab"])
    assert result.required_secrets == ["PERF_FILL_BOT_BYPASS", "PERF_FILL_SHOP_PASSWORD", "PERF_FILL_TOTP_SEED"]
    script = (tmp_path / "perf/tests/shop/loadtest.js").read_text()
    assert (
        "const REQUIRED_SECRETS = ['PERF_FILL_BOT_BYPASS', 'PERF_FILL_SHOP_PASSWORD', 'PERF_FILL_TOTP_SEED'];" in script
    )
    assert "(__ENV.PERF_FILL_BOT_BYPASS || '')" in script
    workflow = (tmp_path / ".github/workflows/perf-perf.yml").read_text()
    assert "PERF_FILL_SHOP_PASSWORD: ${{ secrets.PERF_FILL_SHOP_PASSWORD }}" in workflow
    assert any("Set PERF_FILL_BOT_BYPASS as a CI secret" in w for w in result.warnings)
    for path in tmp_path.rglob("*"):
        if path.is_file():
            text = path.read_text(errors="ignore")
            assert BYPASS_VALUE not in text and PASSWORD not in text, path
    assert not (tmp_path / "perf/tests/shop/perfagent-capture.js").exists()


def test_the_leak_scan_knows_the_hidden_values(tmp_path, monkeypatch):
    monkeypatch.setenv("PERF_FILL_BOT_BYPASS", BYPASS_VALUE)
    leaky = _model(headers={"X-Note": BYPASS_VALUE})  # pasted where a name belongs
    with pytest.raises(ExportError, match="secret or data value"):
        _export(tmp_path, leaky)


def test_browser_sign_in_runs_on_the_runner_before_the_load(tmp_path, monkeypatch):
    monkeypatch.setenv("PERF_FILL_SSO_PASSWORD", PASSWORD)
    result = _export(tmp_path, _model(auth=CAPTURE, data_file=DATA), ci=["github", "gitlab"], include_data=True)
    folder = tmp_path / "perf/tests/shop"
    capture = (folder / "perfagent-capture.js").read_text()
    assert "iterations: 20" in capture  # 50 wanted, 20 accounts in the data file: each signs in once
    assert 'perfagentParseDelimited(open("./users.csv")' in capture
    assert 'const ALLOWED = ["https://shop.example.com", "https://login.example.com"];' in capture
    assert "perfagent-sessions.json" in (folder / ".gitignore").read_text().splitlines()
    assert "perfagent-sessions.json" in (tmp_path / "perf/.gitignore").read_text()
    assert (tmp_path / "perf/scripts/browser_sign_in.py").is_file()
    run = (tmp_path / "perf/scripts/run-tests.sh").read_text()
    assert 'python3 scripts/browser_sign_in.py "tests/$t"' in run and 'rm -f "tests/$t/perfagent-sessions.json"' in run
    assert "scripts/browser_sign_in.py" in (tmp_path / "perf/scripts/run-tests.ps1").read_text()
    assert "PERF_FILL_SSO_PASSWORD" in result.required_secrets
    assert any("grafana/k6:latest-with-browser" in w for w in result.warnings)
    assert PASSWORD not in capture

    # A later export without browser sign-in removes the capture script.
    _export(tmp_path, _model(data_file=DATA), include_data=True)
    assert not (folder / "perfagent-capture.js").exists()


def test_the_runner_helper_reads_sessions_and_hides_values(tmp_path, monkeypatch, capsys):
    output = "\n".join(
        [
            'PERFAGENT_SESSION {"i": 0, "token": "tok-a", "at": 5}',
            'PERFAGENT_CAPTURE_FAIL {"i": 1, "step": 2, "error": "typed Secret-Typed-1 and failed"}',
        ]
    )
    sessions, failures = browser_sign_in.parse(output)
    assert sessions == [{"token": "tok-a", "at": 5}] and failures[0]["step"] == 2
    monkeypatch.setenv("PERF_FILL_X", "Secret-Typed-1")
    assert "Secret-Typed-1" not in browser_sign_in._hide(failures[0]["error"])
    assert browser_sign_in.main([sys.argv[0], str(tmp_path)]) == 0  # no capture script: nothing to do

    class Done:
        stderr = output

    monkeypatch.setattr(browser_sign_in.subprocess, "run", lambda *a, **k: Done())
    (tmp_path / "perfagent-capture.js").write_text("// capture")
    assert browser_sign_in.main([sys.argv[0], str(tmp_path)]) == 0
    saved = json.loads((tmp_path / "perfagent-sessions.json").read_text())
    assert saved == {"sessions": [{"token": "tok-a", "at": 5}]}
    printed = capsys.readouterr()
    assert "tok-a" not in printed.out + printed.err and "step 3" in printed.err
    assert "Secret-Typed-1" not in printed.err
