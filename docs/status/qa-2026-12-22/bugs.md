# PerfAgent bug tracker — QA run of 22 December 2026

> **Internal.** The 75 bugs from the [22 December QA run](README.md), one row each. Steps, evidence and causes are in the area reports ([A](A-shell-home-projects.md) · [B](B-describe-review.md) · [C](C-verify-run-report.md) · [D](D-dashboard-tools.md) · [E](E-security-api-hosted.md) · [F](F-performance-reliability.md) · [G](G-exports-imports-ci.md)). Retest cases are in the [test case catalogue](test-cases.md).

**75 bugs:** 9 High · 28 Medium · 35 Low · 3 Info. **74 Fixed** on develop (23 Dec 2026, merges listed in "Fixed in"); **1 Open:** B-4, which waits for the secret store (F8). Fixed means fixed in code with tests; each still needs its retest case passed in the next QA run.

> **Release gate.** 0.6.0 needs no open **High** here and every P1 case in [test-cases.md](test-cases.md) Pass.

## Fix batches

| Batch | What | Bugs |
| --- | --- | ---: |
| 1 | Describe and Review: accept real input | 7 |
| 2 | Secrets and safety | 10 |
| 3 | Exports and CI | 12 |
| 4 | Verdicts and report screens | 7 |
| 5 | Speed | 8 |
| 6 | Shell and polish | 30 |
| F8 | Waits for the secret store (F8) | 1 |

The batches follow the README's fix order. Eight bugs the README did not place were placed by the QA lead and are marked † (G-5 with Describe input; E-7, E-8 with safety; E-6, G-12, G-13 with exports; F-5, F-8 with speed).

## Bugs

| ID | Severity | Area | Title | Status | Fix batch | Retest case(s) | Fixed in |
| --- | --- | --- | --- | --- | --- | --- | --- |
| B-1 | High | Describe | Browser "Copy as cURL" (any Authorization or Cookie header) is refused with a vague message | Fixed | 1 | DSC-14 | batch 1, ad2992b |
| B-2 | High | Describe | Postman `{{base}}` variables not applied; query parameters and headers dropped | Fixed | 1 | DSC-12 | batch 1, ad2992b |
| B-3 | High | Review sections | Review request preview shows real passwords from the test data file | Fixed | 2 | REV-21 | batch 1, ad2992b |
| B-4 | High | Review sections | Client credentials secret stored as a value and returned by the drafts API | Open | F8 | REV-24, REV-40 |  |
| F-1 | High | Performance | Nothing is compressed: 1.55 MB first load, about 11 s on Slow 4G | Fixed | 5 | PRF-01, PRF-02 | batch 5, 9b018ad |
| G-1 | High | Git/CI framework | Sign-in plans with the default sign-in rate cannot be exported (409, 5 vs 5.0) | Fixed | 3 | GIT-03 | batch 3, 64b36bc |
| G-2 | High | Git/CI framework | Secret columns of made rows never reach CI and are not listed as required secrets | Fixed | 3 | GIT-04 | batch 3, 64b36bc |
| G-3 | High | Exports per tool | JMeter and Gatling exports turn `status < 400` into `status == 400` | Fixed | 3 | EXP-12, EXP-15 | batch 3, 64b36bc |
| G-4 | High | Git/CI framework | GitLab job image has no python3, so made rows and browser sign-in fail there | Fixed | 3 | GIT-05 | batch 3, 64b36bc |
| A-1 | Medium | Home | Adding the sample project changes the address to the report, but the page stays on Tests | Fixed | 6 | HOM-04 | batch 6, 69091d6 |
| A-2 | Medium | Public pages | Public pages' main button is 3.9:1 contrast (needs 4.5:1); raw hex, not `--pa-action` | Fixed | 6 | PUB-02, A11Y-07 | batch 6, 69091d6 |
| B-5 | Medium | Describe | "What kind of site is this?" radios lose their checked dot (panel mounted twice, duplicate ids) | Fixed | 6 | DSC-07, A11Y-11 | batch 1, ad2992b |
| B-6 | Medium | Review sections | Invalid load values (0 users, 0 duration) show no message and the old value is approved | Fixed | 6 | REV-10 | batch 1, ad2992b |
| B-7 | Medium | Describe | Dropping an OpenAPI file alone gives an empty test | Fixed | 1 | DSC-13 | batch 1, ad2992b |
| B-8 | Medium | Describe | cURL with a JSON password still ends in a `<…REDACTED>` to-do | Fixed | 1 | DSC-16 | batch 1, ad2992b |
| B-9 | Medium | Review sections | Save draft refused while any field is invalid, without naming the field | Fixed | 6 | REV-37 | batch 1, ad2992b |
| B-10 | Medium | Review sections | Pasting the bypass value into "Hidden value name" stores it, uppercased, in the plan | Fixed | 2 | REV-23 | batch 1, ad2992b |
| B-11 | Medium | Review sections | Review edits lost without warning when leaving through the sidebar | Fixed | 6 | REV-38 | batch 1, ad2992b |
| C-1 | Medium | Verify | Verify never shows "This machine" or "Browser for journeys" readiness rows | Fixed | 4 | VER-04 | batch 4, 872ecb0 |
| C-2 | Medium | Verify | Opening Verify counts against the run limit; the 429 shows as a script syntax failure | Fixed | 4 | VER-05 | batch 4, 872ecb0 |
| C-3 | Medium | Report and downloads | When every request fails, the latency rule is "Met" at p95 0 ms | Fixed | 4 | RPT-03 | batch 4, 872ecb0 |
| C-4 | Medium | Report and downloads | Stopped or out-of-rows run says "2 of 2 pass rules met" while every requirement is Insufficient evidence | Fixed | 4 | RPT-02 | batch 4, 872ecb0 |
| D-1 | Medium | Runs | Runs "Needs attention" never counts failed runs | Fixed | 4 | RNS-03 | batch 4, 872ecb0 |
| D-2 | Medium | Test Library | Opening a saved test logs a false "Script downloaded" event | Fixed | 6 | LIB-04, ACT-03 | batch 2, 54cf738 |
| D-3 | Medium | Integrations and CI publishers | Azure Pipelines connect error (422) echoes the access token | Fixed | 2 | INT-04 | batch 2, 54cf738 |
| D-4 | Medium | Dashboard | Release timeline leaves out CI and imported results | Fixed | 4 | DSH-06 | batch 4, 872ecb0 |
| D-5 | Medium | Activity | Imported/CI-published results and publisher token create/revoke are not audited | Fixed | 6 | ACT-04 | batch 2, 54cf738 |
| E-1 | Medium | Organizations/hosted | Hosted: an invitation link works for anyone signed in when the gateway sends no email | Fixed | 2 | ORG-06 | batch 2, 54cf738 |
| F-2 | Medium | Performance | `GET /api/projects` runs 2 queries per project; every page calls it 4 times | Fixed | 5 | PRF-05 | batch 5, 9b018ad |
| F-3 | Medium | Performance | `GET /api/plans` runs 1 query per plan | Fixed | 5 | PRF-06 | batch 5, 9b018ad |
| G-5 | Medium | Import | Endpoint import returns 500 on wrong-typed HAR/OpenAPI fields | Fixed | 1 † | IMP-11 | batch 3, 64b36bc |
| G-6 | Medium | Exports per tool | JMX exports lose the target port | Fixed | 3 | EXP-13 | batch 3, 64b36bc |
| G-7 | Medium | Exports per tool | Locust export drops the bypass header and makes step rules global | Fixed | 3 | EXP-17 | batch 3, 64b36bc |
| G-8 | Medium | Git/CI framework | Literal secrets in bodies and query parameters exported to Git with no warning | Fixed | 2 | GIT-10 | batch 3, 64b36bc |
| G-9 | Medium | Git/CI framework | Git import keeps step-level secret placeholders as literal header text | Fixed | 2 | GIT-11 | batch 3, 64b36bc |
| G-10 | Medium | Git/CI framework | Made rows' `{run}` tag is always "local" on Jenkins and GitLab | Fixed | 3 | GIT-12 | batch 3, 64b36bc |
| G-11 | Medium | Import | Re-importing PerfAgent's own k6 script breaks `${randomInt}`; fidelity says "preserved" | Fixed | 3 | IMP-04 | batch 3, 64b36bc |
| A-3 | Low | Shell | First Esc in search clears the text instead of closing | Fixed | 6 | SHL-07 | batch 6, 69091d6 |
| A-4 | Low | Shell | Stray dot under the sidebar project picker | Fixed | 6 | SHL-05 | batch 6, 69091d6 |
| A-5 | Low | Accessibility | "Upload logo…" has no keyboard focus ring | Fixed | 6 | A11Y-03 | batch 6, 69091d6 |
| A-6 | Low | Accessibility | Closing "Usage and limits" drops focus to the page | Fixed | 6 | A11Y-05 | batch 6, 69091d6 |
| A-7 | Low | Public pages | Not-found page's tab title says "Projects" | Fixed | 6 | PUB-06 | batch 6, 69091d6 |
| B-12 | Low | Review sections | Server validation messages doubled and in jargon | Fixed | 6 | REV-05 | batch 1, ad2992b |
| B-13 | Low | Review sections | Think time "5 to 1" shown, saved as 5 to 5 | Fixed | 6 | REV-04 | batch 1, ad2992b |
| B-14 | Low | Describe | Postman Authorization and HAR Cookie dropped without notice | Fixed | 1 | DSC-25 | batch 1, ad2992b |
| B-15 | Low | Describe | AI-off messages are developer text | Fixed | 6 | DSC-22, REV-33 | batch 1, ad2992b |
| B-16 | Low | Review sections | "1 rows", "1 users" | Fixed | 6 | REV-11 | batch 1, ad2992b |
| B-17 | Low | Describe | OpenAPI placeholder text leaks into bodies | Fixed | 1 | DSC-26 | batch 1, ad2992b |
| C-5 | Low | Report and downloads | Client report: "95% of responses latency breached…" | Fixed | 6 | RPT-12 | batch 4, 872ecb0 |
| C-6 | Low | Shell | Bell: "1e+02% errors" | Fixed | 6 | SHL-12 | batch 4, 872ecb0 |
| C-7 | Low | Verify | Empty "Sign-in and access" row always shown in Verify | Fixed | 6 | VER-06 | batch 4, 872ecb0 |
| C-8 | Low | Run | Live view "Virtual users / peak 3 / 2" with a browser journey | Fixed | 6 | RUN-03 | batch 4, 872ecb0 |
| C-9 | Low | Run | Journey rules show "Whole test" scope and "< 0.05" instead of 5% | Fixed | 6 | RUN-13, RPT-07 | batch 4, 872ecb0 |
| C-10 | Low | Report and downloads | Next experiment suggests lowering load for a sign-in failure | Fixed | 6 | RPT-08 | batch 4, 872ecb0 |
| D-6 | Low | Shell | Bell shows "passed" (green) when the release is Blocked | Fixed | 4 | SHL-13 | batch 4, 872ecb0 |
| D-7 | Low | Import | Import script: "Error: [object Object]" | Fixed | 6 | IMP-02 | batch 4, 872ecb0 |
| D-8 | Low | Import | Script upload accepts any text as the target URL | Fixed | 6 | IMP-03 | batch 2, 54cf738 |
| D-9 | Low | Server metrics and monitoring | Monitoring dashboard links accept `?auth_token=` | Fixed | 6 | MET-07 | batch 2, 54cf738 |
| D-10 | Low | Integrations and CI publishers | Pipeline demo ignores whitespace-only fields silently | Fixed | 6 | INT-10 | batch 4, 872ecb0 |
| D-11 | Low | Compare | Compare "Swap runs" not kept in the address | Fixed | 6 | CMP-05 | batch 4, 872ecb0 |
| E-2 | Low | Organizations/hosted | Organization export misses keys like `api_key`, `Authorization`, `cookie` | Fixed | 2 | ORG-07 | batch 2, 54cf738 |
| E-3 | Low | Administration | Admin dashboard 500 on a non-ASCII admin header | Fixed | 2 | ADM-03 | batch 2, 54cf738 |
| E-4 | Low | Organizations/hosted | Hosted viewers can use AI routes and spend the AI budget | Fixed | 6 | ORG-03 | batch 2, 54cf738 |
| E-5 | Low | Public pages | `/docs` is blank (CSP blocks Swagger's CDN); `/legacy` loses its fonts | Fixed | 6 | PUB-07, PUB-08 | batch 2, 54cf738 |
| F-4 | Low | Performance | Same API called several times per page | Fixed | 5 | PRF-07 | batch 5, 9b018ad |
| F-5 | Low | Performance | Idle workspace polls 36 times a minute; external runs polled twice | Fixed | 5 † | PRF-08 | batch 5, 9b018ad |
| F-6 | Low | Performance | `/api/health` re-reads all migrations on each call | Fixed | 5 | PRF-09 | batch 5, 9b018ad |
| F-7 | Low | Performance | Large uploads block the server for other users (300–400 ms) | Fixed | 5 | PRF-10 | batch 5, 9b018ad |
| F-8 | Low | Performance | Main bundle grew 17% since the speed work | Fixed | 5 † | PRF-11 | batch 5, 9b018ad |
| G-12 | Low | Import | One machine's part of a split result refused with a vague message | Fixed | 3 † | IMP-07 | batch 3, 64b36bc |
| G-13 | Low | Git/CI framework | Git scan/import ignore bypass and sign-in secrets | Fixed | 3 † | GIT-13 | batch 3, 64b36bc |
| G-14 | Low | Git/CI framework | Zip download drops export warnings | Fixed | 3 | GIT-14 | batch 3, 64b36bc |
| E-6 | Info | Exports per tool | Gatling `#{…}` in plan text not escaped | Fixed | 3 † | EXP-16 | batch 3, 64b36bc |
| E-7 | Info | Share links | Share link `expires_days` accepts `true` and `"7"` | Fixed | 2 † | SHR-04 | batch 2, 54cf738 |
| E-8 | Info | Share links | Malformed share paths get the gateway's 401, not the uniform 404 | Fixed | 2 † | SHR-07 | batch 2, 54cf738 |

Also noted, without a bug ID: the chat checkpoint file `perfagent_chat.db` does not follow `DATABASE_URL` (case SEC-18), and the sign-in token is saved from `token` while the shop returns `access_token` when Try is skipped (case DSC-27, batch 1).

## How to retest a fix

1. The fix lands on `develop` with a test first, as usual. Write the commit hash in **Fixed in** and keep the status Open.
2. Start a scratch PerfAgent from that commit ([runbook](../../development/qa-runbook.md)), and restart the practice shop if the fix touches it.
3. Run every case in **Retest case(s)**, with its script where one is listed. Also rerun the other cases in the same area, to catch side effects.
4. If every retest case passes, set the status to **Fixed** and fill those cases' **Next run** column in [test-cases.md](test-cases.md). If not, set it to **Reopened** with one line on what still fails.
5. A bug is **Closed** only after a full QA run with the fix shows the cases Pass. Use **Won't fix** only with the owner's decision, written in the row.
