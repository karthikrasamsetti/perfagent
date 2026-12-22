"""Files that make an exported folder a reusable framework, not just a set of scripts.

* ``lib/config.js``  - read by every exported test: loads ``config/<PERF_ENV>.json``
  and applies the PERF_TIER (smoke or load) and any budget overrides to its options.
* ``lib/http.js`` and ``lib/data.js`` - small helpers for tests written by hand next
  to the generated ones. Generated scripts stay self-contained apart from
  ``lib/config.js``, so they always match the script that was reviewed in PerfAgent.
* ``config/<env>.json`` - per-environment budgets and load tiers (created once).
* ``scripts/run-tests.sh`` / ``.ps1`` - run a tier; ``scripts/validate-tests.sh`` -
  ``k6 inspect`` every selected test without sending traffic (CI runs it first).
"""

from __future__ import annotations

import json

# --------------------------------------------------------------------------- k6 lib

LIB_CONFIG_JS = r"""// Managed by PerfAgent - regenerated on every export. Put your own helpers in other files.
//
// Every exported tests/<test>/loadtest.js imports this file. It reads
// config/<PERF_ENV>.json and applies the PERF_TIER to the test's options:
//   smoke  1 virtual user per journey for a short time; only error budgets apply
//   load   the approved plan's load, optionally scaled ("scale": 0.5 = half)
// Budgets in the config (k6 thresholds by metric) replace the plan's budget for
// that metric. A "tests" entry overrides budgets or tiers for one test.

const NAME = /^[A-Za-z0-9_-]+$/;
const ERROR_BUDGETS = ['errors', 'http_req_failed', 'checks'];

export const DEFAULT_TIERS = {
  smoke: { vus: 1, duration: '30s', budgets: 'errors-only' },
  load: { scale: 1, budgets: 'all' },
};

export function environmentName() {
  const name = __ENV.PERF_ENV || 'dev';
  if (!NAME.test(name)) {
    throw new Error(`PERF_ENV "${name}" is not a valid environment name (letters, numbers, - and _ only)`);
  }
  return name;
}

export function parseConfig(text, name) {
  if (text === null || text === undefined) {
    return {};
  }
  let config;
  try {
    config = JSON.parse(text);
  } catch (e) {
    throw new Error(`config/${name}.json is not valid JSON: ${e.message}`);
  }
  if (!config || typeof config !== 'object' || Array.isArray(config)) {
    throw new Error(`config/${name}.json must hold a JSON object`);
  }
  return config;
}

function testSettings(config) {
  const test = __ENV.PERF_TEST || '';
  const tests = config.tests || {};
  const own = NAME.test(test) ? tests[test] : null;
  return own && typeof own === 'object' ? own : {};
}

export function tierSettings(config) {
  const name = String(__ENV.PERF_TIER || 'load').toLowerCase();
  const tiers = Object.assign({}, DEFAULT_TIERS, config.tiers || {});
  if (!tiers[name]) {
    throw new Error(`Unknown PERF_TIER "${name}". Use one of: ${Object.keys(tiers).join(', ')}`);
  }
  const own = (testSettings(config).tiers || {})[name] || {};
  return Object.assign({ name: name }, tiers[name], own);
}

function scaled(value, factor) {
  if (typeof value !== 'number') {
    return value;
  }
  return value > 0 ? Math.max(1, Math.ceil(value * factor)) : value;
}

export function applyFrameworkConfig(options, config) {
  const tier = tierSettings(config);
  const budgets = Object.assign({}, config.budgets || {}, testSettings(config).budgets || {});
  const thresholds = Object.assign({}, options.thresholds || {}, budgets);
  if (tier.budgets === 'errors-only') {
    for (const key of Object.keys(thresholds)) {
      if (ERROR_BUDGETS.indexOf(key.split('{')[0]) < 0) {
        delete thresholds[key];
      }
    }
  }
  options.thresholds = thresholds;

  const scenarios = options.scenarios || {};
  for (const key of Object.keys(scenarios)) {
    const scenario = scenarios[key];
    if (tier.vus) {
      scenarios[key] = {
        executor: 'constant-vus',
        vus: Number(tier.vus),
        duration: String(tier.duration || '30s'),
        exec: scenario.exec,
        gracefulStop: scenario.gracefulStop || '30s',
      };
      continue;
    }
    const factor = Number(tier.scale === undefined ? 1 : tier.scale);
    if (!(factor > 0)) {
      throw new Error(`Tier "${tier.name}" needs a "scale" greater than 0`);
    }
    if (factor === 1) {
      continue;
    }
    for (const field of ['vus', 'preAllocatedVUs', 'maxVUs', 'startVUs', 'rate', 'startRate']) {
      if (field in scenario) {
        scenario[field] = scaled(scenario[field], factor);
      }
    }
    if (scenario.executor === 'shared-iterations') {
      scenario.iterations = scaled(scenario.iterations, factor);
    }
    for (const stage of scenario.stages || []) {
      stage.target = scaled(stage.target, factor);
    }
  }
  return options;
}
"""

LIB_HTTP_JS = r"""// Managed by PerfAgent - regenerated on every export.
// Small HTTP helpers for tests you write by hand in this framework.
import http from 'k6/http';
import { check } from 'k6';

export const BASE_URL = __ENV.BASE_URL || '';

// Read a JSON field such as 'data.items[0].id'; undefined when it is missing.
export function field(res, path) {
  try {
    return res.json(path.replace(/\[(\d+)\]/g, '.$1'));
  } catch (e) {
    return undefined;
  }
}

// Send a JSON request. `name` groups the request in results, like generated tests do.
export function jsonRequest(method, path, body, name, headers) {
  const params = {
    headers: Object.assign({ 'Content-Type': 'application/json' }, headers || {}),
    tags: { name: name || path },
  };
  const payload = body === undefined || body === null ? null : JSON.stringify(body);
  return http.request(method, `${BASE_URL}${path}`, payload, params);
}

// Check the status code; any 2xx or 3xx passes unless `expected` is given.
export function expectStatus(res, name, expected) {
  const label = expected === undefined ? `${name} status ok` : `${name} status ${expected}`;
  return check(res, {
    [label]: (r) => (expected === undefined ? r.status >= 200 && r.status < 400 : r.status === expected),
  });
}
"""

LIB_DATA_JS = r"""// Managed by PerfAgent - regenerated on every export.
// Test-data helpers for tests you write by hand in this framework.
// k6 resolves open() paths from the test script, so read the file there and pass
// its text in:  const USERS = csvRows('users', open('./users.csv'));
import { SharedArray } from 'k6/data';
import exec from 'k6/execution';

// Parse simple CSV (a header row, comma-separated, no quoted commas) into objects.
export function csvRows(name, text) {
  return new SharedArray(name, function () {
    const lines = text.split(/\r?\n/).filter((line) => line.trim() !== '');
    const header = (lines.shift() || '').split(',').map((h) => h.trim());
    return lines.map((line) => {
      const cells = line.split(',');
      const row = {};
      header.forEach((key, i) => { row[key] = (cells[i] || '').trim(); });
      return row;
    });
  });
}

// Pick a row: 'random' (repeats possible), 'sequential' (file order, wraps) or
// 'unique' (each row once; the test stops when rows run out).
export function pickRow(rows, mode) {
  if (!rows.length) {
    exec.test.abort('The data file has no rows.');
  }
  const n = exec.scenario.iterationInTest;
  if (mode === 'sequential') {
    return rows[n % rows.length];
  }
  if (mode === 'unique') {
    if (n >= rows.length) {
      exec.test.abort(`Data file exhausted: all ${rows.length} rows were used once.`);
    }
    return rows[n];
  }
  return rows[Math.floor(Math.random() * rows.length)];
}
"""

LIB_FILES = {
    "lib/config.js": LIB_CONFIG_JS,
    "lib/http.js": LIB_HTTP_JS,
    "lib/data.js": LIB_DATA_JS,
}

# Inserted into each exported loadtest.js (see framework.render_framework_script).
SCRIPT_PRELUDE = """
// Framework settings: budgets and load tiers from config/<PERF_ENV>.json, tier from
// PERF_TIER (smoke or load). Without a config file the approved plan applies as is.
import { applyFrameworkConfig, environmentName, parseConfig } from '../../lib/config.js';

const PERF_ENV = environmentName();
let PERF_CONFIG_TEXT = null;
try {
  PERF_CONFIG_TEXT = open(`../../config/${PERF_ENV}.json`);
} catch (e) {
  PERF_CONFIG_TEXT = null;
}
const PERF_CONFIG = parseConfig(PERF_CONFIG_TEXT, PERF_ENV);
"""

SCRIPT_EPILOGUE = """
// Apply config/<PERF_ENV>.json budgets and the PERF_TIER load settings.
applyFrameworkConfig(options, PERF_CONFIG);
"""


def config_file(env: str) -> str:
    """config/<env>.json: per-environment budgets and load tiers (created once)."""
    config = {
        "about": (
            f"Budgets and load tiers for the '{env}' environment (PERF_ENV={env}). "
            "PerfAgent creates this file once and never overwrites it, so edit it freely. "
            "The target address lives in environments/" + env + ".env. See README.md."
        ),
        "budgets": {},
        "tiers": {
            "smoke": {"vus": 1, "duration": "30s", "budgets": "errors-only"},
            "load": {"scale": 1, "budgets": "all"},
        },
        "tests": {},
        "examples": {
            "budgets": {"http_req_duration": ["p(95)<800"], "errors": ["rate<0.01"]},
            "tests": {"checkout": {"tiers": {"load": {"scale": 0.5}}}},
        },
    }
    return json.dumps(config, indent=2) + "\n"


# --------------------------------------------------------------------------- shell

# Shared by run-tests.sh and validate-tests.sh: arguments, env file, tier, test list.
_SH_SETUP = r"""set -u
cd "$(dirname "$0")/.." || exit 2

TEST="${1:-all}"
ENVIRONMENT="${2:-dev}"
case "$TEST$ENVIRONMENT" in */*|*..*|*\\*) echo "Invalid test or environment name" >&2; exit 2 ;; esac

ENV_FILE="environments/${ENVIRONMENT}.env"
if [ ! -f "$ENV_FILE" ]; then
  echo "Environment file not found: $ENV_FILE" >&2
  exit 2
fi

# Load KEY=VALUE lines. Values already set (e.g. CI secrets) are not overridden.
while IFS= read -r line || [ -n "$line" ]; do
  line=$(printf '%s' "$line" | tr -d '\r')
  case "$line" in ''|'#'*) continue ;; esac
  key=${line%%=*}
  value=${line#*=}
  case "$key" in ''|[0-9]*|*[!A-Za-z0-9_]*) echo "Skipping invalid line in $ENV_FILE" >&2; continue ;; esac
  eval "current=\${$key:-}"
  if [ -z "$current" ]; then export "$key=$value"; fi
done < "$ENV_FILE"

# Tier: third argument, else PERF_TIER, else "load". config/<env>.json defines tiers.
TIER="${3:-${PERF_TIER:-load}}"
case "$TIER" in ''|*[!A-Za-z0-9_-]*) echo "Invalid tier: $TIER" >&2; exit 2 ;; esac
export PERF_ENV="$ENVIRONMENT" PERF_TIER="$TIER"

command -v k6 >/dev/null 2>&1 || { echo "k6 is not on PATH" >&2; exit 2; }
mkdir -p results

if [ "$TEST" = "all" ]; then
  TESTS=$(ls tests)
else
  TESTS=$TEST
fi
"""

RUN_SH = (
    r"""#!/bin/sh
# Managed by PerfAgent - regenerated on every export, edit environments/ and config/ instead.
#
# Usage:  sh scripts/run-tests.sh [test-name|all] [environment] [tier]
#   sh scripts/run-tests.sh all dev              # full load from the approved plans
#   sh scripts/run-tests.sh all dev smoke        # 1 user per journey, 30 seconds
#   sh scripts/run-tests.sh checkout-peak uat load
#
# Exit code: 0 = every test passed its thresholds, 1 = a test failed or errored,
# 2 = bad arguments. CI uses this exit code to pass or fail the build.
"""
    + _SH_SETUP
    + r"""
# Split over several machines (CI sets PERFAGENT_PART of PERFAGENT_PARTS): each machine
# runs an even share through the collector, and only machine 1 sends live telemetry.
if [ "${PERFAGENT_PARTS:-1}" != 1 ]; then
  export PERFAGENT_COLLECT_EVIDENCE=1
  if [ "${PERFAGENT_PART:-1}" != 1 ]; then unset PERFAGENT_TELEMETRY_URL PERFAGENT_TELEMETRY_TOKEN; fi
fi
status=0
for t in $TESTS; do
  if [ ! -f "tests/$t/loadtest.js" ]; then
    echo "No such test: $t" >&2
    status=1
    continue
  fi
  export PERF_TEST="$t"
  if [ -f "tests/$t/data.spec.json" ] && ! python3 scripts/make_data.py --test "tests/$t"; then
    echo "ERROR  $t - could not make the test data rows"
    status=1
    continue
  fi
  if [ -f "tests/$t/perfagent-capture.js" ] && ! python3 scripts/browser_sign_in.py "tests/$t"; then
    echo "ERROR  $t - browser sign-in signed nobody in"
    status=1
    continue
  fi
  echo "=== $t (environment: $ENVIRONMENT, tier: $TIER) ==="
  if [ "${PERFAGENT_COLLECT_EVIDENCE:-0}" = 1 ]; then
    python3 scripts/collect_k6.py "$t" "$ENVIRONMENT"
  else
    k6 run --summary-trend-stats "avg,min,med,max,p(90),p(95),p(99)" --summary-export "results/$t-summary.json" "tests/$t/loadtest.js"
  fi
  rc=$?
  rm -f "tests/$t/perfagent-sessions.json"
  case $rc in
    0)  echo "PASS   $t" ;;
    99) echo "FAIL   $t - thresholds breached"; status=1 ;;
    108) echo "STOPPED $t - the test stopped itself, for example because its data rows ran out"; status=1 ;;
    *)  echo "ERROR  $t - k6 exited with code $rc"; status=1 ;;
  esac
done
exit $status
"""
)

VALIDATE_SH = (
    r"""#!/bin/sh
# Managed by PerfAgent - regenerated on every export.
#
# Usage:  sh scripts/validate-tests.sh [test-name|all] [environment] [tier]
# Runs `k6 inspect` on each test: checks the script, lib/ imports, config/<env>.json,
# required secrets and the tier's options. Sends no traffic. CI runs it before tests.
"""
    + _SH_SETUP
    + r"""
status=0
for t in $TESTS; do
  if [ ! -f "tests/$t/loadtest.js" ]; then
    echo "No such test: $t" >&2
    status=1
    continue
  fi
  if [ -f "tests/$t/data.spec.json" ] && ! python3 scripts/make_data.py --test "tests/$t"; then
    echo "INVALID  $t - could not make the test data rows"
    status=1
    continue
  fi
  if PERF_TEST="$t" k6 inspect --include-system-env-vars "tests/$t/loadtest.js" >/dev/null; then
    echo "VALID    $t (environment: $ENVIRONMENT, tier: $TIER)"
  else
    echo "INVALID  $t - k6 could not load the script; see the error above"
    status=1
  fi
done
exit $status
"""
)

RUN_PS1 = r"""# Managed by PerfAgent - regenerated on every export, edit environments/ and config/ instead.
# Usage:  pwsh scripts/run-tests.ps1 [-Test all|<name>] [-Environment dev] [-Tier load|smoke] [-Validate]
#   -Validate runs `k6 inspect` on each test instead of running it (no traffic).
param(
  [string]$Test = "all",
  [string]$Environment = "dev",
  [string]$Tier = "",
  [switch]$Validate
)
# "Continue", not "Stop": Windows PowerShell 5.1 can turn a native program's stderr
# (k6 logs warnings there) into a terminating error under "Stop", e.g. inside Jenkins.
# Every failure below is checked explicitly and ends with an exit code instead.
$ErrorActionPreference = "Continue"
Set-Location (Join-Path $PSScriptRoot "..")

if ("$Test$Environment" -match '[\\/]|\.\.') { Write-Error "Invalid test or environment name"; exit 2 }
$envFile = "environments/$Environment.env"
if (-not (Test-Path $envFile)) { Write-Error "Environment file not found: $envFile"; exit 2 }

foreach ($line in Get-Content $envFile) {
  $line = $line.Trim()
  if ($line -eq "" -or $line.StartsWith("#")) { continue }
  $key, $value = $line -split "=", 2
  if ($key -notmatch '^[A-Za-z_][A-Za-z0-9_]*$') { continue }
  if (-not [Environment]::GetEnvironmentVariable($key)) {
    [Environment]::SetEnvironmentVariable($key, $value, "Process")
  }
}

if (-not $Tier) { $Tier = if ($env:PERF_TIER) { $env:PERF_TIER } else { "load" } }
if ($Tier -notmatch '^[A-Za-z0-9_-]+$') { Write-Error "Invalid tier: $Tier"; exit 2 }
$env:PERF_ENV = $Environment
$env:PERF_TIER = $Tier

if (-not (Get-Command k6 -ErrorAction SilentlyContinue)) { Write-Error "k6 is not on PATH"; exit 2 }
New-Item -ItemType Directory -Force -Path results | Out-Null

$tests = if ($Test -eq "all") { Get-ChildItem tests -Directory | ForEach-Object Name } else { @($Test) }
$status = 0
foreach ($t in $tests) {
  if (-not (Test-Path "tests/$t/loadtest.js")) { Write-Host "No such test: $t"; $status = 1; continue }
  $env:PERF_TEST = $t
  if (Test-Path "tests/$t/data.spec.json") {
    $python = if (Get-Command python3 -ErrorAction SilentlyContinue) { "python3" } else { "python" }
    & $python scripts/make_data.py --test "tests/$t"
    if ($LASTEXITCODE -ne 0) { Write-Host "ERROR  $t - could not make the test data rows"; $status = 1; continue }
  }
  if ($Validate) {
    & k6 inspect --include-system-env-vars "tests/$t/loadtest.js" | Out-Null
    if ($LASTEXITCODE -eq 0) { Write-Host "VALID    $t" } else { Write-Host "INVALID  $t"; $status = 1 }
    continue
  }
  if (Test-Path "tests/$t/perfagent-capture.js") {
    $python = if (Get-Command python3 -ErrorAction SilentlyContinue) { "python3" } else { "python" }
    & $python scripts/browser_sign_in.py "tests/$t"
    if ($LASTEXITCODE -ne 0) { Write-Host "ERROR  $t - browser sign-in signed nobody in"; $status = 1; continue }
  }
  Write-Host "=== $t (environment: $Environment, tier: $Tier) ==="
  & k6 run --summary-trend-stats "avg,min,med,max,p(90),p(95),p(99)" --summary-export "results/$t-summary.json" "tests/$t/loadtest.js"
  $rc = $LASTEXITCODE
  Remove-Item -ErrorAction SilentlyContinue "tests/$t/perfagent-sessions.json"
  switch ($rc) {
    0  { Write-Host "PASS   $t" }
    99 { Write-Host "FAIL   $t - thresholds breached"; $status = 1 }
    108 { Write-Host "STOPPED $t - the test stopped itself, for example because its data rows ran out"; $status = 1 }
    default { Write-Host "ERROR  $t - k6 exited with code $rc"; $status = 1 }
  }
}
exit $status
"""
