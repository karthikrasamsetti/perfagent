# G4: the guided flow for clients

Part of [plan-real-world-testing.md](../../status/plan-real-world-testing.md). Done 3 December 2026; see [Results](#results).

## Why

The workspace (Describe, Review, Verify, Run, Report) is built for performance testers and uses their vocabulary. A client team should be able to test their site and trust the answer without learning it. G4 puts G2 (exploration) and G3 (main transactions) behind three plain screens. Everything it creates is an ordinary project, test, plan and run, so a tester can open any of it in the workspace afterwards.

## Where

`/guided`: a focused page with its own slim header, outside the workspace frame. It is linked from Home and from the landing page's health-check section. In hosted workspaces the page loads like the others; starting a run follows the same rules as the workspace (blocked until the isolated runner exists).

## The three screens

1. **Connect your site.**
   - **Site:** the address and what kind of site it is (test, staging or production).
   - **What it can do:** API docs (OpenAPI, Postman or HAR) are optional. Without them, PerfAgent checks the address alone.
   - **Sign-in:** one test account, or a CSV of test accounts so each virtual user signs in as a different person.
   - **Permission:** whether PerfAgent may create or change data. Never on production.
   - **Traffic:** optional, an access log or traffic CSV for the real mix.
2. **PerfAgent explores and proposes.**
   - **Exploring:** it tries the requests (G2) and shows progress in plain words. Then come the main transactions with their shares (G3) and anything that did not work, with the reason and the full request detail one click away.
   - **The question:**
     - "Can my site handle my busiest time?" (peak);
     - "Where does it start to slow down?" (breaking point);
     - "Does everything work under a little load?" (smoke).

     Each comes with a recommended size, from the traffic when given and otherwise from a plain default, and an editable duration.
   - **Requirements:** in plain words, such as pages answering within 800 ms for 95% of requests and fewer than 1% errors.
   - **Approve and run.**
3. **Run and read the answer.**
   - **While running:** a progress bar, live requests per second, errors and response time.
   - **After:** the answer first (the report's headline and reasons), then each transaction's response time and errors, how much load it held where that was measured, and what to do next. **Open the full report** takes testers to the workspace report.

## Done when

1. A browser run against the practice shop goes from an empty page to a finished answer: Connect, explore, proposal, run, answer. A test, plan and run appear in the workspace afterwards.
2. Production disables writes. Missing input and failed steps are explained in plain words beside the control.
3. Browser checks cover every screen with mocked APIs, including errors.
4. It works at phone width with no sideways scrolling, and the keyboard reaches every control.

## Results

- **Page:** `frontend/src/pages/GuidedPage.tsx` and `guided.css`, at `/guided` (its own page, outside the workspace frame). Home has **Guided test in three steps**.
- **Real end to end** against the practice shop, with its OpenAPI file, a one-day access log and the 200-account CSV:
  - 19 requests tried, 15 worked;
  - the real mix (61/23/10/5) from the traffic;
  - a two-minute peak run at 4 journeys per second;
  - answer: "Both requirements met": 95% of responses took 46 ms or less with 0% errors, plus each request's row and what to test next;
  - **Open the full report** goes to the workspace report;
  - no sideways scrolling on a phone.
- **Browser checks** (9 new):
  - the three steps;
  - production disables writes;
  - a missing address is explained;
  - exploration sends the account, site type and permission;
  - the proposal shows counts and the mix;
  - a request opens without secrets;
  - a breaking-point approval drafts six stages with linked requirements;
  - a failure shows beside the button;
  - the page fits a phone.
- **Found and fixed while testing:**
  - **Rate in journeys, not requests.** Peak tests driven by requests per second "failed" a healthy site (33 of 36 requests in the steady window), because a multi-step journey's requests spread over its pauses. G3 now also gives the peak in customer journeys per second. The guided flow and Describe's **Use these transactions** drive tests by journeys started per second, which is what traffic logs measure.
  - **Requirements not measured.** The requirements read "Not measured" because the wording and the operator (`<=` against "under") did not link. They now read "p95 response time under 800 ms" and "Error rate below 1%" with `<` rules, and the answer screen shows them in plain words.

**Finding for later (R2):** with a requests-per-second target, the exact steady-state request count also makes multi-step journeys with think time fail by a few requests. The delivery check needs a tolerance of about one journey's requests per virtual user in flight.
