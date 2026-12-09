# Plan: real-world testing, browsers, richer dashboards and the runner machine

Status: proposed 2 December 2026. Follows [plan-redesign-and-organizations.md](plan-redesign-and-organizations.md), whose remaining items (O4 execution, built-in sign-in) are folded in below.

## 1. Where PerfAgent really stands on complex APIs

What the engine already supports, checked in the code and in a generated script on 2 December 2026:

| Need | Today |
| --- | --- |
| POST, PUT, PATCH, DELETE with JSON or form bodies | Yes. Nested objects and arrays render correctly |
| Dynamic values in bodies, paths and headers | Yes: `${uuid}`, `${randomInt(1,5)}` (sent as a number), `${randomEmail}`, `${randomString(8)}`, `${timestamp}`, `${sequential}`, `${randomFrom(a,b,c)}`, `${vu}`, `${iter}`, date offsets |
| Test data from a file | Yes: CSV with random, sequential or unique rows (unique stops when rows run out) |
| Chaining (login token, created order ID) | Yes: capture from JSON path, header, cookie or regex; use later as `${name}`; a sign-in can run once per virtual user (own account each) or once for the whole test |
| Checks on responses | Yes: status, JSON field equals, contains, greater or less than, or exists; body contains or doesn't contain; response time |
| Imports | OpenAPI, Postman (with saved responses), HAR, existing k6 scripts |
| GraphQL | Yes |

**What is not proven.** The real-k6 acceptance tests run against a tiny local server that ignores request bodies, has no sign-in and never rejects bad data. So nothing has yet shown, end to end, that a PerfAgent test logs in, sends a correct nested body, gets a `201`, captures the new ID, uses it, and fails clearly when the server rejects the data. That is the doubt to remove first.

**Gaps for complex endpoints:**
- File upload (multipart).
- XML, SOAP or raw text bodies.
- Waiting until a status changes, for example polling an order until it is `completed`.
- Picking a random item from a list in a response.
- Branching on a response.
- Refreshing a token when it expires.
- An OAuth2 client-credentials helper.
- Signed requests (HMAC, AWS SigV4).
- Response checks against the OpenAPI schema.
- JMeter (`.jmx`) and cURL import.
- WebSocket and gRPC.
- Browser tests.

## 2. Product direction: a guided flow for clients who are not performance testers

Agreed with the owner on 2 December 2026. The current Describe, Review, Verify, Run and Report flow works well for a performance tester, but uses their vocabulary throughout (executors, arrival rates, thresholds). A client team should get a trustworthy answer without learning that vocabulary.

**Guided flow (new, three screens):**
1. **Connect your site:** a base URL, plus any of API docs (OpenAPI, Postman), a HAR recording of a real session, an access log or analytics export, and test credentials.
2. **The agent explores and proposes.** It calls each endpoint as one user (section 2a) and learns:
   - what each endpoint needs: sign-in, required fields, IDs that come from earlier responses;
   - what a correct response looks like.

   It then proposes the main transactions in plain words ("Sign in, search, add to cart, checkout"), each with its evidence. It proposes the mix and peak rate from logs or analytics when given, and otherwise asks two or three questions (busiest hour, orders per hour). It drafts the requirements. The client approves or edits.
3. **Run and read the answer:** a one-user check, then the load test, then the answer-first report written for the client:
   - how much load each transaction held;
   - where it broke;
   - the likely cause (with server metrics when connected);
   - what to do next.

**Expert flow:** today's screens stay for performance testers. Both flows produce the same plan, so a client can start guided and hand over to an expert, or the other way round.

**2a. Exploring safely**
- **Read requests (GET):** may be sent to any site the organization has verified.
- **Write requests (POST, PUT, PATCH, DELETE):**
  - only on sites marked as test or staging;
  - one request each, with generated test data;
  - every write the agent wants to send is shown first and needs approval.
- **Production:** never gets writes without explicit permission.
- **Secrets:** masked in everything shown or sent to the AI (already done by the guarded provider).

**2b. Where accuracy comes from.** The script matters less than the workload model. Sources, best first:
1. Access logs or analytics for the real mix and the busiest hour.
2. Monitoring or APM.
3. A HAR recording of a real session.
4. API docs, which say what exists but not what is used.

Each run also needs unique data, correct chaining, think time, a warm-up, a check that the load generator itself was not overloaded, and a repeat run to confirm the result is stable.

**2c. Market check (2 December 2026).** Grafana now generates k6 scripts from plain language (Grafana Assistant) and records browser flows with automatic correlation (k6 Studio 2.0). Speedscale replays recorded production traffic. Loadmill builds flows from captured traffic or specs. Most tools stop at "a script was generated". PerfAgent's difference should be:
- an agent that proves each transaction works before load;
- a workload model built from the client's real traffic;
- an answer written for the client, not a script.

## 3. Next items, in order

**G1–G4 come first** (guided flow and proof); the R items follow.
- **G1. Practice API:** the realistic shop from R1 below. It serves as the proof, as the demo for prospects, and as the guided flow's sample.
- **G2. Agent exploration:** endpoint calls under the 2a rules, building on `preflight.py`, `dynamize.py` and `request_data.py`. It works out sign-in, required fields and chaining, and shows a request inspector.
- **G3. Transaction finder and workload model:** reads access logs, analytics exports, HAR and docs, and proposes the transactions, mix and peak rate.
- **G4. Guided mode screens** (Connect, Proposal, Answer) on top of the existing plan and runs.
- **G5. Client-facing report and a pitch page** ("know where your site breaks before your customers do"), and a "performance health check" offer for prospects.
  - **Done 3 December 2026 (first part):**
    - The landing page has "No performance tester? Start with a health check": what you give, what PerfAgent works out, what you get, and **Start a guided test** and **Ask for a health check**. The hero links to it.
    - The guided answer has **Download the report to share** (the existing HTML report).
  - **Done 3 December 2026 (second part):**
    - **One-page client summary:** `GET /api/runs/{id}/summary?client=…` (`analyzer/client_summary.py`). It says "Prepared for" the client and leads with the answer: plain words, key numbers, load held, slowest requests, requirement outcomes, what to test next. A real run printed to exactly one A4 PDF page with no errors. The page's security policy allows only its own Print script, by hash.
    - **Links:** "One-page summary to share" on the guided answer, and **Client summary (one page)** in the workspace report menu.
    - **The written offer:** [docs/business/health-check-offer.md](../business/health-check-offer.md), with prices left for the owner.

### R1. Prove it on a real-shaped API
- **Practice API** shipped with PerfAgent: a small shop.
  - **Behaviour:** JWT login with refresh, sign-up that rejects duplicate emails, a nested order `POST` that validates every field and returns `201` with an ID, an idempotency key, pagination, an order that becomes `completed` after a delay, a file upload and a rate limit.
  - **Where it runs:** locally and in CI.
- **End-to-end acceptance test:** an OpenAPI import goes through Describe, Review, Verify, a real k6 run and the Report. It must show the captured IDs used, validation errors caught, and the check pass rate.
- **Request inspector in Verify:** for each step, the exact request sent (values filled in, secrets masked), the response, which checks passed and what was captured. This is how a tester trusts a complex test.
- **Pilot on one of your real staging APIs** (your choice of target), one user first, then a small load.

### R2. Complex request coverage

Bounded polling, fixed repeats, random item capture, and local or CI OAuth2 client credentials are integrated. Multipart uploads, raw and XML bodies, cURL paste, and JMeter file import are integrated. See [R2a advanced steps](../archive/finished-plans/r2a-steps.md) and [R2b request coverage](../archive/finished-plans/r2b-bodies-import.md).

Paced multi-step journeys now allow for requests from journeys still in flight at the end of steady state. Reports disclose the original target and the allowance. The guided flow can also use journeys per second when the input measures journey starts.

**Found by G1, both fixed on 2 December 2026:**
- A step can run **once per virtual user**. Each user signs in with its own data row and keeps its token; a failed sign-in is retried on the next iteration. Review warns when a shared, once-for-the-test sign-in uses data-file accounts.
- Generated scripts no longer download anything while they run. CSV and TSV files are read by a parser written into the script, checked against Python's CSV reader on real k6, and `${uuid}` uses k6's built-in `crypto.randomUUID()`.

In order of how often clients need them:
1. Signed requests.
2. Per-environment variables and a secret store for credentials, including managed-worker delivery.

OpenAPI imports can add a k6 check for the documented JSON response shape. Review shows the shape before approval. The check covers required fields, primitive types, objects, and arrays for an explicitly documented single success response. Combinators, formats, and other unsupported constraints produce an import warning.

### R3. Browser tests
- **Hybrid tests:** a few real browsers on the key pages, while many API users create the load. Use the k6 browser module, so it stays one engine with one report.
- **Page measures:** load time, Largest Contentful Paint, Interaction to Next Paint, Cumulative Layout Shift and failed page requests.
- **How journeys are built:** from steps you describe, or a recorded HAR, which is already imported for API steps.
- **Cost:** browsers are heavy, roughly one browser user per half to one CPU, so they run on the runner machine (section 4).

### R4. Other tools
- **k6 stays the engine that runs tests.** JMeter, Gatling and Locust scripts can already be exported.
- **Import JMeter plans** (R2), so clients can bring existing tests.
- **Results from JMeter, Gatling or Locust runs in a client's own CI** can be read in, the way k6 summaries are today.
- Running other engines inside PerfAgent is not planned unless a client requires it.

### R5. Dashboard and report charts

The local Run screen, Report screen, and HTML report now include the within-run charts for recorded measurements. See [R5 implementation and coverage](../archive/finished-plans/r5-charts.md).

- **Within one run:**
  - response time over time (p50, p95, p99) with virtual users overlaid;
  - throughput against users;
  - errors over time by status code and error type;
  - latency distribution (histogram);
  - a per-endpoint table with a sparkline each;
  - slowest endpoints;
  - check pass rate per check;
  - data sent and received.
- **Capacity curve:** load against p95, marking where it bends.
- **Across runs:**
  - per-endpoint trend by release;
  - requirement compliance over time;
  - side-by-side overlays of two runs;
  - a calendar of runs and outcomes.
- **Server side:** CPU, memory and database from the monitoring connection, overlaid on the run timeline, so slowdowns line up with their cause.
- **Browser:** page measures over time.

### R6. Hosted runner (O4 execution)
- **Isolated runs:** each run in its own container on the runner machine. `runner/docker_worker.py` exists as a starting point.
- **Fixed outgoing IP address,** so clients can allowlist the load source.
- **Address pinned** after the verified-site check (closes the known gap from O4).
- **Live results streamed back** to the app.
- **Stop button** that works within seconds.

### R7. Built-in sign-in (item 5)
- **Direct Microsoft and Google sign-in,** tested against a local test identity provider.
- **Needed for:** hosted clients without their own sign-in gateway.

### R8. Bigger tests later
- Several runner machines for one test.
- Runs from more than one region.
- Scheduled runs.
- Alerts when a trend breaks.

## 4. Screens

**Existing, to be extended:**
- **Describe:** practice API as a sample; JMeter and cURL import.
- **Review:** wait-until, loop and pick-from-list steps; multipart and XML bodies; environment variables and secrets; browser steps.
- **Verify:** the request inspector.
- **Live run:** time-series charts.
- **Report:** charts from R5 and browser page measures.
- **Dashboard:** run calendar, per-endpoint trends, compliance.
- **Compare:** overlays.
- **Organization settings:** runner status and the outgoing IP to allowlist.

**New:**
- **Environments and secrets** (per project).
- **Runner** (admin: machines, capacity, current runs).
- **Browser journey editor** (inside Review).
- **Practice API guide** (a short tour that builds a real test against it).

## 5. Runner machine (for the hosted runner, R3 and R6)

Rules of thumb for k6:
- **API tests:** one CPU drives roughly 500 to 1,000 simple API users. Memory is 1 to 5 MB per user, more with large bodies or data files.
- **Browser tests:** each browser user needs about half to one CPU and 0.5 to 1 GB of memory.

**The t3 family is burstable.** It runs at full CPU only while it has credits, so a long load test can slow the load generator itself and distort results. That is fine for the app server and a pilot. For real tests, use a compute-optimised machine (c6i or c7i), started only while tests run.

**Recommended:**

| Machine | Purpose | Size | Runs |
| --- | --- | --- | --- |
| App server | PerfAgent and PostgreSQL | t3.medium (2 vCPU, 4 GiB), 50 GB gp3 disk | Always on |
| Runner | k6 and browsers, one container per run | c6i.xlarge or c7i.xlarge (4 vCPU, 8 GiB), 30 GB gp3. Use c6i.2xlarge (8 vCPU, 16 GiB) for tests above about 2,000 users or more than 5 browsers | Only during tests |

**Pilot on a single machine:** t3.xlarge (4 vCPU, 16 GiB) from the price list. Turn on "unlimited" CPU credits and keep tests under about 30 minutes.

**For all machines:**
- Ubuntu 24.04 LTS, Docker installed.
- An Elastic IP on the runner, so clients can allowlist the load source.
- **Inbound:** HTTPS (443) to the app only, behind the sign-in gateway or load balancer. SSH only from the office IP. Nothing to the runner.
- **Outbound:** HTTPS to targets.
- No extra cloud permissions needed.
- Data sent out of AWS (load requests) is billed per GB on top of the machine price.
