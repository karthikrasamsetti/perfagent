"""One test split over two machines merges into the same answer as one machine (S3).

Runs real k6 twice as two execution segments through the exported collector, merges
them with the exported merge script, and compares with one run of the whole test.
Traffic goes only to a fixture server on 127.0.0.1.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from perfagent.gitexport import merge_k6
from perfagent.runner.k6_binary import find_k6

GITEXPORT = Path(__file__).resolve().parents[1] / "src" / "perfagent" / "gitexport"

SCRIPT = """
import http from 'k6/http';
import { check } from 'k6';
import exec from 'k6/execution';
export const options = {
  scenarios: { browse: { executor: 'shared-iterations', vus: 4, iterations: 400, maxDuration: '60s' } },
  thresholds: {
    'http_req_duration{name:GET /slow}': ['p(95)<5000'],
    http_req_duration: ['p(95)<5000', 'avg<5000'],
    http_req_failed: ['rate<0.5'],
    checks: ['rate>0.5'],
  },
};
export default function () {
  const fast = http.get(__ENV.BASE + '/fast', { tags: { name: 'GET /fast' } });
  check(fast, { 'fast is 200': r => r.status === 200 });
  const slow = http.get(__ENV.BASE + '/slow', { tags: { name: 'GET /slow' } });
  check(slow, { 'slow is 200': r => r.status === 200 });
  // Unique across machines too, so exactly 40 of the 400 iterations ask for /missing.
  if (exec.scenario.iterationInTest % 10 === 0) http.get(__ENV.BASE + '/missing', { tags: { name: 'GET /missing' } });
}
"""


class Fixture(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"  # keep-alive, so k6's users reuse connections

    def do_GET(self):  # noqa: N802
        if self.path == "/slow":
            time.sleep(0.02)
        status = 404 if self.path == "/missing" else 200
        self.send_response(status)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, *args):
        pass


@pytest.fixture
def server():
    class Server(ThreadingHTTPServer):
        request_queue_size = 256
        daemon_threads = True

    httpd = Server(("127.0.0.1", 0), Fixture)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


def _framework(root: Path) -> Path:
    (root / "tests" / "demo").mkdir(parents=True)
    (root / "tests" / "demo" / "loadtest.js").write_text(SCRIPT)
    (root / "results").mkdir()
    (root / "scripts").mkdir()
    shutil.copy(GITEXPORT / "collect_k6.py", root / "scripts" / "collect_k6.py")
    return root


def _collect(root: Path, base: str, extra: dict) -> subprocess.Popen:
    k6 = find_k6()
    env = {
        **os.environ,
        "PATH": str(Path(k6).parent) + os.pathsep + os.environ.get("PATH", ""),
        "BASE": base,
        "K6_NO_USAGE_REPORT": "true",
        **extra,
    }
    return subprocess.Popen([sys.executable, "scripts/collect_k6.py", "demo", "dev"], cwd=root, env=env)


@pytest.mark.k6
@pytest.mark.skipif(not find_k6(), reason="needs an installed k6 binary")
def test_two_segments_merge_to_the_whole_run(tmp_path, server):
    whole = _framework(tmp_path / "whole")
    assert _collect(whole, server, {}).wait(timeout=120) == 0
    parts = []
    for index in (1, 2):
        root = _framework(tmp_path / f"part-{index}")
        parts.append(
            (
                root,
                _collect(
                    root,
                    server,
                    {"PERFAGENT_PART": str(index), "PERFAGENT_PARTS": "2"},
                ),
            )
        )
    for _, process in parts:
        assert process.wait(timeout=120) == 0
    downloaded = tmp_path / "downloaded"
    for index, (root, _) in enumerate(parts, start=1):
        shutil.copytree(root / "results", downloaded / f"perf-results-fw-part-{index}")
    out = tmp_path / "merged"
    assert merge_k6.merge_folder(downloaded, out) == 0

    single = json.loads((whole / "results" / "demo-summary.json").read_text())
    merged = json.loads((out / "demo-summary.json").read_text())
    one, two = single["metrics"], merged["metrics"]
    # Each part really ran half of the work.
    halves = [json.loads((root / "results" / "demo-summary.json").read_text()) for root, _ in parts]
    assert [half["metrics"]["iterations"]["count"] for half in halves] == [200, 200]
    # Counts are exact.
    for key in ("http_reqs", "iterations"):
        assert two[key]["count"] == one[key]["count"]
    assert two["http_req_failed"]["passes"] == one["http_req_failed"]["passes"]
    assert two["checks"]["passes"] == one["checks"]["passes"] and two["checks"]["fails"] == one["checks"]["fails"]
    # Percentiles come from merged histograms: same order as one machine (timing noise allowed).
    slow_one, slow_two = one["http_req_duration{name:GET /slow}"], two["http_req_duration{name:GET /slow}"]
    assert slow_two["p(95)"] == pytest.approx(slow_one["p(95)"], rel=0.5)
    assert slow_two["p(95)"] > 15  # the fixture holds /slow for 20 ms
    # Thresholds were evaluated again on the merged values.
    assert two["http_req_failed"]["thresholds"] == {"rate<0.5": {"ok": True}}
    assert two["http_req_duration{name:GET /slow}"]["thresholds"] == {"p(95)<5000": {"ok": True}}
    evidence = merged["perfagent_evidence"]
    assert evidence["parts"] == 2 and evidence["sampled_percentiles"] is False
    assert "http_req_duration" not in evidence["approximate_metrics"]
    endpoints = {item["name"]: item for item in evidence["per_endpoint"]}
    assert endpoints["GET /missing"]["status_codes"] == {"404": 40}
    assert endpoints["GET /fast"]["requests"] == 400
    # PerfAgent imports the merged file (it used to refuse the merge's own keys).
    from perfagent.api.projects import _parse_ci_artifact

    snapshot, _, _, imported = _parse_ci_artifact((out / "demo-summary.json").read_bytes())
    assert imported["parts"] == 2 and snapshot["requests"] == one["http_reqs"]["count"]


def test_segment_flags_split_evenly():
    sys.path.insert(0, str(GITEXPORT))
    try:
        import collect_k6
    finally:
        sys.path.remove(str(GITEXPORT))
    assert collect_k6.segment_args(1, 1) == []
    assert collect_k6.segment_args(1, 3) == [
        "--execution-segment",
        "0:1/3",
        "--execution-segment-sequence",
        "0,1/3,2/3,1",
    ]
    assert collect_k6.segment_args(3, 3)[1] == "2/3:1"
    with pytest.raises(ValueError):
        collect_k6.segment_args(4, 3)


def test_one_part_is_copied_unchanged(tmp_path):
    part = tmp_path / "parts" / "perf-results-fw-part-1"
    part.mkdir(parents=True)
    summary = {"metrics": {"http_reqs": {"count": 3, "rate": 1.5}}, "perfagent_evidence": {"version": 1}}
    (part / "demo-summary.json").write_text(json.dumps(summary))
    (part / "demo-workload.json").write_text('{"test": "demo"}')
    assert merge_k6.merge_folder(tmp_path / "parts", tmp_path / "out") == 0
    assert json.loads((tmp_path / "out" / "demo-summary.json").read_text()) == summary
    assert (tmp_path / "out" / "demo-workload.json").read_text() == '{"test": "demo"}'


def _part(root, name, summary):
    folder = root / name
    folder.mkdir(parents=True)
    (folder / "demo-summary.json").write_text(json.dumps(summary))


def _summary(reqs, failed, p95, *, histogram=None):
    return {
        "metrics": {
            "http_reqs": {"count": reqs, "rate": reqs / 10},
            "vus": {"value": 2, "min": 0, "max": 2},
            "http_req_failed": {
                "passes": failed,
                "fails": reqs - failed,
                "value": failed / reqs,
                "thresholds": {"rate<0.05": False},
            },
            "http_req_waiting": {"avg": 10.0, "min": 1.0, "med": 9.0, "max": 40.0, "p(90)": 20.0, "p(95)": p95},
        },
        "perfagent_evidence": {
            "version": 1,
            "per_endpoint": [],
            "samples": [],
            **({"histograms": histogram} if histogram else {}),
        },
    }


def test_thresholds_are_judged_again_and_trends_without_histograms_take_the_slowest_part(tmp_path):
    parts = tmp_path / "parts"
    _part(parts, "a", _summary(100, 1, 30.0))
    _part(parts, "b", _summary(100, 9, 50.0))  # 9% alone, 5% overall: k6 per part said a breach
    assert merge_k6.merge_folder(parts, tmp_path / "out") == 99
    merged = json.loads((tmp_path / "out" / "demo-summary.json").read_text())
    metrics = merged["metrics"]
    assert metrics["http_reqs"] == {"count": 200, "rate": 20.0}
    assert metrics["vus"]["value"] == 4
    assert metrics["http_req_failed"]["value"] == pytest.approx(0.05)
    assert metrics["http_req_failed"]["thresholds"] == {"rate<0.05": {"ok": False}}
    assert metrics["http_req_waiting"]["p(95)"] == 50.0
    assert "http_req_waiting" in merged["perfagent_evidence"]["approximate_metrics"]


def test_a_missing_part_fails_the_merge_and_is_named(tmp_path):
    parts = tmp_path / "parts"
    _part(parts, "a", _summary(100, 0, 30.0))
    (parts / "b").mkdir()
    assert merge_k6.merge_folder(parts, tmp_path / "out") == 1
    merged = json.loads((tmp_path / "out" / "demo-summary.json").read_text())
    assert merged["perfagent_evidence"]["missing_parts"] == ["b"]


def test_histogram_percentiles_match_the_numbers():
    import random

    import numpy as np

    from perfagent.stats.samples import Samples

    rng = random.Random(3)
    values = [rng.lognormvariate(3.5, 0.7) for _ in range(20_000)]
    halves = []
    for chunk in (values[:10_000], values[10_000:]):
        histogram = {"count": 0, "total": 0.0, "min": None, "max": None, "zeros": 0, "bins": {}}
        sys.path.insert(0, str(GITEXPORT))
        try:
            import collect_k6

            h = collect_k6.Histogram()
            for value in chunk:
                h.add(value)
            histogram = h.to_json()
        finally:
            sys.path.remove(str(GITEXPORT))
        halves.append(histogram)
    merged = merge_k6.merge_histograms(halves)
    for p in (50, 90, 95, 99):
        assert merge_k6.percentile(merged, p) == pytest.approx(float(np.percentile(values, p)), rel=0.006)
    # The same bucket edges as PerfAgent's own bounded samples.
    samples = Samples(exact_limit=10)
    for value in values:
        samples.append(value)
    assert merge_k6.percentile(merged, 95) == pytest.approx(samples.percentile(95), rel=1e-9)


@pytest.mark.k6
@pytest.mark.skipif(not find_k6(), reason="needs an installed k6 binary")
@pytest.mark.skipif(shutil.which("sh") is None, reason="POSIX sh not available (Windows)")
def test_an_exported_framework_split_over_two_machines_merges(tmp_path, server):
    """What a CI machine runs: the exported run-tests.sh with PERFAGENT_PART, then the exported merge."""
    from perfagent.contracts.load_model import LoadProfile, LoadProfileType, Stage
    from perfagent.gitexport import build_framework
    from tests.test_git_export import _model

    model = _model(
        target_base_url=server,
        headers={},
        load_profile=LoadProfile(type=LoadProfileType.RAMP, stages=[Stage(duration_seconds=4, target_users=4)]),
    )
    k6 = find_k6()
    downloaded = tmp_path / "parts"
    for part in (1, 2):
        root = tmp_path / f"machine-{part}"
        build_framework(
            root, framework_name="fw", test_name="checkout", model=model, plan_id="a" * 32, script_id="b" * 32
        )
        env = {
            **os.environ,
            "PATH": str(Path(k6).parent) + os.pathsep + os.environ.get("PATH", ""),
            "K6_NO_USAGE_REPORT": "true",
            "PERFAGENT_PART": str(part),
            "PERFAGENT_PARTS": "2",
            "PERFAGENT_TELEMETRY_URL": "https://telemetry.invalid/x",
            "PERFAGENT_TELEMETRY_TOKEN": "fixture-only",
        }
        done = subprocess.run(
            ["sh", "scripts/run-tests.sh", "checkout", "dev", "load"], cwd=root / "fw", env=env, timeout=120
        )
        assert done.returncode == 0
        # CI's "Record workload identity" step writes this next to the summary.
        (root / "fw" / "results" / "checkout-workload.json").write_text('{"test": "checkout", "environment": "dev"}')
        shutil.copytree(root / "fw" / "results", downloaded / f"perf-results-fw-part-{part}")
    halves = [
        json.loads((downloaded / name / "checkout-summary.json").read_text())
        for name in sorted(p.name for p in downloaded.iterdir())
    ]
    assert all(
        "histograms" in half["perfagent_evidence"] for half in halves
    )  # evidence was collected without being asked
    out = tmp_path / "merged"
    merged_run = subprocess.run(
        [sys.executable, str(tmp_path / "machine-1" / "fw" / "scripts" / "merge_k6.py"), str(downloaded), str(out)],
        capture_output=True,
        text=True,
    )
    assert merged_run.returncode == 0, merged_run.stderr
    merged = json.loads((out / "checkout-summary.json").read_text())
    assert merged["metrics"]["http_reqs"]["count"] == sum(h["metrics"]["http_reqs"]["count"] for h in halves)
    assert merged["metrics"]["vus_max"]["max"] == sum(h["metrics"]["vus_max"]["max"] for h in halves) == 4
    assert all(rule.get("ok") is True for rule in merged["metrics"]["http_req_duration"].get("thresholds", {}).values())
    assert json.loads((out / "checkout-workload.json").read_text())["parts"] == 2


# ---- F3: regions ---------------------------------------------------------------------------

from perfagent.gitexport import collect_k6  # noqa: E402


def _region_summary(reqs, failed, p95, region, segment, started_at, histogram=None):
    summary = _summary(reqs, failed, p95, histogram=histogram)
    summary["metrics"]["http_req_duration"] = {
        "avg": p95 / 2,
        "min": 1.0,
        "med": p95 / 3,
        "max": p95 * 2,
        "p(90)": p95 * 0.9,
        "p(95)": p95,
        "p(99)": p95 * 1.2,
    }
    summary["perfagent_evidence"].update(region=region, segment=segment, started_at=started_at)
    return summary


def test_without_regions_the_merge_adds_no_region_keys(tmp_path):
    parts = tmp_path / "parts"
    _part(parts, "a", _summary(100, 0, 30.0))
    _part(parts, "b", _summary(100, 0, 50.0))
    merge_k6.merge_folder(parts, tmp_path / "out")
    evidence = json.loads((tmp_path / "out" / "demo-summary.json").read_text())["perfagent_evidence"]
    assert "regions" not in evidence and "start_spread_s" not in evidence


def test_parts_tagged_with_regions_merge_per_region(tmp_path):
    parts = tmp_path / "parts"
    _part(parts, "perf-results-fw-part-1-eu-west", _region_summary(1000, 10, 100.0, "eu-west", "0:1/3", 1000.0))
    _part(parts, "perf-results-fw-part-2-eu-west", _region_summary(1000, 0, 140.0, "eu-west", "1/3:2/3", 1002.5))
    _part(parts, "perf-results-fw-part-3-us-east", _region_summary(500, 50, 400.0, "us-east", "2/3:1", 1004.0))
    merge_k6.merge_folder(parts, tmp_path / "out")
    raw = (tmp_path / "out" / "demo-summary.json").read_bytes()
    evidence = json.loads(raw)["perfagent_evidence"]
    eu, us = evidence["regions"]
    assert eu["name"] == "eu-west" and eu["parts"] == 2 and eu["planned_share"] == pytest.approx(0.6667)
    assert eu["share"] == pytest.approx(0.8)  # 2,000 of 2,500 requests
    assert eu["requests"] == 2000 and eu["failed"] == 10 and eu["error_rate"] == 0.005
    assert eu["p95_ms"] == 140.0 and eu["exact"] is False  # no histograms: the slowest part, marked
    assert us == {
        "name": "us-east",
        "parts": 1,
        "share": pytest.approx(0.2),
        "planned_share": pytest.approx(0.3333),
        "requests": 500,
        "failed": 50,
        "error_rate": 0.1,
        "rps": 50.0,
        "p50_ms": pytest.approx(133.3333),
        "p95_ms": 400.0,
        "p99_ms": 480.0,
        "avg_ms": 200.0,
        "exact": True,
        "missing_parts": 0,
    }
    assert evidence["start_spread_s"] == 4.0
    from perfagent.api.projects import _parse_ci_artifact

    _, _, _, imported = _parse_ci_artifact(raw)
    assert [region["name"] for region in imported["regions"]] == ["eu-west", "us-east"]


def test_a_missing_region_part_is_named_by_its_folder(tmp_path):
    parts = tmp_path / "parts"
    _part(parts, "perf-results-fw-part-1-eu-west", _region_summary(1000, 0, 100.0, "eu-west", "0:1/2", 1.0))
    (parts / "perf-results-fw-part-2-us-east").mkdir()
    assert merge_k6.merge_folder(parts, tmp_path / "out") == 1
    regions = json.loads((tmp_path / "out" / "demo-summary.json").read_text())["perfagent_evidence"]["regions"]
    assert regions[1]["name"] == "us-east" and regions[1]["parts"] == 0 and regions[1]["missing_parts"] == 1
    assert regions[1]["p95_ms"] is None


@pytest.mark.parametrize(
    ("segment", "sequence"),
    [
        ("0:1/3", "0,1/2,1"),  # end not on the sequence
        ("1/3:1/3", "0,1/3,1"),  # empty
        ("2/3:1/3", "0,1/3,2/3,1"),  # backwards
        ("0-1/3", "0,1/3,1"),
        ("0:1/3", "0,2/3,1/3,1"),  # sequence not rising
        ("0:1/3", "1/3,1"),  # sequence not from 0
        ("0:1/3;rm", "0,1/3,1"),
        ("0:1/0", "0,1"),
    ],
)
def test_bad_explicit_segments_are_refused(segment, sequence):
    with pytest.raises(ValueError):
        collect_k6.explicit_segment_args(segment, sequence)


def test_explicit_segment_flags():
    assert collect_k6.explicit_segment_args("1/3:2/3", "0,1/3,2/3,1") == [
        "--execution-segment",
        "1/3:2/3",
        "--execution-segment-sequence",
        "0,1/3,2/3,1",
    ]


def test_regions_wait_for_the_shared_start_at_most_15_minutes():
    slept = []
    collect_k6.wait_for_start("1100", now=lambda: 1000.0, sleep=slept.append)
    collect_k6.wait_for_start("99999", now=lambda: 1000.0, sleep=slept.append)
    collect_k6.wait_for_start("900", now=lambda: 1000.0, sleep=slept.append)  # already past
    collect_k6.wait_for_start("soon", now=lambda: 1000.0, sleep=slept.append)
    collect_k6.wait_for_start("", now=lambda: 1000.0, sleep=slept.append)
    assert slept == [100.0, 900]


@pytest.mark.k6
@pytest.mark.skipif(not find_k6(), reason="needs an installed k6 binary")
def test_two_regions_weighted_two_to_one_run_and_merge(tmp_path, server):
    sequence = "0,2/3,1"
    runs = []
    for index, (region, segment) in enumerate([("eu-west", "0:2/3"), ("us-east", "2/3:1")], start=1):
        root = _framework(tmp_path / region)
        env = {
            "PERFAGENT_PART": str(index),
            "PERFAGENT_PARTS": "2",
            "PERFAGENT_REGION": region,
            "PERFAGENT_SEGMENT": segment,
            "PERFAGENT_SEGMENT_SEQUENCE": sequence,
            "PERFAGENT_START_AT": "0",
        }
        runs.append((root, region, index, _collect(root, server, env)))
    for *_, process in runs:
        assert process.wait(timeout=120) == 0
    downloaded = tmp_path / "downloaded"
    for root, region, index, _ in runs:
        shutil.copytree(root / "results", downloaded / f"perf-results-fw-part-{index}-{region}")
    assert merge_k6.merge_folder(downloaded, tmp_path / "out") == 0
    merged = json.loads((tmp_path / "out" / "demo-summary.json").read_text())
    assert merged["metrics"]["iterations"]["count"] == 400
    eu, us = merged["perfagent_evidence"]["regions"]
    assert (eu["name"], us["name"]) == ("eu-west", "us-east")
    assert eu["planned_share"] == pytest.approx(0.6667) and us["planned_share"] == pytest.approx(0.3333)
    # k6 rounds each part to whole users: 4 users at 2:1 run as 3 and 1, so iterations go 300 and 100.
    halves = [json.loads((root / "results" / "demo-summary.json").read_text()) for root, *_ in runs]
    assert [half["metrics"]["iterations"]["count"] for half in halves] == [300, 100]
    assert eu["share"] + us["share"] == pytest.approx(1, abs=0.001) and eu["share"] > 0.7
    assert eu["requests"] + us["requests"] == merged["metrics"]["http_reqs"]["count"]
    assert eu["exact"] and us["exact"] and us["p95_ms"] > 0
    assert merged["perfagent_evidence"]["start_spread_s"] < 30


@pytest.mark.k6
@pytest.mark.skipif(not find_k6(), reason="needs an installed k6 binary")
def test_a_part_too_small_for_one_user_still_finishes_and_merges(tmp_path, server):
    root = _framework(tmp_path / "tiny")
    env = {"PERFAGENT_REGION": "tiny", "PERFAGENT_SEGMENT": "0:1/10", "PERFAGENT_SEGMENT_SEQUENCE": "0,1/10,1"}
    status = _collect(root, server, env).wait(timeout=120)
    summary = json.loads((root / "results" / "demo-summary.json").read_text())
    assert status == 0, status
    assert summary["perfagent_evidence"]["region"] == "tiny"
