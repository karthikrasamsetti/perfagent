"""A test split over several machines (S3) merges into a summary that PerfAgent can import.

The merge adds ``parts``, ``approximate_metrics`` and, when a machine sent nothing,
``missing_parts``. The import used to refuse those keys. Uses a temporary database only.
"""

from __future__ import annotations

import json

from perfagent.gitexport import merge_k6
from tests.test_projects import project
from tests.test_run_reliability import setup  # noqa: F401 - pytest fixture

FIELDS = {"target": "https://fixture.test", "environment": "qa", "release": "v9"}


def _part_summary(requests: int, failed: int, p95: float, retained: int) -> dict:
    return {
        "metrics": {
            "http_reqs": {"count": requests, "rate": requests / 60},
            "iterations": {"count": requests, "rate": requests / 60},
            "http_req_failed": {"passes": failed, "fails": requests - failed, "value": failed / requests},
            "http_req_duration": {
                "avg": p95 / 2,
                "min": 1.0,
                "med": p95 / 3,
                "max": p95 * 2,
                "p(90)": p95 * 0.9,
                "p(95)": p95,
            },
            "vus_max": {"value": 5, "min": 5, "max": 5},
        },
        "perfagent_evidence": {
            "version": 1,
            "samples": [],
            "per_endpoint": [
                {
                    "name": "GET /products",
                    "requests": requests,
                    "failed": failed,
                    "checks_failed": 0,
                    "p95_ms": p95,
                    "avg_ms": p95 / 2,
                    "status_codes": {"200": requests - failed, **({"500": failed} if failed else {})},
                    "failure_example_ms": {"500": p95} if failed else {},
                    "retained": retained,
                }
            ],
            "checks": [{"name": "status is 200", "passed": requests - failed, "failed": failed, "total": requests}],
            "journey_buckets": {},
            "checks_by_scope": [],
            "failed_checks_by_scope": [],
            "sampled_percentiles": False,
            "omitted_labels": False,
        },
    }


def _merge(tmp_path, parts: dict) -> bytes:
    folder = tmp_path / "parts"
    for name, summary in parts.items():
        (folder / name).mkdir(parents=True)
        if summary is not None:
            (folder / name / "demo-summary.json").write_text(json.dumps(summary))
    merge_k6.merge_folder(folder, tmp_path / "out")
    return (tmp_path / "out" / "demo-summary.json").read_bytes()


def test_a_merged_split_run_imports_with_its_parts(tmp_path, setup):
    client, _, _, _, _ = setup
    project_id = project(client, "Split")["project_id"]
    merged = _merge(
        tmp_path,
        {
            "perf-results-fw-part-1": _part_summary(3000, 3, 120.0, 2048),
            "perf-results-fw-part-2": _part_summary(3000, 6, 180.0, 2048),
        },
    )
    evidence = json.loads(merged)["perfagent_evidence"]
    assert evidence["parts"] == 2 and evidence["per_endpoint"][0]["retained"] == 2048
    response = client.post(
        f"/api/projects/{project_id}/imported-results",
        data=FIELDS,
        files={"file": ("demo-summary.json", merged, "application/json")},
    )
    assert response.status_code == 200, response.text
    report = client.get(f"/api/runs/{response.json()['run_id']}/saved-report").json()
    assert report["snapshot"]["requests"] == 6000
    assert report["execution"]["parts"] == 2
    assert "missing_parts" not in report["execution"]
    endpoint = report["snapshot"]["per_endpoint"][0]
    assert endpoint["requests"] == 6000 and endpoint["status_codes"] == {"200": 5991, "500": 9}


def test_a_merge_with_a_missing_part_still_imports_and_names_it(tmp_path, setup):
    client, _, _, _, _ = setup
    project_id = project(client, "Split missing")["project_id"]
    merged = _merge(
        tmp_path,
        {"perf-results-fw-part-1": _part_summary(1000, 0, 90.0, 500), "perf-results-fw-part-2": None},
    )
    response = client.post(
        f"/api/projects/{project_id}/imported-results",
        data=FIELDS,
        files={"file": ("demo-summary.json", merged, "application/json")},
    )
    assert response.status_code == 200, response.text
    report = client.get(f"/api/runs/{response.json()['run_id']}/saved-report").json()
    assert report["execution"]["missing_parts"] == ["perf-results-fw-part-2"]


def test_a_merge_without_evidence_does_not_invent_partial_evidence(tmp_path):
    bare = {"metrics": {"http_reqs": {"count": 10, "rate": 1.0}}}
    merged = json.loads(_merge(tmp_path, {"a": bare, "b": None}))
    assert "perfagent_evidence" not in merged
