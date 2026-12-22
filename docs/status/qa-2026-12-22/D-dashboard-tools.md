# QA area D: Dashboard, Runs, Compare, Test Library, Activity, Monitoring, Integrations, Import script, Pipeline run, Administration

App under test: http://127.0.0.1:8091 (local mode, throw-away SQLite, no AI keys). Load only to the practice shop on 8010 (2 users, 15 s, 3 runs). External services were never contacted.
Test data (prefix QA-D): projects **QA-D Empty** (`dee8a985…`) and **QA-D Results** (`ef341c7b…`), with imported k6, JMeter, Gatling and Locust results, a CI publisher result, 3 local runs (pass, fail, and a release candidate blocked by its budget), plus the shared **Sample shop**.
Scripts: `scratchpad/qa/area-d/*.cjs`. Screenshots: `scratchpad/qa/shots/d-*.png` (89 files, light and dark for each main screen).

## 1. Summary

- 11 reproduced bugs: **0 critical, 0 high, 5 medium, 6 low**.
- Every page loaded with no console errors and no unexpected 4xx/5xx responses. The only errors came from deliberate 403 (admin, wrong token), 404 (unknown ids) and 422 (validation) checks. Light and dark themes both render cleanly.
- These work well: the release decision card (Ready or Blocked, with correct budget math), the compare numbers, dashboard filters and date validation, publisher tokens (shown once, `no-store`, revoke with confirm, 401 on bad or missing tokens), server-metrics validation and secret handling (sealed, never echoed, safe error text), admin token gating, and the AI settings screen (no keys shown).
- The main problems:
  - The Runs **Needs attention** filter never counts failed runs.
  - The release timeline leaves out every CI or imported result.
  - Opening a test writes a false "Script downloaded" event to Activity.
  - The Azure Pipelines connect error sends the access token back in the response.
  - Imported or CI results, and publisher create and revoke, leave no Activity entry and no notification.

| Severity | Count | IDs |
| --- | --- | --- |
| Critical | 0 | |
| High | 0 | |
| Medium | 5 | D-1, D-2, D-3, D-4, D-5 |
| Low | 6 | D-6, D-7, D-8, D-9, D-10, D-11 |

## 2. Feature table

| Feature | What tested | Result | Evidence |
| --- | --- | --- | --- |
| Dashboard: release decision | Sample (Ready); QA-D after a baseline with p95 ≤ 10 ms → Blocked; budget rows and p95 change 4.1% checked by hand | Pass | d-sample-dashboard-*, d-qad-dashboard-blocked-* |
| Dashboard: KPI strip | Matching runs, pass rate, requests, worst p95 checked against the runs (QA-D 2,834 requests, 4 of 9 passed) | Pass (copy issue U-5) | d-qad-dashboard-* |
| Dashboard: decision by test | All tests listed with Not run, No baseline or Blocked, and the next step | Pass | d-qad-dashboard-dark |
| Dashboard: trend + requirement line | Dashed requirement line and tag drawn, metric picker, Show as table | Pass | d-sample-dashboard-light |
| Dashboard: comparable runs | Slider, 4 small charts, Open selected run | Pass | same |
| Dashboard: release timeline | Sample 1.3–1.5; QA-D local releases | **Fail** (D-4) | release-timeline API |
| Share with client (local) | Opens a dialog explaining hosted-only and pointing to the client report; Esc and × close it | Pass | d-dash-share-local-light |
| Dashboard: filters | Verdict, release, target, from/through, from > through, future date, viewer disables fields | Pass (U-8) | dash2.cjs output |
| Dashboard: audience tabs | 4 tabs, arrow keys, help text changes, table columns change | Partial (U-7) | |
| Dashboard: active runs | Running local run appears under "Runs in progress" | Pass | d-dash-active-run-light |
| Dashboard: empty state | New empty project | Pass (U-6) | d-empty-dashboard-* |
| Runs: list, durations | Local 18.9 s / 19.2 s; imported "—"; release and target | Pass | d-qad-runs-* |
| Runs: In progress | Live run shows "In progress (1)" and "Running" | Pass | d-runs-inprogress-light |
| Runs: Needs attention | Failed local and imported runs | **Fail** (D-1) | runs.cjs, cmp.cjs output |
| Runs: Failed / Inconclusive filters | Verdict select | Pass | |
| Runs: saved filters | Save, survives reload, apply, remove, clear | Pass | d-runs-saved-filter-light |
| Runs: open a run | Row link opens the saved report | Pass | |
| Compare runs | Auto-picks a pair; requests, errors, p95 and throughput diffs checked by hand; mismatch warning; same run twice; unknown id | Pass | d-compare-import-light, d-compare-different-light |
| Compare: swap / link | Swap, Link to this comparison | Partial (D-11) | cmp2.cjs |
| Test Library | List, verdict chips, search (name, target, case, no match, HTML), open in Verify | Pass | d-library-light |
| Test Library: delete | No delete exists in the UI or API (no `DELETE /api/plans/{id}`) | Not available | |
| Activity | Rows link to the right report or test; AI traces, spend and quality tabs | Partial (D-2, D-5, U-10) | act.cjs |
| Activity filters | No filter controls exist | Not available | |
| Monitoring (dashboards) | Link, duplicate, credentials, javascript:, tokens in the query | Partial (D-9) | d-monitoring-linked-light |
| Server metrics: Prometheus | Validation; Test connection to an unreachable, unresolvable or non-Prometheus address gives a safe message; save seals the token (not in DB, API or audit) | Pass | API log |
| Server metrics: Datadog / New Relic / Dynatrace / Azure Monitor | Missing keys, bad site, non-integer account, bad tenant id, unreachable Dynatrace | Pass (copy U-14) | API log |
| Integrations: GitHub Actions | Form validation; app sign-in reports "awaiting setup" (503) | Partial (no live test) | d-integ-github-actions-* |
| Integrations: Azure Pipelines | Bad URL, short token, missing URL | **Fail** (D-3), UI hides the token | d-integ-azure-error-light |
| Integrations: Jenkins / GitLab / Custom / VM publishers | Create (token once, `no-store`), list, publish with good, bad and missing token, garbage file, revoke with confirm, revoke from another project → 404 | Pass | d-integ-publisher-token-light, pub.cjs |
| CI demo / Simulate pipeline run | Check, simulate, sample result | Pass (D-10) | d-integ-demo-light |
| Git push access | GET status; PUT with bad token → 422 | Partial (no real repo) | |
| Import script (k6) | Upload, Use this script, extract plan (requests, capture, header, checks, thresholds, fidelity) | Partial (D-7, D-8) | d-import-script-* |
| Imported results k6/JMeter/Gatling/Locust | All 4 import; numbers checked against the inputs; bad files give clear errors; re-import reuses | Pass | runs table |
| Plan from result | JMeter/Locust → new plan; k6 without paths → clear 422; test with a plan → 409 | Pass | |
| Pipeline run page | Unknown id | Partial (U-11); no real external run | d-qad-external-missing-* |
| Notifications bell | Count, filters, open one marks one read, Esc returns focus, Mark all read | Pass (D-6) | d-bell-open-light |
| Status bar | Workspace, engine and data shown | Pass | |
| Administration | Empty, wrong and right token; overview numbers match runs (QA-D 9 runs / 2,834 requests / 44.4%); Clear | Pass (U-12) | d-admin-overview-light |
| Admin-only routes | `/api/admin/dashboard` 403 without or with a wrong token, 200 with it; ai-settings, timings, ai-costs open in local mode (owner role by design) | Pass | curl log |
| Timings page | `GET /api/timings` works; there is no UI page | Not available | |
| AI settings / spend / quality | No keys in the API or UI; model test gives "OPENAI_API_KEY is not set"; untested models refused | Pass | |
| Console errors, 4xx/5xx | Every page in both themes | Pass | shots.cjs logs |

## 3. Bugs

### D-1: Runs "Needs attention" never counts failed runs (Medium)
- **Steps:**
  1. Run a test whose p95 rule fails (QA-D Local fail), or import a failing k6 summary.
  2. Open Runs and choose **Needs attention**.
- **Expected:** "Needs attention (N)" counts the failed run and the filter lists it. `docs/getting-started/ui-check-practice-shop.md:91` says so, and the Dashboard's side panel lists this same run under "Needs attention".
- **Actual:** "Needs attention (0)" and "No runs match this filter", with 1 failed local run and 1 failed imported run in the list.
- **Evidence:** runs.cjs and cmp.cjs output; d-qad-runs-dark.png.
- **Suspected cause:** `frontend/src/pages/RunsPage.tsx:112`. Local rows get stage `'attention'` only when `status === 'error'`, otherwise the verdict (`'fail'`), and the tab filter at `:134`/`:137` matches only `row.stage === 'attention'`.

### D-2: Opening any saved test logs a false "Script downloaded" event (Medium)
- **Steps:** Open a saved test (Verify, step 3) from the library and look at Activity.
- **Expected:** No event, because nothing was downloaded.
- **Actual:** A "Script downloaded · Downloaded loadtest.js" row is added on every open. 27 of the last 100 audit events were these, which buries real activity.
- **Evidence:** The audit count went from 1 to 2 after only loading `/projects/…/tests/888a…?step=3` (verify.cjs).
- **Suspected cause:** `frontend/src/workspace/controller.js:4866` fetches `/api/scripts/{id}/download` to show the script, and `src/perfagent/api/app.py:2186` records `script.downloaded` on every call.

### D-3: Azure Pipelines connect error sends the access token back (Medium, security hygiene)
- **Steps:** `PUT /api/projects/{id}/azure-pipelines` with `{"url":"https://evil.example.com/org/proj","token":"QADFAKETOKEN12345"}` (the UI form does the same with a non-Azure URL).
- **Expected:** A 422 that names the problem without the token. The Jenkins route says "a 422 can never echo the token back".
- **Actual:** The 422 body includes `"input":{"url":…,"token":"QADFAKETOKEN12345"}`. A short token also echoes (`"input":"short"`). The UI hides it, but the token reaches browser devtools, HAR files, proxies and any API client.
- **Suspected cause:** `src/perfagent/api/azure_pipelines.py:31-49`. `AzureConnection` has `token: SecretStr = Field(min_length=10)` and a `model_validator`. FastAPI's `RequestValidationError` puts the raw body in `input`. It needs the same pattern as `JenkinsAuth` (optional fields checked in code), or a handler that strips `input`.

### D-4: The release timeline leaves out every CI and imported result (Medium)
- **Steps:**
  1. Import k6 results with releases r1, r2 and r3 (env qa), or let a CI publisher deliver release ci-1.
  2. Open the Dashboard → Release timeline.
- **Expected:** A row for each release label and environment. The CI publisher even answers the pipeline with a release decision for ci-1 (`needs_evidence`).
- **Actual:** Only local runs appear (qa-d-1/2/3). r1, r2, r3 and ci-1 never show, and neither does the Share-with-client release comparison built from it. CI-first teams get an empty timeline.
- **Suspected cause:** `src/perfagent/analyzer/release_timeline.py:41` filters `RunResultRow.run_mode == "full"`, and CI imports are saved with mode `external`.

### D-5: Imported or CI-published results, and publisher tokens, leave no audit trail (Medium)
- **Steps:**
  1. Import 6 results.
  2. Create a CI publisher, publish a result through it, then revoke it.
- **Expected:** Activity rows (and a bell item for a CI result), and in particular an audit entry when a write credential is issued or revoked.
- **Actual:** None of these write an audit event. Activity and the bell never show CI results, and nothing records who created or revoked a publisher token. Server-metrics connect does write `apm.connected`.
- **Suspected cause:** `src/perfagent/api/projects.py`: `_import_ci_result` (:338), `create_ci_publisher` (:667) and `revoke_ci_publisher` (:692) never call `audit.record`. The only call in this file is project delete (:1112).

### D-6: The bell says a run "passed" (green) when its release decision is Blocked (Low)
- **Steps:** Approve a baseline with p95 ≤ 10 ms, then run the candidate (qa-d-3).
- **Expected:** The bell shows a release item (or a warning) because the dashboard says **Blocked**.
- **Actual:** The bell shows "✓ QA-D Local pass passed". No release item appears. `release.budget_breached` is written only by scheduled runs.
- **Suspected cause:** `src/perfagent/api/schedules.py:186` is the only emitter. Manual and CI runs never record a breach for `api/notifications.py:21`.

### D-7: Import script shows "Error: [object Object]" (Low)
- **Steps:** Import script → paste a script over the 4 MB limit → **Use this script**.
- **Expected:** A readable message, such as "The script is longer than 4,000,000 characters."
- **Actual:** `Error: [object Object]` (big.cjs; d-import-script-big-error-light.png).
- **Suspected cause:** `frontend/src/workspace/controller.js:5080`: `throw new Error(j.detail||…)` with FastAPI's list `detail`. It should use `requestJson` / `validationMessage` from `api/client.ts`.

### D-8: Script upload accepts any text as the target URL (Low)
- **Steps:** `POST /api/scripts/upload` with `target_base_url` set to `"not a url"` or `"javascript:alert(1)"`.
- **Expected:** A 422 like other target fields (imported results do refuse `javascript:`).
- **Actual:** 200. The values are saved and shown as the target in the Test library and the Dashboard decision table (as text, not links).
- **Suspected cause:** `src/perfagent/api/app.py:2485`: `target = body.target_base_url.strip() or …` with no `_report_url`-style check.

### D-9: Monitoring dashboard links accept access tokens in the URL (Low)
- **Steps:** Monitoring → Link dashboard → `https://grafana.example.com/d/x?auth_token=SECRET123`.
- **Expected:** Refused. The hint says "Use a dashboard URL without access tokens or credentials".
- **Actual:** Saved to localStorage `perfagent.monitors` and rendered as a link. Only user:pass URLs are refused.
- **Suspected cause:** `frontend/src/workspace/controller.js:5752-5757`: `monitoringUrl` checks only the protocol and userinfo, not secret-looking query names.

### D-10: The pipeline demo silently ignores fields that hold only spaces (Low)
- **Steps:** Integrations → Try the pipeline connection demo → set Organization/repository to three spaces → **Test demo connection**.
- **Expected:** A message naming the empty field.
- **Actual:** Nothing happens. The status stays empty.
- **Suspected cause:** `frontend/src/components/PipelineDemo.tsx:19`: `if (Object.values(fields).some(value => !value)) return` with no message.

### D-11: Compare "Swap runs" does not update the address bar (Low)
- **Steps:** Open `/compare?baseline=A&candidate=B` → **Swap runs** → reload, or copy the address bar.
- **Expected:** The URL becomes `baseline=B&candidate=A`.
- **Actual:** The page and the "Link to this comparison" href swap, but the address bar keeps A/B, so a reload or a copied address undoes the swap.
- **Evidence:** cmp2.cjs output.
- **Suspected cause:** The compare swap handler in `controller.js` (comparison section near :4380) updates the link but does not call `history.replaceState`.

## 4. UX, visual and copy issues

1. **Recent runs table is cramped at 1440 px:** headers and cells break mid-word ("Requ ests", "Enviro nment", "Checko ut journey", "sm oke"). The Endpoints column takes the space (d-sample-dashboard-light, d-qad-dashboard-dark).
2. **Raw run id in the release decision card:** it shows "Baseline run 5b64beb8ca384b84aeb1789ae3268c17". The release label or date would read better for an executive view.
3. **Baseline release reads as a problem:** the release timeline marks the baseline release (sample 1.4, QA-D qa-d-1) **Needs evidence** with an amber chip, which looks like a fault on a release that is the reference.
4. **Two requirement numbers on the sample dashboard:** the release budget is p95 ≤ 500 ms while the trend line and capacity planner say 800 ms, with no explanation.
5. **"k6 pass rate" counts non-k6 runs:** it includes JMeter, Gatling and Locust imports (shown as Inconclusive), so the label is misleading.
6. **Heavy empty dashboard:** it still draws the comparable-runs panel and four empty chart boxes, and the Recent runs header shows only "Report".
7. **Audience tabs change little:** QA results and Engineering show the same sections. Only the help line and the table columns change.
8. **Stale numbers next to a date error:** with an invalid date range, the error shows but the tiles and table keep the previous numbers.
9. **Capacity planner picks an empty test:** it defaults to the first test even when that test has no runs (it showed "QA-D upload js").
10. **Activity:**
    - It has no filters and lists at most 100 events.
    - The summary copy is upper-case ("Run FAIL — 14 requests").
    - Script-download rows have an empty Target.
    - The Target column shows the site URL rather than the test.
11. **Pipeline run page with an unknown id:** shows only "External run not found." with no way back. Other pages show "Page unavailable" with links.
12. **Admin:**
    - **Load overview** with an empty token still calls the server, and the reply ("requires the configured admin token") doesn't say "enter the token".
    - The Ollama provider shows **Ready** although it is not in use and may not be running.
13. **Azure Pipelines form layout:** the **Verify and save** button sits inline with the hint sentence (d-integ-azure-error-light).
14. **Raw validation text from the API:**
    - "account_id: Input should be a valid integer, unable to parse string as an integer"
    - "Value should have at least 10 items after validation"
    - Imported-results with an empty environment gives a raw "Field required" list instead of the friendly "Enter the environment and release" (`projects.py:481`).
15. **Wrong label on a bad .txt upload:** importing a non-XML .txt result says "This XML file is not a JMeter result".
16. **Empty "Saved filters" card:** on Runs, the collapsed card is a large empty box.
17. **Unrounded number in the report (outside area D):** "p95 measured 17.82475 ms".

## 5. Not tested, and why

- **Live tests against external services:** GitHub token Test connection, GitHub App, Azure DevOps verify, Jenkins trigger, and Test connection for Datadog, New Relic and Azure Monitor. These would contact real external services, which the rules forbid. Validation and unreachable-host paths were covered instead.
- **Pipeline run page with a real GitHub/Azure run:** none can exist locally without those services. Only the not-found state was checked.
- **Share with client, hosted mode (link creation and revoke):** local mode only, so only the explanatory dialog was checked.
- **Git push access save:** needs a real repository and token.
- **Test Library delete and Activity filters:** neither feature exists.
- **Timings UI:** there is none. The API was checked.
- **Desktop alerts and phone layouts:** out of scope for headless desktop runs.
