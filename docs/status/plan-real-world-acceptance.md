# Plan: prove PerfAgent on real apps before 0.6.0

Status: started 17 December 2026. The owner asked whether we are confident enough. We are not yet. Every end-to-end proof so far ran against sites we built (the practice shop on 8010 and small test fixtures). This plan closes that gap and sets the bar for calling it done.

Hands-on guide: [real-world-check.md](../getting-started/real-world-check.md). Apps: [`real-world/docker-compose.yml`](../../real-world/docker-compose.yml).

## 1. Where we stand

| Area | Proven | Not proven |
| --- | --- | --- |
| Building tests | 1,575 backend tests; real k6 against the practice shop (sign-in, chaining, uploads, XML); the shop's own counts match the report | Any site we did not write: real sign-in (JWT in nested JSON, cookies with CSRF, OAuth), large real OpenAPI files, browser-recorded HAR, GraphQL on a real server, odd error replies |
| Safety | Load only to verified sites in hosted mode; writes need approval in exploring; secrets hidden from the AI | Behaviour with real traffic and real secrets in HAR files |
| Security | Own review on 11 Dec: 4 high findings, all fixed; rate limits | Secret store (finding 10); DNS rebinding window on verified sites; rate limits per process only; no outside scan or test |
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

## 4. When we can say "confident"

- Every tier A app: a test built in at least two ways runs Verify, smoke and a load test with no failures we cannot explain.
- Juice Shop's own count matches the report within 1%.
- Tier B: Verify passes with one user on all three sites.
- Every bug found in R1 and R2 is fixed with a test, or listed here with a reason.
- AI: the plan set with the real model scores at least as well as the rules planner, and no describe or verify case fails a must-pass check.
- Security: the secret store and the DNS pin are done, ZAP reports no high alerts, and the dependency scans are clean or each item is explained.
- Then release 0.6.0. Hosted mode still waits for staging and the outside test.

## 5. Results

Fill in as each step finishes.

| Step | Date | Result |
| --- | --- | --- |
| R1 Juice Shop | | |
| R1 Gitea | | |
| R1 Keycloak | | |
| R1 Saleor | | |
| R2 public sites | | |
| R3 counts | | |
| R4 AI scores | | |
| R5 security | | |
| R6 one machine | | |
| R7 staging | | |
