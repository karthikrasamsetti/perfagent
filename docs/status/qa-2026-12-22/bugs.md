# PerfAgent bug tracker — QA run of 22 December 2026

> **Internal.** The 75 bugs from the [22 December QA run](README.md), one row each. Steps, evidence and causes are in the area reports ([A](A-shell-home-projects.md) · [B](B-describe-review.md) · [C](C-verify-run-report.md) · [D](D-dashboard-tools.md) · [E](E-security-api-hosted.md) · [F](F-performance-reliability.md) · [G](G-exports-imports-ci.md)). Retest cases are in the [test case catalogue](test-cases.md).

**75 bugs:** 9 High · 28 Medium · 35 Low · 3 Info. All Open.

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
| B-1 | High | Describe | Browser "Copy as cURL" (any Authorization or Cookie header) is refused with a vague message | Open | 1 | DSC-14 |  |
| B-2 | High | Describe | Postman `{{base}}` variables not applied; query parameters and headers dropped | Open | 1 | DSC-12 |  |
| B-3 | High | Review sections | Review request preview shows real passwords from the test data file | Open | 2 | REV-21 |  |
| B-4 | High | Review sections | Client credentials secret stored as a value and returned by the drafts API | Open | F8 | REV-24, REV-40 |  |
| F-1 | High | Performance | Nothing is compressed: 1.55 MB first load, about 11 s on Slow 4G | Open | 5 | PRF-01, PRF-02 |  |
| G-1 | High | Git/CI framework | Sign-in plans with the default sign-in rate cannot be exported (409, 5 vs 5.0) | Open | 3 | GIT-03 |  |
| G-2 | High | Git/CI framework | Secret columns of made rows never reach CI and are not listed as required secrets | Open | 3 | GIT-04 |  |
| G-3 | High | Exports per tool | JMeter and Gatling exports turn `status < 400` into `status == 400` | Open | 3 | EXP-12, EXP-15 |  |
| G-4 | High | Git/CI framework | GitLab job image has no python3, so made rows and browser sign-in fail there | Open | 3 | GIT-05 |  |
| A-1 | Medium | Home | Adding the sample project changes the address to the report, but the page stays on Tests | Open | 6 | HOM-04 |  |
| A-2 | Medium | Public pages | Public pages' main button is 3.9:1 contrast (needs 4.5:1); raw hex, not `--pa-action` | Open | 6 | PUB-02, A11Y-07 |  |
| B-5 | Medium | Describe | "What kind of site is this?" radios lose their checked dot (panel mounted twice, duplicate ids) | Open | 6 | DSC-07, A11Y-11 |  |
| B-6 | Medium | Review sections | Invalid load values (0 users, 0 duration) show no message and the old value is approved | Open | 6 | REV-10 |  |
| B-7 | Medium | Describe | Dropping an OpenAPI file alone gives an empty test | Open | 1 | DSC-13 |  |
| B-8 | Medium | Describe | cURL with a JSON password still ends in a `<…REDACTED>` to-do | Open | 1 | DSC-16 |  |
| B-9 | Medium | Review sections | Save draft refused while any field is invalid, without naming the field | Open | 6 | REV-37 |  |
| B-10 | Medium | Review sections | Pasting the bypass value into "Hidden value name" stores it, uppercased, in the plan | Open | 2 | REV-23 |  |
| B-11 | Medium | Review sections | Review edits lost without warning when leaving through the sidebar | Open | 6 | REV-38 |  |
| C-1 | Medium | Verify | Verify never shows "This machine" or "Browser for journeys" readiness rows | Open | 4 | VER-04 |  |
| C-2 | Medium | Verify | Opening Verify counts against the run limit; the 429 shows as a script syntax failure | Open | 4 | VER-05 |  |
| C-3 | Medium | Report and downloads | When every request fails, the latency rule is "Met" at p95 0 ms | Open | 4 | RPT-03 |  |
| C-4 | Medium | Report and downloads | Stopped or out-of-rows run says "2 of 2 pass rules met" while every requirement is Insufficient evidence | Open | 4 | RPT-02 |  |
| D-1 | Medium | Runs | Runs "Needs attention" never counts failed runs | Open | 4 | RNS-03 |  |
| D-2 | Medium | Test Library | Opening a saved test logs a false "Script downloaded" event | Open | 6 | LIB-04, ACT-03 |  |
| D-3 | Medium | Integrations and CI publishers | Azure Pipelines connect error (422) echoes the access token | Open | 2 | INT-04 |  |
| D-4 | Medium | Dashboard | Release timeline leaves out CI and imported results | Open | 4 | DSH-06 |  |
| D-5 | Medium | Activity | Imported/CI-published results and publisher token create/revoke are not audited | Open | 6 | ACT-04 |  |
| E-1 | Medium | Organizations/hosted | Hosted: an invitation link works for anyone signed in when the gateway sends no email | Open | 2 | ORG-06 |  |
| F-2 | Medium | Performance | `GET /api/projects` runs 2 queries per project; every page calls it 4 times | Open | 5 | PRF-05 |  |
| F-3 | Medium | Performance | `GET /api/plans` runs 1 query per plan | Open | 5 | PRF-06 |  |
| G-5 | Medium | Import | Endpoint import returns 500 on wrong-typed HAR/OpenAPI fields | Open | 1 † | IMP-11 |  |
| G-6 | Medium | Exports per tool | JMX exports lose the target port | Open | 3 | EXP-13 |  |
| G-7 | Medium | Exports per tool | Locust export drops the bypass header and makes step rules global | Open | 3 | EXP-17 |  |
| G-8 | Medium | Git/CI framework | Literal secrets in bodies and query parameters exported to Git with no warning | Open | 2 | GIT-10 |  |
| G-9 | Medium | Git/CI framework | Git import keeps step-level secret placeholders as literal header text | Open | 2 | GIT-11 |  |
| G-10 | Medium | Git/CI framework | Made rows' `{run}` tag is always "local" on Jenkins and GitLab | Open | 3 | GIT-12 |  |
| G-11 | Medium | Import | Re-importing PerfAgent's own k6 script breaks `${randomInt}`; fidelity says "preserved" | Open | 3 | IMP-04 |  |
| A-3 | Low | Shell | First Esc in search clears the text instead of closing | Open | 6 | SHL-07 |  |
| A-4 | Low | Shell | Stray dot under the sidebar project picker | Open | 6 | SHL-05 |  |
| A-5 | Low | Accessibility | "Upload logo…" has no keyboard focus ring | Open | 6 | A11Y-03 |  |
| A-6 | Low | Accessibility | Closing "Usage and limits" drops focus to the page | Open | 6 | A11Y-05 |  |
| A-7 | Low | Public pages | Not-found page's tab title says "Projects" | Open | 6 | PUB-06 |  |
| B-12 | Low | Review sections | Server validation messages doubled and in jargon | Open | 6 | REV-05 |  |
| B-13 | Low | Review sections | Think time "5 to 1" shown, saved as 5 to 5 | Open | 6 | REV-04 |  |
| B-14 | Low | Describe | Postman Authorization and HAR Cookie dropped without notice | Open | 1 | DSC-25 |  |
| B-15 | Low | Describe | AI-off messages are developer text | Open | 6 | DSC-22, REV-33 |  |
| B-16 | Low | Review sections | "1 rows", "1 users" | Open | 6 | REV-11 |  |
| B-17 | Low | Describe | OpenAPI placeholder text leaks into bodies | Open | 1 | DSC-26 |  |
| C-5 | Low | Report and downloads | Client report: "95% of responses latency breached…" | Open | 6 | RPT-12 |  |
| C-6 | Low | Shell | Bell: "1e+02% errors" | Open | 6 | SHL-12 |  |
| C-7 | Low | Verify | Empty "Sign-in and access" row always shown in Verify | Open | 6 | VER-06 |  |
| C-8 | Low | Run | Live view "Virtual users / peak 3 / 2" with a browser journey | Open | 6 | RUN-03 |  |
| C-9 | Low | Run | Journey rules show "Whole test" scope and "< 0.05" instead of 5% | Open | 6 | RUN-13, RPT-07 |  |
| C-10 | Low | Report and downloads | Next experiment suggests lowering load for a sign-in failure | Open | 6 | RPT-08 |  |
| D-6 | Low | Shell | Bell shows "passed" (green) when the release is Blocked | Open | 4 | SHL-13 |  |
| D-7 | Low | Import | Import script: "Error: [object Object]" | Open | 6 | IMP-02 |  |
| D-8 | Low | Import | Script upload accepts any text as the target URL | Open | 6 | IMP-03 |  |
| D-9 | Low | Server metrics and monitoring | Monitoring dashboard links accept `?auth_token=` | Open | 6 | MET-07 |  |
| D-10 | Low | Integrations and CI publishers | Pipeline demo ignores whitespace-only fields silently | Open | 6 | INT-10 |  |
| D-11 | Low | Compare | Compare "Swap runs" not kept in the address | Open | 6 | CMP-05 |  |
| E-2 | Low | Organizations/hosted | Organization export misses keys like `api_key`, `Authorization`, `cookie` | Open | 2 | ORG-07 |  |
| E-3 | Low | Administration | Admin dashboard 500 on a non-ASCII admin header | Open | 2 | ADM-03 |  |
| E-4 | Low | Organizations/hosted | Hosted viewers can use AI routes and spend the AI budget | Open | 6 | ORG-03 |  |
| E-5 | Low | Public pages | `/docs` is blank (CSP blocks Swagger's CDN); `/legacy` loses its fonts | Open | 6 | PUB-07, PUB-08 |  |
| F-4 | Low | Performance | Same API called several times per page | Open | 5 | PRF-07 |  |
| F-5 | Low | Performance | Idle workspace polls 36 times a minute; external runs polled twice | Open | 5 † | PRF-08 |  |
| F-6 | Low | Performance | `/api/health` re-reads all migrations on each call | Open | 5 | PRF-09 |  |
| F-7 | Low | Performance | Large uploads block the server for other users (300–400 ms) | Open | 5 | PRF-10 |  |
| F-8 | Low | Performance | Main bundle grew 17% since the speed work | Open | 5 † | PRF-11 |  |
| G-12 | Low | Import | One machine's part of a split result refused with a vague message | Open | 3 † | IMP-07 |  |
| G-13 | Low | Git/CI framework | Git scan/import ignore bypass and sign-in secrets | Open | 3 † | GIT-13 |  |
| G-14 | Low | Git/CI framework | Zip download drops export warnings | Open | 3 | GIT-14 |  |
| E-6 | Info | Exports per tool | Gatling `#{…}` in plan text not escaped | Open | 3 † | EXP-16 |  |
| E-7 | Info | Share links | Share link `expires_days` accepts `true` and `"7"` | Open | 2 † | SHR-04 |  |
| E-8 | Info | Share links | Malformed share paths get the gateway's 401, not the uniform 404 | Open | 2 † | SHR-07 |  |

Also noted, without a bug ID: the chat checkpoint file `perfagent_chat.db` does not follow `DATABASE_URL` (case SEC-18), and the sign-in token is saved from `token` while the shop returns `access_token` when Try is skipped (case DSC-27, batch 1).

## How to retest a fix

1. The fix lands on `develop` with a test first, as usual. Write the commit hash in **Fixed in** and keep the status Open.
2. Start a scratch PerfAgent from that commit ([runbook](../../development/qa-runbook.md)), and restart the practice shop if the fix touches it.
3. Run every case in **Retest case(s)**, with its script where one is listed. Also rerun the other cases in the same area, to catch side effects.
4. If every retest case passes, set the status to **Fixed** and fill those cases' **Next run** column in [test-cases.md](test-cases.md). If not, set it to **Reopened** with one line on what still fails.
5. A bug is **Closed** only after a full QA run with the fix shows the cases Pass. Use **Won't fix** only with the owner's decision, written in the row.
