"""Can this machine drive the planned load? (S2 of plan-real-world-acceptance.md)

k6 holds roughly one connection, and so one open file, per virtual user, and uses a few
megabytes of memory per virtual user for API scripts. A Mac terminal often starts with
an open-files limit of 256, so a few hundred users could fail with "too many open
files" before the site under test was ever the limit.
"""

from __future__ import annotations

import os

WANTED_OPEN_FILES = 65_536
# k6's own guidance is 1-5 MB per virtual user for API scripts; plan with the middle.
MB_PER_USER = 3
MB_PER_BROWSER_USER = 300
BASE_MB = 300
FILES_SPARE = 200  # k6's own files, DNS, the data file and the browser


def raise_open_file_limit(wanted: int = WANTED_OPEN_FILES) -> int | None:
    """Raise this process's soft open-files limit (k6 inherits it). Returns the limit now in force."""
    try:
        import resource
    except ImportError:  # Windows has no such limit
        return None
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    target = wanted if hard == resource.RLIM_INFINITY else min(wanted, hard)
    if soft == resource.RLIM_INFINITY or soft >= target:
        return None if soft == resource.RLIM_INFINITY else soft
    for candidate in (target, 10_240):
        if candidate <= soft:
            break
        try:
            resource.setrlimit(resource.RLIMIT_NOFILE, (candidate, hard))
            return candidate
        except (ValueError, OSError):
            continue
    return soft


def total_memory_mb() -> int | None:
    try:
        return int(os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 1024 / 1024)
    except (AttributeError, ValueError, OSError):
        return None


def load_machine_check(
    peak_users: int,
    browser_users: int = 0,
    *,
    open_files: int | None = None,
    memory_mb: int | None = None,
) -> dict:
    """One readiness row. It warns and never blocks: the person decides."""
    needed_mb = BASE_MB + peak_users * MB_PER_USER + browser_users * MB_PER_BROWSER_USER
    needed_files = peak_users + FILES_SPARE
    problems = []
    if memory_mb is not None and needed_mb > memory_mb * 0.6:
        problems.append(
            f"{peak_users:,} users need about {needed_mb / 1024:.1f} GB of memory and this machine has "
            f"{memory_mb / 1024:.0f} GB. Split the test over more machines or lower the users"
        )
    if open_files is not None and needed_files > open_files:
        problems.append(
            f"{peak_users:,} users need about {needed_files:,} open connections and this machine allows "
            f"{open_files:,}. Raise the limit (ulimit -n 65536) before starting the server"
        )
    detail = (
        "; ".join(problems) + "."
        if problems
        else f"{peak_users:,} users fit this machine (about {needed_mb / 1024:.1f} GB of memory)."
    )
    return {"key": "machine", "name": "This machine", "ok": not problems, "detail": detail}
