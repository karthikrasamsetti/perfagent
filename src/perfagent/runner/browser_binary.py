"""Find Chrome or Chromium for page speed checks (the k6 browser module).

Order: PERFAGENT_BROWSER_PATH (settings), K6_BROWSER_EXECUTABLE_PATH, PERFAGENT_EDGE_PATH
(the browser-check suite's variable), then the usual install locations.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from perfagent.config import get_settings

BROWSER_MISSING = (
    "Page speed checks need Chrome or Chromium. Install Chrome, or set PERFAGENT_BROWSER_PATH "
    "in .env to its program file. Or remove the pages in Review to run the API test alone."
)

_MAC = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "~/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
)
_NAMES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome")


def _windows_paths() -> list[str]:
    roots = [os.environ.get(name, "") for name in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
    return [str(Path(root) / "Google" / "Chrome" / "Application" / "chrome.exe") for root in roots if root]


def _usable(path: str) -> bool:
    candidate = Path(path).expanduser()
    return candidate.is_file() and os.access(candidate, os.X_OK)


def find_browser() -> str | None:
    """The browser program to hand to k6, or None when none is installed."""
    configured = [
        get_settings().perfagent_browser_path,
        os.environ.get("K6_BROWSER_EXECUTABLE_PATH", ""),
        os.environ.get("PERFAGENT_EDGE_PATH", ""),
    ]
    for path in configured:
        if path and _usable(path):
            return str(Path(path).expanduser())
    for path in (*_MAC, *_windows_paths()):
        if _usable(path):
            return str(Path(path).expanduser())
    for name in _NAMES:
        found = shutil.which(name)
        if found:
            return found
    return None
