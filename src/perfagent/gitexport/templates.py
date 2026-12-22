"""Text templates for the exported framework.

Plain strings with @@TOKEN@@ placeholders: CI YAML is full of ${{ }} and shell
${VAR}, so Jinja or str.format would fight with it.
"""

from __future__ import annotations

from . import framework_files


def _sub(text: str, **values: str) -> str:
    for key, value in values.items():
        if not isinstance(value, str):
            continue
        text = text.replace(f"@@{key.upper()}@@", value)
    return text


def secret_guard(secrets: list[str]) -> str:
    if not secrets:
        return ""
    names = ", ".join(f"'{s}'" for s in secrets)
    return (
        "\n// Secrets come from environment variables / CI secrets - never from Git.\n"
        f"const REQUIRED_SECRETS = [{names}];\n"
        "for (const name of REQUIRED_SECRETS) {\n"
        "  if (!__ENV[name]) {\n"
        "    throw new Error(`Missing required secret ${name}: set it as an environment variable or CI secret`);\n"
        "  }\n"
        "}\n"
    )


def env_file(env: str, base_url: str) -> str:
    return (
        f"# Settings for the '{env}' environment. Copy this file to staging.env, uat.env...\n"
        "# for other environments and pick one with: run-tests.sh <test|all> <env>\n"
        "# Never put secrets here - set PERF_HEADER_* as environment variables / CI secrets.\n"
        "# Variables already set in the environment take priority over this file.\n"
        f"BASE_URL={base_url}\n"
    )


GITIGNORE = """\
# k6 run output
results/*
!results/.gitkeep
# local secrets
*.local.env
.env
# signed-in sessions from browser sign-in, made on the runner
perfagent-sessions.json
"""


# The run/validate scripts and lib/ helpers live in framework_files.py.
RUN_SH = framework_files.RUN_SH
RUN_PS1 = framework_files.RUN_PS1
VALIDATE_SH = framework_files.VALIDATE_SH


# --------------------------------------------------------------------------- CI

_INSTALL_K6 = """\
curl -fsSL -o /tmp/k6.tgz https://github.com/grafana/k6/releases/download/@@K6_VERSION@@/@@K6_TAR@@
echo "@@K6_SHA@@  /tmp/k6.tgz" | sha256sum -c -
tar -xzf /tmp/k6.tgz -C /tmp"""


def _indent(text: str, spaces: int) -> str:
    pad = " " * spaces
    return "\n".join(pad + line if line else line for line in text.splitlines())


# Writes results/<test>-workload.json: a hash of every input that shapes the load, so PerfAgent
# can tell whether two runs used the same workload.
WORKLOAD_PY = """\
import hashlib, json, os, re, subprocess
from pathlib import Path

test, environment = os.environ["TEST"], os.environ["PERF_ENV"]
if not all(re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*", value)
           for value in (test, environment)):
    raise SystemExit(0)
summary = Path("results") / f"{test}-summary.json"
if not summary.is_file():
    raise SystemExit(0)
root = Path("tests") / test
made = set()  # rows made on the runner from data.spec.json differ per run; the spec is hashed instead
if (root / "data.spec.json").is_file() and (root / "test.json").is_file():
    made.add((json.loads((root / "test.json").read_text()).get("data_file") or {}).get("filename"))
inputs = [p for p in root.rglob("*") if p.is_file()
          and p.name not in {"test.json", "plan.json"} | made]
inputs += [Path("environments") / f"{environment}.env", Path("scripts/run-tests.sh"), Path("scripts/collect_k6.py")]
inputs += [p for p in Path("lib").rglob("*") if p.is_file()]
inputs += [p for p in (Path("config") / f"{environment}.json",) if p.is_file()]
digest = hashlib.sha256()
for path in sorted(inputs):
    digest.update(str(path).encode() + bytes(1))
    digest.update(hashlib.sha256(path.read_bytes()).digest())
version_file = Path("results/k6-version.txt")  # written by jobs whose image has k6 but no Python
digest.update(version_file.read_bytes() if version_file.is_file() else subprocess.check_output(["k6", "version"]))
summary.with_name(f"{test}-workload.json").write_text(json.dumps({
    "version": digest.hexdigest(), "test": test, "environment": environment,
    "commit": os.environ.get("CI_COMMIT_SHA")
    or subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
    "tier": os.environ.get("PERF_TIER", "load"),
}))
"""
WORKLOAD_SCRIPT = "python3 - <<'PYCODE'\n" + WORKLOAD_PY + "PYCODE\n"


# Sends the k6 summary to a PerfAgent result publisher and exits with its release decision.
# Plain Python 3 standard library, so it runs on any runner without installing anything.
RELEASE_GATE_PY = """\
import json, os, sys, urllib.error, urllib.request, uuid
from pathlib import Path

strict = os.environ.get("PERFAGENT_GATE_STRICT", "").strip().lower() == "true"
test = os.environ.get("TEST", "all")
if test == "all":
    print("PerfAgent release gate: runs for a single test, not 'all'.")
    sys.exit(0)
summary = Path("results") / f"{test}-summary.json"
token = os.environ.get("PERFAGENT_RESULTS_TOKEN", "")
if not token:
    print("PerfAgent release gate: set the secret PERFAGENT_RESULTS_TOKEN to the publisher token.")
    sys.exit(1)
if not summary.is_file():
    print("PerfAgent release gate: Needs evidence. k6 wrote no summary for this test.")
    sys.exit(1 if strict else 0)
fields = {"release": os.environ.get("CI_RELEASE", "")[:100], "pipeline_url": os.environ.get("CI_RUN_URL", "")}
manifest = summary.with_name(f"{test}-workload.json")
if manifest.is_file():
    fields["workload"] = manifest.read_text()
boundary = uuid.uuid4().hex
body = b"".join(
    f'--{boundary}\\r\\nContent-Disposition: form-data; name="{name}"\\r\\n\\r\\n{value}\\r\\n'.encode()
    for name, value in fields.items()
)
body += (
    f'--{boundary}\\r\\nContent-Disposition: form-data; name="file"; filename="{summary.name}"\\r\\n'
    "Content-Type: application/json\\r\\n\\r\\n"
).encode() + summary.read_bytes() + f"\\r\\n--{boundary}--\\r\\n".encode()
request = urllib.request.Request(
    os.environ["PERFAGENT_RESULTS_URL"],
    data=body,
    method="POST",
    headers={"Authorization": "Bearer " + token, "Content-Type": "multipart/form-data; boundary=" + boundary},
)
try:
    with urllib.request.urlopen(request, timeout=120) as response:
        decision = json.load(response).get("release") or {}
except urllib.error.HTTPError as error:
    print(f"PerfAgent refused the results ({error.code}): {error.read()[:300].decode(errors='replace')}")
    sys.exit(1)
except (OSError, ValueError) as error:
    print(f"PerfAgent release gate: could not reach PerfAgent ({error}).")
    sys.exit(1 if strict else 0)
if os.environ.get("PERF_TIER", "load") != "load":
    print("PerfAgent saved the result. Smoke runs are not release candidates, so the gate does not apply.")
    sys.exit(0)
label = {"ready": "Ready", "blocked": "Blocked"}.get(decision.get("status"), "Needs evidence")
lines = [f"PerfAgent release decision: {label}. {decision.get('reason', '')}"]
for rule in decision.get("rules") or []:
    result = {True: "met", False: "BREACHED", None: "unavailable"}[rule.get("passed")]
    lines.append(f"- {rule.get('name')}: {rule.get('actual')} {rule.get('op')} {rule.get('limit')} {rule.get('unit')} ({result})")
print("\\n".join(lines))
if os.environ.get("GITHUB_STEP_SUMMARY"):
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as step_summary:
        step_summary.write("\\n".join(lines) + "\\n")
sys.exit(1 if label == "Blocked" or (strict and label != "Ready") else 0)
"""
RELEASE_GATE_SCRIPT = "python3 - <<'PYCODE'\n" + RELEASE_GATE_PY + "PYCODE\n"


def github(ctx: dict) -> str:
    secrets = (
        "".join(f"      {s}: ${{{{ secrets.{s} }}}}\n" for s in ctx["secrets"])
        or "      # no secrets needed by the current tests\n"
    )
    install = _sub(_INSTALL_K6, **ctx) + "\nsudo mv /tmp/@@K6_DIR@@/k6 /usr/local/bin/k6\nk6 version"
    body = """\
# Managed by PerfAgent - regenerated on every export of the '@@FW@@' framework.
# Add the secrets listed under env: in Settings > Secrets and variables > Actions.
name: "Performance - @@FW@@"

on:
  workflow_dispatch:
    inputs:
      test:
        description: "Test folder under @@FW@@/tests, or 'all'"
        default: all
        required: true
      environment:
        description: "Environment file under @@FW@@/environments (without .env)"
        default: dev
        required: true
      release:
        description: "Optional release or commit label"
        required: false
        type: string
      commit:
        description: "Optional commit SHA to test instead of the branch head (PerfAgent sends the reviewed commit)"
        required: false
        type: string
      tier:
        description: "Load tier: load (the approved plan) or smoke (1 user per journey, 30 seconds)"
        required: false
        default: load
        type: string
      parts:
        description: "Machines to split the load over (1 to 20). Each runs an even share; the results job merges them."
        required: false
        default: "1"
        type: string
  # Uncomment to run on every pull request that touches the framework:
  # pull_request:
  #   paths: ["@@FW@@/**"]
  # Uncomment for a nightly run (UTC):
  # schedule:
  #   - cron: "30 20 * * *"

jobs:
  plan:
    runs-on: ubuntu-latest
    outputs:
      parts: ${{ steps.parts.outputs.parts }}
      count: ${{ steps.parts.outputs.count }}
    steps:
      - name: Choose the machines
        id: parts
        env:
          PARTS: ${{ inputs.parts || '1' }}
        run: |
          case "$PARTS" in ''|*[!0-9]*) echo "parts must be a number from 1 to 20" >&2; exit 2 ;; esac
          if [ "$PARTS" -lt 1 ] || [ "$PARTS" -gt 20 ]; then echo "parts must be from 1 to 20" >&2; exit 2; fi
          echo "count=$PARTS" >> "$GITHUB_OUTPUT"
          echo "parts=[$(seq 1 "$PARTS" | paste -sd, -)]" >> "$GITHUB_OUTPUT"

  performance:
    needs: plan
    runs-on: ubuntu-latest
    timeout-minutes: 120
    strategy:
      fail-fast: false
      matrix:
        part: ${{ fromJSON(needs.plan.outputs.parts) }}
    defaults:
      run:
        working-directory: @@FW@@
    env:
      TEST: ${{ inputs.test || 'all' }}
      PERF_ENV: ${{ inputs.environment || 'dev' }}
      CI_RELEASE: ${{ inputs.release || inputs.commit || github.sha }}
      PERF_TIER: ${{ inputs.tier || 'load' }}
      PERFAGENT_PART: ${{ matrix.part }}
      PERFAGENT_PARTS: ${{ needs.plan.outputs.count }}
@@SECRETS@@    steps:
      - uses: actions/checkout@v4
        with:
          ref: ${{ inputs.commit || github.ref }}

      - name: Install k6 @@K6_VERSION@@ (pinned, checksum-verified)
        run: |
@@INSTALL@@

      - name: Validate scripts (k6 inspect, no traffic)
        run: sh scripts/validate-tests.sh "$TEST" "$PERF_ENV" "$PERF_TIER"

      - name: Run performance tests
        env:
          PERFAGENT_COLLECT_EVIDENCE: "1"
          PERFAGENT_TELEMETRY_URL: ${{ vars.PERFAGENT_TELEMETRY_URL }}
          PERFAGENT_TELEMETRY_TOKEN: ${{ secrets.PERFAGENT_TELEMETRY_TOKEN }}
          CI_RUN_URL: ${{ github.server_url }}/${{ github.repository }}/actions/runs/${{ github.run_id }}
        run: sh scripts/run-tests.sh "$TEST" "$PERF_ENV" "$PERF_TIER"

      - name: Record workload identity
        if: always()
        run: |
@@WORKLOAD@@

      - name: Upload this machine's k6 results
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: perf-results-@@FW@@-part-${{ matrix.part }}
          path: @@FW@@/results/

  # Merges every machine's results into one (a single machine's are copied unchanged),
  # so PerfAgent imports perf-results-@@FW@@ the same way however many machines ran.
  results:
    needs: [plan, performance]
    if: ${{ always() && needs.plan.result == 'success' }}
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: @@FW@@
    env:
      TEST: ${{ inputs.test || 'all' }}
      CI_RELEASE: ${{ inputs.release || inputs.commit || github.sha }}
      PERF_TIER: ${{ inputs.tier || 'load' }}
    steps:
      - uses: actions/checkout@v4
        with:
          ref: ${{ inputs.commit || github.ref }}

      - name: Download every machine's results
        uses: actions/download-artifact@v4
        with:
          pattern: perf-results-@@FW@@-part-*
          path: @@FW@@/parts

      - name: Merge the results
        run: python3 scripts/merge_k6.py parts results

      - name: Upload k6 results
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: perf-results-@@FW@@
          path: @@FW@@/results/

      # Optional release gate. Create a result publisher in PerfAgent (Integrations) for this test
      # and environment, then set the Actions variable PERFAGENT_RESULTS_URL to its .../results URL
      # and the secret PERFAGENT_RESULTS_TOKEN to its token. The job fails when the release is
      # Blocked; set the variable PERFAGENT_GATE_STRICT to true to fail on Needs evidence too.
      - name: PerfAgent release gate
        if: ${{ always() && vars.PERFAGENT_RESULTS_URL != '' && env.TEST != 'all' && env.PERF_TIER == 'load' }}
        env:
          PERFAGENT_RESULTS_URL: ${{ vars.PERFAGENT_RESULTS_URL }}
          PERFAGENT_RESULTS_TOKEN: ${{ secrets.PERFAGENT_RESULTS_TOKEN }}
          PERFAGENT_GATE_STRICT: ${{ vars.PERFAGENT_GATE_STRICT }}
          CI_RUN_URL: ${{ github.server_url }}/${{ github.repository }}/actions/runs/${{ github.run_id }}
        run: |
@@GATE@@
"""
    out = (
        body.replace("@@SECRETS@@", secrets)
        .replace("@@INSTALL@@", _indent(install, 10))
        .replace("@@GATE@@", _indent(RELEASE_GATE_SCRIPT, 10))
        .replace("@@WORKLOAD@@\n", _indent(WORKLOAD_SCRIPT, 10) + "\n")
    )
    out = _sub(out, fw=ctx["fw"], k6_version=ctx["k6_version"], k6_dir=ctx["k6_tar"].removesuffix(".tar.gz"))
    return github_regions(out, ctx) if ctx.get("regions") else out


def jenkins(ctx: dict) -> str:
    """Jenkinsfile that works on Linux/macOS agents (sh) and Windows agents (PowerShell).

    k6 is downloaded once per workspace into .bin/k6-<version>/ and checked against the
    pinned SHA-256; later builds reuse it. No backslashes are used anywhere, so Groovy
    string escaping can't change the commands."""
    ver = ctx["k6_version"]
    k6_dir = f".bin/k6-{ver}"
    lin_dir = ctx["k6_tar"].removesuffix(".tar.gz")
    win_dir = ctx["k6_win_zip"].removesuffix(".zip")
    unix_install = f"""\
if [ -x "$WORKSPACE/{k6_dir}/k6" ]; then "$WORKSPACE/{k6_dir}/k6" version; exit 0; fi
TMP="$WORKSPACE/.k6tmp"
rm -rf "$TMP" && mkdir -p "$TMP" "$WORKSPACE/{k6_dir}"
curl -fsSL -o "$TMP/k6.tgz" https://github.com/grafana/k6/releases/download/{ver}/{ctx["k6_tar"]}
echo "{ctx["k6_sha"]}  $TMP/k6.tgz" | sha256sum -c -
tar -xzf "$TMP/k6.tgz" -C "$TMP"
mv "$TMP/{lin_dir}/k6" "$WORKSPACE/{k6_dir}/k6"
rm -rf "$TMP"
"$WORKSPACE/{k6_dir}/k6" version"""
    win_install = f"""\
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
$bin = Join-Path $env:WORKSPACE '{k6_dir}'
$exe = Join-Path $bin 'k6.exe'
if (Test-Path $exe) {{ & $exe version; exit 0 }}
$tmp = Join-Path $env:WORKSPACE '.k6tmp'
if (Test-Path $tmp) {{ Remove-Item -Recurse -Force $tmp }}
New-Item -ItemType Directory -Force -Path $tmp, $bin | Out-Null
$zip = Join-Path $tmp 'k6.zip'
Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/grafana/k6/releases/download/{ver}/{ctx["k6_win_zip"]}' -OutFile $zip
$hash = (Get-FileHash -Algorithm SHA256 -Path $zip).Hash.ToLower()
if ($hash -ne '{ctx["k6_win_sha"]}') {{ throw "k6 download failed its checksum check ($hash)" }}
Expand-Archive -Path $zip -DestinationPath $tmp -Force
Copy-Item -Force (Join-Path $tmp '{win_dir}/k6.exe') $exe
Remove-Item -Recurse -Force $tmp
& $exe version"""
    unix_run = f"""sh 'PATH="$WORKSPACE/{k6_dir}:$PATH" sh scripts/run-tests.sh "$TEST" "$PERF_ENV"'"""
    win_run = (
        f"""powershell '$env:PATH = (Join-Path $env:WORKSPACE "{k6_dir}") + ";" + $env:PATH; """
        """& ./scripts/run-tests.ps1 -Test $env:TEST -Environment $env:PERF_ENV; exit $LASTEXITCODE'"""
    )
    unix_validate = f"""sh 'PATH="$WORKSPACE/{k6_dir}:$PATH" sh scripts/validate-tests.sh "$TEST" "$PERF_ENV"'"""
    win_validate = (
        f"""powershell '$env:PATH = (Join-Path $env:WORKSPACE "{k6_dir}") + ";" + $env:PATH; """
        """& ./scripts/run-tests.ps1 -Test $env:TEST -Environment $env:PERF_ENV -Validate; exit $LASTEXITCODE'"""
    )
    run_steps = (
        "script {\n"
        "  if (isUnix()) {\n"
        f"    {unix_validate}\n"
        f"    {unix_run}\n"
        "  } else {\n"
        f"    {win_validate}\n"
        f"    {win_run}\n"
        "  }\n"
        "}"
    )
    if ctx["secrets"]:
        creds = ",\n".join(f"  string(credentialsId: '{s}', variable: '{s}')" for s in ctx["secrets"])
        run_block = "withCredentials([\n" + creds + "\n]) {\n" + _indent(run_steps, 2) + "\n}"
    else:
        run_block = run_steps
    body = """\
// Managed by PerfAgent - regenerated on every export of the '@@FW@@' framework.
// In your Jenkins job set "Script Path" to: @@FW@@/ci/Jenkinsfile
// Works on Linux/macOS agents (sh) and Windows agents (PowerShell).
// Create a "Secret text" credential for each secret below (ID = variable name).
pipeline {
  agent any
  parameters {
    string(name: 'TEST', defaultValue: 'all', description: "Test folder under @@FW@@/tests, or 'all'")
    string(name: 'PERF_ENV', defaultValue: 'dev', description: 'Environment file under @@FW@@/environments')
    string(name: 'PERF_TIER', defaultValue: 'load', description: 'Load tier: load (the approved plan) or smoke (1 user per journey, 30 seconds)')
  }
  options { timeout(time: 2, unit: 'HOURS') }
  stages {
    stage('Install k6') {
      steps {
        script {
          if (isUnix()) {
            sh '''
@@UNIX_INSTALL@@
'''
          } else {
            powershell '''
@@WIN_INSTALL@@
'''
          }
        }
      }
    }
    stage('Performance tests') {
      steps {
        dir('@@FW@@') {
@@RUN@@
        }
      }
    }
  }
  post {
    always {
      archiveArtifacts artifacts: '@@FW@@/results/*.json', allowEmptyArchive: true
      // Optional release gate: set the job's environment variable PERFAGENT_RESULTS_URL to a PerfAgent
      // result publisher URL and add a "Secret text" credential PERFAGENT_RESULTS_TOKEN with its token.
      // The build fails when the release is Blocked (PERFAGENT_GATE_STRICT=true: when not Ready).
      script {
        if (env.PERFAGENT_RESULTS_URL?.trim()) {
          if (isUnix()) {
            dir('@@FW@@') {
              withCredentials([string(credentialsId: 'PERFAGENT_RESULTS_TOKEN', variable: 'PERFAGENT_RESULTS_TOKEN')]) {
                withEnv(["PATH+K6=${env.WORKSPACE}/@@K6_BIN@@", "CI_RELEASE=${env.GIT_COMMIT ?: env.BUILD_TAG}", "CI_RUN_URL=${env.BUILD_URL ?: ''}"]) {
                  sh 'python3 scripts/workload_identity.py && python3 scripts/release_gate.py'
                }
              }
            }
          } else {
            echo 'PerfAgent release gate: runs on Linux and macOS agents, which have python3.'
          }
        }
      }
    }
  }
}
"""
    out = (
        body.replace("@@UNIX_INSTALL@@", _indent(unix_install, 12))
        .replace("@@WIN_INSTALL@@", _indent(win_install, 12))
        .replace("@@RUN@@", _indent(run_block, 10))
        .replace("@@K6_BIN@@", k6_dir)
    )
    return _sub(out, fw=ctx["fw"])


def azure(ctx: dict) -> str:
    secrets = "".join(f"          {s}: $({s})\n" for s in ctx["secrets"])
    install = _sub(_INSTALL_K6, **ctx) + "\nsudo mv /tmp/@@K6_DIR@@/k6 /usr/local/bin/k6\nk6 version"
    body = """\
# Managed by PerfAgent - regenerated on every export of the '@@FW@@' framework.
# Create the pipeline from this file: @@FW@@/ci/azure-pipelines.yml
# Add each PERF_HEADER_* below as a secret pipeline variable (or a variable group).
trigger: none

parameters:
  - name: test
    displayName: "Test folder under @@FW@@/tests, or 'all'"
    type: string
    default: all
  - name: environment
    displayName: "Environment file under @@FW@@/environments"
    type: string
    default: dev
  - name: agentPool
    displayName: "Self-hosted Linux agent pool, or Microsoft-hosted"
    type: string
    default: Microsoft-hosted
  - name: tier
    displayName: "Load tier: load (the approved plan) or smoke (1 user per journey, 30 seconds)"
    type: string
    default: load
    values:
      - load
      - smoke
  - name: parts
    displayName: "Machines to split the load over (1 to 20). Each runs an even share; the results job merges them."
    type: number
    default: 1

variables:
  ${{ if eq(parameters.agentPool, 'Microsoft-hosted') }}:
    perfagentVmImage: ubuntu-latest

jobs:
  - job: performance
    displayName: Performance tests
    timeoutInMinutes: 120
    strategy:
      parallel: ${{ parameters.parts }}
    pool:
      ${{ if eq(parameters.agentPool, 'Microsoft-hosted') }}:
        vmImage: ubuntu-latest
      ${{ else }}:
        name: ${{ parameters.agentPool }}
    steps:
      - checkout: self

      - bash: |
          if [ "${{ parameters.parts }}" -lt 1 ] || [ "${{ parameters.parts }}" -gt 20 ]; then echo "parts must be from 1 to 20" >&2; exit 2; fi
@@INSTALL@@
        displayName: Install k6 @@K6_VERSION@@ (pinned, checksum-verified)

      - bash: sh scripts/validate-tests.sh "$TEST" "$PERF_ENV" "$PERF_TIER"
        displayName: Validate scripts (k6 inspect, no traffic)
        workingDirectory: @@FW@@
        env:
          TEST: ${{ parameters.test }}
          PERF_ENV: ${{ parameters.environment }}
          PERF_TIER: ${{ parameters.tier }}
@@SECRETS@@

      - bash: |
          export CI_RUN_URL=$(python3 -c 'import os,urllib.parse as u; print(os.environ["SYSTEM_COLLECTIONURI"].rstrip("/")+"/"+u.quote(os.environ["SYSTEM_TEAMPROJECT"],safe="")+"/_build/results?buildId="+os.environ["BUILD_BUILDID"])')
          sh scripts/run-tests.sh "$TEST" "$PERF_ENV" "$PERF_TIER"
        displayName: Run performance tests
        workingDirectory: @@FW@@
        env:
          TEST: ${{ parameters.test }}
          PERF_ENV: ${{ parameters.environment }}
          PERF_TIER: ${{ parameters.tier }}
          PERFAGENT_PART: $(System.JobPositionInPhase)
          PERFAGENT_PARTS: ${{ parameters.parts }}
          PERFAGENT_COLLECT_EVIDENCE: "1"
          PERFAGENT_TELEMETRY_URL: $(PERFAGENT_TELEMETRY_URL)
          PERFAGENT_TELEMETRY_TOKEN: $(PERFAGENT_PUBLISH_TOKEN)
@@SECRETS@@

      - bash: |
@@WORKLOAD@@
        displayName: Record workload identity
        condition: succeededOrFailed()
        workingDirectory: @@FW@@
        env:
          TEST: ${{ parameters.test }}
          PERF_ENV: ${{ parameters.environment }}
          PERF_TIER: ${{ parameters.tier }}

      - task: PublishPipelineArtifact@1
        displayName: Publish this machine's k6 results
        condition: always()
        inputs:
          targetPath: @@FW@@/results
          artifact: perf-results-@@FW@@-part-$(System.JobPositionInPhase)

  # Merges every machine's results into one (a single machine's are copied unchanged),
  # so PerfAgent imports perf-results-@@FW@@ the same way however many machines ran.
  - job: results
    displayName: Merge results and release gate
    dependsOn: performance
    condition: succeededOrFailed()
    pool:
      ${{ if eq(parameters.agentPool, 'Microsoft-hosted') }}:
        vmImage: ubuntu-latest
      ${{ else }}:
        name: ${{ parameters.agentPool }}
    steps:
      - checkout: self

      - task: DownloadPipelineArtifact@2
        displayName: Download every machine's results
        inputs:
          buildType: current
          itemPattern: perf-results-@@FW@@-part-*/**
          targetPath: $(Build.SourcesDirectory)/@@FW@@/parts

      - bash: python3 scripts/merge_k6.py parts results
        displayName: Merge the results
        workingDirectory: @@FW@@

      # Sends the result to PerfAgent and applies the release gate: the step fails when the release
      # is Blocked (set the variable PERFAGENT_GATE_STRICT to true to fail on Needs evidence too).
      # Needs the variable PERFAGENT_PUBLISH_URL and the secret variable PERFAGENT_PUBLISH_TOKEN.
      - bash: |
          case "$PERFAGENT_RESULTS_URL" in https://*) ;; *) echo "Result publishing is not configured."; exit 0 ;; esac
          export CI_RUN_URL=$(python3 -c 'import os,urllib.parse as u; print(os.environ["SYSTEM_COLLECTIONURI"].rstrip("/")+"/"+u.quote(os.environ["SYSTEM_TEAMPROJECT"],safe="")+"/_build/results?buildId="+os.environ["BUILD_BUILDID"])')
@@GATE@@
        displayName: Publish result to PerfAgent and apply the release gate
        condition: succeededOrFailed()
        workingDirectory: @@FW@@
        env:
          TEST: ${{ parameters.test }}
          PERF_TIER: ${{ parameters.tier }}
          CI_RELEASE: $(Build.SourceVersion)
          PERFAGENT_RESULTS_URL: $(PERFAGENT_PUBLISH_URL)
          PERFAGENT_RESULTS_TOKEN: $(PERFAGENT_PUBLISH_TOKEN)
          PERFAGENT_GATE_STRICT: $(PERFAGENT_GATE_STRICT)

      - task: PublishPipelineArtifact@1
        displayName: Publish k6 results
        condition: always()
        inputs:
          targetPath: @@FW@@/results
          artifact: perf-results-@@FW@@
"""
    out = (
        body.replace("@@INSTALL@@", _indent(install, 10))
        .replace("@@SECRETS@@\n", secrets)
        .replace("@@WORKLOAD@@", _indent(WORKLOAD_SCRIPT.rstrip("\n"), 10))
        .replace("@@GATE@@", _indent(RELEASE_GATE_SCRIPT.rstrip("\n"), 10))
    )
    out = _sub(out, fw=ctx["fw"], k6_version=ctx["k6_version"], k6_dir=ctx["k6_tar"].removesuffix(".tar.gz"))
    return azure_regions(out, ctx) if ctx.get("regions") else out


def gitlab(ctx: dict) -> str:
    note = (" ".join(ctx["secrets"]) + " as masked CI/CD variables") if ctx["secrets"] else "no secrets"
    body = """\
# Managed by PerfAgent - regenerated on every export of the '@@FW@@' framework.
# Include it from your root .gitlab-ci.yml:
#   include:
#     - local: '@@FW@@/ci/gitlab-ci.yml'
# Needs: @@NOTE@@ (Settings > CI/CD > Variables).
perf-@@FW@@:
  stage: test
  image:
    name: grafana/k6:@@K6_NUM@@
    entrypoint: [""]
    # Root, so apk can add python3 (made test data rows and browser sign-in need it).
    docker:
      user: root
  variables:
    TEST: "all"
    PERF_ENV: "dev"
    PERF_TIER: "load"
  rules:
    - when: manual
  before_script:
    - command -v python3 >/dev/null || apk add --no-cache python3
  script:
    - cd @@FW@@
    - mkdir -p results && k6 version > results/k6-version.txt
    - printf '%s' "$TEST" > results/run-test.txt && printf '%s' "$PERF_ENV" > results/run-env.txt && printf '%s' "$PERF_TIER" > results/run-tier.txt
    - sh scripts/validate-tests.sh "$TEST" "$PERF_ENV" "$PERF_TIER"
    - sh scripts/run-tests.sh "$TEST" "$PERF_ENV" "$PERF_TIER"
  artifacts:
    when: always
    paths:
      - @@FW@@/results/

# Optional release gate: set the CI/CD variables PERFAGENT_RESULTS_URL (a PerfAgent result publisher
# URL) and PERFAGENT_RESULTS_TOKEN (masked, its token). Fails when the release is Blocked
# (PERFAGENT_GATE_STRICT=true: when not Ready). Runs after the job above, for a single test.
perf-@@FW@@-release-gate:
  stage: test
  image: python:3.12-slim
  needs:
    - job: perf-@@FW@@
      artifacts: true
  rules:
    - if: $PERFAGENT_RESULTS_URL
      when: always
  script:
    - cd @@FW@@
    - export TEST="$(cat results/run-test.txt)" PERF_ENV="$(cat results/run-env.txt)" PERF_TIER="$(cat results/run-tier.txt)"
    - export CI_RELEASE="$CI_COMMIT_SHA" CI_RUN_URL="$CI_JOB_URL"
    - python3 scripts/workload_identity.py
    - python3 scripts/release_gate.py
"""
    return _sub(body, fw=ctx["fw"], note=note, k6_num=ctx["k6_version"].lstrip("v"))


README_MARKER = "<!-- Managed by PerfAgent: regenerated on every export. Delete this line to keep your own README. -->"


def readme(fw: str, tests: list[str], secrets: list[str], ci: list[str]) -> str:
    test_lines = "\n".join(f"- `{t}`" for t in tests)
    secret_lines = "\n".join(f"- `{s}`" for s in secrets) or "- none for the current tests"
    ci_files = {
        "github": f"- **GitHub Actions:** `.github/workflows/perf-{fw}.yml` (Actions tab > Run workflow; "
        "choose the test, environment and tier)",
        "jenkins": f"- **Jenkins:** set the job's Script Path to `{fw}/ci/Jenkinsfile` "
        "(parameters `TEST`, `PERF_ENV`, `PERF_TIER`)",
        "azure": f"- **Azure DevOps:** new pipeline from `{fw}/ci/azure-pipelines.yml` "
        "(parameters test, environment, tier, agent pool)",
        "gitlab": f"- **GitLab:** `include: local: '{fw}/ci/gitlab-ci.yml'` in your root `.gitlab-ci.yml` "
        "(variables `TEST`, `PERF_ENV`, `PERF_TIER`)",
    }
    ci_lines = "\n".join(ci_files[c] for c in ci if c in ci_files) or "- none selected at the last export"
    return f"""{README_MARKER}
# {fw} - performance test framework

Generated by PerfAgent. Each folder under `tests/` is one approved load test,
written as a k6 script. Budgets (thresholds) from the approved plan are built
into each script, so a run that breaks one exits with code 99 and fails the build.

## Layout

```
{fw}/
  tests/<test>/loadtest.js   the k6 script (regenerated from the approved plan)
  tests/<test>/plan.json     the approved plan, secrets removed
  tests/<test>/test.json     lineage, budgets, required secrets, data file
  lib/config.js              applies config/<env>.json and the tier (used by every test)
  lib/http.js, lib/data.js   helpers for tests you write by hand
  config/<env>.json          budgets and load tiers per environment   (yours to edit)
  environments/<env>.env     target address (BASE_URL) per environment (yours to edit)
  scripts/run-tests.sh/.ps1  run one test or all
  scripts/validate-tests.sh  k6 inspect every test, no traffic
  ci/                        Jenkins, Azure Pipelines and GitLab pipelines
  results/                   k6 summaries (not committed)
  perfagent.json             every test and where it came from
```

## Tests

{test_lines}

## Run locally

Install k6 (https://grafana.com/docs/k6/latest/set-up/install-k6/), set any
secrets, then pick a test (or `all`), an environment and a tier:

```sh
export PERF_HEADER_AUTHORIZATION="Bearer ..."     # example secret
sh scripts/validate-tests.sh all dev               # check every script, no traffic
sh scripts/run-tests.sh all dev smoke              # smoke: 1 user per journey, 30 seconds
sh scripts/run-tests.sh <test-name> uat load       # load: the approved plan's load
```

On Windows: `pwsh scripts/run-tests.ps1 -Test all -Environment dev -Tier smoke`
(add `-Validate` to only check the scripts).

Results are written to `results/<test>-summary.json`.

## Tiers

| Tier | What runs | Budgets checked |
| --- | --- | --- |
| `smoke` | 1 virtual user per journey for 30 seconds | error budgets only (`errors`, `http_req_failed`, `checks`) |
| `load` | the approved plan's load (`scale` 1) | every budget |

Run a smoke test first: it proves the scripts, secrets, data and target work
before a full load run. The tier comes from the third argument, else `PERF_TIER`,
else `load`. Change a tier or add your own (for example `soak`) under `tiers` in
`config/<env>.json`: `vus` + `duration` give a fixed number of users per journey;
`scale` multiplies the plan's users and rates (`0.5` = half).

## Environments and budgets

- `environments/<env>.env` holds non-secret variables such as `BASE_URL` (the
  target). Copy `dev.env` to create `staging.env`, `uat.env` and so on.
- `config/<env>.json` holds budgets and tiers for that environment. Budgets use
  k6 threshold syntax and replace the plan's budget for the same metric, for
  example `"budgets": {{"http_req_duration": ["p(95)<800"]}}`. Use `"tests":
  {{"<test>": {{...}}}}` to override budgets or tiers for one test. Without a
  config file the approved plan applies unchanged.

Variables already set in the environment (for example CI secrets) take priority
over the env file. PerfAgent creates these files once and never overwrites them.

## Secrets

Secrets are never stored in this repository. Set these as environment variables
locally, or as secrets in your CI system:

{secret_lines}

A test refuses to start (and validation fails) if a secret it needs is missing.

## CI/CD

{ci_lines}

Every pipeline validates the scripts with `k6 inspect` before running them.
Test data that was not committed must be placed next to its test before the run.

Files marked "Managed by PerfAgent" are regenerated whenever a test is exported
again; put your own changes in `environments/`, `config/` or separate files.

## Updating a test

Change the plan in PerfAgent and export again with the same framework and test
name. PerfAgent commits the new version, so Git history shows every change.
"""


# ---- F3: load from several regions ----------------------------------------------------------
# Only frameworks with regions take these paths; without regions the files above are unchanged.
# Every label, pool and segment was checked by gitexport.regions and is written with json.dumps,
# a valid YAML double-quoted string. Nothing a dispatch sends can choose a runner.

START_DELAY_SECONDS = 180


def _must_replace(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise RuntimeError(f"region template anchor not found once: {old[:60]!r}")
    return text.replace(old, new)


def github_regions(text: str, ctx: dict) -> str:
    """Turn the generated workflow into one with a matrix leg per machine, each on its region's runner."""
    from json import dumps

    parts, sequence = ctx["region_parts"], ctx["segment_sequence"]
    labels = {region.name: region.github_runs_on for region in ctx["regions"]}
    text = _must_replace(
        text,
        """      parts:
        description: "Machines to split the load over (1 to 20). Each runs an even share; the results job merges them."
        required: false
        default: "1"
        type: string
""",
        "",
    )
    start, end = text.index("  plan:\n"), text.index("  performance:\n")
    plan = f"""  # Regions: {", ".join(region.name for region in ctx["regions"])}. Set in PerfAgent's Project settings;
  # export again to change them. Every region starts at the same time, {START_DELAY_SECONDS} s after this job.
  plan:
    runs-on: ubuntu-latest
    outputs:
      start_at: ${{{{ steps.start.outputs.start_at }}}}
    steps:
      - name: Choose a shared start time
        id: start
        run: echo "start_at=$(( $(date +%s) + {START_DELAY_SECONDS} ))" >> "$GITHUB_OUTPUT"

"""
    text = text[:start] + plan + text[end:]
    include = "".join(
        f"          - {{part: {item['part']}, region: {dumps(item['region'])}, "
        f"runs_on: {dumps(labels[item['region']])}, segment: {dumps(item['segment'])}}}\n"
        for item in parts
    )
    text = _must_replace(
        text,
        """    runs-on: ubuntu-latest
    timeout-minutes: 120
    strategy:
      fail-fast: false
      matrix:
        part: ${{ fromJSON(needs.plan.outputs.parts) }}
""",
        """    runs-on: ${{ matrix.runs_on }}
    timeout-minutes: 120
    strategy:
      fail-fast: false
      matrix:
        include:
"""
        + include,
    )
    text = _must_replace(
        text,
        """      PERFAGENT_PART: ${{ matrix.part }}
      PERFAGENT_PARTS: ${{ needs.plan.outputs.count }}
""",
        f"""      PERFAGENT_PART: ${{{{ matrix.part }}}}
      PERFAGENT_PARTS: "{len(parts)}"
      PERFAGENT_REGION: ${{{{ matrix.region }}}}
      PERFAGENT_SEGMENT: ${{{{ matrix.segment }}}}
      PERFAGENT_SEGMENT_SEQUENCE: {dumps(sequence)}
      PERFAGENT_START_AT: ${{{{ needs.plan.outputs.start_at }}}}
""",
    )
    return _must_replace(
        text,
        "          name: perf-results-" + ctx["fw"] + "-part-${{ matrix.part }}\n",
        "          name: perf-results-" + ctx["fw"] + "-part-${{ matrix.part }}-${{ matrix.region }}\n",
    )


def azure_regions(text: str, ctx: dict) -> str:
    """Turn the generated pipeline into one job per region on its own agent pool."""
    from json import dumps

    parts, sequence, fw = ctx["region_parts"], ctx["segment_sequence"], ctx["fw"]
    text = _must_replace(
        text,
        """  - name: parts
    displayName: "Machines to split the load over (1 to 20). Each runs an even share; the results job merges them."
    type: number
    default: 1
""",
        "",
    )
    start, end = text.index("  - job: performance\n"), text.index("  # Merges every machine's results")
    job = text[start:end]
    job = _must_replace(
        job,
        """          if [ "${{ parameters.parts }}" -lt 1 ] || [ "${{ parameters.parts }}" -gt 20 ]; then echo "parts must be from 1 to 20" >&2; exit 2; fi
""",
        "",
    )
    job = _must_replace(
        job,
        """          PERFAGENT_PART: $(System.JobPositionInPhase)
          PERFAGENT_PARTS: ${{ parameters.parts }}
""",
        f"""          PERFAGENT_PART: $(PERFAGENT_PART)
          PERFAGENT_PARTS: "{len(parts)}"
          PERFAGENT_REGION: @@REGION@@
          PERFAGENT_SEGMENT: $(PERFAGENT_SEGMENT)
          PERFAGENT_SEGMENT_SEQUENCE: {dumps(sequence)}
          PERFAGENT_START_AT: $(PERFAGENT_START_AT)
""",
    )
    job = _must_replace(
        job,
        f"          artifact: perf-results-{fw}-part-$(System.JobPositionInPhase)\n",
        f"          artifact: perf-results-{fw}-part-$(PERFAGENT_PART)-@@REGION_NAME@@\n",
    )
    header = """  - job: performance
    displayName: Performance tests
    timeoutInMinutes: 120
    strategy:
      parallel: ${{ parameters.parts }}
    pool:
      ${{ if eq(parameters.agentPool, 'Microsoft-hosted') }}:
        vmImage: ubuntu-latest
      ${{ else }}:
        name: ${{ parameters.agentPool }}
"""
    if not job.startswith(header):
        raise RuntimeError("region template anchor not found: performance job header")
    steps = job[len(header) :]
    jobs = [
        f"""  # Regions: {", ".join(region.name for region in ctx["regions"])}. Set in PerfAgent's Project settings;
  # export again to change them. Every region starts at the same time, {START_DELAY_SECONDS} s after this job.
  - job: plan
    displayName: Choose a shared start time
    pool:
      vmImage: ubuntu-latest
    steps:
      - checkout: none
      - bash: echo "##vso[task.setvariable variable=startAt;isOutput=true]$(( $(date +%s) + {START_DELAY_SECONDS} ))"
        name: at
        displayName: Choose a shared start time

"""
    ]
    for region in ctx["regions"]:
        matrix = "".join(
            f"        part_{item['part']}:\n"
            f'          PERFAGENT_PART: "{item["part"]}"\n'
            f"          PERFAGENT_SEGMENT: {dumps(item['segment'])}\n"
            for item in parts
            if item["region"] == region.name
        )
        jobs.append(
            f"""  - job: {region.job_id}
    displayName: {dumps("Performance tests (" + region.name + ")")}
    dependsOn: plan
    timeoutInMinutes: 120
    strategy:
      matrix:
{matrix}    pool:
      name: {dumps(region.azure_pool)}
    variables:
      PERFAGENT_START_AT: $[ dependencies.plan.outputs['at.startAt'] ]
"""
            + steps.replace("@@REGION@@", dumps(region.name)).replace("@@REGION_NAME@@", region.name)
        )
    text = text[:start] + "".join(jobs) + text[end:]
    needs = ", ".join(region.job_id for region in ctx["regions"])
    return _must_replace(text, "    dependsOn: performance\n", f"    dependsOn: [{needs}]\n")
