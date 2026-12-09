# Hands-on testing guide

[Back to PerfAgent](../../README.md) · [Local setup](local-setup.md) · [Feature tracker](../status/feature-tracker.md)

Use this guide to try every PerfAgent feature yourself in about 45 minutes. Load is sent only to the **built-in sample target** on your machine. DummyJSON is used for one-user checks only (section 9). Never load-test a public site you do not own.

## 0. Start everything (5 minutes)

Before the walkthroughs below, you can [try the sample project](#try-the-sample-project-2-minutes) for a finished example.

The walkthroughs use the **Manual form** tab in Describe (the other tabs are Quick start, Conversation (Beta), Import script and Import from Git). Where a section says "Draft plan", select **Review test plan**.

You need three terminals, all in the project folder with the virtual environment active (`source .venv/bin/activate`). You do not need to install k6: PerfAgent downloads a checksum-verified copy on the first run (see [Local setup](local-setup.md#k6-is-installed-automatically)).

| Terminal | Command | Expect |
| --- | --- | --- |
| 1 · PerfAgent | `uv run uvicorn perfagent.api.app:app --reload --port 8080` | `Application startup complete` |
| 2 · Sample target | `uv run python -m perfagent.sample_target.app` | `PerfAgent sample target on http://127.0.0.1:8000` |
| 3 · Spare | `curl http://127.0.0.1:8000/health` | `{"status": "ok"}` |

Open **http://127.0.0.1:8080/workspace**. Create a project called `Guide` (Projects → New project) and choose it under **Project** at the top of the sidebar.

Before you start, check the **status bar** along the bottom: it should read *Workspace: Local*, *Load engine: k6 ready* and *Data: SQLite, saved*. If any item is amber or red, it says why; fix that first.

### What the sample target does

| Endpoint | Behaviour | Use it to try |
| --- | --- | --- |
| `GET /health` | Always fast | Smoke test |
| `GET /products`, `GET /products/{id}` | Product list and one product | Release check, correlation |
| `POST /login` → `GET /account` | Login returns `token`; `/account` needs `Authorization: Bearer <token>` | Captured values and auth |
| `GET /search?q=…` | Fast until about **15 req/s**, then about 250 ms slower | Breaking point |
| `GET /limited` | HTTP **429** above about **8 req/s** | Rate limit |
| `POST /orders` | Omits `orderId` on **every 10th** order | A requirement that fails |
| `GET /flash-sale` | About 300 ms slower above about 20 req/s | Sudden spike |

### Colours you will see

| Colour | Means |
| --- | --- |
| **Violet** | The next thing to do: the main button, the current step and focus |
| **Green** | Passed, ready, measured or done (completed steps show ✓) |
| **Red** | Failed, blocked or must fix; Stop run |
| **Amber** | Needs attention: not measured yet, inconclusive, partial |
| **Blue** | Neutral information and work in progress |

---

## Try the sample project (2 minutes)

The fastest way to see a finished test. No setup beyond a running PerfAgent.

1. Open **Projects** and choose **Add the sample project**. On an empty workspace it is also offered on Home. If you already have projects, it is a quiet line under the project cards. It is never added by itself.
2. One click adds **Sample shop**: a checkout journey on the practice shop, a smoke run, three recorded release runs (1.3, 1.4, 1.5), a report, a trend, a recorded 5% throughput regression and a Ready release decision. Its card is marked **Sample**. Adding it twice gives one project.
3. Open its report. A **Sample run** note says the run was recorded. Open the Dashboard to see the trend and release decision.
4. Select **Run it yourself**. It opens Verify when the practice shop is running (`uv run python -m perfagent.practice_api`, port 8010). Otherwise it shows the command to start it.
5. When done, open the sample's **Project settings** and use **Delete project**. It removes everything the sample added.

The sample does not count toward usage (runs, requests, projects or tests). It is not offered in hosted workspaces.

[![Home offering the sample project](../screenshots/home-sample-offer.png)](../screenshots/home-sample-offer.png) [![Sample report](../screenshots/sample-report.png)](../screenshots/sample-report.png)

---

## 1. Smoke test: does the journey work at all? (3 minutes)

1. **New test** → name it `Smoke health`.
2. Under **What do you need to prove?**, choose **Smoke**. The workload becomes 1 user for 10 seconds, and the requirement box fills with `No errors` and `p95 under 2000 ms`.
3. **Target URL:** `http://127.0.0.1:8000`. Under **Requests in this journey**, set the request to `GET /health`.
4. Select **Review test plan**.
5. **Review plan:** under *What must be true?*, both requirements show a green **Measured** badge. Click **Approve & continue to Verify**.
6. **Verify:** select **Check everything**. Each required row turns green and **Ready to load** appears. Click **Start load test**.
7. **Report** (opens when the run finishes): the header has a green band. It reads *Smoke test · Does the journey work at all?*, then a **✓** mark and **All 2 requirements met**. The scorecard shows two green cards. A smoke test has one load stage, so no trace chart is drawn.

✅ Pass if: two green requirement cards and a green ✓ headline ("Test passed" or "All requirements met").

## 2. Requirements tracing: a requirement that fails (6 minutes)

1. **New test** → `Orders release`. Choose **Release check**.
2. Target `http://127.0.0.1:8000`, request `POST /orders`, body `{"sku": "A1"}`. Under the request, set the check field to `orderId`.
3. Replace the requirement lines with:
   ```text
   Orders return an order ID
   Orders p95 under 800 ms
   Customers love the new checkout
   ```
4. Select **Review test plan**. In **Review plan → What must be true?**:
   - the first two lines are green **Measured**, linked to *Response check · orderId exists* and a p95 pass rule;
   - `Customers love the new checkout` is amber **Not measured yet**, and a *Check* finding explains why.
5. Try **Add requirement**: type `orders return status 201` and press **Add requirement**. It links only if a matching check already exists. Otherwise it stays amber, and you can link something from the dropdown.
6. Approve → Verify → **Start load test**. Release check runs 10 users for 1 minute.
7. **Report:**
   - Header: a red band and a **✕** mark with **1 of 3 requirements not met**. The reasons are listed under it.
   - Red card: *Orders return an order ID*, with evidence *about 90% passed (N of M failed)*. Every 10th order has no ID.
   - Green card: the p95 requirement. Amber card: **Not measured** for the customer statement.
8. **Download → Download HTML.** The exported page starts with the same *Release requirements* cards.

✅ Pass if: the order-ID requirement is **Not met** with about 10% failed, latency is **Met**, and the vague statement is **Not measured**. Nothing is silently counted as a pass.

## 3. Breaking point: how much load can we take? (5 minutes)

1. **New test** → `Search capacity`. Choose **Breaking point**.
2. Target `http://127.0.0.1:8000`, request `GET /search`, query parameters `{"q": "item"}`.
3. Set the requirement lines to `Search p95 under 200 ms` and `Error rate below 1%`.
4. Under **Traffic and duration**, set *How to schedule* to **Ramp journey starts per second**:
   - Starting journeys per second `4`
   - Stage 1: duration `10`, rate `8`
   - Stage 2: duration `10`, rate `8`
   - Stage 3: duration `20`, rate `30`
   - Duration `40`, preallocated virtual users `40`
5. Review test plan → Approve → Verify → **Start load test**.
6. **Report:**
   - Header question: *How much load can we take before requirements break?*
   - **The trace** under the header: one point per stage, violet while p95 stays under the dashed *Requirement: under 200 ms* line, then red with a **Broke at …** marker at stage 3. The sentence under it says the same in words. *Show as table* lists the numbers.
   - Answer sentence (labelled **Under load:**): *Highest tested load meeting your requirements: 8 … (stage 2); requirements were first breached at stage 3 … where p95 < 200 ms measured about 255 ms.*
   - **Capacity by stage:** stages 1–2 show **Yes** (green), stage 3 shows **No** (red) with the breached rule.

✅ Pass if: the highest passing stage is 2, the breach is at stage 3 in both the trace and the table, and the answer says "highest tested" and never predicts beyond the tested load. **Download → Download HTML** shows the same trace.

## 4. Rate limit: does throttling start where expected? (4 minutes)

1. **New test** → `Gateway limit`. Choose **Rate limit**. The schedule becomes journey starts per second, 10/s then 30/s.
2. Target `http://127.0.0.1:8000`, request `GET /limited`. Keep the template requirement lines.
3. Review test plan → Approve → Verify → **Start load test**.
4. **Report:**
   - Answer: *Throttling began at stage N (~8–12 req/s measured …); no other failures.*
   - HTTP outcomes list `HTTP 429 rate limited × …` separately.
   - Failure reasons say *…including N rate limited (HTTP 429) (expected for a rate-limit test)*.

✅ Pass if: 429s are counted apart from other failures and the throttling point is about 8 req/s.

## 5. Planned peak with the seasonal calculator (5 minutes)

1. **New test** → `Holiday peak`. Choose **Planned peak**. The schedule becomes requests per second with a ramp, and *Calculate from a previous peak* opens.
2. In the calculator, enter last year's peak `4` req/s and a multiplier `2.5`, then apply it. The target becomes `10` req/s, and the requirement line `Sustains 10 req/s` appears.
3. Target `http://127.0.0.1:8000`, request `GET /products`.
4. Review test plan → Approve → Verify → Start load test (5 minutes; set the duration to `60` to save time, but keep it at least one minute: Review warns when a rate test is too short and suggests a length).
5. **Report:**
   - The trace shows the ramp-up and the 10 req/s hold (the ramp-down is left out), with your p95 requirement as the dashed line.
   - The answer sentence (**Under load:**) says whether the 10 req/s hold stage met your rules.
   - **Traffic delivery** shows time meeting target, coverage and the longest shortfall.
   - The *Sustains 10 req/s* card is green when the rate was achieved.

## 6. Sudden spike and endurance (optional, 5–12 minutes)

- **Sudden spike:** choose **Sudden spike**, request `GET /flash-sale`, then run. The answer compares the stage after the burst with the stage before it ("recovered" or "did not recover").
- **Endurance:** choose **Endurance**, request `GET /products`, then run. Keep the 10-minute default or shorten it. The answer reports *Stable* or *Drift detected* between the first and last thirds of the hold.

## 7. Correlation and auth: a two-step journey (5 minutes)

1. **New test** → `Account journey`, choose **Release check**.
2. Requests in order:
   1. `POST /login`, body `{"username": "ada", "password": "x"}`. Capture `token` from the JSON response.
   2. `GET /account`, header `{"Authorization": "Bearer ${token}"}`.
3. **Review plan:** the step editor shows `token` captured in step 1 and used in step 2. Move step 2 above step 1 and a red **Must fix** finding blocks approval. Move it back.
4. Use **Preview two iterations** to see the real values before any traffic is sent.
5. Verify: select **Check everything**. Both requests show green **OK** under **Each journey works**.

## 8. Bring your own result or script (5 minutes)

- **Import a k6 result:**
  1. In terminal 3, run any k6 script with `--summary-export=summary.json`, or use a summary from CI.
  2. Go to **Test Library → Import k6 result**, choose the file and fill in target, environment and release.
  3. You get a report-only test, with measured results and the script's own thresholds but no invented targets.
- **Migrate a k6 script:**
  1. In Describe, choose **Import requests or a test → Import k6 script**.
  2. In Verify, choose **Extract editable draft**.
  3. The **Migration fidelity** table lists what was preserved (green), changed (amber) or unsupported (red).

## 9. A real public API, one user only: DummyJSON (3 minutes)

DummyJSON (`https://dummyjson.com`) is a free public fake API. Use it for **Verify** and the **Smoke** scenario only, because its operators have not agreed to load tests.

1. **New test** → `DummyJSON smoke`, choose **Smoke**, target `https://dummyjson.com`.
2. Requests:
   1. `POST /auth/login`, body `{"username": "emilys", "password": "emilyspass"}`. These are DummyJSON's published demo credentials. Capture `accessToken`.
   2. `GET /auth/me`, header `{"Authorization": "Bearer ${accessToken}"}`. Check field `id`.
   3. `GET /products/1`. Check field `title`.
3. Review test plan → Approve → **Check everything** (one request each) → optionally a 10-second, 1-user smoke run.

✅ Pass if: Verify shows three green OK rows and the captured token is used in step 2.

## 10. Results across runs (3 minutes)

1. Open the passing report from section 1 and choose **Make this run the baseline**. Set a release budget such as *p95 may increase by up to 10%*.
2. Run the same test again with release `rc-2`. The report shows **Ready**, **Blocked** or **Needs evidence** against the baseline.
3. **Dashboard → Release decision by test** lists every test, blocked first.
4. **Runs** lists local runs and imported results, with *In progress* and *Needs attention* filters.

## 11. Organizations: members, invitations, usage, limits, export and deletion (10 minutes)

In local mode you are the only user, so these screens only appear in **hosted mode**, where a sign-in gateway tells PerfAgent who each person is. A development gateway lets you try it on your own machine. Keep your normal PerfAgent running; this uses two more terminals and its own throw-away database.

| Terminal | Command |
| --- | --- |
| 4 · Hosted PerfAgent | `PERFAGENT_ACCESS_MODE=managed PERFAGENT_GATEWAY_SECRET=dev-gateway-secret-at-least-32-characters PERFAGENT_WORKSPACE_MEMBERS='["founder"]' DATABASE_URL=sqlite:///hosted-trial.db uv run uvicorn perfagent.api.app:app --port 8090` |
| 5 · Development gateway | `uv run python scripts/dev_gateway.py` |

Open **http://127.0.0.1:8091/workspace**. You are *founder*, owner of the local organization.

1. **Create an organization:** in a sixth terminal run `curl -s -X POST -H "Content-Type: application/json" http://127.0.0.1:8091/api/organizations -d '{"name":"Acme Retail","slug":"acme"}'`, then reload. An **Organization** switcher appears at the top of the sidebar; choose **Acme Retail**.
2. **Organization settings:** account chip (top right) → **Organization settings**. You see usage this month, limits (set *Runs per month* to `25` and **Save limits**), members, and **Invite someone**.
3. **Invite:** enter `dana@example.com`, role *Member*, **Create invitation**. Copy the invitation link.
4. **Accept as Dana:** open `http://127.0.0.1:8091/__dev/as?subject=dana`, then paste the invitation link into the address bar, then open `/workspace`. Dana joins Acme; her Organization settings show members and limits but no invite controls.
5. **Export and delete** (as founder: open `/__dev/as?subject=founder`): in Organization settings, **Download all data** saves a JSON file with secrets removed. **Delete this organization** → type `acme` → **Schedule deletion** shows a red banner with the date; **Cancel deletion** removes it.

✅ Pass if: Dana only ever sees Acme; the founder sees both organizations; a limit saves; deletion can be scheduled and cancelled. Stop both terminals and delete `hosted-trial.db` afterwards.

---

## 12. Practice-shop import, advanced requests, and run charts

For the port 8010 endpoint matrix, exact checkout inputs, failure scenarios, and screen links, follow the [practice shop walkthrough](../guides/practice-api.md).

Start the practice shop with `uv run python -m perfagent.practice_api`, or reuse the instance on port 8010. In **Describe → Requests in this journey → Import requests or a test**, paste `curl http://127.0.0.1:8010/products`. You can also select the [practice JMeter plan](../../tests/fixtures/practice_shop.jmx). Review the imported requests and schedule before approving them.

- In **Review**, open a request that sends a body to choose JSON, form fields, multipart, or raw text and XML. Read the request preview before approving. Use the [practice-shop flow](../archive/finished-plans/g1-practice-api.md) for an authenticated receipt upload.
- When an OpenAPI import includes a supported JSON response schema, open **Imported JSON response shape** in Review. Verify exercises the check and Report lists passes and failures. The import notice explains schemas outside the supported subset.
- In **Review**, configure fixed repeats, a bounded wait condition, or a random item capture. Configure client credentials through the Sign-in helper. [Advanced steps](../archive/finished-plans/r2a-steps.md)
- In **Run** and **Report**, open the recorded charts. Use the arrow keys on a focused chart or select **Show as table** to inspect exact readings. Compare Report with the downloaded HTML. [Run charts](../archive/finished-plans/r5-charts.md)

## What to report back

For each section, note:

- **Pass or fail** against the ✅ line.
- **Confusing moments:** a label, colour or step that made you hesitate.
- **Screenshots** of anything that looks wrong. Desktop and phone width both matter.

---

## Automated checks you can run

```bash
uv run pytest -q -m "not k6"                                       # backend without real k6 (quick)
uv run pytest -q                                                   # everything, including real-k6 acceptance (slower)
uv run pytest -q tests/test_cross_organization_routes.py           # every API route tried against another organization
cd frontend && npm test && npx tsc -b                              # frontend unit tests and types
PERFAGENT_EDGE_PATH="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" node tests/ui_smoke.cjs  
```

To run the backend tests on PostgreSQL, point `PERFAGENT_TEST_DATABASE_URL` at an empty database owned by an ordinary role (see [Your database](database.md#your-data-is-safe-from-the-test-suite)).
