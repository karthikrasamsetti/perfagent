"""F6 batch 4: browser sign-in (auth kind browser_capture) for single sign-on sites."""

from __future__ import annotations

import json
import shutil
import subprocess
import threading
import time

import httpx
import pytest
from pydantic import ValidationError

from perfagent.contracts.load_model import LoadModel
from perfagent.generator import render
from perfagent.generator.k6_signin import CAPTURE_FILE
from perfagent.practice_api import app as practice
from perfagent.runner import browser_binary
from perfagent.runner.browser_capture import (
    CaptureFailed,
    accounts_to_sign_in,
    capture_script,
    capture_sessions,
    parse_capture,
)
from perfagent.runner.process_environment import k6_process_environment

STEPS = [
    {"kind": "goto", "path": "/shop/sso"},
    {"kind": "fill", "selector": "#username", "value": "${email}"},
    {"kind": "fill", "selector": "#password", "value": "${password}"},
    {"kind": "fill", "selector": "#code", "value": "${totp:totp_seed}"},
    {"kind": "click", "selector": "button[type=submit]", "navigates": True},
    {"kind": "wait_for", "selector": "#status[data-signed-in=true]"},
]


def _model(base: str, idp: str, **auth) -> LoadModel:
    return LoadModel.model_validate(
        {
            "target_base_url": base,
            "scenarios": [{"name": "Me", "steps": [{"name": "Me", "path": "/me"}]}],
            "load_profile": {
                "stages": [{"duration_seconds": 1, "target_users": 2}, {"duration_seconds": 5, "target_users": 2}]
            },
            "data_file": {"filename": "accounts.csv", "fields": ["email", "password", "totp_seed"], "row_count": 2},
            "auth": {
                "kind": "browser_capture",
                "steps": STEPS,
                "idp_origins": [idp],
                "store": "local_storage",
                "key": "practice_access_token",
                "pool_size": 2,
                "rate_per_second": 2,
                **auth,
            },
        }
    )


def test_browser_sign_in_is_checked_when_the_plan_is_read():
    model = _model("http://127.0.0.1:1", "http://localhost:1/")
    assert model.auth.kind == "browser_capture"
    assert model.auth.idp_origins == ["http://localhost:1"]
    assert model.auth.columns() == {"email", "password", "totp_seed"}
    with pytest.raises(ValidationError, match="must start by opening a page"):
        _model("http://127.0.0.1:1", "http://localhost:1", steps=STEPS[1:])
    with pytest.raises(ValidationError, match="origin like"):
        _model("http://127.0.0.1:1", "https://login.example.com/path")
    with pytest.raises(ValidationError, match="storage key"):
        _model("http://127.0.0.1:1", "http://localhost:1", key="a b")
    with pytest.raises(ValidationError, match="less than or equal to 500"):
        _model("http://127.0.0.1:1", "http://localhost:1", pool_size=501)
    with pytest.raises(ValidationError, match="column 'email'"):
        LoadModel.model_validate(
            {**_model("http://127.0.0.1:1", "http://localhost:1").model_dump(mode="json"), "data_file": None}
        )


def test_the_load_script_reads_sessions_and_never_holds_one():
    model = _model("http://127.0.0.1:1", "http://localhost:1")
    script = render(model, "k6")[1]
    assert f"open('./{CAPTURE_FILE}')" in script
    assert "Authorization" in script and "perfagentAuthToken()" in script
    assert "practice_access_token" not in script  # the storage key is for the capture only
    cookie = render(_model("http://127.0.0.1:1", "http://localhost:1", store="cookie", key="sid", send_as="cookie"))[1]
    assert '"Cookie": `sid=${vars.token}`' in cookie or "sid=" in cookie
    for tool in ("locust", "gatling", "jmeter"):
        with pytest.raises(ValueError, match="k6 only"):
            render(model, tool)


def test_capture_script_keeps_the_browser_on_the_target_and_sign_in_site():
    model = _model("http://127.0.0.1:1/api", "http://localhost:1")
    script = capture_script(model, model.auth, 2)
    assert 'const ALLOWED = ["http://127.0.0.1:1", "http://localhost:1"];' in script
    assert "perfagentTotp(String(row[\"totp_seed\"] ?? ''))" in script
    assert "iterations: 2" in script and "const RATE = 2;" in script


def test_accounts_sign_in_once_each():
    auth = _model("http://127.0.0.1:1", "http://localhost:1", pool_size=50).auth
    assert accounts_to_sign_in(auth, [{}] * 3) == 3  # never the same account twice
    assert accounts_to_sign_in(auth, [{}] * 80) == 50
    assert accounts_to_sign_in(auth, [{}] * 80, verify=True) == 1
    shared = _model("http://127.0.0.1:1", "http://localhost:1", session="shared").auth
    assert accounts_to_sign_in(shared, [{}] * 80) == 1


def test_capture_lines_are_read_and_bad_ones_skipped():
    output = "\n".join(
        [
            'PERFAGENT_SESSION {"i": 1, "token": "b", "at": 2}',
            'PERFAGENT_SESSION {"i": 0, "token": "a", "at": 1}',
            "PERFAGENT_SESSION {not json",
            'PERFAGENT_CAPTURE_FAIL {"i": 2, "step": 1, "error": "nope"}',
        ]
    )
    sessions, failures = parse_capture(output)
    assert [s["token"] for s in sessions] == ["a", "b"]
    assert failures == [{"i": 2, "step": 1, "error": "nope"}]


def test_capture_without_a_browser_says_so(tmp_path):
    model = _model("http://127.0.0.1:1", "http://localhost:1")
    with pytest.raises(CaptureFailed, match="Chrome or Edge"):
        capture_sessions(model, tmp_path, browser_path="", rows=[], fill_env={})


@pytest.fixture
def shop():
    uvicorn = pytest.importorskip("uvicorn")
    server = uvicorn.Server(uvicorn.Config(practice.app, host="127.0.0.1", port=0, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        port = server.servers[0].sockets[0].getsockname()[1]
        base = f"http://127.0.0.1:{port}"
        assert httpx.post(base + "/practice/reset").is_success
        yield base, f"http://localhost:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=5)


@pytest.mark.k6
@pytest.mark.skipif(shutil.which("k6") is None, reason="k6 not installed")
def test_chrome_signs_accounts_in_and_k6_uses_their_sessions(shop, tmp_path):
    browser = browser_binary.find_browser()
    if not browser:
        pytest.skip("no Chrome or Chromium installed")
    base, idp = shop
    csv = httpx.get(base + "/practice/mfa-users.csv").text.strip().splitlines()
    rows = [dict(zip(csv[0].split(","), line.split(","), strict=True)) for line in csv[1:3]]
    model = _model(base, idp)

    info = capture_sessions(model, tmp_path, browser_path=browser, rows=rows, fill_env={})
    assert info["signed_in"] == 2, info
    saved = json.loads((tmp_path / CAPTURE_FILE).read_text())["sessions"]
    assert len(saved) == 2 and all(entry["token"] and entry["at"] for entry in saved)
    assert not (tmp_path / "perfagent-capture-rows.json").exists()  # account values are not left behind
    assert "Practice-123" not in info["message"]
    stats = httpx.get(base + "/practice/stats").json()
    assert stats["idp_logins"] == 2, stats

    (tmp_path / "loadtest.js").write_text(render(model, "k6")[1])
    (tmp_path / "accounts.csv").write_text("\n".join(csv[:3]) + "\n")
    proc = subprocess.run(
        [shutil.which("k6"), "run", "--address=", "--quiet", "--summary-export", "summary.json", "loadtest.js"],
        cwd=tmp_path,
        env=k6_process_environment(tmp_path),
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 0, proc.stderr[-2000:]
    metrics = json.loads((tmp_path / "summary.json").read_text())["metrics"]
    assert metrics["http_reqs"]["count"] >= 2
    assert metrics["http_req_failed"]["value"] == 0, proc.stderr[-2000:]
    after = httpx.get(base + "/practice/stats").json()
    assert after["responses"]["GET /me 200"] >= stats["responses"]["GET /me 200"] + 2
    assert not any(key.startswith("GET /me 401") for key in after["responses"])
    assert after["idp_logins"] == 2  # the load reused the sessions: nobody signed in again


@pytest.mark.k6
@pytest.mark.skipif(shutil.which("k6") is None, reason="k6 not installed")
def test_a_failed_browser_sign_in_names_the_step_and_hides_the_password(shop, tmp_path):
    browser = browser_binary.find_browser()
    if not browser:
        pytest.skip("no Chrome or Chromium installed")
    base, idp = shop
    model = _model(base, idp, steps=[*STEPS[:4], {"kind": "click", "selector": "#missing-button"}])
    rows = [{"email": "mfa001@practice.test", "password": "Secret-Value-9", "totp_seed": "JBSWY3DPEHPK3PXP"}]
    with pytest.raises(CaptureFailed) as failed:
        capture_sessions(model, tmp_path, browser_path=browser, rows=rows, fill_env={}, timeout=90)
    assert "step 5 (click)" in str(failed.value)
    assert "Secret-Value-9" not in str(failed.value)
    assert not (tmp_path / CAPTURE_FILE).exists()


@pytest.mark.k6
@pytest.mark.skipif(shutil.which("k6") is None, reason="k6 not installed")
def test_verify_signs_one_account_in_through_the_browser(shop):
    browser = browser_binary.find_browser()
    if not browser:
        pytest.skip("no Chrome or Chromium installed")
    from perfagent.runner.validator import preflight_script

    base, idp = shop
    csv = httpx.get(base + "/practice/mfa-users.csv").text.strip().splitlines()
    model = _model(base, idp)
    result = preflight_script(
        render(model, "k6")[1], "accounts.csv", "\n".join(csv[:3]) + "\n", timeout=120, model=model, fill_env={}
    )
    assert result["all_ok"], result
    assert httpx.get(base + "/practice/stats").json()["idp_logins"] == 1  # Verify signs one account in


@pytest.mark.k6
@pytest.mark.skipif(shutil.which("k6") is None, reason="k6 not installed")
def test_the_exported_ci_helper_signs_in_from_the_csv(shop, tmp_path, monkeypatch):
    browser = browser_binary.find_browser()
    if not browser:
        pytest.skip("no Chrome or Chromium installed")
    from perfagent.gitexport import browser_sign_in

    base, idp = shop
    csv = httpx.get(base + "/practice/mfa-users.csv").text.strip().splitlines()
    model = _model(base, idp)
    (tmp_path / "accounts.csv").write_text("\n".join(csv[:3]) + "\n")
    (tmp_path / "perfagent-capture.js").write_text(capture_script(model, model.auth, 2, from_data_file=True))
    monkeypatch.setenv("K6_BROWSER_EXECUTABLE_PATH", browser)
    assert browser_sign_in.main(["browser_sign_in.py", str(tmp_path)]) == 0
    assert len(json.loads((tmp_path / CAPTURE_FILE).read_text())["sessions"]) == 2
