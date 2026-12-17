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


# ---- During the run: was the load machine itself the limit? (S2c) ----

BUSY_SHARE = 0.85  # k6's share of all cores, or memory used, that counts as the machine being full
BUSY_LOAD = 1.0  # machine load average per core
BUSY_SAMPLES = 2  # consecutive readings, so one spike is not called a bottleneck


def _cpu_seconds(text: str) -> float:
    """``ps -o time=`` in any of its forms: 0:01.84, 01:02:03, 2-01:02:03."""
    days = 0.0
    if "-" in text:
        day_text, text = text.split("-", 1)
        days = float(day_text)
    seconds = 0.0
    for part in text.split(":"):
        seconds = seconds * 60 + float(part)
    return days * 86_400 + seconds


def read_process(pid: int) -> tuple[float, float] | None:
    """(CPU seconds used so far, memory in MB) of one process, or None where ps is unavailable."""
    import subprocess

    try:
        out = subprocess.run(
            ["ps", "-o", "time=,rss=", "-p", str(pid)], capture_output=True, text=True, timeout=3, check=False
        ).stdout.split()
        return (_cpu_seconds(out[0]), float(out[1]) / 1024) if len(out) >= 2 else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def _load_average() -> float | None:
    try:
        return os.getloadavg()[0]
    except (AttributeError, OSError):
        return None


class LoadMachineMonitor:
    """Samples k6's CPU and memory, and the machine's load, while a run goes on."""

    def __init__(
        self,
        pid: int,
        *,
        interval: float = 5.0,
        cores: int | None = None,
        memory_mb: int | None = None,
        reader=read_process,
        load_average=_load_average,
        clock=None,
    ) -> None:
        import threading
        import time

        self.pid = pid
        self.interval = interval
        self.cores = cores or os.cpu_count() or 1
        self.memory_mb = memory_mb if memory_mb is not None else total_memory_mb()
        self._reader = reader
        self._load_average = load_average
        self._clock = clock or time.monotonic
        self._last: tuple[float, float] | None = None  # (clock, cpu seconds)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.readings = 0
        self.cpu_total = 0.0
        self.peak_cpu = 0.0
        self.peak_rss_mb = 0.0
        self.peak_load = 0.0
        self._streak = 0
        self.busy_reason: str | None = None

    def sample(self) -> None:
        reading = self._reader(self.pid)
        if reading is None:
            return
        cpu_seconds, rss_mb = reading
        now = self._clock()
        self.peak_rss_mb = max(self.peak_rss_mb, rss_mb)
        load = self._load_average()
        if load is not None:
            self.peak_load = max(self.peak_load, load / self.cores)
        if self._last is None:
            self._last = (now, cpu_seconds)
            return
        elapsed = now - self._last[0]
        if elapsed <= 0:
            return
        share = max(0.0, (cpu_seconds - self._last[1]) / elapsed / self.cores)
        self._last = (now, cpu_seconds)
        self.readings += 1
        self.cpu_total += share
        self.peak_cpu = max(self.peak_cpu, share)
        reason = None
        if share >= BUSY_SHARE:
            reason = f"k6 used {share * 100:.0f}% of this machine's {self.cores} cores"
        elif load is not None and load / self.cores >= BUSY_LOAD:
            reason = f"this machine was fully loaded (load {load:.1f} on {self.cores} cores)"
        elif self.memory_mb and rss_mb >= BUSY_SHARE * self.memory_mb:
            reason = f"k6 used {rss_mb / 1024:.1f} GB of this machine's {self.memory_mb / 1024:.0f} GB memory"
        self._streak = self._streak + 1 if reason else 0
        if reason and self._streak >= BUSY_SAMPLES and self.busy_reason is None:
            self.busy_reason = reason

    def _loop(self) -> None:
        while not self._stop.wait(self.interval):
            self.sample()

    def start(self) -> None:
        import threading

        self.sample()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=self.interval + 1)

    def summary(self) -> dict | None:
        if not self.readings:
            return None
        return {
            "cores": self.cores,
            "memory_mb": self.memory_mb,
            "avg_cpu_pct": round(self.cpu_total / self.readings * 100, 1),
            "peak_cpu_pct": round(self.peak_cpu * 100, 1),
            "peak_memory_mb": round(self.peak_rss_mb),
            "peak_load_per_core": round(self.peak_load, 2),
            "busy": self.busy_reason is not None,
            "busy_reason": self.busy_reason,
        }
