"""Print a client report to PDF with headless Chrome (F4, local mode only).

The page is written to a temporary folder with its own Chrome profile, printed once and removed.
Chrome keeps its sandbox. The page's own policy blocks every request, so printing reads nothing but
the page. One PDF is made at a time; on timeout the whole process group is killed.
"""

from __future__ import annotations

import os
import signal
import subprocess
import tempfile
import threading
from pathlib import Path

from perfagent.runner.browser_binary import find_browser

MAX_PDF_BYTES = 15_000_000
TIMEOUT_SECONDS = 60
_BUSY = threading.Lock()


class PdfError(Exception):
    """Why no PDF was made; `status` is the HTTP status the route answers with."""

    status = 502


class NoBrowser(PdfError):
    status = 409


class PdfBusy(PdfError):
    status = 429


def chrome_args(browser: str, page: Path, output: Path, profile: Path) -> list[str]:
    return [
        browser,
        "--headless=new",
        "--disable-gpu",
        "--disable-extensions",
        "--disable-sync",
        "--disable-background-networking",
        "--no-first-run",
        "--no-default-browser-check",
        "--no-pdf-header-footer",
        f"--user-data-dir={profile}",
        f"--print-to-pdf={output}",
        page.as_uri(),
    ]


def _kill(process: subprocess.Popen) -> None:
    try:
        if os.name == "nt":
            process.kill()  # Only the main process on Windows; noted in the F4 plan.
        else:
            os.killpg(process.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass
    process.wait()


def print_pdf(page_html: str, *, browser: str | None = None, timeout: float = TIMEOUT_SECONDS) -> bytes:
    """The page as PDF bytes. Raises NoBrowser, PdfBusy or PdfError."""
    browser = browser or find_browser()
    if not browser:
        raise NoBrowser("Chrome or Edge is not installed here. Open the client report and use Print or save as PDF.")
    if not _BUSY.acquire(blocking=False):
        raise PdfBusy("Another PDF is being made. Try again in a moment.")
    try:
        with tempfile.TemporaryDirectory(prefix="perfagent-pdf-") as work:
            folder = Path(work)
            page, output = folder / "summary.html", folder / "summary.pdf"
            page.write_text(page_html, encoding="utf-8")
            process = subprocess.Popen(  # noqa: S603 - fixed arguments, no shell
                chrome_args(browser, page, output, folder / "profile"),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=os.name != "nt",
            )
            try:
                process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                _kill(process)
                raise PdfError(f"Chrome did not finish the PDF within {timeout:g} seconds.") from None
            data = output.read_bytes() if output.is_file() else b""
    finally:
        _BUSY.release()
    if not data.startswith(b"%PDF-"):
        raise PdfError("Chrome did not produce a PDF. Open the client report and use Print or save as PDF.")
    if len(data) > MAX_PDF_BYTES:
        raise PdfError("The PDF came out larger than 15 MB.")
    return data
