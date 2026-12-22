# Plan: prove PerfAgent on real apps before 0.6.0

Status: started 17 December 2026. The owner asked whether we are confident enough. We are not yet. Every end-to-end proof so far ran against sites we built (the practice shop on 8010 and small test fixtures). This plan closes that gap and sets the bar for calling it done.

Hands-on guide: [real-world-check.md](../getting-started/real-world-check.md). Apps: [`real-world/docker-compose.yml`](../../real-world/docker-compose.yml).

## 1. Where we stand

| Area | Proven | Not proven |
| --- | --- | --- |
| Building tests | 1,575 backend tests; real k6 against the practice shop (sign-in, chaining, uploads, XML); the shop's own counts match the report | Any site we did not write: real sign-in (JWT in nested JSON, cookies with CSRF, OAuth), large real OpenAPI files, browser-recorded HAR, GraphQL on a real server, odd error replies |
| Safety | Load only to verified sites in hosted mode; writes need approval in exploring; secrets hidden from the AI | Behaviour with real traffic and real secrets in HAR files |
| Security | Own review on 11 Dec: 4 high findings, all fixed; rate limits; ZAP baseline scan with no failures (17 Dec); verified sites pin the checked address | Secret store (finding 10); rate limits per process only; no outside penetration test |
| Our own speed | Before/after numbers in [app-speed-2026-12.md](app-speed-2026-12.md) | How many virtual users one machine drives before the load generator is the bottleneck |
| AI quality | Evaluation sets for plan, describe, report and verify; AI judge | Regular scores with the real model; cases taken from real APIs |
| Hosted and CI | Built and tested with simulations | Live GitHub and Azure runs; hosted sign-in; staging |

## 2. Where we test, and how hard

Only apps we run ourselves get load. Sites run by others get one user, for checking and never for load.

| Tier | Targets | Allowed |
| --- | --- | --- |
| A. Local real apps (Docker, this machine) | OWASP Juice Shop (8021), Gitea (8022), Keycloak (8023), Saleor (8024, optional) | Everything, including load tests |
| B. Public practice sites | Grafana QuickPizza, restful-booker, Swagger Petstore | Verify and a 1-user smoke run only. Never Start load test |
| C. The company's staging app | Owner to choose, with written permission | Verified in PerfAgent first, then the full flow |

What each tier A app tests that the practice shop does not:

| App | What is new for PerfAgent |
| --- | --- |
| Juice Shop | Sign-in token nested in the reply (`authentication.token`), a basket ID from sign-in, an Express app with its own Prometheus `/metrics` to compare counts |
| Gitea | A real 300+ operation Swagger 2.0 file, Basic auth and API tokens, cookie and CSRF sign-in in a browser-recorded HAR, writes that create real objects |
| Keycloak | OAuth2 client credentials and password grant, form-encoded bodies, a CPU-heavy endpoint (password hashing) for a breaking-point test |
| Saleor | GraphQL queries and mutations on a real server, token from `data.tokenCreate.token` |

## 3. Steps

**R1. Local real apps (owner runs the guide, Claude fixes what breaks).** For every tier A app, try at least two ways of building the test (Quick start with cURL, OpenAPI import, HAR import, Manual, Conversation). Then Verify, smoke, a short load test and the report. Record every surprise in the guide's notes table. Each bug gets a test that reproduces it before the fix.

**R2. Public practice sites, one user.** Import and Verify only. This checks HTTPS, real networks, CDNs and other people's error pages.

**R3. Do the numbers match?** On Juice Shop, compare the report's request count with the app's own `/metrics` count for the same run. Allow 1% for requests still in flight when the run stops.

**R4. AI quality with the real model.** Run every evaluation set with the configured key and `--save`, so scores show on the AI quality screen:

```bash
.venv/bin/python -m perfagent.evaluation.run --planner ai --save --json eval-plan.json
.venv/bin/python -m perfagent.evaluation.run --set describe --save
.venv/bin/python -m perfagent.evaluation.run --set report --save
.venv/bin/python -m perfagent.evaluation.run --set verify --save
.venv/bin/python -m perfagent.evaluation.run --judge --save      # one extra AI call per case
```

Then turn each tier A app into a new case under `src/perfagent/evaluation/cases/` and `describe_cases/`, so the AI is scored on real APIs and not only made-up ones. Re-run at every release.

**R5. Security.**
- Build the secret store (finding 10; questions in [secret-store-plan.md](../development/secret-store-plan.md)).
- Pin the checked address for verified sites (the DNS rebinding window).
- Re-run bandit, pip-audit and npm audit.
- Run an OWASP ZAP baseline scan against a scratch PerfAgent on 8091:

  ```bash
  docker run --rm -t ghcr.io/zaproxy/zaproxy:stable zap-baseline.py -t http://host.docker.internal:8091
  ```

- Before hosting for clients, book an outside penetration test.

**R6. One machine's limit.** On Juice Shop, step from 50 to 500 virtual users. Note where PerfAgent's own CPU or memory, not the app, limits the run. Then put a warning in Review above that number.

**R7. Tier C.** The owner picks the staging app. Verify it in PerfAgent, then run the full flow.

## 3a. Scale: what limits one run today

Measured on 17 December 2026 on a 10-core, 16 GB Mac, before S1. The figures below are the limits S1 and S2 fixed (see the tracker). The benchmark fed k6-style results into PerfAgent's reader with no servers and no traffic. Rerun the measurement after S1.

| Part | Today | Limit |
| --- | --- | --- |
| Reading k6's results | Every request arrives as about 13 JSON lines on k6's output; PerfAgent parses about 35,000 requests per second on one core | Not the first limit |
| Live summary (`stats/aggregator.py`) | Every response time is kept in Python lists (overall, per request, and 7 timing phases), and the live summary re-reads all of them up to 4 times a second | 250,000 requests: 112 ms per refresh, 112 MB. 1 million: 369 ms, 349 MB. 2 million: 858 ms, 601 MB, still growing. **Beyond about 1 million requests per run, the live view lags and memory grows by about 300 MB per million.** That is 1,000 requests per second for about 17 minutes, so a 1-hour soak at that rate is at risk |
| Open files | k6 needs at least one connection per virtual user. PerfAgent does not raise the open-files limit for k6, and a macOS terminal often starts at 256 | Above a few hundred virtual users, k6 can fail with "too many open files", depending on how the server was started |
| k6 itself | Roughly 1–5 MB per virtual user for API scripts (k6's own guidance) | 1,000 virtual users fit on this machine. Several thousand need a bigger machine or more machines |
| Where load comes from | One machine, or one CI job, per run | No way yet to split one test over several machines |

**Scale work, in order:**
- **S1. Constant-memory live summary.** Replace the stored lists with fixed-size histograms, so memory and refresh time stay flat however long the run. Keep k6's own end-of-run summary for exact final percentiles. Drop the timing-phase lines that the report does not use.
- **S2. Load-machine safety.**
  - Raise the open-files limit for k6.
  - Before a run, estimate memory and connections for the planned virtual users, and warn when this machine cannot drive them.
  - During the run, show the load machine's CPU and memory. When it, and not the site, was the bottleneck, say so in the report.
- **S3. Split a test over several machines.** k6 supports execution segments (`--execution-segment`). Start N segments as N jobs in the GitHub or Azure pipelines we already drive (a job matrix), or on N runner machines, then merge their results into one report. This is the cheapest path to tens of thousands of virtual users.
- **S4. Measure the real limit** (R6) on Juice Shop with 1,000, 2,000 and 5,000 virtual users after S1 and S2.

## 3b. Ready for a client project

**Before the first client:**
- R1–R3 above pass.
- S1 and S2 are done.
- **A pilot on one client's test environment.** An experienced tester checks every script, and the same test runs in the client's existing tool (JMeter or similar) to confirm the numbers agree.
- **Paperwork kept with each project:**
  - written permission;
  - the environment (test, not live, unless agreed);
  - time windows and contacts;
  - test accounts and data;
  - notice to the client's hosting or CDN provider where they require it;
  - the load machines' addresses, for the client's firewall or bot protection to allow.

**Features that make PerfAgent stronger for clients, after S1–S3:**
1. Server-side cause: Datadog, New Relic, Dynatrace and Azure Monitor next to the existing Grafana and Prometheus.
2. Multi-step browser journeys (sign in, search, buy) alongside the existing single-page speed checks.
3. Load from several regions (follows S3).
4. A client-ready report: company logo, PDF, and an executive summary page.
5. Test data at scale: thousands of unique accounts from a file or generated, with a check before the run that there are enough.
6. Bot protection and single sign-on handling: documented bypass headers, MFA test accounts, session reuse.
7. Run comparison across releases for a client (exists), plus a shareable read-only link for the client.
8. The secret store, so client credentials never sit in plans.

## 4. When we can say "confident"

- Every tier A app: a test built in at least two ways runs Verify, smoke and a load test with no failures we cannot explain.
- Juice Shop's own count matches the report within 1%.
- Tier B: Verify passes with one user on all three sites.
- Every bug found in R1 and R2 is fixed with a test, or listed here with a reason.
- AI: the plan set with the real model scores at least as well as the rules planner, and no describe or verify case fails a must-pass check.
- Security: the secret store and the DNS pin are done, ZAP reports no high alerts, and the dependency scans are clean or each item is explained.
- Then release 0.6.0. Hosted mode still waits for staging and the outside test.

## 5. Tracker

Done, next and left, in priority order. Update this table whenever an item changes. The owner's items, step by step, are in [owner-checklist.md](../getting-started/owner-checklist.md).

| # | Item | Status | Who | Notes |
| --- | --- | --- | --- | --- |
| S1 | Constant-memory live summary | **Done** 17 Dec | Claude | `stats/samples.py`: exact up to 10,000 values per series, then a log histogram within 0.5%. At 2 million requests a refresh went from 858 ms and 601 MB to 1 ms and 31 MB. The refresh also backs off when it gets expensive |
| S2a | Raise the open-files limit for k6 | **Done** 17 Dec | Claude | `runner/load_machine.py`; up to 65,536, or 10,240 if refused |
| S2b | "This machine" row before a run | **Done** 17 Dec | Claude | Verify → Before you run. It estimates memory and connections for the planned users, and warns without blocking |
| S2c | Load machine's CPU and memory during the run; say in the report when the load machine was the bottleneck | **Done** 17 Dec | Claude | `LoadMachineMonitor` samples k6 with `ps` and the machine's load average every 5 s. The live run line shows the load machine's CPU. Two full readings in a row (85% of all cores, load ≥ 1 per core, or 85% of memory) add the high finding "The load machine was the bottleneck" to the report |
| R1 | Real apps in Docker (Juice Shop, Gitea, Keycloak, Saleor) | **In progress** | Owner runs the guide, Claude fixes | [real-world-check.md](../getting-started/real-world-check.md) |
| S3 | Split one test over several machines (k6 execution segments as CI jobs) | **Built** 17 Dec; live pipeline check waiting | Claude built; owner runs one live GitHub or Azure run | **Machines** (1–20) in the run dialog. GitHub runs a job matrix and Azure runs `strategy: parallel`, then a results job merges with `scripts/merge_k6.py` into the usual artifact. Real k6 split into 2 parts gives exactly the same counts as 1 machine. Note: k6 1.3 ignores `K6_EXECUTION_SEGMENT`, so the collector passes the flags itself |
| S3-live | One real GitHub run with Machines = 2 | **Next** | Owner | Export the framework again first |
| R2 | Public practice sites, one user | Waiting | Owner | Part 5 of the guide |
| R3 | Report count matches Juice Shop's own count | Waiting | Owner | Part 1 of the guide |
| S4 / R6 | Measure the real limit at 1,000, 2,000 and 5,000 users on Juice Shop | Waiting | Owner | Needs R1's Juice Shop setup |
| S5 | Split local runs over your own runner machines (no CI) | Later | Claude | Only if needed; CI splitting covers most cases |
| R4a | Real apps as plan evaluation cases | **Done** 17 Dec | Claude | Cases 12–15 (Juice Shop, Gitea, Keycloak, Saleor). They found a real bug: requests that share an address (every GraphQL operation is POST `/graphql/`) all got the last one's body. Fixed with one matcher (`planner/spec.step_endpoints`: by step name, then by order) used everywhere; AI drafts that merge such requests are sent back. Captures now bind a reply field whose name is exactly the value (`authentication.bid`, `data.tokenCreate.token`). New expectations `own_bodies` and `blocking_findings`. Rules planner: 100% over all 15 cases. Describe cases 14–16 (Juice Shop, Gitea, Keycloak) found three more gaps in rules Describe, now fixed: a read is also found by its description ("profile" → `userinfo`), requests are ranked by their own parameter (so listing issues comes before creating one) with a parent item read first, and signing out is chosen, last, when the notes say users sign out. Rules Describe: 99% over 16 cases (the one miss, `iot-telemetry`, was already there) |
| R4b | Every evaluation set with the real AI key, `--save` | Waiting | Owner | Commands in R4 above |
| R5a | Scans: ZAP baseline, pip-audit, npm audit, bandit | **Done** 17 Dec | Claude | ZAP baseline on a scratch server: 0 failures, 63 passes, 5 header warnings. Fixed: every reply now sends `Permissions-Policy`, `Cross-Origin-Opener-Policy` and `Cross-Origin-Resource-Policy` (checked in Chrome on the real app). `script-src 'unsafe-inline'` was removed in R5e. Left as is: inline styles (React style attributes; styles cannot run code) and `Cross-Origin-Embedder-Policy` (adds risk, protects nothing we load). pip-audit: only orjson's 4 advisories (no fix released); our code no longer imports orjson and `tests/test_fastjson_safety.py` keeps it that way. bandit clean, npm audit 0 |
| R5b | Pin the checked address for verified sites | **Done** (already) | Claude | `api/targets.fetch_proof` connects to the address it checked, with SNI; managed egress does the same. The old note about a rebinding window was out of date |
| R5c | Secret store (finding 10) | Waiting | Owner answers 7 questions, then Claude | [secret-store-plan.md](../development/secret-store-plan.md) |
| R5d | Outside penetration test | Later | Owner | Before hosting for clients |
| R5e | Drop `script-src 'unsafe-inline'` | **Done** 17 Dec | Claude | The 25 inline handler attributes the workspace controller wrote are now `data-act` names run by one listener. The workspace page sends `script-src 'self'`; only `/legacy` keeps the old policy, and the client summary sends its own (print script by hash). The browser smoke suite now serves the real policies and fails on any blocked script, and a test fails if frontend code writes an `on...=` attribute again |
| C1 | Pilot on one client's test environment, cross-checked with their tool | Later | Owner | After R1–R3 |
| R7 | Company staging app | Later | Owner | |
| F1 | Server metrics from the client's APM (Datadog, New Relic, Dynatrace, Azure Monitor) | **Built** 18 Dec: all 8 batches; live vendor checks wait for read-only accounts | Claude | [plan-f1-apm.md](plan-f1-apm.md). Batch 1: shared source interface, guarded outbound calls, Prometheus moved onto it, peak and per-minute values, late-data flag. Batch 2: settings per project with sealed keys and a 15-minute test query (local mode only). Batch 3: the report says whether the server was the bottleneck (worst client minute against the server's p95, CPU and database time for the same minute), a refresh for late data, and a minute-by-minute chart. Batch 4: the **Server metrics** card on Integrations (Prometheus) and the report section in the app. Batch 5: Datadog. Batches 6–8: New Relic, Dynatrace, Azure Monitor |
| F2–F8 | Client features in 3b (APM, browser journeys, regions, client report, test data at scale, bot protection and single sign-on, share link, secret store) | Later | | In 3b order |
| F3 | Load from several regions | **Built** 21 Dec: batches 1–6 | Claude | [plan-f3-load-regions.md](plan-f3-load-regions.md). Project settings → *Load regions* (up to 5; runner labels or agent pool, weight, machines); GitHub matrix or Azure job per region with one shared start time; *By region* table and findings in the report. Also fixed: merged S3 results could not be imported at all (CiEvidence refused `parts`) |
| F3-live | One GitHub run from two regions | Waiting | Owner | Item K in [owner-checklist.md](../getting-started/owner-checklist.md) |
| F4 | Client-ready report | **Built** 21 Dec: batches 1–6 | Claude | [plan-f4-client-report.md](plan-f4-client-report.md). Two-page client report (executive summary, then details), one-click PDF with headless Chrome in local mode, per-project branding (logo, accent, names, footer) also on the full HTML report |
| F4-look | Owner reviews a branded PDF | Waiting | Owner | Item L in [owner-checklist.md](../getting-started/owner-checklist.md) |
| F5 | Test data at scale | **Built** 21 Dec: batches 1–6 | Claude | [plan-f5-test-data.md](plan-f5-test-data.md). Review → *Make rows* (up to 100,000 rows from a recipe, made fresh at each run), uploads up to 25 MiB, *Enough rows* check that stops a run sure to run out, rows made on the CI runner. Also fixed: each-row-once gave every machine the same rows |
| F5-live | A full run with made rows on a real app | Waiting | Owner | Item M in [owner-checklist.md](../getting-started/owner-checklist.md) |
| F6 | Bot protection and sign-in | **Built** 22 Dec: batches 1–6 | Claude | [plan-f6-bot-protection-sso.md](plan-f6-bot-protection-sso.md). Proven on the practice shop with real k6 and Chrome: a Cloudflare-style block stops the run and the bypass header passes; MFA accounts sign in once each; Chrome signs accounts in through the PKCE identity provider with a TOTP code and the load reuses the sessions; the exported CI helper does the same from the CSV |
| F6-live | A real site behind bot protection, and a real identity provider with TOTP | Waiting | Owner | Items N and O in [owner-checklist.md](../getting-started/owner-checklist.md) |
| F7 | Share link for the client | **Built** 22 Dec: batches 1–5 | Claude | [plan-f7-share-link.md](plan-f7-share-link.md). Hosted only. Read-only snapshot of the client report or a release comparison at `/share/{token}`; hashed token shown once; 1–90 day expiry, revoke, per-project list with open counts, organization off switch; uniform 404, per-address limits, no-referrer and noindex, writes in the link's own organization (tested) |
| F7-look | Owner opens a link as a client would | Waiting | Owner | Item P in [owner-checklist.md](../getting-started/owner-checklist.md) |
| F2 | Multi-step browser journeys (sign in, search, buy) beside the API load | Built | | All 7 batches built and proven on the practice shop in real Chrome; a run on a real app is still to do ([plan](plan-f2-browser-journeys.md)) |
