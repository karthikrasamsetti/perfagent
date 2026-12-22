# Area G: script generation, exports, Git/CI framework export, imports

Tester: QA agent G. App under test: http://127.0.0.1:8091 (local mode, throw-away SQLite DB, no AI keys). Load went only to the practice shop on port 8010 (2 to 3 VUs, 12 to 15 s per run). Test items are named `QA-G ...` in projects `QA-G Exports` (f9a8ba04...) and `QA-G Regions` (8740413b...).

Paths below are relative to the evidence folder
`/private/tmp/claude-501/-Users-karthikrasamsetti-Desktop-projects-perfagent/3672a227-be66-4a21-b1ba-09da42207b08/scratchpad/qa/area-g/`
(`bin/` holds the test scripts, `gen/` the generated scripts and k6 run logs, `zips/` the extracted framework exports, `fixtures/` the import inputs and responses, `bare/repo.git` the local Git remote).

## 1. Summary

- 14 plans built through the API, covering: plain GET/POST, captures and checks, an uploaded data file read each row once, made rows (F5 generator, including an env column), sign-in with TOTP (data-column seed and env seed), browser sign-in (browser_capture), a bot bypass header, browser pages and journeys, ramp stages, constant arrival rate, ramping arrival rate, shared iterations, and regions with machines.
- **k6:** every generated script passes `k6 inspect` (scripts that need a data file fail only because the CSV is not next to them). Six ran against the practice shop with 100% checks passing. Thresholds, step and tag scopes and the bypass header are correct, and no secret appears in any script.
- **Framework export:** 12 zips. All YAML parses, every `.py` compiles with `-I`, every `.sh` passes `bash -n`, and the leak scan is clean for header, bypass and sign-in secrets. `run-tests.sh` passed against the practice shop for 4 tests, and so did the 2-machine split plus `merge_k6.py` and a region segment run. Git push, re-push (no change) and scan/import were tested against a local bare repo through the publisher code, because the server refuses `file://` (GIT_ALLOW_LOCAL is off).
- **Imports:** 24 endpoint-import cases and 24 result-import cases ran. k6, JMeter (CSV and XML), Gatling and Locust results all import, and most malformed files get a clear 4xx. **5 malformed HAR/OpenAPI shapes return HTTP 500.**

**Counts:** about 120 checks run. 14 reproduced bugs: **High 4, Medium 7, Low 3**.

| Sev | ID | Title |
|---|---|---|
| High | G-1 | A sign-in plan with the default `rate_per_second` cannot be exported (409 "plan changed") |
| High | G-2 | Env columns of made rows are never passed into CI and are not listed as required secrets |
| High | G-3 | JMeter/Gatling exports turn `status < 400` checks into `status == 400`, so every success fails |
| High | G-4 | GitLab job image has no python3, so tests with made rows (or browser sign-in) always fail on GitLab |
| Medium | G-5 | HAR/OpenAPI import returns HTTP 500 on wrong-typed fields (5 shapes) |
| Medium | G-6 | Generated JMX puts the target port in a stray element; samplers have no port |
| Medium | G-7 | Locust export drops the bot bypass header without a word; step/journey rules become global rules |
| Medium | G-8 | Literal secrets in request bodies and query parameters are exported to Git with no warning |
| Medium | G-9 | Git import keeps step-level secret placeholders as literal header values |
| Medium | G-10 | Made rows' `{run}` tag is always "local" on Jenkins and GitLab, so every run reuses the same unique values |
| Medium | G-11 | Re-importing PerfAgent's own k6 script turns `${randomInt(1,16)}` into the path `/products/${floor}1`, and the fidelity report still says "preserved" |
| Low | G-12 | A single machine's result artifact from a multi-machine run is refused as "Invalid k6 JSON summary." |
| Low | G-13 | Git scan/import lists only header secrets; bypass and sign-in secrets show as none |
| Low | G-14 | The zip download returns no export warnings (bypass, data, regions, hosted-label notes) |

## 2. Feature table

| Feature | What tested | Result | Evidence |
|---|---|---|---|
| Plan via API without AI | POST /api/plan (rules draft) then generate with an edited load_model | Pass | bin/build.py |
| k6: plain, captures, checks, tags, thresholds | inspect plus a 12 s run on the shop; step-scoped and tag-scoped thresholds | Pass | gen/plain.k6.js, gen/plain.run.log |
| k6: data file each row once | users.csv with unique mode, login capture, Bearer header; abort-on-exhaustion code present | Pass | gen/data_unique.run.log |
| k6: made rows | spec in data.spec.json; make_data on the runner; run-tests passed | Pass (CI wiring: see G-2, G-4, G-10) | zips/made_rows, zips/made-run.log |
| k6: sign-in + TOTP | generate OK; export fails with the default rate (G-1); export works with rate 2.5; seed read from a column; password listed as a required secret | Partial | bin/signin2.py, zips/signin_float_* |
| k6: TOTP end to end | Not possible: the running shop (started Thursday) has no /auth/mfa or MFA users (404) | Not tested | - |
| k6: browser_capture | generate and export; capture script, browser_sign_in.py ran with `-I` and failed cleanly; no password in its output | Pass | zips/browser_capture |
| k6: bypass header | `__ENV.PERF_FILL_BOT_BYPASS`, required secret, workflow env mapping | Pass | gen/bypass.k6.js, zips/bypass |
| k6: browser pages/journeys | generate OK; CI export leaves browser checks out (stated in the script header) | Pass | zips/browser |
| k6: constant rate, rate stages, shared iterations | run on the shop, executors correct | Pass | gen/*.run.log |
| k6: `--vus 1 --iterations 1` | Fails: no default export (named exec functions) | Note (section 4) | gen/plain.run.log (first attempt in out/) |
| JMeter export | xmllint well-formed; non-k6 features refused with clear messages; status op and port wrong | Partial (G-3, G-6) | gen/*.jmx |
| Gatling export | static check (no scalac); status op and json exists mistranslated | Partial (G-3) | gen/*.scala |
| Locust export | py_compile OK (locust not installed); bypass dropped, rule scope lost | Partial (G-7) | gen/*.locust.py |
| Unsupported features refused | sign-in/browser sign-in and arrival-rate/iterations on JMeter/Gatling/Locust: clear 400 | Pass | bin/build.py output |
| Framework zip file tree | workflow, Jenkinsfile, Azure, GitLab, README, config, env, scripts, tests | Pass | zips/index.json |
| GitHub workflow / Azure YAML | yaml.safe_load on all; regions matrix and segments correct (2:1 weight, 3 machines) | Pass | zips/regions |
| Required secrets | header/bypass/sign-in correct; made-rows env column missing | Partial (G-2) | zips/envcol |
| run-tests.sh | plain, made-rows, envcol, regions segment against the shop | Pass | zips/*-run.log, zips/regions/seg3.log |
| Multi-machine split + merge | 2 parts plus merge_k6.py: 30+21 = 51 requests, VUs summed | Pass | zips/plain/qa-g-fw/parts, merged |
| make_data.py / browser_sign_in.py with standard library only | `python3 -I` runs both | Pass | - |
| .gitignore / leak scan | results, .env, sessions and data ignored; no Practice-123/TOTP seed in any export unless include_data | Pass (G-8 for body/query literals) | - |
| Git push (local bare repo, through the publisher) | 3 commits, unchanged re-push, scan, import round trip | Pass (G-9, G-13) | bin/gitpub.py |
| Git URL validation | file://, ext::, -oProxyCommand, --upload-pack, creds in URL all refused | Pass | - |
| Name slugs | `../evil` and `.github` sanitised; unicode refused with a clear message; unknown CI refused | Pass | - |
| Endpoint import: OpenAPI (incl. 6000 operations, yaml, swagger2, recursive $ref), Postman, HAR, curl, JMX | 200 with endpoints; curl secret headers masked in `secret_headers_shown` | Pass | fixtures/imports-log.json |
| Endpoint import: malformed | most give 4xx; 5 shapes give 500 | Fail (G-5) | server.log tracebacks |
| k6 upload / validate / extract-plan | upload, validate OK and bad, extract pasted and saved, accept, generate, export | Pass (G-8, G-11) | bin/k6imp.py |
| Result import: k6 handleSummary, merged multi-machine, JMeter CSV/XML, Gatling, Locust | 200; report numbers match the input (300 req and 10% errors; Gatling 14.5%) | Pass | fixtures/result-imports.json |
| Result import: malformed / NaN / DTD / binary / empty | clear 422 | Pass | same |
| Result import: one machine's artifact from a split run | 422 generic | Fail (G-12) | - |
| ci-results onto a plan | merged k6 and JMeter CSV attach; bad plan gives 404 | Pass | - |
| Plan from result | Locust 200 (2 requests); JMeter/Gatling/k6 names are not paths, so a clear 422 | Pass (limitation) | - |

## 3. Bugs

### G-1 (High): a sign-in plan with the default `rate_per_second` cannot be exported to Git or zip
- **Steps:** create a plan with `auth: {kind: sign_in, url: /auth/login, fields:{...}}` and leave `rate_per_second` unset (the default). Generate k6, then POST `/api/scripts/{id}/export/zip` (or `/export/git`).
- **Expected:** the framework zip.
- **Actual:** `409 the plan changed after this script was generated; generate again, then export`, straight after generating. Generating again does not help. Plans signin_totp and signin_env_totp both failed this way.
- **Evidence:** bin/diffsig.py diff: script `const PERFAGENT_SIGN_IN_RATE = 5;` vs re-render `= 5.0;`. In Python, `SignInAuth(...).rate_per_second` is `5` (int default), and after a JSON round trip it is `5.0`.
- **Cause:** `contracts/load_model.py:1398` `rate_per_second: float = Field(default=5, ...)`. The int default is not coerced. `generator/k6_signin.py:168` prints it raw, so the script made at generate time differs from the one rendered from the frozen snapshot (`api/export_routes.py:100`). The same comparison in `runner/k6_runner.py:206` would also refuse managed runs. Workaround: set a non-integer rate.

### G-2 (High): env columns of made rows never reach CI and are not listed as required secrets
- **Steps:** made-rows spec with a column `{kind: env, env: PERF_FILL_SHOP_PW}` used as the login password. Generate, then export the zip with all CI systems.
- **Expected:** `PERF_FILL_SHOP_PW` listed in required_secrets / X-Required-Secrets, in README "Needs", and mapped from secrets into the job env in the GitHub workflow, Azure, Jenkins and GitLab files.
- **Actual:** X-Required-Secrets is empty, and the name appears only in loadtest.js, plan.json and data.spec.json. On GitHub/Azure a repository secret is never exposed to the job, so the column is always empty in CI. `run-tests.sh` without the variable: 0% checks, FAIL. With it set locally: PASS.
- **Evidence:** bin/envcol.py, zips/envcol, zips/envcol-with.log, zips/envcol-without.log. The export warning "Set PERF_FILL_QA_PW as CI secrets" exists, but the zip does not return it (G-14), and following it would not help because the YAML does not map the secret.
- **Cause:** `gitexport/framework.py:112-121` `hidden_value_names` deliberately leaves out generated-data env columns, and `framework.py:328` sets `required_secrets` from header secrets only.

### G-3 (High): JMeter and Gatling exports turn `status < 400` checks into `status == 400`
- **Steps:** a step with assertion `{kind: status, op: lt, value: "400"}`. The rules drafter adds this by default to POST steps. Generate jmeter or gatling.
- **Expected:** a "less than 400" check, or the check skipped and listed as a gap.
- **Actual:** JMeter `ResponseAssertion` "status 400" (test_type 8, equals). Gatling `status.is(400)`. Every successful response fails its check. Gatling also maps `json_path exists items` to `jsonPath("$.items").is("")`, which fails whenever the field has a value.
- **Evidence:** gen/data_unique.jmeter.jmx lines 123-126 and 163-166; gen/data_unique.gatling.scala ("random product", "add item", "list products").
- **Cause:** `generator/gatling_renderer.py:89-95` and `generator/jmeter_renderer.py:125-136` ignore `a.op`.

### G-4 (High): the GitLab job image has no python3, so made rows and browser sign-in always fail there
- **Steps:** export a made-rows test with GitLab CI. The job uses `image: grafana/k6:1.3.0`. Run `sh scripts/run-tests.sh made-rows dev` in that image (`docker run --network none grafana/k6:1.3.0`, image already local).
- **Expected:** rows made and the test runs.
- **Actual:** `python3: not found`, `ERROR made-rows - could not make the test data rows`, exit 1. browser_sign_in.py (its docstring suggests `grafana/k6:latest-with-browser`) needs python3 the same way.
- **Evidence:** the docker command output (recorded in this session). zips/made_rows/qa-g-fw/ci/gitlab-ci.yml line 9.
- **Cause:** the GitLab template in `gitexport/templates.py`, together with `run-tests.sh` calling `python3 scripts/make_data.py` (the run-tests template in `gitexport/templates.py`).

### G-5 (Medium): endpoint import returns HTTP 500 on wrong-typed HAR/OpenAPI fields
- **Steps:** POST `/api/import-endpoints` with:
  - `{"log":[1]}` (.har)
  - `{"log":{"entries":[{"request":"x"}]}}`
  - an entry with `"url":5`
  - an entry with `"response":"x"`
  - OpenAPI with `"responses":[1]`
- **Expected:** 400 with a message.
- **Actual:** 500 Internal Server Error.
- **Evidence:** server.log tracebacks, each an `AttributeError`.
- **Cause:** `importers/endpoints.py:660` (log not a dict), `:603` `_har_host`, `:593` `_har_static`, `:674` (url int → `.decode`), and `:303` `_success_is_json` (responses list). Related lower-impact cases: `"method":5` gives method "5", and an OpenAPI path without `/` gives path "a". Both are accepted at 200 and fail later in planning.

### G-6 (Medium): generated JMX puts the target port in a stray element, and samplers have no port
- **Steps:** generate jmeter for target `http://127.0.0.1:8010`.
- **Expected:** port 8010 on each sampler or in HTTP Request Defaults.
- **Actual:** `<stringProp name="HTTPSampler.port">8010</stringProp>` sits directly in the TestPlan's `<hashTree>` (gen/plain.jmeter.jmx:26), which is not a valid test element there. The samplers carry only domain and protocol, so JMeter would use port 80 (or fail to load the stray element). PerfAgent's own JMX importer reads the file back as base_url `http://127.0.0.1` with the port lost (fixtures/resp-plan.jmx.json).
- **Cause:** `generator/jmeter_renderer.py:150` and `:189`.

### G-7 (Medium): Locust export drops the bot bypass header and loses rule scope
- **Steps:** a plan with `access.bypass_header {name: X-QA-Load, env: PERF_FILL_BOT_BYPASS}` and thresholds that include `p95<900 step "view product"` and `p99<1500 tag catalog`. Generate locust.
- **Expected:** the bypass header sent, or a refusal or listed gap. Step-scoped rules kept per step or skipped with a gap.
- **Actual:** `HEADERS = {}` (gen/bypass.locust.py:44), with nothing in known gaps, so every Locust request would be challenged by the bot protection. `THRESHOLDS = [... ['p95_ms','<',900.0]]`: the step-only rule becomes a global p95 rule, and the tag rule is silently dropped. JMeter and Gatling also drop the bypass header (covered only loosely by the "plan headers are not added" gap).
- **Cause:** `generator/locust_renderer.py:176` keeps `(metric, op, value)` and discards `step` and `journey`. The bypass header is never added to HEADERS. `generator/catalog.py` has no gap entry for it.

### G-8 (Medium): literal secrets in request bodies and query parameters are exported to Git with no warning
- **Steps:**
  - (a) Upload a hand k6 script that logs in with `{password:'Practice-123'}`, extract the plan, accept, generate, export. The export route claims uploaded scripts are blocked because "PerfAgent can't reliably separate secrets", but after the plan step the same secret goes through.
  - (b) A step with `query_params {api_key: QUERYSECRET555}`.
- **Expected:** a finding or warning, or an env placeholder as is done for headers.
- **Actual:** `Practice-123` and `QUERYSECRET555` are written to tests/*/loadtest.js and plan.json in the zip. No finding, no warning, and required secrets are empty. Headers (global and per step) are correctly moved to `PERF_HEADER_*`.
- **Evidence:** zips/from_upload, zips/step_secret.
- **Cause:** `gitexport/framework.py:62,106` and `render_export_script` (`:124`) look only at header names.

### G-9 (Medium): Git import keeps step-level secret placeholders as literal header values
- **Steps:** export a test with a step header `Authorization: Bearer ...`. It becomes `PERF_HEADER_AUTHORIZATION_S1_1`, and plan.json holds `"<from environment variable PERF_HEADER_AUTHORIZATION_S1_1>"`. Import it with `import_test(..., secrets={'PERF_HEADER_AUTHORIZATION_S1_1': 'Bearer real'})`.
- **Expected:** the step header filled from the secret, or reported missing.
- **Actual:** the step header stays `<from environment variable PERF_HEADER_AUTHORIZATION_S1_1>` (it would be sent literally), and `missing_secrets=[]`. Global headers work.
- **Cause:** `gitexport/importer.py:287-296` handles only `model.headers`.

### G-10 (Medium): made rows' `{run}` tag is always "local" on Jenkins and GitLab
- **Steps:** `python3 -I scripts/make_data.py --test tests/made-rows` with `BUILD_NUMBER=333 BUILD_TAG=...` or `CI_PIPELINE_ID=444`.
- **Expected:** a per-run tag. The docs (plan-f5-test-data.md:40, every-feature-explained.md:344) say "the CI run number, so two runs do not reuse users".
- **Actual:** `sku-0001-local` in both cases. GitHub (`111`) and Azure (`222`) work. On Jenkins and GitLab every run gets identical "unique" values, so signups and orders collide from the second run.
- **Cause:** `data/generate.py` `run_tag` (exported as scripts/make_data.py:125-133) reads only PERFAGENT_RUN_TAG, GITHUB_RUN_ID and BUILD_BUILDID, and the Jenkinsfile and gitlab-ci templates do not set PERFAGENT_RUN_TAG.

### G-11 (Medium): re-importing PerfAgent's own k6 script breaks generator paths, and the fidelity report misses it
- **Steps:** POST `/api/scripts/extract-plan` with gen/plain.k6.js, which has step path `/products/${randomInt(1,16)}`.
- **Expected:** `${randomInt(1,16)}` back, or the request marked changed/unsupported.
- **Actual:** the step path is `/products/${floor}1` (an undefined variable), yet `fidelity_summary.areas.requests` says 3 preserved, 0 changed.
- **Cause:** the k6 script importer (`importers/k6_script.py`) parses the rendered `(Math.floor(...) + 1)` expression as a template variable.

### G-12 (Low): one machine's result from a split run is refused with a generic message
- **Steps:** import `parts/perf-results-qa-g-fw-part-1/plain-summary.json` (made by collect_k6 with PERFAGENT_PARTS=2, or a region part) through `/imported-results` or `/ci-results`.
- **Expected:** imported as a partial result, or a message saying to send the merged `perf-results-<fw>` artifact.
- **Actual:** `422 Invalid k6 JSON summary.` The cause is that `CiEvidence` forbids the `histograms` key. The merged file and single-machine runs import fine.
- **Cause:** `api/projects.py:298` (`CiEvidence` with extra=forbid) and `_invalid_summary` hiding the reason.

### G-13 (Low): Git scan and import ignore bypass and sign-in secrets
- **Steps:** push the bypass test (test.json `required_secrets: ["PERF_FILL_BOT_BYPASS"]`), then `scan_repo` and `import_test`.
- **Actual:** `TestInfo.required_secrets=[]`, and the import reports `missing_secrets=[]` with no warning.
- **Cause:** `gitexport/importer.py:164-166` reads only header placeholders instead of test.json or `header_env_names`.

### G-14 (Low): the zip download returns no export warnings
- **Steps:** export a zip for the bypass, made-rows or regions (hosted label `ubuntu-latest`, plus Jenkins) tests.
- **Expected:** the same warnings the Git push returns ("Set PERF_FILL_BOT_BYPASS as a CI secret", "data made on the runner", "Region us-east uses a GitHub-hosted label", "Jenkins ignores regions").
- **Actual:** only an `X-Required-Secrets` header. The warnings, computed in `ExportResult.warnings`, are dropped.
- **Cause:** `api/export_routes.py:300-317`.

## 4. Issues in generated files (not counted as bugs)

- k6 scripts have no `default` export (one exec function per journey), so the common smoke form `k6 run --vus 1 --iterations 1 loadtest.js` fails with "function 'default' not found". The script header does not mention this. The framework's `smoke` tier is the supported way.
- The CI k6 script leaves out browser checks, but test.json and plan.json still list the `lcp_p75_ms` page rule, so a release gate may show that rule as unavailable.
- When browser sign-in fails because a page returns HTTP 422, browser_sign_in.py still ends with "Check that Chrome is on the runner", which is misleading.
- Gatling POST steps with body `{}` send no body.
- The GitHub workflow pins k6 v1.3.0, while the local machine has k6 v2.4.0. The scripts work on both.
- The regions export correctly warns (Git push only) about the GitHub-hosted `ubuntu-latest` label. The zip does not show this (G-14).
- `include_data=true` commits a data file holding TOTP seeds. The warning says only "make sure it holds no real customer data"; it does not flag seed or password columns.

## 5. Not tested, and why

- **TOTP sign-in end to end against the shop:** the running practice shop is an older build with no `/auth/mfa` and no MFA accounts (404), and servers may not be restarted. Generation, export and secrets were checked statically.
- **Bot protection on the live shop:** turning on `/practice/bot` would change shared state that other QA agents use. Only the header wiring was checked.
- **Git push through the server API:** `GIT_ALLOW_LOCAL` is off and `file://` is refused (400 "repository URL must be https:// or SSH"). Contacting GitHub is not allowed. Push, re-push, scan and import were run through `gitexport.publish` and `importer` against a local bare repo instead. `/api/git/scan` and `/api/git/import` over HTTP were not run.
- **Running JMeter, Gatling, Locust or PowerShell:** none are installed. JMX was checked with xmllint, Locust with py_compile, Gatling by bracket balance and reading, and run-tests.ps1 by reading.
- **Real GitHub Actions / Azure Pipelines runs:** off-limits. The YAML was parsed, and the matrix, segments and secret mappings were inspected.
- **UI (Share/Export dialogs):** API only, in the time available.
