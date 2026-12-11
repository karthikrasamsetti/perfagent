"""Results from other load tools, read into the k6 summary shape PerfAgent already reports on.

Supported files:

  k6          JSON summary (``--summary-export`` or ``handleSummary``); passed through unchanged
  JMeter      JTL results, CSV (with a header row) or XML
  Gatling     ``simulation.log`` (the tab-separated text log)
  Locust      ``--csv`` statistics (``*_stats.csv``); aggregates only, so no timeline

JMeter and Gatling record every request, so percentiles are exact and the report gets a
per-request table and a timeline. Locust's statistics file holds only totals per request.
Nothing here sends traffic.
"""

from __future__ import annotations

import csv
import io
import json
import math
import re
import xml.etree.ElementTree as ElementTree
from collections import defaultdict
from dataclasses import dataclass

MAX_LABELS = 64
MAX_SAMPLES = 120
MAX_ROWS = 2_000_000
TOOLS = ("k6", "jmeter", "gatling", "locust")
TOOL_NAMES = {"k6": "k6", "jmeter": "JMeter", "gatling": "Gatling", "locust": "Locust"}
_LATENCY = {"p50_ms": 50, "median_ms": 50, "p90_ms": 90, "p95_ms": 95, "p99_ms": 99}
_K6_AGG = {"p50_ms": "med", "median_ms": "med", "p90_ms": "p(90)", "p95_ms": "p(95)", "p99_ms": "p(99)"}
_K6_AGG.update({"avg_ms": "avg", "max_ms": "max"})


class ResultFileError(ValueError):
    """The file is not a result this module can read; the message says what to send instead."""


@dataclass(slots=True)
class Request:
    start_ms: float
    elapsed_ms: float
    label: str
    ok: bool
    code: str = ""
    users: int | None = None


def percentile(sorted_values: list[float], pct: float) -> float:
    """Linear interpolation between closest ranks (the method k6 uses)."""
    if not sorted_values:
        return 0.0
    rank = (len(sorted_values) - 1) * pct / 100
    low, high = math.floor(rank), math.ceil(rank)
    return sorted_values[low] + (sorted_values[high] - sorted_values[low]) * (rank - low)


def _text(raw: bytes) -> str:
    return raw.decode("utf-8-sig", errors="replace")


def detect_tool(raw: bytes, filename: str = "") -> str:
    head = _text(raw[:4096]).lstrip()
    first = head.splitlines()[0] if head else ""
    if head.startswith("{"):
        return "k6"
    if head.startswith("<"):
        if "<testResults" in head:
            return "jmeter"
        raise ResultFileError("This XML file is not a JMeter result. Save JMeter results as a .jtl file.")
    lowered = first.lower()
    if "timestamp" in lowered and "elapsed" in lowered and "label" in lowered:
        return "jmeter"
    if lowered.startswith("type,name,request count") or lowered.startswith('"type","name","request count"'):
        return "locust"
    if re.match(r"^(RUN|REQUEST|USER|GROUP|ASSERTION|ERROR)\t", first):
        return "gatling"
    if filename.lower().endswith(".log") and "\x00" in _text(raw[:512]):
        raise ResultFileError(
            "This Gatling log is in the binary format of Gatling 3.10 or later. Export it as text "
            "(Gatling's logs can be printed with the gatling-log-printer) or send a JMeter, Locust or k6 result."
        )
    raise ResultFileError(
        "Send a k6 JSON summary, a JMeter .jtl (CSV or XML), a Gatling simulation.log or a Locust *_stats.csv file."
    )


# ---------------------------------------------------------------- readers


def _status(code: str) -> str:
    code = (code or "").strip()
    return code if re.fullmatch(r"[1-5][0-9]{2}", code) else "0"


def read_jmeter_csv(raw: bytes) -> list[Request]:
    reader = csv.DictReader(io.StringIO(_text(raw)))
    fields = {name.lower(): name for name in reader.fieldnames or []}
    missing = [name for name in ("timestamp", "elapsed", "label") if name not in fields]
    if missing:
        raise ResultFileError(f"The JMeter file has no {', '.join(missing)} column. Save results with the header row.")
    requests = []
    for number, row in enumerate(reader, start=2):
        if number > MAX_ROWS:
            raise ResultFileError(f"The JMeter file has more than {MAX_ROWS:,} rows.")
        try:
            start = float(row[fields["timestamp"]])
            elapsed = float(row[fields["elapsed"]])
        except (TypeError, ValueError):
            if not (row.get(fields["timestamp"]) or "").strip():
                continue
            raise ResultFileError(f"Row {number} of the JMeter file has no valid timeStamp or elapsed value.") from None
        success = (row.get(fields.get("success", ""), "true") or "true").strip().lower() == "true"
        users = row.get(fields.get("allthreads", ""), "") or ""
        requests.append(
            Request(
                start_ms=start,
                elapsed_ms=elapsed,
                label=(row.get(fields["label"]) or "Unnamed").strip()[:128] or "Unnamed",
                ok=success,
                code=_status(row.get(fields.get("responsecode", ""), "")),
                users=int(users) if users.strip().isdigit() else None,
            )
        )
    return requests


def read_jmeter_xml(raw: bytes) -> list[Request]:
    # defusedxml refuses DTDs and entities in any encoding (a byte check misses UTF-16).
    from defusedxml import ElementTree as SafeTree
    from defusedxml.common import DefusedXmlException

    try:
        root = SafeTree.fromstring(raw, forbid_dtd=True)
    except DefusedXmlException:
        raise ResultFileError("JMeter XML results with a DOCTYPE are not accepted.") from None
    except ElementTree.ParseError as error:
        raise ResultFileError(f"The JMeter XML could not be read: {error}.") from None
    requests = []
    # Top-level samples only: a transaction's children are already counted in its time.
    for sample in root:
        if sample.tag not in {"httpSample", "sample"}:
            continue
        try:
            start, elapsed = float(sample.get("ts", "")), float(sample.get("t", ""))
        except ValueError:
            raise ResultFileError("A JMeter XML sample has no valid ts or t value.") from None
        users = sample.get("na", "")
        requests.append(
            Request(
                start_ms=start,
                elapsed_ms=elapsed,
                label=(sample.get("lb") or "Unnamed")[:128],
                ok=sample.get("s", "true").lower() == "true",
                code=_status(sample.get("rc", "")),
                users=int(users) if users.isdigit() else None,
            )
        )
        if len(requests) > MAX_ROWS:
            raise ResultFileError(f"The JMeter file has more than {MAX_ROWS:,} samples.")
    return requests


def read_gatling(raw: bytes) -> list[Request]:
    """Gatling 3.x text log: REQUEST lines end with start, end, OK|KO and an optional message.
    USER START/END lines give the number of active users."""
    requests: list[Request] = []
    user_events: list[tuple[float, int]] = []
    for line in _text(raw).splitlines():
        parts = line.split("\t")
        kind = parts[0]
        if kind == "REQUEST":
            status_at = next((i for i in range(len(parts) - 1, 2, -1) if parts[i] in {"OK", "KO"}), None)
            if status_at is None or status_at < 3:
                continue
            try:
                start, end = float(parts[status_at - 2]), float(parts[status_at - 1])
            except ValueError:
                continue
            name = parts[status_at - 3].strip() or "Unnamed"
            message = parts[status_at + 1] if len(parts) > status_at + 1 else ""
            code = re.search(r"\b(?:found|status)\s+([1-5][0-9]{2})\b", message or "")
            requests.append(
                Request(
                    start_ms=start,
                    elapsed_ms=max(0.0, end - start),
                    label=name[:128],
                    ok=parts[status_at] == "OK",
                    code=code.group(1) if code else ("200" if parts[status_at] == "OK" else "0"),
                )
            )
            if len(requests) > MAX_ROWS:
                raise ResultFileError(f"The Gatling log has more than {MAX_ROWS:,} requests.")
        elif kind == "USER" and len(parts) >= 4:
            event = next((p for p in parts if p in {"START", "END"}), None)
            stamp = next((p for p in reversed(parts) if p.isdigit() and len(p) >= 10), None)
            if event and stamp:
                user_events.append((float(stamp), 1 if event == "START" else -1))
    if user_events and requests:
        user_events.sort()
        active, index = 0, 0
        for request in sorted(requests, key=lambda r: r.start_ms):
            while index < len(user_events) and user_events[index][0] <= request.start_ms:
                active += user_events[index][1]
                index += 1
            request.users = max(active, 0)
    return requests


def _number(value) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return 0.0
    return result if math.isfinite(result) and result >= 0 else 0.0


def read_locust(raw: bytes) -> dict:
    """A k6-shaped summary from Locust's aggregates. Percentiles are Locust's own."""
    rows = list(csv.DictReader(io.StringIO(_text(raw))))
    if not rows or "Request Count" not in rows[0]:
        raise ResultFileError("The Locust file has no Request Count column. Send the *_stats.csv file.")
    total = next((row for row in rows if (row.get("Name") or "").strip() == "Aggregated"), None)
    per_request = [row for row in rows if row is not total and (row.get("Name") or "").strip()]
    if total is None:
        raise ResultFileError("The Locust file has no Aggregated row. Send the *_stats.csv file as Locust wrote it.")
    count = int(_number(total.get("Request Count")))
    failed = int(_number(total.get("Failure Count")))
    if count <= 0:
        raise ResultFileError("The Locust file records no requests.")
    endpoints = []
    for row in sorted(per_request, key=lambda r: -_number(r.get("Request Count")))[:MAX_LABELS]:
        requests = int(_number(row.get("Request Count")))
        if requests <= 0:
            continue
        method = (row.get("Type") or "").strip()
        endpoints.append(
            {
                "name": f"{method} {row['Name'].strip()}".strip()[:128],
                "requests": requests,
                "failed": min(int(_number(row.get("Failure Count"))), requests),
                "checks_failed": None,
                "p95_ms": _number(row.get("95%")),
                "avg_ms": _number(row.get("Average Response Time")),
                "status_codes": {},
                "failure_example_ms": {},
                "retained": min(requests, 2048),
            }
        )
    metrics = {
        "http_reqs": {"count": count, "rate": _number(total.get("Requests/s"))},
        "http_req_failed": {"rate": failed / count, "passes": failed, "fails": count - failed},
        "http_req_duration": {
            "avg": _number(total.get("Average Response Time")),
            "med": _number(total.get("50%") or total.get("Median Response Time")),
            "p(90)": _number(total.get("90%")),
            "p(95)": _number(total.get("95%")),
            "p(99)": _number(total.get("99%")),
            "max": _number(total.get("100%") or total.get("Max Response Time")),
            "min": _number(total.get("Min Response Time")),
        },
    }
    evidence = {
        "version": 1,
        "samples": [],
        "per_endpoint": endpoints,
        "checks": [],
        "sampled_percentiles": False,
        "omitted_labels": len(per_request) > MAX_LABELS,
    }
    return {"metrics": metrics, "perfagent_evidence": evidence}


# ---------------------------------------------------------------- one summary from many requests


def summarize(requests: list[Request]) -> dict:
    """The k6 summary shape (metrics and PerfAgent evidence) for individually recorded requests."""
    if not requests:
        raise ResultFileError("The file records no requests.")
    requests.sort(key=lambda r: r.start_ms)
    start = requests[0].start_ms
    end = max(r.start_ms + r.elapsed_ms for r in requests)
    seconds = max((end - start) / 1000, 0.001)
    times = sorted(r.elapsed_ms for r in requests)
    failed = sum(1 for r in requests if not r.ok)
    count = len(requests)
    users = [r.users for r in requests if r.users is not None]

    metrics: dict = {
        "http_reqs": {"count": count, "rate": count / seconds},
        "http_req_failed": {"rate": failed / count, "passes": failed, "fails": count - failed},
        "http_req_duration": {
            "avg": sum(times) / count,
            "min": times[0],
            "med": percentile(times, 50),
            "p(90)": percentile(times, 90),
            "p(95)": percentile(times, 95),
            "p(99)": percentile(times, 99),
            "max": times[-1],
        },
    }
    if users:
        metrics["vus"] = {"max": max(users), "min": min(users), "value": users[-1]}

    by_label: dict[str, list[Request]] = defaultdict(list)
    for request in requests:
        by_label[request.label].append(request)
    endpoints = []
    for label, items in sorted(by_label.items(), key=lambda kv: -len(kv[1]))[:MAX_LABELS]:
        label_times = sorted(r.elapsed_ms for r in items)
        codes: dict[str, int] = defaultdict(int)
        for item in items:
            if item.code:
                codes[item.code] += 1
        examples = {}
        for item in items:
            if not item.ok and item.code and (item.code == "0" or item.code[0] in "45") and item.code not in examples:
                examples[item.code] = item.elapsed_ms
            if len(examples) >= 8:
                break
        endpoints.append(
            {
                "name": label,
                "requests": len(items),
                "failed": sum(1 for r in items if not r.ok),
                "checks_failed": None,
                "p95_ms": percentile(label_times, 95),
                "avg_ms": sum(label_times) / len(items),
                "status_codes": dict(codes),
                "failure_example_ms": examples,
                "retained": min(len(items), 2048),
            }
        )

    bucket = max(1, math.ceil(seconds / MAX_SAMPLES))
    windows: dict[int, list[Request]] = defaultdict(list)
    for request in requests:
        windows[int((request.start_ms - start) / 1000 // bucket)].append(request)
    samples, total, total_failed = [], 0, 0
    for index in range(max(windows) + 1 if windows else 0):
        items = windows.get(index, [])
        window_times = sorted(r.elapsed_ms for r in items)
        bad = sum(1 for r in items if not r.ok)
        total += len(items)
        total_failed += bad
        active = [r.users for r in items if r.users is not None]
        samples.append(
            {
                "t": float((index + 1) * bucket),
                "rps": len(items) / bucket,
                "p95": percentile(window_times, 95) if items else None,
                "err": round(100 * bad / len(items), 4) if items else None,
                "active_vus": max(active) if active else None,
                "dropped_iterations": 0,
                "requests": total,
                "failed": total_failed,
                "window": {
                    "seconds": float(bucket),
                    "requests": len(items),
                    "p95": percentile(window_times, 95) if items else None,
                },
            }
        )
    evidence = {
        "version": 1,
        "samples": samples[:MAX_SAMPLES],
        "per_endpoint": endpoints,
        "checks": [],
        "sampled_percentiles": False,
        "omitted_labels": len(by_label) > MAX_LABELS,
    }
    return {"metrics": metrics, "perfagent_evidence": evidence}


def apply_pass_rules(summary: dict, thresholds: list[dict]) -> int:
    """Judge whole-test latency and error-rate rules (the test's own) against the converted
    numbers, written as k6 threshold outcomes. Returns how many rules were judged."""
    metrics = summary["metrics"]
    duration, failed = metrics["http_req_duration"], metrics["http_req_failed"]
    ops = {
        "<": lambda a, b: a < b,
        "<=": lambda a, b: a <= b,
        ">": lambda a, b: a > b,
        ">=": lambda a, b: a >= b,
    }
    judged = 0
    for rule in thresholds:
        if rule.get("step") or rule.get("journey") or rule.get("tag") or rule.get("page") or rule.get("op") not in ops:
            continue
        metric, value = rule.get("metric"), float(rule.get("value", 0))
        if metric in _K6_AGG:
            aggregation = _K6_AGG[metric]
            actual, target = duration.get(aggregation), duration
        elif metric == "error_rate":
            aggregation, actual, target = "rate", failed["rate"], failed
        else:
            continue
        if actual is None:
            continue
        expression = f"{aggregation}{rule['op']}{value:g}"
        target.setdefault("thresholds", {})[expression] = {"ok": ops[rule["op"]](actual, value)}
        judged += 1
    return judged


def convert_result_file(raw: bytes, filename: str = "", thresholds: list[dict] | None = None) -> tuple[bytes, str]:
    """Return ``(k6 summary JSON, tool)`` for a k6, JMeter, Gatling or Locust result file."""
    tool = detect_tool(raw, filename)
    if tool == "k6":
        return raw, tool
    if tool == "jmeter":
        head = _text(raw[:4096]).lstrip()
        summary = summarize(read_jmeter_xml(raw) if head.startswith("<") else read_jmeter_csv(raw))
    elif tool == "gatling":
        summary = summarize(read_gatling(raw))
    else:
        summary = read_locust(raw)
    if thresholds:
        apply_pass_rules(summary, thresholds)
    return json.dumps(summary, allow_nan=False).encode(), tool


__all__ = [
    "ResultFileError",
    "TOOLS",
    "TOOL_NAMES",
    "apply_pass_rules",
    "convert_result_file",
    "detect_tool",
    "percentile",
    "read_gatling",
    "read_jmeter_csv",
    "read_jmeter_xml",
    "read_locust",
    "summarize",
]
