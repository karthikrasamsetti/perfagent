# Plan: real-world testing, browsers, richer dashboards and the runner machine

Status: proposed 2 December 2026. Follows [plan-redesign-and-organizations.md](plan-redesign-and-organizations.md), whose remaining items (O4 execution, built-in sign-in) are folded in below.

## 1. Where PerfAgent really stands on complex APIs

What the engine already supports, checked in the code and in a generated script on 2 December 2026:

| Need | Today |
| --- | --- |
| POST, PUT, PATCH, DELETE with JSON or form bodies | Yes. Nested objects and arrays render correctly |
| Dynamic values in bodies, paths and headers | Yes: `${uuid}`, `${randomInt(1,5)}` (sent as a number), `${randomEmail}`, `${randomString(8)}`, `${timestamp}`, `${sequential}`, `${randomFrom(a,b,c)}`, `${vu}`, `${iter}`, date offsets |
| Test data from a file | Yes: CSV with random, sequential or unique rows (unique stops when rows run out) |
| Chaining (login token, created order ID) | Yes: capture from JSON path, header, cookie or regex; use later as `${name}`; login can run once per user |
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

## 2. Next items, in order

### R1. Prove it on a real-shaped API (first)
- **Practice API** shipped with PerfAgent: a small shop.
  - **Behaviour:** JWT login with refresh, sign-up that rejects duplicate emails, a nested order `POST` that validates every field and returns `201` with an ID, an idempotency key, pagination, an order that becomes `completed` after a delay, a file upload and a rate limit.
  - **Where it runs:** locally and in CI.
- **End-to-end acceptance test:** an OpenAPI import goes through Describe, Review, Verify, a real k6 run and the Report. It must show the captured IDs used, validation errors caught, and the check pass rate.
- **Request inspector in Verify:** for each step, the exact request sent (values filled in, secrets masked), the response, which checks passed and what was captured. This is how a tester trusts a complex test.
- **Pilot on one of your real staging APIs** (your choice of target), one user first, then a small load.

### R2. Complex request coverage
In order of how often clients need them:
1. Wait-until steps and loops.
2. Token refresh and an OAuth2 client-credentials helper.
3. Random item from a response list.
4. Multipart upload.
5. XML and raw bodies.
6. JMeter and cURL import.
7. Response schema checks from OpenAPI.
8. Signed requests.
9. Per-environment variables and a secret store, so passwords never sit in plans.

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

## 3. Screens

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

## 4. Runner machine (for the hosted runner, R3 and R6)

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
