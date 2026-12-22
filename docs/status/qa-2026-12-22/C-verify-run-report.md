# Area C: Verify, Run and Report (QA report)

App under test: http://127.0.0.1:8091 (local mode, QA SQLite DB, AI keys blank). Load went only to the practice shop on 8010, plus 15 refused connections to 127.0.0.1:9 for the bad-target case. Every run used 3 users or fewer for 30 s or less. Project: **QA-C Verify** (`fdf5df2754dc475e8264db0b490663ec`).
Shots are in `.../scratchpad/qa/shots/c-*.png`. Scripts are in `.../scratchpad/qa/area-c/`. Downloads are in `.../scratchpad/qa/area-c/dl/`.

## 1. Summary

- **Tests built (all from Quick start):** `QA-C products` (GET /products, GET /products/3), `QA-C search fails` (GET /search with no sign-in, so it returns 401), `QA-C login rows` (POST /auth/login with an 8-row CSV, each row used once), `QA-C bad target` (127.0.0.1:9), `QA-C browser journey` (API step plus a Chrome journey on /shop).
- **Runs:** 13 local runs: 4 smoke and 9 full. They cover a baseline, a Ready run, a Blocked run, a stopped run, a run that ran out of rows, a bad target, a run with a browser journey, and two runs at once.
- **Overall:** The core path works end to end: Verify, then run, then the live view, then the report.
  - Results survive a reload and navigating away and back.
  - Request counts match the practice shop's counters exactly.
  - The Baseline → Ready → Blocked decisions work.
  - Downloads are valid files and contain no secrets.
  - The Share dialog explains that share links are hosted-only.
  - Ask AI fails clearly.
- **Bugs reproduced:** 10 in total.
  - **High:** 0
  - **Medium:** 4 (C-1, C-2, C-3, C-4)
  - **Low:** 6 (C-5 to C-10)
- **Not tested:** the bot-protection banner. The practice shop on 8010 is an older build: `POST /practice/bot` returns 404, and `/shop/login` is missing.

## 2. Feature table

| Feature | What tested | Result | Evidence |
|---|---|---|---|
| Readiness: Load engine, Target, Test data | Check everything on 5 tests | Partial | Target shows **Ready** for an unreachable 127.0.0.1:9, because it only checks that a URL is set (UX-3). c-verify-checkall.png |
| Readiness: Enough rows | 8 rows, each used once, 3 users for 30 s | Partial | A warning appears. After a run that ran out of rows it still says "known after the first full run" (UX-4). |
| Readiness: This machine | Server returns it; is it shown? | **Fail** | C-1 |
| Readiness: Sign-in and access | Test with no access settings | **Fail** | An empty row with no status is always shown (C-7). |
| Readiness: Script syntax | Opening Verify, Check syntax | **Fail** | Hits the rate limit, then shows "Needs a fix: script syntax" (C-2). |
| Verify test (one user, request by request) | Passing, 401 and refused-connection journeys | Pass | Each step shows status, time, check result, a fix hint and the redacted reply. c-verify-failing-requests.png |
| Ask AI why it failed (no AI set up) | Clicked on a failed Verify | Pass | Shows "AI is not set up for this workspace. The fixed-rule hints above still apply." c-verify-ask-ai.png |
| Try in browser | Journey with a bad selector, then a good one | Pass | Failed step shows a screenshot and the error. Passed run shows "Passed in 678 ms". Error text is raw Playwright (UX-6). |
| Bot-protection banner | – | Not tested | Practice shop has no `/practice/bot` (404). |
| Smoke run | Run smoke test from Verify | Pass | Readiness row "Passed: 6 requests, 0% errors" with a link to the smoke report. |
| Start full run | Confirm dialog "Start local load test?", then Start locally | Pass | c-after-run-click.png |
| Live view | Users, rps, p95, p99, elapsed, stage chart, time chart, load machine CPU | Partial | All present. With a browser journey, "Virtual users / peak" reads **3 / 2** (C-8). Status bar showed "0 virtual users" while live showed 3/3 (UX-7). |
| Reload during run | Reloaded the live page | Pass | Same `?run=` resumes and counters continue. |
| Navigate away and back during run | Home, then Back | Pass | Live view resumes and the report opens at the end. |
| Stop run mid-way | Stop at about 10 s | Partial | Stops in about 1 s with "Run stopped · partial results". The header still says "2 of 2 pass rules met" (C-4). No confirmation is asked (UX-8). |
| Run errors (bad target) | 127.0.0.1:9 | Partial | Clear "No HTTP response × 15" guidance. The latency rule is still judged **Met with p95 0 ms** (C-3). |
| Data rows, each row once | 8 rows, 3 users | Pass | Run stopped once rows ran out, with a clear banner. Practice shop counted exactly 8 logins. |
| Browser-journey run | 2 API users plus 1 Chrome user | Partial | The Browser journeys table is correct but sits in a closed section. Rules show "Whole test" scope and "< 0.05" (C-9). |
| Bell and status bar during a run | Opened the bell mid-run | Partial | Status bar names only the newest run (two were running). The bell shows "**1e+02% errors**" (C-6). |
| Re-run | Report → Run again; bell → Run again | Pass | Opens Verify with the saved script. |
| Two runs at once | Two tests in two tabs, plus a third start | Pass | Both ran. The third got "All k6 run slots are busy" (limit is 2, shared by every agent). |
| Verdict hero, pass rules, KPIs, charts, endpoint table | 9 full reports | Pass | Matches the rule results. Copy issues listed in section 5. |
| Failure evidence and findings | Search run with 401s | Pass | Investigate failures table, HTTP outcomes, Ask about this run (rule-based answer works without AI). |
| Release readiness | Baseline approved with budgets | Pass | 1.1 → **Ready** (all budgets met). After setting p95 ≤ 5 ms, 1.2 → **Blocked** with the breached budget named. Smoke, stopped and failed runs are refused as baseline, with the reason. |
| Compare with previous run | From the 1.1 report | Pass | Compares 1.0 with 1.1, with per-endpoint deltas. c-compare-previous.png |
| Download HTML / JSON | Blocked, failed and rows runs | Pass | Valid HTML (no scripts) and valid JSON. Numbers match the UI. |
| Client report HTML / PDF | Blocked run, rows run | Partial | Valid HTML and a valid 2-page PDF. The copy is garbled (C-5). The "Client report (HTML)" entry in the Download menu opens a tab instead of downloading. |
| Secrets in exports | Searched every file for the password, emails, bearer tokens, the `changeme` value | Pass | None found. |
| Copy report link | Read the clipboard | Pass | `/projects/<pid>/runs/<rid>` |
| Share with client (local) | Opened the dialog | Pass | "Share links work in hosted PerfAgent … send the Client report (HTML or PDF) file instead." |
| Next experiment | Open as a new test | Partial | Creates "… follow-up". The proposal is wrong for a functional failure (C-10). |
| Console and network errors | Watched throughout | Partial | 429s on `/validate` (C-2). Repeated 422s from `POST /api/plan-review` while editing browser-journey steps (UX-9). Otherwise clean. |

## 3. Bugs

### C-1 Medium: Verify never shows the "This machine" or "Browser for journeys" readiness rows

- **Steps:** Open Verify on any test, then select Check everything.
- **Expected:** "Before you run" shows a **This machine** row, as the changelog says, and a **Browser for journeys** row for tests with journeys.
- **Actual:** `GET /api/scripts/{id}/readiness` returns both checks (`key: "machine"`, `key: "browser"`). The checklist only maps the keys `engine`, `target`, `admission`, `limits`, `data`, `version`, `data_rows`, `access_values`, `sign_in` and `bot`, so these two rows are dropped. The only copy is in `#readinessResult`, which stays hidden (checked with the DOM: `visible:false`, hidden ancestor `readinessResult`). A failing machine check, for example too many users for this computer, is therefore never shown in Verify, and the test still counts as "Ready to load".
- **Evidence:** c-verify-checkall-bj.png, and the readiness JSON for the browser-journey test.
- **Suspected cause:** `frontend/src/workspace/readinessChecklist.ts:85-135`, where `checklistState` has no `machine` or `browser` row. The server side is at `src/perfagent/api/app.py` around line 2630 (`load_machine_check`) and the browser check just before it.

### C-2 Medium: Opening Verify uses up the "runs started" rate limit, and a 429 is shown as a script syntax failure

- **Steps:** Open the Verify page 12 times within a minute, as happens with reloads and moving between steps. Or select Check everything a few times.
- **Expected:** A syntax check that sends no traffic should not count as a run start. If it is limited, the row should say it was rate-limited, not that the script is broken.
- **Actual:** Each Verify load calls `POST /api/scripts/{id}/validate` automatically. That call sits in the `run` bucket: 10 per minute, shared by the whole workspace in local mode. Response codes were 200×4, then 429 on 8 of the next 12 loads. The Script syntax row turns red ("Needs a fix … Too many runs started in a minute") and the launch note says "Needs a fix: script syntax". The same bucket also blocks real run starts.
- **Evidence:** c-verify-validate-429.png
- **Suspected cause:**
  - `src/perfagent/api/rate_limits.py:105` puts `/api/scripts/{id}/validate` in "run".
  - `frontend/src/workspace/controller.js:163` calls `doValidate()` on every Verify open.
  - `controller.js:5262` turns any error into `mark('fix', …)`.

### C-3 Medium: With every request failing (no response), the latency rule is "Met" at p95 0 ms

- **Steps:** Run a test against a closed port (127.0.0.1:9) with the rules "No errors" and "p95 under 2000 ms".
- **Expected:** The latency requirement should be **Insufficient evidence**, because no response was received. KPI p95 should read Unavailable.
- **Actual:** The p95 card shows "0 ms · Met" and the pass rules read "1 of 2 pass rules met". The KPIs read p95, p99 and average all 0 ms. "What happened" says "p95 latency: 0.0 ms".
- **Evidence:** c-report-bad-target.png, run `8610d7514ea947d18acd6ce977b8d8a5`.
- **Suspected cause:** `src/perfagent/analyzer/requirements.py:139-157` (`_threshold_result`) takes k6's `passed` and `actual` as they are. k6's `http_req_duration` counts failed requests as 0 ms. Latency rules need at least one successful response.

### C-4 Medium: A stopped or out-of-rows run says "2 of 2 pass rules met" in the header while every requirement is "Insufficient evidence"

- **Steps:**
  1. Start a full run of `QA-C products`.
  2. Select **Stop run** after about 10 s. The run that ran out of rows shows the same thing.
- **Expected:** The header pill should agree with the verdict: pass rules not judged.
- **Actual:**
  - The hero reads "Run stopped · partial results / Insufficient evidence" and then "**2 of 2 pass rules met**".
  - The Release requirements section reads "0 of 2 met · 2 insufficient evidence".
  - The "What happened" text says "Error rate <= 0% passed … A final pass/fail verdict is unavailable."
- **Evidence:** c-report-stopped.png (run `e27c764c…`), and the rows run `0e4ebbfb…`.
- **Suspected cause:** The header pill counts k6 threshold `passed` flags without checking the run status. The requirements table does check it (`requirements.py:149`, `status == "finished"`). The pill is in the report header renderer in `frontend/src/workspace/controller.js` ("pass rules met").

### C-5 Low: The client report garbles "p95 latency" into "95% of responses latency"

- **Steps:** Open Client report (HTML) or PDF for a **Blocked** run (`1cd76a41…`).
- **Actual:** "Release decision: blocked. The run passed its k6 thresholds. The release is blocked. **95% of responses latency breached its release budget.**" The headline also says "✓ Both requirements met" directly above a blocked decision. The footer reads "QA-C products · " with a trailing separator and nothing after it.
- **Evidence:** dl/blocked-client.html
- **Suspected cause:** `src/perfagent/analyzer/client_summary.py:49`, where the blanket `re.sub(r"\bp95\b", "95% of responses", text)` runs after the more specific patterns.

### C-6 Low: The bell shows "1e+02% errors" for a 100% error run

- **Steps:** Run the bad-target test, then open the bell.
- **Actual:** "QA-C bad target failed · 15 requests · **1e+02% errors**"
- **Evidence:** c-bell-after.png
- **Suspected cause:** `src/perfagent/api/notifications.py:91` and `:93`, which use `f"{error_rate * 100:.2g}%"`.

### C-7 Low: An empty "Sign-in and access" row is always shown in Verify

- **Steps:** Open Verify for a test with no sign-in or bot settings.
- **Actual:** The row shows an empty circle, no status, no detail and a "Change in plan" button. The JS sets `hidden=true`, but the computed style is `display:grid` and the height is 69 px.
- **Evidence:** c-after-run-click.png
- **Suspected cause:** `frontend/src/styles/redesign.css:26`: `.verify-check { display: grid }` overrides the `[hidden]` attribute. The markup is at `TestWorkspacePage.tsx:939`. Add `.verify-check[hidden]{display:none}`.

### C-8 Low: With a browser journey, live "Virtual users / peak" reads 3 / 2

- **Steps:** Run `QA-C browser journey` (2 API users plus 1 browser user).
- **Actual:** The live tile shows "3 / 2". The active count includes the browser user but the planned peak does not.
- **Evidence:** out-bj.txt and c-live-run.png from that run.
- **Suspected cause:** The live metrics in `controller.js` (`mActiveVus`) mix `active_vus` (k6 including `browser_vus`) with `planned peak_users`.

### C-9 Low: Browser-journey pass rules show the wrong scope and a raw fraction

- **Steps:** Open the report for `298b9dca…`, section Approved requirements.
- **Actual:**
  - "Whole test · journey p95 < 8000 ms". The rule is for journey "Browse shop".
  - "Whole test · journey error rate · **< 0.05** · measured **0**". The threshold table on the same page says "< 5% · 0%".
  - The Browser journeys table only appears inside the collapsed "Requests, journeys & workload" section.
- **Suspected cause:** `src/perfagent/analyzer/requirements.py:133-137`: `_display` only formats `checks_rate` and `error_rate` as percentages. The scope at lines 151-154 ignores the browser-journey field.

### C-10 Low: Next experiment suggests lowering load for a functional failure

- **Steps:** Open the report of `QA-C search fails`, where every /search returns 401 (no sign-in) at any load.
- **Actual:** It suggests "Find a load that holds below 2 VUs … Proposed steps: 1, 2 VUs". Two VUs is not below 2. **Open as a new test** creates "Up to 2 virtual users · 80 s". The failure is not load-related: there are 100% 401s on one endpoint.
- **Evidence:** c-next-experiment.png
- **Suspected cause:** The next-experiment rule (behind `POST /api/runs/{id}/next-experiment`, in `app.py:804`) does not check whether the breach is a constant functional error (one status on 100% of an endpoint's requests). The range it builds also includes the breaking level.

## 4. Accuracy findings

| Run | Report | Independent source | Match |
|---|---|---|---|
| products 1.0 (`a04e939a`) | 36 requests (18 + 18), 0% errors, p95 19.48 ms, avg 17.65 ms | Practice shop counter change: `GET /products 200` +18, `GET /products/{id} 200` +18. The k6 handleSummary in the run log also reads 36 requests, p95 19.48 ms, avg 17.65 ms. | Exact |
| login rows (`0e4ebbfb`) | 8 requests, stopped because rows ran out | Practice shop: `POST /auth/login 200` +8, one per CSV row | Exact |
| search fails (`e8662b4d`) | 16 requests, 8 failed (HTTP 401 × 8), 50% | 2-step journey of 200 then 401, so exactly 50% is expected | Consistent |
| products 1.2 (`1cd76a41`) | 38 requests, p95 19.64 ms. Endpoints: 19 and 19 | JSON snapshot and client report: "Requests sent: 38" | Consistent |
| bad target (`8610d751`) | 15 requests, 100% failed, **p95 0 ms judged Met** | No server reached | Wrong verdict (C-3) |
| Stage table (search fails) | Stage error rates 36.4% and 66.7% against 50% overall | The report itself says the stage values are sampled differences | Expected given sampling, though it looks odd for a journey that always fails 50% |
| Load machine CPU | "0%, peak 0%" (raw: avg 0.0, peak 0.1, 10 cores) | 3 users at about 1 req/s | Plausible |

I could not do an independent k6 summary for the same run: PerfAgent replaces k6's end-of-test summary with its own, and the temporary `--summary-export` file is deleted afterwards.

## 5. UX, visual and copy issues

1. Numbers are formatted inconsistently on one report. "What happened" says "measured 19.48175 ms" and "Error rate: 0.00%". Next to it, KPIs read "19.48 ms" and "0%". The stage table uses "36.364%".
2. Ask about this run answers with machine text: "error_rate < 0.01 (measured 0.5)".
3. The Target readiness row is "Ready" for an unreachable target. Only Verify test finds the refused connection.
4. Enough rows:
   - It warns "Column password repeats 7 times, so some rows are not unique". A shared test password is normal.
   - After a run that ran out of rows, it still says rows needed are "known after the first full run". That run was the evidence.
5. The Browser journeys row says "Walks each of the 0 journeys once…" and still offers **Try in browser** when the test has no journeys.
6. Try in browser shows raw Playwright text: "strict mode violation, multiple elements returned for selector query". It could suggest a more specific selector.
7. The status bar shows only the newest local run. With two runs going it gave no hint of the second. Its user count lagged: "0 virtual users" while live showed 3/3.
8. **Stop run** acts at once, with no confirmation. **Start load test** does ask for one.
9. While editing browser-journey steps in Review, `POST /api/plan-review` returns 422 four to seven times. These are visible as console errors.
10. A failed start ("All k6 run slots are busy") leaves the URL at `?step=4` with no run id. A reload shows a blank Run panel before falling back to Verify content.
11. **Client report (HTML)** is in the Download menu but opens a new tab instead of downloading.
12. A Blocked client report headline reads "✓ Both requirements met" just above "Release decision: blocked". This is technically true but reads as a contradiction to a client.
13. Describe (outside area C, but it blocked my data-rows setup): after mapping both redacted body fields to data-file columns, **Review test plan** did nothing. The "Replace hidden values (<…REDACTED>)" to-do stayed until I replaced the example body by hand. c-quick-login-csv.png

## 6. Not tested and why

- **Bot-protection banner, and runs stopping at more than 20% blocked:** The practice shop on 8010 is an older build. `POST /practice/bot` returns 404 and `/practice/stats` has no `bot_mode`. Rules allow load only to 8010, so I did not stand up a fake challenge server. Nothing was changed on the shop.
- **Practice browser pages (`/shop/login`, cart, checkout):** Missing on this build (`/shop/login` returns 422). I tested browser journeys with /shop and a product page instead.
- **Server restart during a run:** Not allowed.
- **Hosted share links:** Local mode only. I checked the dialog explanation.
- **Practice-shop cross-checks for runs other than those in section 4:** Other agents were sending traffic to the same shop at the same time.
- **Machine-check failure path (too many users for this machine):** It would need a very large plan. C-1 means it would not show either way.

Clean-up: practice bot mode was never changed (the endpoint is missing). Every headless Chrome was stopped (`pkill -f profile-area-c`). The QA-C project and its runs are left in the throw-away QA DB.
