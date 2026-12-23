# PerfAgent feature overview

[Back to PerfAgent](../../README.md) · [Feature tracker](feature-tracker.md) (full detail) · [Roadmap](roadmap.md) · [Owner checklist](../getting-started/owner-checklist.md) · [QA run 22 Dec 2026](qa-2026-12-22/README.md)

> **Internal.** Every feature on one page: what it does and where it stands. Updated 23 December 2026. For how each one works and how it was verified, see the [feature tracker](feature-tracker.md).

**Key:** ✅ built and tested on this machine · 🟡 built, still needs one real-world check (owner checklist item in brackets) · 🔶 partly done · ⏳ not built yet

## Where we are

- **Released:** 0.5.2 (on `master`).
- **On `develop`:** features F1–F7, and 74 of the 75 bugs from the [22 December QA run](qa-2026-12-22/README.md) fixed. The last open bug is B-4, which waits for F8.
- **Next release, 0.6.0:** waits for the real-app checks in the [owner checklist](../getting-started/owner-checklist.md), items B–P.
- **Not started:** F8, the secret store. It waits for the answers to owner checklist item H.

## 1. Getting started

| Feature | What it does | Status |
| --- | --- | --- |
| Landing and sign-in | Public front page and sign-in; hosted mode signs in through your gateway | ✅ local · 🟡 hosted sign-in needs the real gateway |
| Demo | A full walkthrough that runs in the browser with no traffic | ✅ |
| Guided tour | Steps that walk you through the real buttons | ✅ (a manual check with Mac VoiceOver is deferred) |
| Sample project | One click adds a finished example project with reports | ✅ |
| First-run checklist | "Get to your first report" progress on Home | ✅ |
| Search (⌘K) | Jump to any project, test, run or screen | ✅ |

## 2. Describe: creating a test

| Feature | What it does | Status |
| --- | --- | --- |
| Quick start (Recommended) | Paste a URL, cURL, HAR, Postman or OpenAPI file and get a draft test | ✅ (accepting real input fixed in the QA batches) |
| Manual (fix it) | Build or correct the test by hand | ✅ |
| Conversation (Beta) | Refine the test by chatting with the AI | ✅ when an AI key is set |
| Test purpose | Release check, planned peak, breaking point, spike, endurance, rate limit or smoke; each sets the load shape | ✅ |
| Seasonal target | "Last year's peak × 2.5" becomes the load target | ✅ |
| Import from cURL, JMeter, HAR, Postman, OpenAPI | Brings existing requests in, with notes on what changed | ✅ |
| One-request preview | Sends one sample request before any load | ✅ |
| Choosing the important requests | Picks the key user flows from recordings | 🔶 partly done |
| Describe accuracy score | Measures whether Describe picks the right requests (98% without AI) | ✅ |

## 3. Review: shaping the test

| Feature | What it does | Status |
| --- | --- | --- |
| Per-journey traffic rates | Each user flow gets its own traffic target | ✅ |
| Test data | Values from files, generated values and values taken from earlier responses | ✅ |
| Response checks | Status, body, JSON field and timing checks | ✅ |
| Requirements | One business requirement per line, each linked to a check or rule | ✅ |
| Pass rules from history | Suggests limits from earlier runs | ✅ |
| Tag rules | One rule for a whole flow, such as every checkout request | ✅ |
| Complex requests | File uploads, XML, polling, OAuth2 client credentials | ✅ |
| Shared pass-rule sets | Reuse agreed rules across tests | ✅ |
| Test data manager | See data files, rows used and rows left | ✅ |
| **F5 Test data at scale** | Generates up to 100,000 rows from a short recipe, made fresh at every run | 🟡 (M) |
| **F6 Bot protection and sign-in** | Gets past Cloudflare and similar blockers with a bypass header; signs test accounts in, including one-time codes and single sign-on | 🟡 (N, O) |

## 4. Browser and other protocols

| Feature | What it does | Status |
| --- | --- | --- |
| Page speed | Opens up to 5 pages in Chrome during the load and measures how fast they load | ✅ |
| **F2 Browser journeys** | Real Chrome users click through sign-in or checkout during the load | 🟡 (J) |
| WebSocket steps | Tests live-update features | ✅ |
| gRPC steps | Tests gRPC services, including streams | ✅ |

## 5. Verify and run

| Feature | What it does | Status |
| --- | --- | --- |
| Verify checklist | Syntax, target, data and sign-in checks before any load is sent | ✅ |
| Request inspector | Every failed request gets a plain "Fix it" note | ✅ |
| Local k6 runs | Run the load from your machine | ✅ |
| Live monitoring | Live charts, logs and stop button; you can leave the page and come back | ✅ |
| Split over several machines | One test shared across up to 20 CI machines | 🟡 (E) |
| Real user limit | Shows how many users this machine can really simulate | 🟡 (F) |

## 6. Reports

| Feature | What it does | Status |
| --- | --- | --- |
| Report, HTML and JSON downloads | Verdict, evidence and per-request results | ✅ |
| Charts | Response time, throughput, errors and more over the run | ✅ |
| Sustained traffic | Shows if and when the load target dipped during the hold | ✅ local · 🟡 hosted CI |
| Failure investigation | Groups failures by request and status | 🔶 partly done |
| Capacity by stage | The highest load that met the rules, and where it first broke | ✅ |
| AI diagnosis | Names the likely cause and the next check | 🔶 partly done |
| Ask about this run | Ask questions in plain words; answers come only from the run's own numbers | ✅ |
| Next experiment | Suggests one follow-up test and creates it as a draft | ✅ |
| **F4 Client report** | Two-page branded report written for the client, with PDF | 🟡 (L) |
| **F7 Share link** | Read-only link for a client that you can take back (hosted only) | 🟡 (P) |

## 7. Releases and dashboards

| Feature | What it does | Status |
| --- | --- | --- |
| Dashboard and release decision | Compares a baseline run with the new one against the release budget | ✅ |
| Release timeline | How performance moved release by release | ✅ |
| Capacity planner | How much load the system can take, from measured runs only | ✅ |
| CI release gate | A pipeline step that blocks a release from a saved report | ✅ |
| Scheduled runs and the notification bell | Regular runs; alerts when a release budget is breached | ✅ (email and Slack-style alerts not built) |
| AI quality | AI accuracy scores and cost | ✅ · 🟡 real-key scores (G) |

## 8. Integrations and CI

| Feature | What it does | Status |
| --- | --- | --- |
| Script generation | Exports k6, Locust, JMeter and Gatling scripts; only k6 runs live | ✅ |
| Git import and export | Keeps the test framework in the client's repository | ✅ |
| GitHub Actions and Azure Pipelines | Start runs on the client's own CI and import the results | ✅ local · 🟡 live CI runs |
| Jenkins and GitLab | Export ready-made pipeline files | ✅ |
| CI run tracking | Follows a pipeline run through restarts and import retries | ✅ |
| **F3 Load regions** | Up to 5 regions running one test together | 🟡 (K) |
| Import existing results | Reads k6, JMeter, Gatling or Locust results and can turn them into a plan | ✅ |
| Migrating k6 scripts | Shows what was kept or changed when importing a script | 🔶 partly done |
| **F1 Server metrics (APM)** | Brings the client's server numbers into the report: Prometheus, Datadog, New Relic, Dynatrace, Azure Monitor | 🟡 (I); local mode only until F8 |

## 9. Teams and security

| Feature | What it does | Status |
| --- | --- | --- |
| Organizations, roles and invitations | Owner, admin, member and viewer; per-project access | ✅ server rules · 🟡 real gateway, MFA and session expiry |
| Usage limits and Activity log | Per-organization limits and an audit trail | ✅ |
| Security safeguards | Secrets hidden before reaching the AI, safe uploads, export clean-up, security headers | ✅ (strengthened in QA batch 2) |
| Hosted k6 runs | PerfAgent runs the load for hosted clients | ⏳ needs a Linux runner and a Postgres staging setup |

## 10. Not built yet

| Item | What it is | Waiting on |
| --- | --- | --- |
| **F8 Secret store** | Safe storage for client secrets and per-project environments; also fixes the last open bug, B-4 | Answers to owner checklist item H |
| More sign-in options | Built-in OIDC sign-in without a gateway, and SSO policy | Staging |
| More scale and tools | Distributed runners, live JMeter and Gatling runs | After hosted k6 |
| Outside alerts | Email, Slack, Jira and Azure Boards | Later |
| Agent hub | Shared entry point for several agents | Permission |

## What next, in order

1. Restart the local servers (8080, 5173, and the practice shop on 8010) on the current `develop`.
2. Answer owner checklist item H (5 minutes). It unblocks F8 and the last open bug.
3. Do one QA pass with the [QA runbook](../development/qa-runbook.md) to confirm the fixes in a real browser.
4. Work through owner checklist items B–P, the real-app checks that 0.6.0 waits for.
5. Release 0.6.0, then build F8.
