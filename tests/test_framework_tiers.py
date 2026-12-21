"""Exported framework: lib/ helpers, per-environment config, smoke/load tiers, k6 inspect in CI."""

from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from perfagent.gitexport import build_framework
from perfagent.gitexport.framework import (
    export_script_variants,
    frameworkize,
    render_export_script,
    render_framework_script,
)
from perfagent.gitexport.templates import README_MARKER
from tests.test_git_export import SECRET, _all_text, _model


def _build(root, **kw):
    args = dict(framework_name="fw", test_name="checkout", model=_model(), plan_id="a" * 32, script_id="b" * 32)
    args.update(kw)
    return build_framework(root, **args)


def test_layout_has_lib_config_and_validation(tmp_path):
    res = _build(tmp_path, model=_model(environment="staging"))
    fw = tmp_path / "fw"
    for rel in [
        "lib/config.js",
        "lib/http.js",
        "lib/data.js",
        "config/dev.json",
        "config/staging.json",
        "scripts/validate-tests.sh",
        "environments/staging.env",
    ]:
        assert (fw / rel).is_file(), rel
        assert f"fw/{rel}" in res.files
    config = json.loads((fw / "config/dev.json").read_text())
    assert config["tiers"]["smoke"] == {"vus": 1, "duration": "30s", "budgets": "errors-only"}
    assert config["tiers"]["load"]["scale"] == 1
    assert config["budgets"] == {} and config["tests"] == {}
    manifest = json.loads((fw / "perfagent.json").read_text())
    assert manifest["tiers"] == ["smoke", "load"] and manifest["layout"] == 2
    assert SECRET not in _all_text(tmp_path)
    assert os.access(fw / "scripts/validate-tests.sh", os.X_OK)


def test_exported_script_uses_lib_config_and_keeps_secret_wiring(tmp_path):
    _build(tmp_path)
    script = (tmp_path / "fw/tests/checkout/loadtest.js").read_text()
    assert "from '../../lib/config.js';" in script
    assert "open(`../../config/${PERF_ENV}.json`)" in script
    assert script.rstrip().endswith("applyFrameworkConfig(options, PERF_CONFIG);")
    assert "(__ENV.PERF_HEADER_AUTHORIZATION || '')" in script
    assert "REQUIRED_SECRETS = ['PERF_HEADER_AUTHORIZATION']" in script


def test_single_file_script_is_unchanged_and_both_versions_are_recognised():
    model = _model()
    legacy, _, _ = render_export_script(model)
    assert "lib/config.js" not in legacy  # downloads and local runs stay one file
    wired, _, _, uses_config = render_framework_script(model)
    assert uses_config and wired != legacy
    assert export_script_variants(model) == [wired, legacy]
    assert frameworkize("// an unexpected layout\n") is None


def test_config_is_created_once_and_readme_is_regenerated(tmp_path):
    _build(tmp_path)
    config = tmp_path / "fw/config/dev.json"
    config.write_text('{"budgets": {"errors": ["rate<0.5"]}}\n')  # team edits it
    _build(tmp_path, test_name="browse")
    assert config.read_text() == '{"budgets": {"errors": ["rate<0.5"]}}\n'
    readme = (tmp_path / "fw/README.md").read_text()
    assert readme.startswith(README_MARKER)
    assert "- `browse`" in readme and "- `checkout`" in readme  # list is current
    for phrase in ("## Layout", "## Tiers", "run-tests.sh all dev smoke", "validate-tests.sh", "config/<env>.json"):
        assert phrase in readme


def test_readme_without_marker_is_kept(tmp_path):
    _build(tmp_path)
    readme = tmp_path / "fw/README.md"
    readme.write_text("# Our own notes\n")
    res = _build(tmp_path)
    assert readme.read_text() == "# Our own notes\n"
    assert any("README.md was left as it is" in w for w in res.warnings)


def test_github_workflow_validates_before_running_and_keeps_inputs(tmp_path):
    from perfagent.api.github_prelaunch import declares_commit_input

    _build(tmp_path)
    text = (tmp_path / ".github/workflows/perf-fw.yml").read_text()
    workflow = yaml.safe_load(text)
    inputs = workflow[True]["workflow_dispatch"]["inputs"]
    assert {"test", "environment", "release", "commit", "tier"} <= set(inputs)
    assert inputs["tier"]["default"] == "load" and not inputs["tier"]["required"]
    entry = {"encoding": "base64", "content": base64.b64encode(text.encode()).decode()}
    assert declares_commit_input(entry)
    job = workflow["jobs"]["performance"]
    assert job["env"]["PERF_TIER"] == "${{ inputs.tier || 'load' }}"
    assert job["steps"][0]["with"]["ref"] == "${{ inputs.commit || github.ref }}"
    names = [step.get("name", "") for step in job["steps"]]
    validate = names.index("Validate scripts (k6 inspect, no traffic)")
    run = names.index("Run performance tests")
    assert validate < run
    assert job["steps"][validate]["run"] == 'sh scripts/validate-tests.sh "$TEST" "$PERF_ENV" "$PERF_TIER"'
    assert job["steps"][run]["run"] == 'sh scripts/run-tests.sh "$TEST" "$PERF_ENV" "$PERF_TIER"'
    assert 'Path("lib").rglob' in text  # identity covers lib/ and config/


def test_azure_pipeline_validates_before_running_with_secrets(tmp_path):
    _build(tmp_path)
    pipeline = yaml.safe_load((tmp_path / "fw/ci/azure-pipelines.yml").read_text())
    params = {p["name"]: p for p in pipeline["parameters"]}
    assert {"test", "environment", "agentPool", "tier"} <= set(params)
    assert params["tier"]["default"] == "load" and params["tier"]["values"] == ["load", "smoke"]
    assert params["parts"]["default"] == 1 and params["parts"]["type"] == "number"
    performance, results = pipeline["jobs"]
    assert performance["strategy"]["parallel"] == "${{ parameters.parts }}"
    steps = [s for s in performance["steps"] if "bash" in s]
    names = [s["displayName"] for s in steps]
    validate = steps[names.index("Validate scripts (k6 inspect, no traffic)")]
    run = steps[names.index("Run performance tests")]
    assert names.index("Validate scripts (k6 inspect, no traffic)") < names.index("Run performance tests")
    for step in (validate, run):
        assert step["env"]["PERF_HEADER_AUTHORIZATION"] == "$(PERF_HEADER_AUTHORIZATION)"
        assert step["env"]["PERF_TIER"] == "${{ parameters.tier }}"
    assert run["env"]["PERFAGENT_PART"] == "$(System.JobPositionInPhase)"
    part_artifact = next(s for s in performance["steps"] if s.get("task") == "PublishPipelineArtifact@1")
    assert part_artifact["inputs"]["artifact"] == "perf-results-fw-part-$(System.JobPositionInPhase)"
    # The results job merges the parts, publishes the one artifact PerfAgent imports, and gates.
    assert results["dependsOn"] == "performance" and results["condition"] == "succeededOrFailed()"
    names = [s.get("displayName") for s in results["steps"]]
    assert names.index("Merge the results") < names.index("Publish result to PerfAgent and apply the release gate")
    assert results["steps"][-1]["inputs"]["artifact"] == "perf-results-fw"


def test_github_workflow_splits_over_machines_and_merges(tmp_path):
    _build(tmp_path)
    workflow = yaml.safe_load((tmp_path / ".github/workflows/perf-fw.yml").read_text())
    assert workflow[True]["workflow_dispatch"]["inputs"]["parts"]["default"] == "1"
    jobs = workflow["jobs"]
    assert list(jobs) == ["plan", "performance", "results"]
    performance = jobs["performance"]
    assert performance["strategy"]["matrix"]["part"] == "${{ fromJSON(needs.plan.outputs.parts) }}"
    assert performance["strategy"]["fail-fast"] is False
    assert performance["env"]["PERFAGENT_PART"] == "${{ matrix.part }}"
    upload = next(step for step in performance["steps"] if step.get("uses", "").startswith("actions/upload-artifact"))
    assert upload["with"]["name"] == "perf-results-fw-part-${{ matrix.part }}"
    assert not any("release gate" in step.get("name", "") for step in performance["steps"])
    results = jobs["results"]
    assert results["needs"] == ["plan", "performance"]
    names = [step.get("name", "") for step in results["steps"]]
    assert names.index("Merge the results") < names.index("Upload k6 results") < names.index("PerfAgent release gate")
    final = results["steps"][names.index("Upload k6 results")]
    assert final["with"]["name"] == "perf-results-fw" and final["if"] == "always()"
    assert (tmp_path / "fw/scripts/merge_k6.py").is_file()


@pytest.mark.skipif(shutil.which("sh") is None, reason="POSIX sh not available (Windows)")
def test_plan_job_accepts_one_to_twenty_machines(tmp_path):
    _build(tmp_path)
    workflow = yaml.safe_load((tmp_path / ".github/workflows/perf-fw.yml").read_text())
    script = workflow["jobs"]["plan"]["steps"][0]["run"]
    for parts, ok, expected in (
        ("1", True, "[1]"),
        ("3", True, "[1,2,3]"),
        ("0", False, ""),
        ("21", False, ""),
        ("x", False, ""),
    ):
        output = tmp_path / f"out-{parts}"
        output.write_text("")
        done = subprocess.run(
            ["sh", "-c", script],
            env={"PARTS": parts, "GITHUB_OUTPUT": str(output), "PATH": "/usr/bin:/bin"},
            capture_output=True,
        )
        assert (done.returncode == 0) is ok
        if ok:
            assert f"parts={expected}" in output.read_text()


def test_jenkins_and_gitlab_validate_too(tmp_path):
    _build(tmp_path)
    jenkins = (tmp_path / "fw/ci/Jenkinsfile").read_text()
    assert "string(name: 'PERF_TIER', defaultValue: 'load'" in jenkins
    assert jenkins.index("validate-tests.sh") < jenkins.index("sh scripts/run-tests.sh")
    assert "-Validate; exit $LASTEXITCODE" in jenkins
    gitlab = (tmp_path / "fw/ci/gitlab-ci.yml").read_text()
    assert gitlab.index("validate-tests.sh") < gitlab.index("run-tests.sh")


@pytest.mark.skipif(shutil.which("sh") is None, reason="POSIX sh not available (Windows)")
def test_validate_script_is_valid_posix_sh(tmp_path):
    _build(tmp_path)
    assert subprocess.run(["sh", "-n", str(tmp_path / "fw/scripts/validate-tests.sh")]).returncode == 0


# ------------------------------------------------- real k6 (skipped when not installed)


def _k6():
    from perfagent.runner.k6_binary import find_k6

    try:
        return find_k6()
    except Exception:
        return None


def _inspect(fw_dir, k6, **env):
    run_env = {"PATH": os.environ.get("PATH", ""), "PERF_HEADER_AUTHORIZATION": "fixture", **env}
    proc = subprocess.run(
        [k6, "inspect", "--include-system-env-vars", "tests/checkout/loadtest.js"],
        cwd=fw_dir,
        env=run_env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    return proc.returncode, (json.loads(proc.stdout) if proc.returncode == 0 else proc.stderr)


@pytest.mark.skipif(_k6() is None, reason="k6 is not installed")
def test_k6_applies_tiers_and_config(tmp_path):
    k6 = _k6()
    _build(
        tmp_path,
        model=_model(
            thresholds=[
                {"metric": "p95_ms", "op": "<", "value": 800},
                {"metric": "error_rate", "op": "<", "value": 0.05},
            ]
        ),
    )
    fw = tmp_path / "fw"

    code, load = _inspect(fw, k6)
    assert code == 0, load
    assert load["scenarios"]["browse"]["executor"] == "ramping-vus"
    assert load["scenarios"]["browse"]["stages"][0]["target"] == 10
    assert set(load["thresholds"]) == {"http_req_duration", "errors", "journey_duration{journey:browse}"}

    code, smoke = _inspect(fw, k6, PERF_TIER="smoke")
    assert code == 0, smoke
    assert smoke["scenarios"]["browse"]["executor"] == "constant-vus"
    assert smoke["scenarios"]["browse"]["vus"] == 1 and smoke["scenarios"]["browse"]["duration"] == "30s"
    assert set(smoke["thresholds"]) == {"errors"}  # error budgets only

    config = fw / "config/dev.json"
    data = json.loads(config.read_text())
    data["budgets"] = {"http_req_duration": ["p(95)<300"]}
    data["tests"] = {"checkout": {"tiers": {"load": {"scale": 0.5}}}}
    config.write_text(json.dumps(data))
    code, scaled = _inspect(fw, k6, PERF_TEST="checkout")
    assert code == 0, scaled
    assert scaled["scenarios"]["browse"]["stages"][0]["target"] == 5
    assert scaled["thresholds"]["http_req_duration"] == ["p(95)<300"]

    code, error = _inspect(fw, k6, PERF_TIER="bogus")
    assert code != 0 and "Unknown PERF_TIER" in error

    config.unlink()  # no config: the plan applies
    code, plain = _inspect(fw, k6)
    assert code == 0 and plain["scenarios"]["browse"]["stages"][0]["target"] == 10


@pytest.mark.skipif(_k6() is None or shutil.which("sh") is None, reason="k6 or sh not available")
def test_validate_script_runs_k6_inspect(tmp_path):
    k6 = _k6()
    _build(tmp_path)
    fw = tmp_path / "fw"
    env = {"PATH": os.path.dirname(k6) + os.pathsep + os.environ.get("PATH", "")}
    ok = subprocess.run(
        ["sh", "scripts/validate-tests.sh", "all", "dev", "smoke"],
        cwd=fw,
        capture_output=True,
        text=True,
        timeout=120,
        env={**env, "PERF_HEADER_AUTHORIZATION": "fixture"},
    )
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert "VALID    checkout (environment: dev, tier: smoke)" in ok.stdout
    missing = subprocess.run(
        ["sh", "scripts/validate-tests.sh", "all", "dev"], cwd=fw, capture_output=True, text=True, timeout=120, env=env
    )
    assert missing.returncode == 1 and "INVALID  checkout" in missing.stdout


GOLDEN = {
    ".github/workflows/perf-fw.yml": "github-no-regions.yml",
    "fw/ci/azure-pipelines.yml": "azure-no-regions.yml",
    "fw/ci/Jenkinsfile": "Jenkinsfile",
    "fw/ci/gitlab-ci.yml": "gitlab-ci.yml",
    "fw/scripts/run-tests.sh": "run-tests.sh",
}


def test_ci_files_without_regions_match_the_frozen_copies(tmp_path):
    """F3 adds regions; a framework without them must export exactly what it did before."""
    from pathlib import Path

    golden = Path(__file__).parent / "fixtures" / "ci_templates"
    _build(tmp_path)
    for written, frozen in GOLDEN.items():
        assert (tmp_path / written).read_bytes() == (golden / frozen).read_bytes(), written


REGIONS = [
    {
        "name": "eu-west",
        "github_runs_on": ["self-hosted", "eu-west"],
        "azure_pool": "Perf EU West",
        "weight": 2,
        "machines": 2,
    },
    {"name": "us-east", "github_runs_on": ["self-hosted", "us-east"], "azure_pool": "perf-us-east"},
]


def test_github_workflow_with_regions_runs_each_part_on_its_region(tmp_path):
    res = _build(tmp_path, ci=["github"], load_regions=REGIONS)
    wf = yaml.safe_load((tmp_path / ".github/workflows/perf-fw.yml").read_text())
    on = wf[True]  # PyYAML reads the key `on` as True
    assert "parts" not in on["workflow_dispatch"]["inputs"]
    assert wf["jobs"]["plan"]["outputs"] == {"start_at": "${{ steps.start.outputs.start_at }}"}
    job = wf["jobs"]["performance"]
    assert job["runs-on"] == "${{ matrix.runs_on }}"
    assert job["strategy"]["matrix"]["include"] == [
        {"part": 1, "region": "eu-west", "runs_on": ["self-hosted", "eu-west"], "segment": "0:1/3"},
        {"part": 2, "region": "eu-west", "runs_on": ["self-hosted", "eu-west"], "segment": "1/3:2/3"},
        {"part": 3, "region": "us-east", "runs_on": ["self-hosted", "us-east"], "segment": "2/3:1"},
    ]
    env = job["env"]
    assert env["PERFAGENT_PARTS"] == "3" and env["PERFAGENT_SEGMENT_SEQUENCE"] == "0,1/3,2/3,1"
    assert env["PERFAGENT_START_AT"] == "${{ needs.plan.outputs.start_at }}"
    upload = next(step for step in job["steps"] if step.get("name") == "Upload this machine's k6 results")
    assert upload["with"]["name"] == "perf-results-fw-part-${{ matrix.part }}-${{ matrix.region }}"
    results = wf["jobs"]["results"]
    assert results["needs"] == ["plan", "performance"]
    download = next(step for step in results["steps"] if step.get("name") == "Download every machine's results")
    assert download["with"]["pattern"] == "perf-results-fw-part-*"
    manifest = json.loads((tmp_path / "fw/perfagent.json").read_text())
    assert manifest["regions"] == ["eu-west", "us-east"]
    assert not any("Region" in warning for warning in res.warnings)


def test_azure_pipeline_with_regions_has_one_job_per_region_pool(tmp_path):
    _build(tmp_path, ci=["azure"], load_regions=REGIONS)
    text = (tmp_path / "fw/ci/azure-pipelines.yml").read_text()
    pipeline = yaml.safe_load(text)
    assert "parts" not in [p["name"] for p in pipeline["parameters"]]
    jobs = {job["job"]: job for job in pipeline["jobs"]}
    assert list(jobs) == ["plan", "performance_eu_west", "performance_us_east", "results"]
    eu = jobs["performance_eu_west"]
    assert eu["pool"] == {"name": "Perf EU West"} and eu["dependsOn"] == "plan"
    assert eu["strategy"]["matrix"] == {
        "part_1": {"PERFAGENT_PART": "1", "PERFAGENT_SEGMENT": "0:1/3"},
        "part_2": {"PERFAGENT_PART": "2", "PERFAGENT_SEGMENT": "1/3:2/3"},
    }
    assert eu["variables"]["PERFAGENT_START_AT"] == "$[ dependencies.plan.outputs['at.startAt'] ]"
    run = next(step for step in eu["steps"] if step.get("displayName") == "Run performance tests")
    assert run["env"]["PERFAGENT_REGION"] == "eu-west" and run["env"]["PERFAGENT_PARTS"] == "3"
    publish = next(step for step in eu["steps"] if step.get("displayName") == "Publish this machine's k6 results")
    assert publish["inputs"]["artifact"] == "perf-results-fw-part-$(PERFAGENT_PART)-eu-west"
    assert jobs["performance_us_east"]["strategy"]["matrix"] == {
        "part_3": {"PERFAGENT_PART": "3", "PERFAGENT_SEGMENT": "2/3:1"}
    }
    assert jobs["results"]["dependsOn"] == ["performance_eu_west", "performance_us_east"]
    assert "parameters.parts" not in text


def test_regions_leave_jenkins_and_gitlab_alone_and_say_so(tmp_path):
    res = _build(tmp_path, ci=["jenkins", "gitlab", "github"], load_regions=REGIONS)
    golden = Path(__file__).parent / "fixtures" / "ci_templates"
    assert (tmp_path / "fw/ci/Jenkinsfile").read_bytes() == (golden / "Jenkinsfile").read_bytes()
    assert (tmp_path / "fw/ci/gitlab-ci.yml").read_bytes() == (golden / "gitlab-ci.yml").read_bytes()
    assert any("Jenkins and GitLab ignore them" in warning for warning in res.warnings)


def test_regions_are_checked_again_at_export(tmp_path):
    from perfagent.gitexport.framework import ExportError

    with pytest.raises(ExportError, match="load regions"):
        _build(tmp_path, ci=["github"], load_regions=[{"name": "eu", "github_runs_on": ["${{ secrets.X }}"]}])
    with pytest.raises(ExportError, match="Azure agent pool"):
        _build(tmp_path, ci=["azure"], load_regions=[{"name": "eu", "github_runs_on": ["eu"]}])
