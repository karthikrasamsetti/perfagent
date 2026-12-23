"""Build a Git-ready k6 performance framework from an approved PerfAgent plan.

The framework is a plain folder of files, so the same builder feeds both the
"push to Git" path (publisher.py) and the "download as .zip" path.

Layout written inside the repository (``<framework>`` is the user's name, slugged):

    <framework>/
      README.md                     layout, tiers, how to run          (managed while it
                                    keeps its "Managed by PerfAgent" line)
      perfagent.json                manifest: every test + lineage    (always updated)
      environments/dev.env          BASE_URL and other non-secret settings (created once)
      config/dev.json               budgets and smoke/load tiers per environment (created once)
      lib/config.js                 applies config + PERF_TIER to each test (managed)
      lib/http.js, lib/data.js      helpers for hand-written tests     (managed)
      tests/<test>/loadtest.js      the k6 script; secrets come from env vars
      tests/<test>/plan.json        the approved LoadModel, secrets removed
      tests/<test>/test.json        lineage, thresholds, required secrets, data file
      scripts/run-tests.sh          run one test or all (POSIX sh)    (managed)
      scripts/run-tests.ps1         same, for Windows                 (managed)
      scripts/validate-tests.sh     k6 inspect each test, no traffic  (managed)
      scripts/workload_identity.py  record which workload ran         (managed)
      scripts/release_gate.py       PerfAgent release gate for CI     (managed)
      scripts/make_data.py          make generated test data rows     (managed)
      ci/Jenkinsfile                                                  (managed)
      ci/azure-pipelines.yml                                          (managed)
      ci/gitlab-ci.yml                                                (managed)
      results/                      k6 summaries, gitignored
      .gitignore
    .github/workflows/perf-<framework>.yml                            (managed)

"created once" files are never overwritten, so teams can edit them. "managed" files
are regenerated on every export so new tests and secrets are always wired in.

Secrets: static values of auth-like headers (Authorization, API keys, cookies...)
are NOT written to the repository. The script reads them from environment
variables named PERF_HEADER_<NAME>, which CI provides from its secret store, and
it refuses to start if one is missing. A final scan aborts the export if any real
secret value (or, when not committed, any data-file content) ended up in a file.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from perfagent.contracts.load_model import LoadModel
from perfagent.contracts.script_files import side_files
from perfagent.contracts.secret_refs import whole_reference
from perfagent.generator import render
from perfagent.runner.k6_binary import _ARCHIVES, K6_VERSION

from . import framework_files, templates
from .regions import parse_regions, region_parts, region_warnings, require_runners

ALL_CI = ("github", "jenkins", "azure", "gitlab")

_SLUG_OK = re.compile(r"^[a-z0-9][a-z0-9_-]{0,59}$")
_SECRET_HINT = re.compile(r"auth|token|key|secret|cookie|session|password|passwd|signature|credential", re.I)
_PLACEHOLDER = re.compile(r"\$\{[^}]+\}")
_SENTINEL = "__PERFAGENT_ENV__{}__"
OAUTH_SECRET_ENV = "PERF_OAUTH_CLIENT_SECRET"


class ExportError(ValueError):
    """Raised for bad input or when the export would leak a secret."""


@dataclass
class ExportResult:
    framework: str
    test: str
    files: list[str] = field(default_factory=list)  # repo-relative paths written
    required_secrets: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------- names


def slugify(name: str, kind: str = "name") -> str:
    """Turn a user-given name into a safe folder name, or raise ExportError.

    'Payments Perf Suite' -> 'payments-perf-suite'. Path separators, '..', and
    anything outside [a-z0-9_-] are removed so a name can never escape the repo.
    """
    slug = re.sub(r"[^a-z0-9_-]+", "-", (name or "").strip().lower()).strip("-_")
    slug = re.sub(r"-{2,}", "-", slug)[:60].strip("-_")
    if not _SLUG_OK.match(slug):
        raise ExportError(f"{kind} {name!r} is not usable; use letters, numbers, '-' or '_' (max 60)")
    return slug


def secret_env_name(header: str) -> str:
    return "PERF_HEADER_" + re.sub(r"[^A-Z0-9]+", "_", header.upper()).strip("_")


def is_secret_header(header: str, value: str) -> bool:
    """Static values of auth-like headers are secrets. Values built from ${vars}
    (correlated at run time, e.g. 'Bearer ${token}') contain nothing secret."""
    if not isinstance(value, str) or _PLACEHOLDER.search(value):
        return False
    return bool(_SECRET_HINT.search(header))


# ------------------------------------------------------------------------ rendering


def hidden_value_names(model: LoadModel) -> list[str]:
    """PERF_FILL_* names the exported script reads (F6): ${env:} header values, the bot protection
    bypass header, sign-in fields and TOTP seeds, browser sign-in steps, and the env columns of
    rows made on the runner (F5), which the script adds to every row. Secret references (F8) in
    headers, bodies and the OAuth client secret come in through header_env_names, so CI maps a
    store secret NAME as PERF_FILL_NAME. Browser journeys are not exported."""
    from perfagent.contracts.load_model import BrowserCaptureAuth, header_env_names

    names = set(header_env_names(model))
    if isinstance(model.auth, BrowserCaptureAuth):
        names |= model.auth.env_names()
    spec = model.data_file.generator if model.data_file else None
    if isinstance(spec, dict):
        names |= {
            str(column["env"])
            for column in spec.get("columns") or []
            if isinstance(column, dict) and column.get("kind") == "env" and column.get("env")
        }
    return sorted(names)


# Field names in bodies and query strings whose literal values are secrets. Narrower than the
# header hint: "key" or "auth" alone would flag sort_key or author.
_SECRET_FIELD = re.compile(
    r"pass(word|wd|code)?$|^pwd$|secret|token|api[_-]?key|access[_-]?key|private[_-]?key|credential|"
    r"^otp$|totp|signature|session[_-]?id",
    re.I,
)
_RAW_FIELD = re.compile(r"(?:^|[&\s{,\"'])([A-Za-z_][\w.-]{0,40})\"?\s*[=:]\s*\"?([^&\s\",}]+)")


def _literal(value) -> bool:
    return (
        isinstance(value, (str, int, float))
        and not isinstance(value, bool)
        and str(value).strip() != ""
        and not (isinstance(value, str) and _PLACEHOLDER.search(value))
    )


def _secret_fields(value, prefix: str = "") -> list[str]:
    """Names of secret-looking fields holding a literal value, anywhere in a JSON body."""
    found = []
    if isinstance(value, dict):
        for key, item in value.items():
            name = f"{prefix}{key}"
            if isinstance(item, (dict, list)):
                found += _secret_fields(item, name + ".")
            elif _SECRET_FIELD.search(str(key)) and _literal(item):
                found.append(name)
    elif isinstance(value, list):
        for item in value:
            found += _secret_fields(item, prefix)
    return found


def literal_secret_warnings(model: LoadModel) -> list[str]:
    """Steps that send a literal password, token or key in their body or query (G-8).

    Headers are moved to CI secrets; bodies and queries are written as they are, so the export
    names the fields (never their values) and how to keep them out of Git."""
    warnings = []
    for scenario in model.scenarios:
        for step in scenario.steps:
            fields = [f"query parameter '{key}'" for key, value in (step.query_params or {}).items()
                      if _SECRET_FIELD.search(str(key)) and _literal(value)]  # fmt: skip
            if step.body_format == "raw" and step.raw_body:
                fields += [
                    f"body field '{m.group(1)}'"
                    for m in _RAW_FIELD.finditer(step.raw_body)
                    if _SECRET_FIELD.search(m.group(1)) and _literal(m.group(2))
                ]
            else:
                fields += [f"body field '{name}'" for name in _secret_fields(step.body)]
            if fields:
                warnings.append(
                    f"Step '{step.name}' sends a literal value in {', '.join(dict.fromkeys(fields))}, "
                    "and it is written to Git as it is. Read it from a data file column instead "
                    "(made test data can fill a column from a CI secret)."
                )
    return warnings


def render_export_script(model: LoadModel) -> tuple[str, dict[str, str], LoadModel]:
    """Render the k6 script with secret header values replaced by __ENV lookups.

    Returns (script, {ENV_NAME: header_name}, sanitized_model_for_plan_json).
    """
    secrets: dict[str, str] = {}
    export_headers: dict[str, str] = {}
    plan_headers: dict[str, str] = {}
    for name, value in (model.headers or {}).items():
        if is_secret_header(name, value):
            env = secret_env_name(name)
            secrets[env] = name
            export_headers[name] = _SENTINEL.format(env)
            plan_headers[name] = f"<from environment variable {env}>"
        else:
            export_headers[name] = value
            plan_headers[name] = value

    # CI runners have no Chrome, so pages and browser journeys stay in PerfAgent (local runs).
    render_model = model.model_copy(
        deep=True,
        update={
            "headers": export_headers,
            "browser": None,
            "thresholds": [rule for rule in model.thresholds if not rule.page and not rule.browser_journey],
        },
    )
    portable_model = model.model_copy(deep=True)
    for si, scenario in enumerate(model.scenarios):
        for index, step in enumerate(scenario.steps):
            for name, value in step.headers.items():
                if is_secret_header(name, value):
                    env = f"{secret_env_name(name)}_S{si + 1}_{index + 1}"
                    secrets[env] = name
                    render_model.scenarios[si].steps[index].headers[name] = _SENTINEL.format(env)
                    portable_model.scenarios[si].steps[index].headers[name] = f"<from environment variable {env}>"
    if (
        model.auth is not None
        and model.auth.kind == "client_credentials"
        and not whole_reference(model.auth.client_secret)
    ):
        # The sign-in helper's client secret never goes into Git either. A ${secret:NAME} client
        # secret (F8) is only a name: the script reads PERF_FILL_NAME, listed with the hidden values.
        env = OAUTH_SECRET_ENV
        secrets[env] = "OAuth client secret"
        portable_model.auth = model.auth.model_copy(update={"client_secret": f"<from environment variable {env}>"})
    for env in hidden_value_names(model):
        secrets[env] = "hidden value"  # the renderer reads it as (__ENV.NAME || '')
    _filename, script = render(render_model, "k6")

    for env in secrets:
        if env == OAUTH_SECRET_ENV or env.startswith("PERF_FILL_"):
            continue  # the renderer emits this reference directly
        quoted = json.dumps(_SENTINEL.format(env))
        if quoted not in script:  # renderer changed shape; never silently ship a literal
            raise ExportError(f"could not wire secret {env} into the script")
        script = script.replace(quoted, f"(__ENV.{env} || '')")

    guard = templates.secret_guard(sorted(secrets))
    anchor = "const errorRate = new Rate('errors');"
    if guard:
        if anchor not in script:
            raise ExportError("unexpected k6 script layout; cannot add secret checks")
        script = script.replace(anchor, anchor + "\n" + guard, 1)

    header = (
        "// Exported by PerfAgent for CI/CD. Regenerate from PerfAgent rather than\n"
        "// editing by hand, so the script stays in step with its approved plan.\n"
    )
    if model.browser:
        header += (
            "// Browser page and journey checks are left out: they need Chrome, so they run\n"
            "// only when PerfAgent runs the test on its own machine.\n"
        )
    script = header + script
    portable_data = model.data_file
    if portable_data is not None:
        portable_data = portable_data.model_copy(update={"data_file_id": None})
    sanitized = portable_model.model_copy(update={"headers": plan_headers, "data_file": portable_data})
    return script, secrets, sanitized


_BASE_URL_ANCHOR = "const BASE_URL = __ENV.BASE_URL || "
_OPTIONS_ANCHOR = "export const options = {"


def frameworkize(script: str) -> str | None:
    """Wire an exported script to lib/config.js (config/<env>.json and PERF_TIER).

    Returns None when the script does not have the expected layout, so the caller
    can fall back to the self-contained script instead of shipping a broken one.
    """
    if script.count(_BASE_URL_ANCHOR) != 1 or _OPTIONS_ANCHOR not in script:
        return None
    script = script.replace(_BASE_URL_ANCHOR, framework_files.SCRIPT_PRELUDE + _BASE_URL_ANCHOR, 1)
    return script.rstrip("\n") + "\n" + framework_files.SCRIPT_EPILOGUE


def render_framework_script(model: LoadModel) -> tuple[str, dict[str, str], LoadModel, bool]:
    """The script written into a framework: the export script plus framework settings.

    Returns (script, secrets, sanitized_model, uses_framework_config).
    """
    script, secrets, sanitized = render_export_script(model)
    wired = frameworkize(script)
    return (wired, secrets, sanitized, True) if wired is not None else (script, secrets, sanitized, False)


def export_script_variants(model: LoadModel) -> list[str]:
    """Every loadtest.js PerfAgent may have committed for this plan: the current
    framework script and the self-contained one written by earlier exports."""
    script, _secrets, _sanitized = render_export_script(model)
    wired = frameworkize(script)
    return [script] if wired is None else [wired, script]


# ------------------------------------------------------------------------- building


def _write(
    root: Path, rel: str, content: str, result: ExportResult, *, overwrite: bool = True, executable: bool = False
) -> bool:
    path = root / rel
    if path.exists() and not overwrite:
        return False
    changed = not path.is_file() or path.read_bytes() != content.encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")
    if executable:
        path.chmod(path.stat().st_mode | 0o111)
    result.files.append(rel)
    return changed


def _read_env_base_url(env_file: Path) -> str | None:
    if not env_file.is_file():
        return None
    for line in env_file.read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("BASE_URL="):
            return line.split("=", 1)[1].strip()
    return None


def _all_tests(fw_dir: Path) -> dict[str, dict]:
    """Read test.json of every test already in the framework (from earlier exports)."""
    tests: dict[str, dict] = {}
    tdir = fw_dir / "tests"
    if tdir.is_dir():
        for meta in sorted(tdir.glob("*/test.json")):
            try:
                tests[meta.parent.name] = json.loads(meta.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                tests[meta.parent.name] = {}
    return tests


def _script_file(body: str) -> str:
    return "# Managed by PerfAgent - regenerated on every export.\n" + body


def build_framework(
    repo_root: Path,
    *,
    framework_name: str,
    test_name: str,
    model: LoadModel,
    plan_id: str,
    script_id: str,
    data_file: tuple[str, str] | None = None,  # (filename, content)
    include_data: bool = False,
    ci: list[str] | tuple[str, ...] = ALL_CI,
    load_regions: list[dict] | None = None,
    store_values: Iterable[str] = (),
) -> ExportResult:
    """Write (or update) the framework under repo_root and return what was written.

    ``store_values`` are the decrypted secret store values of the plan's environment (F8), held in
    memory only: the export is aborted if any of them would be written to a file. The caller reads
    them from the store; this module never does."""
    fw = slugify(framework_name, "framework name")
    test = slugify(test_name, "test name")
    ci_set = {c.lower() for c in ci}
    unknown = ci_set - set(ALL_CI)
    if unknown:
        raise ExportError(f"unknown CI option(s): {', '.join(sorted(unknown))}")

    try:
        regions = parse_regions(load_regions)
        require_runners(regions, ci_set & {"github", "azure"})
    except ValueError as error:
        raise ExportError(f"load regions: {error}") from error

    result = ExportResult(framework=fw, test=test)
    result.warnings.extend(region_warnings(regions, ci_set, model.load_profile.peak_users))
    result.warnings.extend(literal_secret_warnings(model))
    bypass = model.access.bypass_header if model.access else None
    if bypass:
        result.warnings.append(f"Bot protection: every request sends {bypass.name}. Set {bypass.env} as a CI secret.")
    elif regions:
        from perfagent.runner.load_addresses import CI_NOTE

        result.warnings.append("If the site has bot protection: " + CI_NOTE)
    fw_dir = repo_root / fw
    _check_folder_is_ours(repo_root, fw)
    fw_rel = fw + "/"
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    script, secrets, sanitized, framework_config = render_framework_script(model)
    if not framework_config:
        result.warnings.append(
            "This script could not be connected to config/ and tiers, so it always runs the "
            "approved plan's load. Regenerate it in PerfAgent and export again."
        )
    if not sanitized.test_name.strip():
        sanitized.test_name = test
    result.required_secrets = sorted(secrets)

    # ---- the test itself -------------------------------------------------------
    tdir = f"{fw_rel}tests/{test}/"
    tests = _all_tests(fw_dir)
    prior_test = tests.get(test, {})
    script_changed = _write(repo_root, tdir + "loadtest.js", script, result)
    # .proto files carried in the script sit beside it, so CI runs it as PerfAgent does.
    carried = side_files(script)
    for name, text in carried.items():
        script_changed = _write(repo_root, tdir + name, text, result) or script_changed
    test_dir = repo_root / tdir
    for stale in sorted(test_dir.glob("perfagent-*.proto")) if test_dir.is_dir() else []:
        if stale.name not in carried:
            stale.unlink()
            result.files.append(tdir + stale.name)
            script_changed = True
    plan_changed = _write(repo_root, tdir + "plan.json", sanitized.model_dump_json(indent=2) + "\n", result)
    data_changed = False

    data_meta = None
    if model.data_file:
        fname = model.data_file.filename
        if "/" in fname or "\\" in fname or fname.startswith("."):
            raise ExportError(f"unsafe data file name {fname!r}")
        spec = model.data_file.generator
        committed = bool(include_data and data_file) and spec is None
        data_meta = {"filename": fname, "rows": model.data_file.row_count, "committed": committed}
        if spec is not None:
            # F5: commit the spec, not the rows; scripts/make_data.py makes them on the runner.
            data_meta["generated"] = "data.spec.json"
            data_changed = _write(repo_root, tdir + "data.spec.json", json.dumps(spec, indent=2) + "\n", result)
            _write(repo_root, tdir + ".gitignore", f"# made on the runner from data.spec.json\n{fname}\n", result)
            needed = [c["env"] for c in spec["columns"] if c["kind"] == "env"]
            result.warnings.append(
                f"Test data '{fname}' is made on the runner from data.spec.json ({spec['rows']:,} rows)."
                + (f" Set {', '.join(needed)} as CI secrets." if needed else "")
            )
        elif committed:
            data_changed = _write(repo_root, tdir + fname, data_file[1], result)  # type: ignore[index]
            result.warnings.append(
                f"Test data '{fname}' was committed to Git. Make sure it holds no real customer data."
            )
        else:
            _write(repo_root, tdir + ".gitignore", f"# test data is supplied by CI, never committed\n{fname}\n", result)
            result.warnings.append(f"Test data '{fname}' was NOT committed. CI must place it in {tdir} before the run.")

    capture_changed = _write_browser_sign_in(repo_root, tdir, model, result, ci_set)

    test_meta = {
        "test": test,
        "plan_id": plan_id,
        "script_id": script_id,
        "exported_at": now,
        "target_base_url": model.target_base_url,
        "profile": model.load_profile.type.value,
        "peak_users": model.load_profile.peak_users,
        "duration_seconds": model.load_profile.total_seconds,
        "thresholds": [t.model_dump() for t in model.thresholds],
        "required_secrets": result.required_secrets,
        "data_file": data_meta,
    }
    unchanged_test = (
        not (script_changed or plan_changed or data_changed or capture_changed)
        and {**prior_test, "exported_at": now} == test_meta
    )
    test_meta["exported_at"] = (prior_test.get("exported_at") or now) if unchanged_test else now
    _write(repo_root, tdir + "test.json", json.dumps(test_meta, indent=2) + "\n", result)

    # ---- framework-wide files ----------------------------------------------------
    tests[test] = test_meta
    all_secrets = sorted({s for t in tests.values() for s in t.get("required_secrets", [])})

    environment = slugify(model.environment or "dev", "environment")
    for name in dict.fromkeys(("dev", environment)):
        relative_path = f"environments/{name}.env"
        existing = _read_env_base_url(fw_dir / relative_path)
        if existing and existing.rstrip("/") != model.target_base_url.rstrip("/"):
            result.warnings.append(
                f"{relative_path} sets BASE_URL={existing}, but this test targets "
                f"{model.target_base_url}. The env file wins when the tests run."
            )
        _write(
            repo_root, fw_rel + relative_path, templates.env_file(name, model.target_base_url), result, overwrite=False
        )
        _write(repo_root, f"{fw_rel}config/{name}.json", framework_files.config_file(name), result, overwrite=False)

    manifest = {
        "framework": fw,
        "generator": "PerfAgent",
        "tool": "k6",
        "k6_version": K6_VERSION,
        "layout": 2,
        "tiers": ["smoke", "load"],
        "updated_at": now,
        "tests": {
            name: {k: meta.get(k) for k in ("plan_id", "script_id", "exported_at", "target_base_url")}
            for name, meta in sorted(tests.items())
        },
    }
    if regions:
        manifest["regions"] = [region.name for region in regions]
    manifest_path = fw_dir / "perfagent.json"
    prior_manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else {}
    if unchanged_test and {**prior_manifest, "updated_at": now} == manifest:
        manifest["updated_at"] = prior_manifest.get("updated_at") or now
    _write(repo_root, f"{fw_rel}perfagent.json", json.dumps(manifest, indent=2) + "\n", result)

    readme_path = fw_dir / "README.md"
    readme_ours = not readme_path.exists() or (
        readme_path.is_file()
        and not readme_path.is_symlink()
        and templates.README_MARKER in readme_path.read_text(encoding="utf-8", errors="ignore")[:500]
    )
    if readme_ours:
        _write(
            repo_root, f"{fw_rel}README.md", templates.readme(fw, sorted(tests), all_secrets, sorted(ci_set)), result
        )
    else:
        result.warnings.append(
            'README.md was left as it is because it has no "Managed by PerfAgent" line. '
            "Delete it and export again to get the guide to config/, lib/ and the smoke and load tiers."
        )
    for rel, content in framework_files.LIB_FILES.items():
        _write(repo_root, fw_rel + rel, content, result)
    _write(repo_root, f"{fw_rel}.gitignore", templates.GITIGNORE, result, overwrite=False)
    _write(repo_root, f"{fw_rel}results/.gitkeep", "", result, overwrite=False)
    collector = Path(__file__).with_name("collect_k6.py").read_text(encoding="utf-8")
    _write(repo_root, f"{fw_rel}scripts/collect_k6.py", collector, result)
    maker = Path(__file__).parent.parent.joinpath("data", "generate.py").read_text(encoding="utf-8")
    _write(repo_root, f"{fw_rel}scripts/make_data.py", maker, result)
    signer = Path(__file__).with_name("browser_sign_in.py").read_text(encoding="utf-8")
    _write(repo_root, f"{fw_rel}scripts/browser_sign_in.py", signer, result)
    merger = Path(__file__).with_name("merge_k6.py").read_text(encoding="utf-8")
    _write(repo_root, f"{fw_rel}scripts/merge_k6.py", merger, result)
    _write(repo_root, f"{fw_rel}scripts/run-tests.sh", templates.RUN_SH, result, executable=True)
    _write(repo_root, f"{fw_rel}scripts/run-tests.ps1", templates.RUN_PS1, result)
    _write(repo_root, f"{fw_rel}scripts/validate-tests.sh", templates.VALIDATE_SH, result, executable=True)
    _write(repo_root, f"{fw_rel}scripts/workload_identity.py", _script_file(templates.WORKLOAD_PY), result)
    _write(repo_root, f"{fw_rel}scripts/release_gate.py", _script_file(templates.RELEASE_GATE_PY), result)

    k6_tar, k6_sha = _ARCHIVES[("linux", "amd64")]
    k6_win_zip, k6_win_sha = _ARCHIVES[("windows", "amd64")]
    ctx = {
        "fw": fw,
        "secrets": all_secrets,
        "k6_version": K6_VERSION,
        "k6_tar": k6_tar,
        "k6_sha": k6_sha,
        "k6_win_zip": k6_win_zip,
        "k6_win_sha": k6_win_sha,
    }
    if regions:
        ctx["regions"] = regions
        ctx["region_parts"], ctx["segment_sequence"] = region_parts(regions)
    if "github" in ci_set:
        _write(repo_root, f".github/workflows/perf-{fw}.yml", templates.github(ctx), result)
    if "jenkins" in ci_set:
        _write(repo_root, f"{fw_rel}ci/Jenkinsfile", templates.jenkins(ctx), result)
    if "azure" in ci_set:
        _write(repo_root, f"{fw_rel}ci/azure-pipelines.yml", templates.azure(ctx), result)
    if "gitlab" in ci_set:
        _write(repo_root, f"{fw_rel}ci/gitlab-ci.yml", templates.gitlab(ctx), result)

    # ---- last line of defence: nothing secret may be in any written file ---------
    forbidden = [v for n, v in (model.headers or {}).items() if is_secret_header(n, v) and len(v) >= 6]
    if data_file and not (include_data and data_file):
        forbidden += [ln.strip() for ln in data_file[1].splitlines()[1:] if len(ln.strip()) >= 8][:500]
    # Hidden values (bypass header, passwords, TOTP seeds) set where PerfAgent runs never ship either.
    forbidden += [v for name in hidden_value_names(model) if len(v := os.environ.get(name, "")) >= 6]
    # Secret store values (F8) never ship either; references to them are only names.
    forbidden += [v for v in store_values if isinstance(v, str) and len(v) >= 6]
    scan_for_leaks(repo_root, result.files, forbidden)
    return result


def _write_browser_sign_in(
    repo_root: Path, tdir: str, model: LoadModel, result: ExportResult, ci_set: set[str]
) -> bool:
    """Browser sign-in (F6): the capture script run before the load, or remove a stale one."""
    from perfagent.contracts.load_model import BrowserCaptureAuth
    from perfagent.runner.browser_capture import accounts_to_sign_in, capture_script

    auth = model.auth
    path = repo_root / tdir / "perfagent-capture.js"
    if not isinstance(auth, BrowserCaptureAuth):
        if path.is_file():
            path.unlink()
            return True
        return False
    if auth.columns() and model.data_file and model.data_file.source_format not in ("csv", "tsv"):
        raise ExportError("browser sign-in reads its accounts from a CSV or TSV data file in CI")
    rows = model.data_file.row_count if model.data_file else 0
    count = accounts_to_sign_in(auth, [{}] * rows)
    changed = _write(
        repo_root, tdir + "perfagent-capture.js", capture_script(model, auth, count, from_data_file=True), result
    )
    ignore = repo_root / tdir / ".gitignore"
    lines = ignore.read_text(encoding="utf-8").splitlines() if ignore.is_file() else []
    if "perfagent-sessions.json" not in lines:
        lines.append("perfagent-sessions.json")
        _write(repo_root, tdir + ".gitignore", "\n".join(lines) + "\n", result)
    note = (
        f"Browser sign-in: before the load, scripts/browser_sign_in.py signs {count} "
        f"{'account' if count == 1 else 'accounts'} in through Chrome on the runner."
    )
    if "gitlab" in ci_set:
        note += (
            " On GitLab use the grafana/k6:latest-with-browser image in ci/gitlab-ci.yml (the job adds python3 itself)."
        )
    result.warnings.append(note)
    return changed


def _check_folder_is_ours(repo_root: Path, fw: str) -> None:
    """Refuse to write into an existing folder (or workflow file) PerfAgent didn't create,
    so existing scripts in a client's repository can never be overwritten."""
    fw_dir = repo_root / fw
    if fw_dir.is_symlink() or (fw_dir.exists() and not fw_dir.is_dir()):
        raise ExportError(f"'{fw}' already exists in the repository and is not a folder; choose another framework name")
    if fw_dir.is_dir() and any(fw_dir.iterdir()):
        manifest = fw_dir / "perfagent.json"
        ours = False
        if manifest.is_file() and not manifest.is_symlink():
            try:
                ours = json.loads(manifest.read_text(encoding="utf-8")).get("generator") == "PerfAgent"
            except (OSError, json.JSONDecodeError):
                ours = False
        if not ours:
            raise ExportError(
                f"the folder '{fw}' already exists in the repository and was not created by "
                "PerfAgent; choose another framework name so existing files aren't overwritten"
            )
    wf = repo_root / ".github" / "workflows" / f"perf-{fw}.yml"
    if wf.exists():
        head = wf.read_text(encoding="utf-8", errors="ignore")[:200] if wf.is_file() else ""
        if "Managed by PerfAgent" not in head:
            raise ExportError(
                f".github/workflows/perf-{fw}.yml already exists and was not created by PerfAgent; "
                "choose another framework name"
            )


def scan_for_leaks(repo_root: Path, files: list[str], forbidden: list[str]) -> None:
    for rel in files:
        if not (repo_root / rel).is_file():
            continue  # removed by this export (a stale .proto file)
        text = (repo_root / rel).read_text(encoding="utf-8", errors="ignore")
        for value in forbidden:
            if value and value in text:
                raise ExportError(f"export aborted: a secret or data value would be written to {rel}")
