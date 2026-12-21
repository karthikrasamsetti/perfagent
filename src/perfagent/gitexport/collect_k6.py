"""Standalone POSIX k6 wrapper copied into exported frameworks. Standard library only."""

import bisect
import json
import math
import os
import queue
import random
import re
import subprocess
import sys
import threading
import time
from fractions import Fraction
from pathlib import Path
from urllib import request
from urllib.parse import urlsplit

HOLD_BUCKETS = frozenset(str(index) for index in range(30))
# Response times are also kept in a log histogram when a test is split over several
# machines (PERFAGENT_PARTS > 1), so scripts/merge_k6.py can merge exact-enough
# percentiles: bucket edges grow by 1%, so a percentile is within 0.5%.
HIST_FLOOR = 0.001
HIST_GROWTH = 1.01
HIST_BINS = 2400
TREND_AGGREGATIONS = ("avg", "min", "max", "med", "p(")


class Histogram:
    def __init__(self):
        self.count = 0
        self.total = 0.0
        self.min = None
        self.max = None
        self.zeros = 0
        self.bins = {}

    def add(self, value):
        self.count += 1
        self.total += value
        self.min = value if self.min is None else min(self.min, value)
        self.max = value if self.max is None else max(self.max, value)
        if value <= HIST_FLOOR:
            self.zeros += 1
        else:
            index = min(HIST_BINS - 1, max(0, int(math.log(value / HIST_FLOOR) / math.log(HIST_GROWTH))))
            self.bins[index] = self.bins.get(index, 0) + 1

    def to_json(self):
        return {
            "count": self.count,
            "total": round(self.total, 6),
            "min": self.min,
            "max": self.max,
            "zeros": self.zeros,
            "bins": {str(index): count for index, count in sorted(self.bins.items())},
        }


def parse_metric_key(key):
    """'http_req_duration{name:GET /a,status:200}' -> ('http_req_duration', {'name': 'GET /a', 'status': '200'}),
    split the way k6 itself reads a threshold's tag filter."""
    if "{" not in key or not key.endswith("}"):
        return key, {}
    base, _, inner = key[:-1].partition("{")
    tags = {}
    for part in inner.split(","):
        name, _, value = part.partition(":")
        tags[name.strip()] = value.strip().strip("\"'")
    return base.strip(), tags


def segment_args(part, parts):
    """k6 flags for machine `part` (1-based) of `parts`: an even share of every scenario.
    k6 reads these only from the command line, not from K6_* environment variables."""
    if parts <= 1:
        return []
    if not 1 <= part <= parts:
        raise ValueError(f"PERFAGENT_PART must be 1 to {parts}")
    sequence = ",".join(["0"] + [f"{index}/{parts}" for index in range(1, parts)] + ["1"])
    start = "0" if part == 1 else f"{part - 1}/{parts}"
    end = "1" if part == parts else f"{part}/{parts}"
    return ["--execution-segment", f"{start}:{end}", "--execution-segment-sequence", sequence]


_FRACTION = re.compile(r"^(0|1|[1-9][0-9]{0,5}/[1-9][0-9]{0,5})$")
_REGION = re.compile(r"^[a-z][a-z0-9-]{0,23}$")
MAX_START_WAIT = 900


def _fraction(text):
    if not _FRACTION.match(text):
        raise ValueError(f"{text!r} is not a fraction such as 1/3")
    return Fraction(text)


def explicit_segment_args(segment, sequence):
    """k6 flags for a segment chosen at export (regions with weights): "start:end" within a sequence
    that rises from 0 to 1. Both are checked strictly, since they arrive through the environment."""
    start_text, colon, end_text = segment.partition(":")
    bounds = [_fraction(item) for item in sequence.split(",")]
    if not colon or len(bounds) > 41:
        raise ValueError("PERFAGENT_SEGMENT must look like 1/3:2/3")
    start, end = _fraction(start_text), _fraction(end_text)
    if bounds[0] != 0 or bounds[-1] != 1 or any(bounds[i] >= bounds[i + 1] for i in range(len(bounds) - 1)):
        raise ValueError("PERFAGENT_SEGMENT_SEQUENCE must rise from 0 to 1")
    if not 0 <= start < end <= 1 or start not in bounds or end not in bounds:
        raise ValueError("PERFAGENT_SEGMENT must lie on PERFAGENT_SEGMENT_SEQUENCE")
    return ["--execution-segment", segment, "--execution-segment-sequence", sequence]


def wait_for_start(start_at, now=time.time, sleep=time.sleep):
    """Regions start together: wait until the shared start time, at most 15 minutes."""
    try:
        delay = float(start_at) - now() if start_at else 0
    except ValueError:
        return
    if delay > 0:
        print(f"Waiting {min(delay, MAX_START_WAIT):.0f} s so every region starts together", file=sys.stderr)
        sleep(min(delay, MAX_START_WAIT))


def threshold_trend_keys(script, env):
    """Metric keys whose thresholds read a trend (p(95), avg...), from `k6 inspect`. Empty when unknown."""
    try:
        out = subprocess.run(
            ["k6", "inspect", "--include-system-env-vars", script],
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        ).stdout
        thresholds = json.loads(out).get("thresholds") or {}
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError):
        return {}
    keys = {}
    for key, rules in thresholds.items():
        expressions = [rule if isinstance(rule, str) else (rule or {}).get("threshold", "") for rule in rules or []]
        if any(str(expression).strip().startswith(TREND_AGGREGATIONS) for expression in expressions):
            keys[key] = parse_metric_key(key)
    return keys


class Durations:
    """Uniform reservoir keeps percentile memory bounded throughout long tests."""

    def __init__(self):
        self.count = 0
        self.total = 0.0
        self.values = []
        self.random = random.Random(119)

    def add(self, value):
        self.count += 1
        self.total += value
        if len(self.values) < 2048:
            bisect.insort(self.values, value)
        else:
            index = self.random.randrange(self.count)
            if index < len(self.values):
                # Replace a uniform member independently of its sorted position.
                self.values.pop(index)
                bisect.insort(self.values, value)

    def p95(self):
        if not self.values:
            return None
        position = 0.95 * (len(self.values) - 1)
        low = int(position)
        high = min(low + 1, len(self.values) - 1)
        return round(self.values[low] + (self.values[high] - self.values[low]) * (position - low), 4)


def label(value):
    if (
        isinstance(value, str)
        and 0 < len(value) <= 128
        and value.isprintable()
        and not any(marker in value for marker in ("://", "?", "#", "@"))
    ):
        return value
    return None


class Evidence:
    def __init__(self):
        self.started = time.monotonic()
        self.requests = self.failed = self.drops = 0
        self.vus = None
        self.durations = Durations()
        self.window = Durations()
        self.window_started = self.started
        self.throttled = 0
        self.endpoints = {}
        self.checks = {}
        self.failed_scopes = {}
        self.check_scopes = {}
        self.journey_buckets = {}
        self.samples = []
        self.interval = 5
        self.omitted_labels = False
        self.histogram = Histogram()
        self.trend_keys = {}  # threshold key -> (metric, tag filter)
        self.trend_histograms = {}

    def add(self, point):
        if point.get("type") != "Point":
            return
        metric, data = point.get("metric"), point.get("data") or {}
        value = data.get("value")
        if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 2**53:
            return
        tags = data.get("tags") or {}
        for key, (base, wanted) in self.trend_keys.items():
            if metric == base and all(str(tags.get(name, "")) == value for name, value in wanted.items()):
                self.trend_histograms.setdefault(key, Histogram()).add(value)
        if metric == "steady_http_requests":
            key = label(tags.get("scenario"))
            bucket = tags.get("hold_bucket")
            if key and isinstance(bucket, str) and bucket in HOLD_BUCKETS:
                if key in self.journey_buckets or len(self.journey_buckets) < 64:
                    counts = self.journey_buckets.setdefault(key, {})
                    counts[bucket] = counts.get(bucket, 0) + int(value)
            return
        if metric == "http_reqs":
            self.requests += int(value)
            if str(tags.get("status", "")) == "429":
                self.throttled += int(value)
        elif metric == "http_req_failed":
            self.failed += int(value)
        elif metric == "http_req_duration":
            self.durations.add(value)
            self.window.add(value)
            self.histogram.add(value)
        elif metric == "vus":
            self.vus = int(value)
        elif metric == "dropped_iterations":
            self.drops += int(value)
        elif metric == "checks":
            check = label(tags.get("check"))
            if check and (check in self.checks or len(self.checks) < 128):
                counts = self.checks.setdefault(check, {"passed": 0, "failed": 0})
                counts["passed" if value else "failed"] += 1
            else:
                self.omitted_labels = True
        if metric not in {"http_req_duration", "http_req_failed", "checks"}:
            return
        endpoint = label(tags.get("perfagent_endpoint") if metric == "checks" else tags.get("name"))
        if not endpoint or endpoint not in self.endpoints and len(self.endpoints) >= 64:
            self.omitted_labels = True
            return
        item = self.endpoints.setdefault(
            endpoint,
            {
                "durations": Durations(),
                "histogram": Histogram(),
                "failed": 0,
                "checks_failed": None,
                "statuses": {},
                "examples": {},
            },
        )
        if metric == "http_req_duration":
            item["durations"].add(value)
            item["histogram"].add(value)
            status = str(tags.get("status", ""))
            if status == "0" or (
                len(status) == 3 and status.isascii() and status.isdecimal() and 100 <= int(status) <= 599
            ):
                item["statuses"][status] = item["statuses"].get(status, 0) + 1
                if (status == "0" or int(status) >= 400) and len(item["examples"]) < 8:
                    item["examples"].setdefault(status, round(value, 3))
        elif metric == "http_req_failed":
            item["failed"] += int(value)
        else:
            if check:
                scope = (endpoint, check)
                if scope in self.check_scopes or len(self.check_scopes) < 128:
                    self.check_scopes.setdefault(scope, [0, 0])[0 if value else 1] += 1
                else:
                    self.omitted_labels = True
            if not value and check:
                phase = tags.get("perfagent_phase")
                scope = (
                    endpoint,
                    check,
                    phase if phase in ("Ramp up", "Steady state", "Ramp down", "Graceful stop") else "",
                )
                if scope in self.failed_scopes or len(self.failed_scopes) < 128:
                    self.failed_scopes[scope] = self.failed_scopes.get(scope, 0) + 1
                else:
                    self.omitted_labels = True
            item["checks_failed"] = (item["checks_failed"] or 0) + int(not value)

    def sample(self):
        now = time.monotonic()
        elapsed = max(0.001, now - self.started)
        # Running totals plus one latency window since the previous sample let reports split stages.
        window = {
            "seconds": round(max(0, now - self.window_started), 3),
            "requests": self.window.count,
            "p95": self.window.p95(),
        }
        self.window, self.window_started = Durations(), now
        return {
            "t": round(elapsed, 3),
            "rps": round(self.requests / elapsed, 4),
            "p95": self.durations.p95(),
            "err": round(min(1, self.failed / self.requests) * 100, 4) if self.requests else None,
            "active_vus": self.vus,
            "dropped_iterations": self.drops,
            "requests": self.requests,
            "failed": min(self.failed, self.requests),
            "throttled": self.throttled,
            "window": window,
        }

    def record(self, sample):
        if len(self.samples) >= 120:
            self.samples = self.samples[::2]
            self.interval *= 2
        self.samples.append(sample)

    def histograms(self):
        """Mergeable response times, written only when the test is split over several machines."""
        return {
            "http_req_duration": self.histogram.to_json(),
            "endpoints": {name: item["histogram"].to_json() for name, item in self.endpoints.items()},
            "thresholds": {key: histogram.to_json() for key, histogram in self.trend_histograms.items()},
        }

    def finish(self, parts=1):
        self.record(self.sample())
        endpoints = []
        for name, item in self.endpoints.items():
            d = item["durations"]
            if d.count:
                endpoints.append(
                    {
                        "name": name,
                        "requests": d.count,
                        "failed": item["failed"],
                        "status_codes": item["statuses"],
                        "failure_example_ms": item["examples"],
                        "checks_failed": item["checks_failed"],
                        "p95_ms": d.p95(),
                        "avg_ms": round(d.total / d.count, 4),
                        "retained": len(d.values),
                    }
                )
        return {
            "version": 1,
            "samples": self.samples,
            "per_endpoint": endpoints,
            "omitted_labels": self.omitted_labels,
            "journey_buckets": self.journey_buckets,
            "checks_by_scope": [
                {"endpoint": e, "check": c, "passed": p, "failed": f} for (e, c), (p, f) in self.check_scopes.items()
            ],
            "failed_checks_by_scope": [
                {"endpoint": e, "check": c, "phase": p, "count": n} for (e, c, p), n in self.failed_scopes.items()
            ],
            "sampled_percentiles": self.durations.count > len(self.durations.values),
            "checks": [{"name": name, **counts, "total": sum(counts.values())} for name, counts in self.checks.items()],
            **({"histograms": self.histograms()} if parts > 1 else {}),
        }


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def telemetry_sender(url, token, pipeline_url, test, environment, pending):
    opener = request.build_opener(NoRedirect())
    while True:
        sample = pending.get()
        payload = json.dumps(
            {"pipeline_url": pipeline_url, "test": test, "environment": environment, "sample": sample}
        ).encode()
        try:
            with opener.open(
                request.Request(
                    url, data=payload, headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"}
                ),
                timeout=2,
            ):
                pass
        except OSError:
            # A telemetry outage must never change k6 execution or its exit status.
            pass


def main():
    test, environment = sys.argv[1:3]
    output = Path("results") / (test + "-summary.json")
    env = os.environ.copy()
    url = env.pop("PERFAGENT_TELEMETRY_URL", "")
    token = env.pop("PERFAGENT_TELEMETRY_TOKEN", "")
    pipeline = env.get("CI_RUN_URL", "")
    pending = queue.Queue(maxsize=1)
    if url and token and pipeline and urlsplit(url).scheme == "https":
        threading.Thread(
            target=telemetry_sender, args=(url, token, pipeline, test, environment, pending), daemon=True
        ).start()
    evidence = Evidence()
    try:
        parts = max(1, int(env.get("PERFAGENT_PARTS", "1") or 1))
        part = int(env.get("PERFAGENT_PART", "1") or 1)
        region = env.get("PERFAGENT_REGION", "")
        if region and not _REGION.match(region):
            raise ValueError("PERFAGENT_REGION must be a region name such as eu-west")
        if env.get("PERFAGENT_SEGMENT"):
            segments = explicit_segment_args(env["PERFAGENT_SEGMENT"], env.get("PERFAGENT_SEGMENT_SEQUENCE", ""))
        else:
            segments = segment_args(part, parts)
    except ValueError as error:
        print(f"Cannot split the test: {error}", file=sys.stderr)
        return 2
    if parts > 1:
        evidence.trend_keys = threshold_trend_keys(f"tests/{test}/loadtest.js", env)
    if region:
        wait_for_start(env.get("PERFAGENT_START_AT", ""))
        evidence.started = evidence.window_started = time.monotonic()
    started_at = time.time()
    # k6 writes JSON points to stdout. stderr remains attached to the pipeline log.
    process = subprocess.Popen(
        [
            "k6",
            "run",
            "--quiet",
            "--out",
            "json",
            "--summary-trend-stats",
            "avg,min,med,max,p(90),p(95),p(99)",
            "--summary-export",
            str(output),
            *segments,
            f"tests/{test}/loadtest.js",
        ],
        env=env,
        stdout=subprocess.PIPE,
    )
    with process.stdout as stream:
        next_sample = evidence.started + 1
        for line in stream:
            try:
                evidence.add(json.loads(line))
            except (ValueError, AttributeError, TypeError):
                continue
            now = time.monotonic()
            if now >= next_sample:
                sample = evidence.sample()
                evidence.record(sample)
                try:
                    pending.put_nowait(sample)
                except queue.Full:
                    pass
                next_sample = now + evidence.interval
        status = process.wait()
    if output.is_file():
        summary = json.loads(output.read_bytes())
        summary["perfagent_evidence"] = evidence.finish(parts)
        if status == 108:  # the script stopped the test, e.g. its unique data rows ran out
            summary["perfagent_evidence"]["stopped_reason"] = "aborted"
        if region:
            summary["perfagent_evidence"].update(
                region=region, segment=env.get("PERFAGENT_SEGMENT") or "0:1", started_at=round(started_at, 3)
            )
        temp = output.with_suffix(".tmp")
        temp.write_text(json.dumps(summary, allow_nan=False))
        temp.replace(output)
    return status


if __name__ == "__main__":
    sys.exit(main())
