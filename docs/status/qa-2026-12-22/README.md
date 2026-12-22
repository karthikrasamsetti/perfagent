# PerfAgent full test report — 22 December 2026

> **For the next run:** [test case catalogue](test-cases.md) (every check with its 22 Dec result and a Next run column) · [bug tracker](bugs.md) (the 75 bugs, fix batch and retest cases) · [QA runbook](../../development/qa-runbook.md) (how to repeat this run) · [QA scripts](../../../tests/qa/README.md).

> **Internal.** Release candidate: `develop` at `1d1e7db` (F1–F7 built). Seven test agents worked in parallel for about 75 minutes, each on one area. Every bug below was reproduced, and the most serious were re-checked against the code by the lead. Detailed reports with steps to reproduce, evidence and suspected causes (file:line) are next to this file: [A](A-shell-home-projects.md) · [B](B-describe-review.md) · [C](C-verify-run-report.md) · [D](D-dashboard-tools.md) · [E](E-security-api-hosted.md) · [F](F-performance-reliability.md) · [G](G-exports-imports-ci.md).

## 1. Verdict

**PerfAgent works end to end and its numbers are right, but it is not ready for 0.6.0 yet.** The core path (Describe → Review → Verify → Run → Report → release decision) works in a real browser against the practice shop, and the load results matched k6's raw output and the shop's own counters exactly in 20 runs. Security held up: no high or critical findings, no stored XSS, no cross-organization access, and the new share links passed every attack tried.

What stands in the way:

1. **Describe refuses what real users paste** (B-1, B-2, B-7). A browser "Copy as cURL" is always refused, Postman variables break the paths, and an OpenAPI file on its own gives an empty test. This is most likely why Describe has been hard to use.
2. **Exported tests break in other tools** (G-1 to G-4). Sign-in tests with the default rate cannot be exported at all; JMeter and Gatling scripts fail every successful response; secrets in made rows never reach CI; the GitLab image cannot make rows.
3. **Some secrets show where they should not** (B-3, B-4, D-3, E-2, G-8). None reach the AI or a public page, but they break the "names, never values" rule.
4. **The app is never compressed** (F-1): 1.55 MB on first load, 11 s on a slow mobile connection.

## 2. Numbers

| | |
| --- | --- |
| Test agents | 7, in parallel |
| Checks run | about 1,000 by the agents (A ~70, B ~45 features, C 13 runs, D 89 screens, E 487 fuzz requests + 152 secret-leak routes + 22-route role matrix, F 12 routes × 3 conditions, G ~120) |
| Automated suites (same day) | Backend 2,003 passed · frontend unit 186 passed · UI smoke 619 passed in real Chrome · lint clean |
| Screenshots | 319 (light and dark, 4 screen widths) |
| Real load runs | 20+ small runs against the practice shop (≤ 5 users, ≤ 45 s) |
| **Bugs** | **75: 0 Critical · 9 High · 28 Medium · 35 Low · 3 Info** |

| Area | Checks | Bugs (H / M / L) |
| --- | --- | --- |
| A. Shell, Home, Projects, settings | 58 of ~70 passed | 0 / 2 / 5 |
| B. Describe and Review | 27 pass, 12 partial, 3 fail of ~45 | 4 / 7 / 6 |
| C. Verify, Run, Report | main path passes; numbers exact | 0 / 4 / 6 |
| D. Dashboard, Runs, tools screens | all screens load, no console errors | 0 / 5 / 6 |
| E. Security, API, hosted mode, share links | no high or critical; 0 server errors in 487 fuzz requests | 0 / 1 / 4 (+3 info) |
| F. Speed and reliability | pages 96–370 ms; API p95 < 71 ms at 10 clients; no leak | 1 / 2 / 5 |
| G. Exports, imports, CI | 6 k6 scripts and 4 CI tests passed on the shop | 4 / 7 / 3 |

## 3. Types of testing done

| Type | How | Result |
| --- | --- | --- |
| Functional, end to end | Real Chrome (Playwright) clicking every screen | Core path works; 75 bugs listed below |
| Accuracy of results | Report vs k6 summary vs practice shop counters | Exact match in all runs |
| UI and visual | Light and dark, 1440 / 1024 / 768 / 390 px | No overflow; contrast passes in the workspace; public button fails (A-2) |
| Accessibility | Keyboard-only, focus, labels, contrast | 3 findings (A-2, A-5, A-6) |
| Usability | First-time user path through Describe | 4 places a new user gets stuck (section 5) |
| Security | Headers, XSS, script injection, SSRF, cross-origin, DNS rebinding, secrets, path tricks | No high/critical; 1 medium (E-1) |
| Hosted / multi-organization | Roles, invitations, cross-org ids, share links | Holds, except invitations (E-1) and viewer AI use (E-4) |
| API negative / fuzz | 487 malformed requests, wrong types, oversized bodies | 0 server errors locally; 5 import shapes give 500 (G-5); 1 admin header 500 (E-3) |
| Performance | Navigation timing, LCP, bundle, throttled CPU, Slow 4G, API at 1 and 10 clients, query counts | Fast locally; no compression; two N+1 queries |
| Reliability | Double clicks, reload mid-run, back/forward, two runs at once, stop mid-run, 100,000-row data | All pass |
| Memory | 10 idle minutes, heap after GC | Flat at 5 MB, no leak |
| Exports and CI | k6 inspect and runs, YAML parse, standard-library helpers, run-tests.sh against the shop | k6 passes; JMeter/Gatling/Locust/GitLab issues |
| Imports | HAR, Postman, OpenAPI (6,000 operations), cURL, JMX, k6, result files | Mostly pass; see B-1, B-2, G-5 |
| Dependency audit | `npm audit` | 0 issues (pip-audit not installed) |

## 4. Results by feature

| Feature | Result | Notes |
| --- | --- | --- |
| Landing, sign-in, demo tour | Pass | Main button contrast 3.9:1 (A-2) |
| Sidebar, header, search, shortcuts, bell, status bar, themes | Pass with minor bugs | A-3, A-4, C-6 |
| Home and sample project | Partial | A-1: the screen does not move to the report |
| Projects and Project settings (branding, regions, bypass, client links) | Pass | Logo and accent checks work in page and API |
| Describe — Quick start | Partial | Works from notes and the shop's API; refuses Copy-as-cURL (B-1), Postman variables (B-2), OpenAPI alone (B-7) |
| Describe — Manual and Conversation | Pass (Conversation needs AI) | AI-off message is developer text (B-15) |
| Review — requests, load, rules | Partial | Invalid load silently ignored (B-6); edits lost on navigation (B-11) |
| Review — Test data and Make rows | Pass | Preview shows real data passwords (B-3) |
| Review — Sign-in and access | Partial | Client secret stored as a value (B-4, known: waits for the secret store F8); B-10 |
| Review — Browser journeys | Pass | Rule scope shown wrong in report (C-9) |
| Verify and readiness | Partial | Machine and browser rows missing (C-1); opening Verify uses the run limit (C-2) |
| Run, live view, stop, two at once | Pass | C-8 cosmetic |
| Report, downloads, client report, PDF | Pass with bugs | Latency "Met" when nothing answered (C-3); header count wrong for stopped runs (C-4); C-5 wording |
| Release decision (baseline, budgets, Ready/Blocked) | Pass | Budget maths checked by hand |
| Compare runs | Pass | D-11 swap not kept on reload |
| Dashboard and release timeline | Partial | CI and imported runs missing (D-4) |
| Runs list and saved filters | Partial | Failed runs not in Needs attention (D-1) |
| Test Library, Activity | Partial | False "Script downloaded" events (D-2); imports not audited (D-5) |
| Server metrics (5 vendors) | Pass | Keys sealed, never returned |
| Integrations, CI publishers, pipeline demo | Pass with bugs | Azure token echoed in 422 (D-3) |
| Import script and result imports | Partial | D-7, D-8, G-5, G-11 |
| k6 script generation | Pass | All scripts inspect and run; no secrets |
| JMeter / Gatling / Locust export | Fail | G-3, G-6, G-7 |
| Git / CI framework export | Partial | G-1, G-2, G-4, G-10 |
| Administration, AI settings | Pass | E-3 crash on a non-ASCII admin header |
| Organizations (hosted) | Pass with one medium | E-1 invitation links |
| **Share with client (F7)** | **Pass** | Every attack refused; uniform 404 verified byte for byte |
| Security headers, XSS, SSRF, cross-origin | Pass | |
| Speed | Partial | F-1 compression, F-2/F-3 N+1 |

## 5. Why Describe is hard to use (from area B)

A new user is most likely stuck at one of these:

1. They copy a request from the browser's developer tools ("Copy as cURL"). It always has a cookie or Authorization header, and Describe answers "Some cURL options … need the advanced editor" — a screen that does not exist (B-1).
2. They import a Postman collection. Paths come out as `${{base}}/carts` (B-2).
3. They drop an OpenAPI file with no notes. The test is empty (B-7).
4. They skip "Try them on my site". The plan saves the sign-in token from `token` while the site returns `access_token`, so Verify fails, and Review only says "Check".

## 6. Bug list

Severity: **High** = a main feature fails or a rule is broken for normal use; **Medium** = wrong result or real friction with a workaround; **Low** = cosmetic, wording, or rare.

### High (9)

| ID | Bug | Where |
| --- | --- | --- |
| B-1 | Browser "Copy as cURL" (any Authorization or Cookie header) is refused with a vague message | `importers/curl.py:432`, `api/app.py:944` |
| B-2 | Postman `{{base}}` variables not applied; query parameters and headers dropped | `importers/endpoints.py:413` |
| B-3 | Review request preview shows real passwords from the test data file | `api/app.py:1741` |
| B-4 | Client credentials secret stored as a value and returned by the drafts API (known security finding 10; fixed by F8) | `SignInHelper.tsx` |
| G-1 | Sign-in plans with the default sign-in rate cannot be exported (409 "plan changed": 5 vs 5.0) | `contracts/load_model.py:1398`, `generator/k6_signin.py:168` |
| G-2 | Secret columns of made rows never reach CI and are not listed as required secrets | `gitexport/framework.py:112, 328` |
| G-3 | JMeter and Gatling exports turn `status < 400` into `status == 400`, failing every success | `generator/jmeter_renderer.py:125`, `gatling_renderer.py:89` |
| G-4 | GitLab job image has no python3, so made rows and browser sign-in always fail there | gitexport templates |
| F-1 | Nothing is compressed: 1.55 MB first load, ~11 s on Slow 4G (about 0.4 MB with gzip) | `api/app.py` (no GZip middleware) |

### Medium (28)

| ID | Bug |
| --- | --- |
| A-1 | Adding the sample project changes the address to the report, but the page stays on Tests |
| A-2 | Public pages' main button: white on #7c6aff is 3.9:1 (needs 4.5:1); uses raw hex, not `--pa-action` |
| B-5 | "What kind of site is this?" radios lose their checked dot (panel mounted twice with the same ids) |
| B-6 | Invalid load values (0 users, 0 duration) show no message and the old value is approved |
| B-7 | Dropping an OpenAPI file alone gives an empty test |
| B-8 | cURL with a JSON password still ends in a `<…REDACTED>` to-do |
| B-9 | Save draft refused while any field is invalid, without naming the field |
| B-10 | Pasting the bypass value into "Hidden value name" stores it, uppercased, in the plan |
| B-11 | Review edits lost without warning when leaving through the sidebar |
| C-1 | Verify never shows "This machine" or "Browser for journeys" readiness rows |
| C-2 | Opening Verify counts against the 10-a-minute run limit; the 429 shows as a script syntax failure |
| C-3 | When every request fails, the latency rule is "Met" at p95 0 ms |
| C-4 | A stopped or out-of-rows run says "2 of 2 pass rules met" while every requirement is "Insufficient evidence" |
| D-1 | Runs "Needs attention" never counts failed runs |
| D-2 | Opening a saved test logs a false "Script downloaded" event (27 of 100 recent events) |
| D-3 | Azure Pipelines connect error (422) echoes the access token |
| D-4 | Release timeline leaves out CI and imported results |
| D-5 | Imported/CI-published results and publisher token create/revoke are not audited |
| E-1 | Hosted: an invitation link works for anyone signed in when the gateway sends no email (requirement is off by default) |
| F-2 | `GET /api/projects` runs 2 queries per project, and every page calls it 4 times |
| F-3 | `GET /api/plans` runs 1 query per plan |
| G-5 | Endpoint import returns 500 on wrong-typed HAR/OpenAPI fields |
| G-6 | JMX exports lose the target port |
| G-7 | Locust export silently drops the bypass header and makes step rules global |
| G-8 | Literal secrets in bodies and query parameters exported to Git with no warning |
| G-9 | Git import keeps step-level secret placeholders as literal header text |
| G-10 | Made rows' `{run}` tag is always "local" on Jenkins and GitLab, so "unique" values repeat |
| G-11 | Re-importing PerfAgent's own k6 script breaks `${randomInt}`, and the fidelity report says "preserved" |

### Low (35) and Info (3)

| ID | Bug |
| --- | --- |
| A-3 | First Esc in search clears the text instead of closing |
| A-4 | Stray dot under the sidebar project picker (`display:block` beats `[hidden]`) |
| A-5 | "Upload logo…" has no keyboard focus ring |
| A-6 | Closing "Usage and limits" drops focus to the page |
| A-7 | Not-found page's tab title says "Projects" |
| B-12 | Server validation messages doubled and in jargon |
| B-13 | Think time "5 to 1" shown, saved as 5 to 5 |
| B-14 | Postman Authorization and HAR Cookie dropped without notice |
| B-15 | AI-off messages are developer text |
| B-16 | "1 rows", "1 users" |
| B-17 | OpenAPI placeholder text leaks into bodies |
| C-5 | Client report: "95% of responses latency breached…" |
| C-6 | Bell: "1e+02% errors" |
| C-7 | Empty "Sign-in and access" row always shown in Verify |
| C-8 | Live view "Virtual users / peak 3 / 2" with a browser journey |
| C-9 | Journey rules show "Whole test" scope and "< 0.05" instead of 5% |
| C-10 | Next experiment suggests lowering load for a sign-in failure |
| D-6 | Bell shows "passed" (green) when the release is Blocked |
| D-7 | Import script: "Error: [object Object]" |
| D-8 | Script upload accepts any text as the target URL |
| D-9 | Monitoring dashboard links accept `?auth_token=` |
| D-10 | Pipeline demo ignores whitespace-only fields silently |
| D-11 | Compare "Swap runs" not kept in the address |
| E-2 | Organization export misses keys like `api_key`, `Authorization`, `cookie` |
| E-3 | Admin dashboard 500 on a non-ASCII admin header (`compare_digest` on text) |
| E-4 | Hosted viewers can use AI routes and spend the AI budget |
| E-5 | `/docs` is blank (CSP blocks Swagger's CDN); `/legacy` loses its fonts |
| F-4 | Same API called several times per page (projects ×4, session ×2, readiness ×3) |
| F-5 | Idle workspace polls 36 times a minute; external runs polled twice |
| F-6 | `/api/health` re-reads all migrations on each call |
| F-7 | Large uploads block the server for other users (300–400 ms) |
| F-8 | Main bundle grew 17% since the speed work |
| G-12 | One machine's part of a split result refused with a vague message |
| G-13 | Git scan/import ignore bypass and sign-in secrets |
| G-14 | Zip download drops export warnings |
| E-6 (info) | Gatling `#{…}` in plan text not escaped (no exploit found) |
| E-7 (info) | `expires_days` accepts `true` and `"7"` |
| E-8 (info) | Malformed share paths get the gateway's 401, not the uniform 404 |

Also noted: the chat checkpoint file `perfagent_chat.db` in the repo root does not follow `DATABASE_URL`, so test runs share it with the owner's workspace (nothing was written during this test).

## 7. What held up well

- Load numbers exact (request count, error rate, p90/p95/p99, max, req/s) in every run, including stopped and concurrent runs.
- Release decisions: Ready and Blocked with the right budget named; invalid baselines refused with a reason.
- Share links (F7): only a hash stored, shown once, byte-identical 404 for every failure, path tricks refused, organization isolation, rate limit, token absent from logs.
- No stored XSS anywhere, including HTML reports and client pages; no script injection into k6, JMeter, Gatling or Locust across 13 payloads.
- No cross-organization access by id; SSRF guards block every internal address variant tried.
- 152 read routes leaked no planted secret.
- Server-metrics keys and publisher tokens are never returned after saving.
- Double-click, reload, back/forward and two-runs-at-once all behave.
- 100,000-row uploads and made rows in under a second; memory flat over 10 minutes.

## 8. Not tested

- Real GitHub, Azure, Jenkins, GitLab and APM vendor connections (no outside services contacted).
- The bot-protection banner and practice sign-in, MFA and SSO pages: the practice shop running on 8010 is an older build without them. Restarting it with the current code would allow this (they are covered by backend tests with real k6 and Chrome).
- Paid AI features (keys blanked on purpose; owner item G).
- JMeter, Gatling and Locust runs (not installed; files checked statically).
- Firefox, Safari, screen readers and zoom.

## 9. Recommended fix order

| Batch | Bugs | Why |
| --- | --- | --- |
| 1. Describe accepts real input | B-1, B-2, B-7, B-8, B-14, B-17, the `token`/`access_token` default | The owner's top priority; this is where users give up |
| 2. Secrets and safety | B-3, B-10, D-3, E-1, E-2, E-3, G-8, G-9 | "Names, never values" and hosted-mode safety; B-4 goes with F8 |
| 3. Exports that run elsewhere | G-1, G-2, G-3, G-4, G-6, G-7, G-10, G-11, G-14 | An exported test that fails is worse than none |
| 4. Correct verdicts | C-3, C-4, C-1, C-2, D-1, D-4, D-6 | The report must never say "Met" without evidence |
| 5. Speed | F-1, F-2, F-3, F-4, F-6, F-7 | Gzip alone cuts first load about 4× |
| 6. Polish and accessibility | A-1 to A-7, B-5, B-6, B-9, B-11 to B-16, C-5 to C-10, D-2, D-5, D-7 to D-11, E-4, E-5 | Many small fixes, one batch |

Each fix gets a test first, as usual.
