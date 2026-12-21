"""F4 batch 5: the client report as a PDF, printed by headless Chrome in local mode only."""

from __future__ import annotations

import os
import re
import sys
import time
from pathlib import Path

import pytest

from perfagent.analyzer import pdf
from perfagent.analyzer.client_summary import render_client_summary
from perfagent.runner.browser_binary import find_browser
from tests.test_client_summary import EVIDENCE, RICH, RULES, WHEN
from tests.test_run_reliability import setup  # noqa: F401 - pytest fixture


def fake_browser(tmp_path: Path, body: str) -> str:
    """A stand-in for Chrome: a Python script that gets Chrome's arguments in `args`."""
    script = tmp_path / "chrome"
    script.write_text(
        f"#!{sys.executable}\nimport sys, os, subprocess, time\nargs = sys.argv[1:]\n"
        "out = next(a.split('=', 1)[1] for a in args if a.startswith('--print-to-pdf='))\n" + body
    )
    script.chmod(0o755)
    return str(script)


def test_prints_with_a_fresh_profile_and_the_sandbox_on(tmp_path):
    record = tmp_path / "args.txt"
    browser = fake_browser(
        tmp_path,
        f"open({str(record)!r}, 'w').write('\\n'.join(args))\n"
        f"open({str(tmp_path / 'page.html')!r}, 'w').write(open(args[-1][7:]).read())\n"
        "open(out, 'wb').write(b'%PDF-1.7 fake')\n",
    )
    page = render_client_summary(RICH, RULES, prepared_for="Shop", run_id="r", generated_at=WHEN, print_button=False)
    assert pdf.print_pdf(page, browser=browser) == b"%PDF-1.7 fake"
    args = record.read_text().splitlines()
    assert "--headless=new" in args and "--no-sandbox" not in args
    profile = next(a for a in args if a.startswith("--user-data-dir="))
    assert "perfagent-pdf-" in profile and not Path(profile.split("=", 1)[1]).exists()  # removed afterwards
    assert args[-1].startswith("file://") and "<script" not in (tmp_path / "page.html").read_text()


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ("sys.exit(1)\n", "did not produce a PDF"),
        ("open(out, 'wb').write(b'<html>not a pdf')\n", "did not produce a PDF"),
        ("open(out, 'wb').write(b'%PDF-' + b'0' * 15_000_001)\n", "larger than 15 MB"),
    ],
)
def test_refuses_anything_but_a_pdf(tmp_path, body, message):
    with pytest.raises(pdf.PdfError, match=message) as error:
        pdf.print_pdf("<p>x</p>", browser=fake_browser(tmp_path, body))
    assert error.value.status == 502


@pytest.mark.skipif(os.name == "nt", reason="Windows kills only the main process")
def test_timeout_kills_chrome_and_its_children(tmp_path):
    child_pid = tmp_path / "child.pid"
    browser = fake_browser(
        tmp_path,
        "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
        f"open({str(child_pid)!r}, 'w').write(str(child.pid))\ntime.sleep(60)\n",
    )
    started = time.monotonic()
    with pytest.raises(pdf.PdfError, match="within 1 seconds"):
        pdf.print_pdf("<p>x</p>", browser=browser, timeout=1)
    assert time.monotonic() - started < 10
    pid = int(child_pid.read_text())
    for _ in range(50):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            break
        time.sleep(0.1)
    else:
        pytest.fail("the child of the timed-out browser is still running")


def test_one_pdf_at_a_time_and_none_without_a_browser(monkeypatch):
    monkeypatch.setattr(pdf, "find_browser", lambda: None)
    with pytest.raises(pdf.NoBrowser) as missing:
        pdf.print_pdf("<p>x</p>")
    assert missing.value.status == 409 and "Print or save as PDF" in str(missing.value)
    with pdf._BUSY:
        with pytest.raises(pdf.PdfBusy) as busy:
            pdf.print_pdf("<p>x</p>", browser="/bin/true")
    assert busy.value.status == 429


def test_route_answers_by_mode_and_browser(setup, monkeypatch, tmp_path):  # noqa: F811
    import perfagent.analyzer.client_summary as summary
    import perfagent.api.access as access
    import perfagent.api.app as module

    client, *_ = setup
    payload = {**RICH, "execution": {**RICH["execution"], "test_name": "Checkout flow"}}
    monkeypatch.setattr(module, "_client_report_inputs", lambda run_id: (payload, EVIDENCE, None, "P", None, WHEN))
    seen = {}

    def printed(page, **_):
        seen["page"] = page
        return b"%PDF-1.7 ok"

    monkeypatch.setattr(pdf, "print_pdf", printed)
    reply = client.get("/api/runs/run-42/summary.pdf", params={"client": "Shop Ltd"})
    assert reply.status_code == 200 and reply.content == b"%PDF-1.7 ok"
    assert reply.headers["content-type"] == "application/pdf"
    assert reply.headers["content-disposition"] == 'attachment; filename="checkout-flow-run-42.pdf"'
    assert "<script" not in seen["page"] and "Prepared for<b>Shop Ltd</b>" in seen["page"]
    assert summary.PRINT_SCRIPT not in seen["page"]

    def busy(page, **_):
        raise pdf.PdfBusy("Another PDF is being made. Try again in a moment.")

    monkeypatch.setattr(pdf, "print_pdf", busy)
    assert client.get("/api/runs/run-42/summary.pdf").status_code == 429
    monkeypatch.setattr(access, "managed_execution_blocked", lambda: True)
    hosted = client.get("/api/runs/run-42/summary.pdf")
    assert hosted.status_code == 403 and "Print or save as PDF" in hosted.json()["detail"]


@pytest.mark.skipif(find_browser() is None, reason="needs Chrome or Edge")
def test_real_chrome_prints_two_a4_pages():
    from perfagent.analyzer.branding import ReportBranding, logo_from_upload
    from tests.test_report_branding import png

    fullest = ReportBranding(
        company_name="Acme QA",
        prepared_by="Jane Doe",
        footer="Confidential. " * 14,
        logo=logo_from_upload(png(240, 80)),
    )
    blocked = {"status": "blocked", "explanation": "p95 grew 40% over the baseline."}
    page = render_client_summary(
        RICH,
        RULES,
        prepared_for="Shop",
        run_id="r",
        generated_at=WHEN,
        print_button=False,
        branding=fullest,
        release_readiness=blocked,
    )
    data = pdf.print_pdf(page)
    assert data.startswith(b"%PDF-")
    assert len(re.findall(rb"/Type\s*/Page[^s]", data)) == 2
