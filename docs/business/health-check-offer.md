# Performance health check: the offer

> **Draft for the owner.** Part 1 can be sent to prospects as written. Part 2 is internal: prices are left for you to decide (marked ▢).

## Part 1: for the client

### Know where your site breaks before your customers do

Most teams find out how their site behaves under load on their busiest day, from their customers. A performance health check tells you beforehand, in plain words, without needing a performance tester on your team.

**You give us**
- The address of a test or staging copy of your site. We never create data on your live site.
- Your API description (OpenAPI, Postman or a browser recording), if you have one.
- One or more test sign-ins.
- Optionally, an access log or traffic export from a busy day, so the test matches what your customers really do. Only the method, page, status and time of each request are read; addresses and personal data are dropped while reading, and nothing is stored.

**We work out**
- Every request your site needs, tried once each: sign-in, the IDs one request passes to the next, and the headers and fields your site requires. You can inspect every request we sent and every reply.
- Your main transactions (browsing, searching, buying and so on) and the share of each, from your own traffic.
- Your busiest hour and busiest minute.

**You get**
- **A one-page summary** you can forward: whether your site handled its busiest time, where it started to slow down, the slowest requests, each requirement met or not, and what to test next.
- **The full report** for your engineers: response times, errors by type, each request, and how the load was delivered.
- **The test itself**, saved, so it can be run again before every release.

**How we keep it safe**
- Load is only sent to sites you have shown you control.
- Nothing that creates or changes data is sent without your permission, and never to a live site. Deletes and resets are never sent.
- Passwords and tokens are hidden in everything we show, and never sent to AI.
- Pass or fail comes from fixed rules on measured numbers, not from AI.

**Timeline**
- Day 1: you send the address, sign-ins and (optionally) traffic.
- Day 2: we run the health check and send the summary and full report.
- A 30-minute call to walk through the answer and agree the next test.

## Part 2: internal (owner decides)

**What one health check costs us**
- Load machine (see [the runner machine plan](../status/plan-real-world-testing.md#5-runner-machine-for-the-hosted-runner-r3-and-r6)): one test day on a 4-vCPU machine is roughly the t3.xlarge line in the price sheet (about ₹200 for 12 hours), plus data sent out of AWS per GB.
- People: about 2 to 4 hours (setup with the client, review of the proposal, the walkthrough call).
- AI: drafting is optional; the health check runs on fixed rules.

**Suggested packages** (prices ▢ to set)

| Package | What is included | Price |
| --- | --- | --- |
| Health check | One site, up to 5 main transactions, busiest-time test plus a breaking-point test, one-page summary, full report, 30-minute walkthrough | ▢ |
| Release check | The health check rerun before each release, with comparison against the last approved run and a ship / don't-ship answer | ▢ per release or ▢ per month |
| Self-serve | The client runs guided tests themselves in their own PerfAgent organization; usage limits per month | ▢ per month |

**Before selling to a client**
- **Runner machine:** the isolated runner machine (R6) must be live for hosted tests. Until then, health checks run from our own machine against the client's staging site.
- **Verified site:** the client's site must be verified (Organization settings → Sites you may test).
- **Known limits to mention:**
  - File uploads, XML or SOAP requests, and steps that wait for a status change are not automated yet (R2). We build those by hand.
  - Browser page-speed measures (R3) are not part of the health check yet.
