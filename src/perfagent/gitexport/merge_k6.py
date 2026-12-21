"""Merge the results of one test split over several machines. Standard library only.

Copied into exported frameworks as scripts/merge_k6.py. Each machine ran one k6
execution segment and wrote ``<test>-summary.json`` (k6's summary export plus PerfAgent's
evidence, with response-time histograms) and ``<test>-workload.json``. This writes the
same two files for the whole test, so PerfAgent imports a split run like any other.

Usage:  python3 scripts/merge_k6.py <folder holding one sub-folder per part> <output folder>

- Counters, rates and checks add up exactly.
- Response-time percentiles come from the merged histograms (within 0.5%). A trend no
  machine kept a histogram for uses the slowest machine's value, so a merged result is
  never better than the truth, and is listed under ``approximate_metrics``.
- Thresholds are evaluated again on the merged values.
- A missing part makes the merge exit 1 and is listed under ``missing_parts``.
- Parts tagged with a region (PERFAGENT_REGION) also get per-region numbers under
  ``regions``, and ``start_spread_s`` says how far apart the regions started.

Exit code: 0 every threshold passed, 99 a threshold failed (as k6), 1 a part is missing
or unreadable.
"""

import json
import re
import shutil
import sys
from fractions import Fraction
from pathlib import Path

HIST_FLOOR = 0.001
HIST_GROWTH = 1.01
HIST_BINS = 2400
_THRESHOLD = re.compile(r"^\s*([a-z]+(?:\(\s*[0-9.]+\s*\))?)\s*(<=|>=|==|!=|<|>)\s*([-+0-9.eE]+)\s*$")


# ---- histograms -------------------------------------------------------------------


def merge_histograms(items):
    items = [item for item in items if isinstance(item, dict) and item.get("count")]
    if not items:
        return None
    bins = {}
    for item in items:
        for index, count in (item.get("bins") or {}).items():
            bins[int(index)] = bins.get(int(index), 0) + int(count)
    return {
        "count": sum(int(item["count"]) for item in items),
        "total": sum(float(item.get("total") or 0) for item in items),
        "min": min(float(item["min"]) for item in items if item.get("min") is not None),
        "max": max(float(item["max"]) for item in items if item.get("max") is not None),
        "zeros": sum(int(item.get("zeros") or 0) for item in items),
        "bins": bins,
    }


def percentile(histogram, p):
    """Like numpy's default percentile, read from bucket middles and clamped to min and max."""
    count = histogram["count"]
    rank = p / 100 * (count - 1)
    seen = histogram["zeros"]
    if rank < seen:
        return max(histogram["min"], 0.0)
    for index in sorted(histogram["bins"]):
        seen += histogram["bins"][index]
        if seen > rank:
            middle = HIST_FLOOR * HIST_GROWTH ** (index + 0.5)
            return min(max(middle, histogram["min"]), histogram["max"])
    return histogram["max"]


def trend_from_histogram(histogram, keys):
    values = {}
    for key in keys:
        if key == "avg":
            values[key] = histogram["total"] / histogram["count"]
        elif key == "min":
            values[key] = histogram["min"]
        elif key == "max":
            values[key] = histogram["max"]
        elif key == "med":
            values[key] = percentile(histogram, 50)
        elif key == "count":
            values[key] = histogram["count"]
        elif key.startswith("p("):
            values[key] = percentile(histogram, float(key[2:-1]))
    return values


# ---- k6 summary metrics -------------------------------------------------------------


def _kind(values):
    if "passes" in values and "fails" in values:
        return "rate"
    if "count" in values and "rate" in values and "avg" not in values:
        return "counter"
    if "value" in values and "avg" not in values:
        return "gauge"
    return "trend"


def merge_metric(key, entries, histogram=None):
    """Merge one metric across parts. Returns (values, exact)."""
    entries = [entry for entry in entries if isinstance(entry, dict)]
    first = entries[0]
    kind = _kind(first)
    if kind == "counter":
        return {
            "count": sum(e.get("count") or 0 for e in entries),
            "rate": sum(e.get("rate") or 0 for e in entries),
        }, True
    if kind == "rate":
        passes = sum(e.get("passes") or 0 for e in entries)
        fails = sum(e.get("fails") or 0 for e in entries)
        return {"passes": passes, "fails": fails, "value": passes / (passes + fails) if passes + fails else 0}, True
    if kind == "gauge":
        # Each machine runs its own users: the test's users are the sum; other gauges keep the largest.
        combine = sum if key.split("{")[0] in ("vus", "vus_max") else max
        return {name: combine(e.get(name) or 0 for e in entries) for name in ("value", "min", "max")}, True
    stats = [name for name in first if name != "thresholds"]
    if histogram is not None:
        return trend_from_histogram(histogram, stats), True
    merged = {}
    counts = [e.get("count") for e in entries]
    for name in stats:
        values = [e.get(name) for e in entries if isinstance(e.get(name), (int, float))]
        if not values:
            continue
        if name == "min":
            merged[name] = min(values)
        elif name == "count":
            merged[name] = sum(values)
        elif name == "avg" and all(isinstance(c, (int, float)) for c in counts) and sum(counts):
            merged[name] = sum(e["avg"] * e["count"] for e in entries) / sum(counts)
        else:
            merged[name] = max(values)  # never better than the slowest machine
    return merged, False


def threshold_ok(expression, values):
    match = _THRESHOLD.match(expression)
    if not match:
        return None
    aggregation, op, target = match.group(1).replace(" ", ""), match.group(2), float(match.group(3))
    actual = values.get(aggregation)
    if aggregation == "rate" and actual is None:
        actual = values.get("value")
    if not isinstance(actual, (int, float)):
        return None
    return {
        "<": actual < target,
        "<=": actual <= target,
        ">": actual > target,
        ">=": actual >= target,
        "==": actual == target,
        "!=": actual != target,
    }[op]


def _breached(outcome):
    if isinstance(outcome, bool):
        return outcome  # the original export records whether the threshold was breached
    if isinstance(outcome, dict) and isinstance(outcome.get("ok"), bool):
        return not outcome["ok"]
    return None


def merge_groups(groups):
    groups = [group for group in groups if isinstance(group, dict)]
    if not groups:
        return None
    merged = {key: value for key, value in groups[0].items() if key not in ("groups", "checks")}
    checks = {}
    for group in groups:
        items = group.get("checks") or {}
        for name, check in items.items() if isinstance(items, dict) else ((c.get("name"), c) for c in items):
            entry = checks.setdefault(name, {**check, "passes": 0, "fails": 0})
            entry["passes"] += check.get("passes") or 0
            entry["fails"] += check.get("fails") or 0
    merged["checks"] = checks if isinstance(groups[0].get("checks"), dict) else list(checks.values())
    children = {}
    for group in groups:
        items = group.get("groups") or {}
        for name, child in items.items() if isinstance(items, dict) else ((c.get("name"), c) for c in items):
            children.setdefault(name, []).append(child)
    merged_children = {name: merge_groups(items) for name, items in children.items()}
    merged["groups"] = merged_children if isinstance(groups[0].get("groups"), dict) else list(merged_children.values())
    return merged


# ---- PerfAgent evidence ---------------------------------------------------------------


def _add_counts(target, source):
    for key, value in (source or {}).items():
        target[key] = target.get(key, 0) + value


def merge_samples(series):
    """Running totals per sample time: each part's latest sample at or before the time, summed."""
    series = [items for items in series if items]
    if not series:
        return []
    grid = max(series, key=len)
    merged = []
    for point in grid:
        latest = []
        for items in series:
            found = None
            for item in items:
                if item.get("t", 0) <= point.get("t", 0) + 0.5:
                    found = item
            if found:
                latest.append(found)
        requests = sum(item.get("requests") or 0 for item in latest)
        failed = sum(item.get("failed") or 0 for item in latest)
        windows = [item.get("window") for item in latest if isinstance(item.get("window"), dict)]
        p95s = [item.get("p95") for item in latest if isinstance(item.get("p95"), (int, float))]
        window_p95 = [w.get("p95") for w in windows if isinstance(w.get("p95"), (int, float))]
        vus = [item.get("active_vus") for item in latest if isinstance(item.get("active_vus"), (int, float))]
        merged.append(
            {
                "t": point.get("t"),
                "rps": round(sum(item.get("rps") or 0 for item in latest), 4),
                "p95": max(p95s) if p95s else None,
                "err": round(min(1, failed / requests) * 100, 4) if requests else None,
                "active_vus": sum(vus) if vus else None,
                "dropped_iterations": sum(item.get("dropped_iterations") or 0 for item in latest),
                "requests": requests,
                "failed": failed,
                "throttled": sum(item.get("throttled") or 0 for item in latest),
                "window": {
                    "seconds": point.get("window", {}).get("seconds")
                    if isinstance(point.get("window"), dict)
                    else None,
                    "requests": sum(w.get("requests") or 0 for w in windows),
                    "p95": max(window_p95) if window_p95 else None,
                },
            }
        )
    return merged


def merge_evidence(evidences):
    evidences = [e for e in evidences if isinstance(e, dict)]
    if not evidences:
        return None
    histograms = [e.get("histograms") or {} for e in evidences]
    endpoints = {}
    for evidence in evidences:
        for item in evidence.get("per_endpoint") or []:
            endpoints.setdefault(item.get("name"), []).append(item)
    per_endpoint = []
    for name, items in endpoints.items():
        requests = sum(item.get("requests") or 0 for item in items)
        histogram = merge_histograms(h.get("endpoints", {}).get(name) for h in histograms)
        statuses, examples = {}, {}
        for item in items:
            _add_counts(statuses, item.get("status_codes"))
            for status, value in (item.get("failure_example_ms") or {}).items():
                if len(examples) < 8:
                    examples.setdefault(status, value)
        checks_failed = [item.get("checks_failed") for item in items if item.get("checks_failed") is not None]
        p95s = [item.get("p95_ms") for item in items if isinstance(item.get("p95_ms"), (int, float))]
        per_endpoint.append(
            {
                "name": name,
                "requests": requests,
                "failed": sum(item.get("failed") or 0 for item in items),
                "status_codes": statuses,
                "failure_example_ms": examples,
                "checks_failed": sum(checks_failed) if checks_failed else None,
                "p95_ms": round(percentile(histogram, 95), 4) if histogram else (max(p95s) if p95s else None),
                "avg_ms": round(
                    sum((item.get("avg_ms") or 0) * (item.get("requests") or 0) for item in items) / requests, 4
                )
                if requests
                else 0,
                # Each part keeps at most 2048 examples; the merged count stays within that bound.
                "retained": min(2048, sum(item.get("retained") or 0 for item in items)),
            }
        )
    journey_buckets = {}
    for evidence in evidences:
        for journey, counts in (evidence.get("journey_buckets") or {}).items():
            _add_counts(journey_buckets.setdefault(journey, {}), counts)

    def summed(field, keys, value):
        totals = {}
        for evidence in evidences:
            for item in evidence.get(field) or []:
                key = tuple(item.get(k) for k in keys)
                entry = totals.setdefault(key, {**{k: item.get(k) for k in keys}, **{v: 0 for v in value}})
                for v in value:
                    entry[v] += item.get(v) or 0
        return list(totals.values())

    checks = summed("checks", ("name",), ("passed", "failed"))
    for check in checks:
        check["total"] = check["passed"] + check["failed"]
    return {
        "version": 1,
        "parts": len(evidences),
        "samples": merge_samples([e.get("samples") for e in evidences]),
        "per_endpoint": per_endpoint,
        "omitted_labels": any(e.get("omitted_labels") for e in evidences),
        "journey_buckets": journey_buckets,
        "checks_by_scope": summed("checks_by_scope", ("endpoint", "check"), ("passed", "failed")),
        "failed_checks_by_scope": summed("failed_checks_by_scope", ("endpoint", "check", "phase"), ("count",)),
        "sampled_percentiles": not all(h.get("http_req_duration") for h in histograms),
        "checks": checks,
    }


# ---- regions (F3) ------------------------------------------------------------------------

_PART_REGION = re.compile(r"-part-[0-9]+-([a-z][a-z0-9-]{0,23})$")


def _segment_share(segment):
    try:
        start, end = (Fraction(value) for value in str(segment).split(":"))
    except (ValueError, ZeroDivisionError):
        return Fraction(0)
    return end - start


def _metric(summary, key):
    value = (summary.get("metrics") or {}).get(key)
    return value if isinstance(value, dict) else {}


def merge_regions(summaries, missing=()):
    """Per-region numbers for a test loaded from several regions, or None when no part has a region.

    Returns (regions, start_spread_s). Percentiles come from the region's merged histograms; a
    part without one makes the region use its slowest part's value, marked not exact.
    """
    evidences = [
        s.get("perfagent_evidence") if isinstance(s.get("perfagent_evidence"), dict) else {} for s in summaries
    ]
    if not any(e.get("region") for e in evidences):
        return None, None
    groups = {}
    for index, summary in enumerate(summaries):
        evidence = evidences[index]
        groups.setdefault(evidence.get("region") or "unknown", []).append((summary, evidence))
    lost = {}
    for name in missing:
        match = _PART_REGION.search(str(name))
        region = match.group(1) if match else "unknown"
        lost[region] = lost.get(region, 0) + 1
        groups.setdefault(region, [])
    regions = []
    for name, items in groups.items():
        requests = sum(int(_metric(s, "http_reqs").get("count") or 0) for s, _ in items)
        failed = sum(int(_metric(s, "http_req_failed").get("passes") or 0) for s, _ in items)
        durations = [_metric(s, "http_req_duration") for s, _ in items]
        histograms = [((e.get("histograms") or {}).get("http_req_duration")) for _, e in items]
        histogram = merge_histograms(histograms) if items and all(histograms) else None
        exact = histogram is not None or len(items) == 1

        def slowest(key, durations=durations):
            values = [d.get(key) for d in durations if isinstance(d.get(key), (int, float))]
            return round(max(values), 4) if values else None

        if histogram is not None:
            p50, p95, p99 = (round(percentile(histogram, q), 4) for q in (50, 95, 99))
            avg = round(histogram["total"] / histogram["count"], 4)
        else:
            p50, p95, p99 = slowest("med"), slowest("p(95)"), slowest("p(99)")
            counted = [
                (_metric(s, "http_req_duration").get("avg"), int(_metric(s, "http_reqs").get("count") or 0))
                for s, _ in items
            ]
            weight = sum(count for avg, count in counted if isinstance(avg, (int, float)))
            avg = (
                round(sum(avg * count for avg, count in counted if isinstance(avg, (int, float))) / weight, 4)
                if weight
                else None
            )
        regions.append(
            {
                "name": name,
                "parts": len(items),
                "planned_share": round(
                    float(sum((_segment_share(e.get("segment")) for _, e in items), Fraction(0))), 4
                ),
                "requests": requests,
                "failed": failed,
                "error_rate": round(failed / requests, 6) if requests else 0.0,
                "rps": round(sum(float(_metric(s, "http_reqs").get("rate") or 0) for s, _ in items), 4),
                "p50_ms": p50,
                "p95_ms": p95,
                "p99_ms": p99,
                "avg_ms": avg,
                "exact": exact,
                "missing_parts": lost.get(name, 0),
            }
        )
    # The share actually run: k6 rounds each part to whole users, so 4 users at 2:1 run as 3 and 1.
    total = sum(region["requests"] for region in regions)
    for region in regions:
        region["share"] = round(region["requests"] / total, 4) if total else region["planned_share"]
    starts = [e.get("started_at") for e in evidences if isinstance(e.get("started_at"), (int, float))]
    spread = round(max(starts) - min(starts), 3) if len(starts) > 1 else None
    return regions, spread


# ---- one test ---------------------------------------------------------------------------


def merge_summaries(summaries, missing=()):
    """Merge k6 summary exports (each with perfagent_evidence) of the parts of one test."""
    evidences = [s.get("perfagent_evidence") for s in summaries]
    histograms = [(e or {}).get("histograms") or {} for e in evidences]
    keys = []
    for summary in summaries:
        for key in summary.get("metrics") or {}:
            if key not in keys:
                keys.append(key)
    metrics, approximate, failed = {}, [], False
    for key in keys:
        entries = [(s.get("metrics") or {}).get(key) for s in summaries]
        present = [entry for entry in entries if isinstance(entry, dict)]
        if key == "http_req_duration":
            histogram = merge_histograms(h.get("http_req_duration") for h in histograms)
        else:
            histogram = merge_histograms((h.get("thresholds") or {}).get(key) for h in histograms)
        if histogram is not None and len([h for h in histograms if h]) < len(summaries):
            histogram = None  # a part without histograms: fall back rather than undercount
        values, exact = merge_metric(key, present, histogram)
        if not exact:
            approximate.append(key)
        thresholds = {}
        for entry in present:
            for expression in entry.get("thresholds") or {}:
                if expression in thresholds:
                    continue
                ok = threshold_ok(expression, values)
                if ok is None:
                    # Cannot recompute: breached anywhere means breached.
                    breaches = [_breached((e.get("thresholds") or {}).get(expression)) for e in present]
                    ok = not any(breaches) if all(b is not None for b in breaches) else None
                thresholds[expression] = {"ok": ok} if ok is not None else {}
                failed |= ok is False
        if thresholds:
            values["thresholds"] = thresholds
        metrics[key] = values
    merged = {
        key: value for key, value in summaries[0].items() if key not in ("metrics", "root_group", "perfagent_evidence")
    }
    merged["metrics"] = metrics
    root = merge_groups([s.get("root_group") for s in summaries])
    if root is not None:
        merged["root_group"] = root
    evidence = merge_evidence(evidences)
    if evidence is not None:
        evidence["approximate_metrics"] = approximate
        if any((e or {}).get("stopped_reason") for e in evidences):
            evidence["stopped_reason"] = "aborted"
        regions, spread = merge_regions(summaries, missing)
        if regions is not None:
            evidence["regions"] = regions
            if spread is not None:
                evidence["start_spread_s"] = spread
        merged["perfagent_evidence"] = evidence
    return merged, failed


def merge_folder(parts_dir, out_dir):
    parts_dir, out_dir = Path(parts_dir), Path(out_dir)
    parts = sorted(path for path in parts_dir.iterdir() if path.is_dir()) if parts_dir.is_dir() else []
    if not parts:
        print(f"No parts found under {parts_dir}", file=sys.stderr)
        return 1
    tests = sorted({path.name[: -len("-summary.json")] for part in parts for path in part.glob("*-summary.json")})
    out_dir.mkdir(parents=True, exist_ok=True)
    if len(parts) == 1:
        # One machine: k6's own exact numbers, unchanged.
        for path in parts[0].iterdir():
            if path.is_file():
                shutil.copyfile(path, out_dir / path.name)
        print(f"ONE PART: {len(tests)} result(s) copied unchanged")
        return 0 if tests else 1
    status = 0
    for test in tests:
        summaries, missing = [], []
        for part in parts:
            path = part / f"{test}-summary.json"
            try:
                summaries.append(json.loads(path.read_text(encoding="utf-8")))
            except (OSError, ValueError):
                missing.append(part.name)
        if not summaries:
            status = 1
            continue
        merged, failed = merge_summaries(summaries, missing)
        if missing:
            if isinstance(merged.get("perfagent_evidence"), dict):
                merged["perfagent_evidence"]["missing_parts"] = missing
            status = 1
            print(f"MISSING {test}: no result from {', '.join(missing)}", file=sys.stderr)
        elif failed and status == 0:
            status = 99
        (out_dir / f"{test}-summary.json").write_text(json.dumps(merged, allow_nan=False), encoding="utf-8")
        workload = next(
            (part / f"{test}-workload.json" for part in parts if (part / f"{test}-workload.json").is_file()), None
        )
        if workload is not None:
            try:
                manifest = json.loads(workload.read_text(encoding="utf-8"))
                manifest["parts"] = len(parts)
                (out_dir / f"{test}-workload.json").write_text(json.dumps(manifest), encoding="utf-8")
            except (OSError, ValueError):
                pass
        print(f"MERGED {test}: {len(summaries)} of {len(parts)} parts" + (" (threshold failed)" if failed else ""))
    if not tests:
        print("No k6 results found in the parts.", file=sys.stderr)
        return 1
    return status


def main(argv):
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    return merge_folder(argv[1], argv[2])


if __name__ == "__main__":
    sys.exit(main(sys.argv))
