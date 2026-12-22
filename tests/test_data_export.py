"""F5 batch 5: exported frameworks carry the row spec and make the rows on the runner."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from perfagent.analyzer.ci_evidence import CiEvidence
from perfagent.contracts.load_model import DataFile, Scenario, Step
from perfagent.data import generate
from perfagent.gitexport.merge_k6 import merge_summaries
from tests.test_data_generate import SPEC
from tests.test_framework_tiers import _build, _k6
from tests.test_git_export import _model

ROWS = {**SPEC, "rows": 40}


def generated_model():
    return _model(
        scenarios=[
            Scenario(
                name="browse",
                weight=1.0,
                steps=[
                    Step(name="sign in", method="POST", path="/login", body={"email": "${email}", "pw": "${password}"})
                ],
            )
        ],
        data_file=DataFile(filename="users.csv", fields=["x"], row_mode="unique", generator=ROWS),
    )


def test_the_spec_is_committed_and_the_rows_are_not(tmp_path):
    result = _build(tmp_path, model=generated_model(), data_file=None, include_data=True)
    test_dir = tmp_path / "fw" / "tests" / "checkout"
    assert json.loads((test_dir / "data.spec.json").read_text()) == ROWS
    assert not (test_dir / "users.csv").exists()
    assert (test_dir / ".gitignore").read_text() == "# made on the runner from data.spec.json\nusers.csv\n"
    meta = json.loads((test_dir / "test.json").read_text())["data_file"]
    assert meta == {"filename": "users.csv", "rows": 40, "committed": False, "generated": "data.spec.json"}
    maker = tmp_path / "fw" / "scripts" / "make_data.py"
    assert maker.read_text() == Path(generate.__file__).read_text()
    assert any("made on the runner" in w and "Set PERF_FILL_PASSWORD as CI secrets." in w for w in result.warnings)


def test_make_data_reads_the_test_folder(tmp_path):
    _build(tmp_path, model=generated_model())
    test_dir = tmp_path / "fw" / "tests" / "checkout"
    assert generate.main(["--test", str(test_dir)]) == 0
    rows = (test_dir / "users.csv").read_text().splitlines()
    assert rows[0] == "email,plan,qty,code" and len(rows) == 41
    (test_dir / "test.json").write_text(json.dumps({"data_file": {"filename": "../escape.csv"}}))
    assert generate.main(["--test", str(test_dir)]) == 1


@pytest.mark.skipif(
    _k6() is None or shutil.which("sh") is None or shutil.which("python3") is None, reason="needs k6, sh, python3"
)
def test_validate_makes_the_rows_before_k6_reads_them(tmp_path):
    k6 = _k6()
    _build(tmp_path, model=generated_model())
    fw = tmp_path / "fw"
    env = {
        "PATH": os.path.dirname(k6) + os.pathsep + os.environ.get("PATH", ""),
        "PERF_HEADER_AUTHORIZATION": "fixture",
        "PERF_FILL_PASSWORD": "fixture",  # the spec's env column is a required CI secret (G-2)
        "GITHUB_RUN_ID": "987654321",
    }
    done = subprocess.run(
        ["sh", "scripts/validate-tests.sh", "all", "dev", "smoke"],
        cwd=fw,
        capture_output=True,
        text=True,
        timeout=120,
        env=env,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert "VALID    checkout" in done.stdout
    first = (fw / "tests" / "checkout" / "users.csv").read_text().splitlines()[1]
    assert first.startswith("user0098+98765432@example.test,")  # tagged with the CI run, same on every machine
    (fw / "tests" / "checkout" / "data.spec.json").write_text('{"rows": 0}')
    broken = subprocess.run(
        ["sh", "scripts/validate-tests.sh", "all", "dev"], cwd=fw, capture_output=True, text=True, timeout=120, env=env
    )
    assert broken.returncode == 1 and "INVALID  checkout - could not make the test data rows" in broken.stdout


def test_workload_identity_ignores_rows_made_on_the_runner(tmp_path):
    import sys

    _build(tmp_path, model=generated_model(), ci=["github"])
    fw = tmp_path / "fw"
    (fw / "results").mkdir(exist_ok=True)
    (fw / "results" / "checkout-summary.json").write_text("{}")
    (fw / "results" / "k6-version.txt").write_text("k6 v1.0.0")
    rows = fw / "tests" / "checkout" / "users.csv"

    def version() -> str:
        env = {**os.environ, "TEST": "checkout", "PERF_ENV": "dev", "CI_COMMIT_SHA": "abc123"}
        subprocess.run([sys.executable, "scripts/workload_identity.py"], cwd=fw, env=env, check=True, timeout=60)
        return json.loads((fw / "results" / "checkout-workload.json").read_text())["version"]

    rows.write_text("email\nuser1+run-a@example.test\n")
    first = version()
    rows.write_text("email\nuser1+run-b@example.test\n")
    assert version() == first  # new rows each run, same workload
    (fw / "tests" / "checkout" / "data.spec.json").write_text(json.dumps({**ROWS, "rows": 41}))
    assert version() != first  # a different spec is a different workload


def test_a_stopped_test_is_recorded_through_the_merge():
    from tests.test_split_run_merge import _summary

    stopped, finished = _summary(100, 0, 50), _summary(100, 0, 60)
    stopped["perfagent_evidence"]["stopped_reason"] = "aborted"
    merged, _ = merge_summaries([stopped, finished])
    assert merged["perfagent_evidence"]["stopped_reason"] == "aborted"
    merged, _ = merge_summaries([_summary(100, 0, 50), _summary(100, 0, 60)])
    assert "stopped_reason" not in merged["perfagent_evidence"]
    assert CiEvidence.model_fields["stopped_reason"].default is None
