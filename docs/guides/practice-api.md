# Test PerfAgent with the practice shop on port 8010

Use the shop to verify PerfAgent from Describe through Report. Start with a read-only smoke test, then build the authenticated checkout and run the failure cases separately so each report answers one question.

## 1. Start the two apps and get the inputs

From the repository root, use two terminals. If a service is already running on its port, reuse it.

```bash
uv run uvicorn perfagent.api.app:app --host 127.0.0.1 --port 8080
```

```bash
uv run python -m perfagent.practice_api --port 8010
```

- Open [PerfAgent Workspace](http://127.0.0.1:8080/workspace) and create the project **Practice shop 8010**. Select **Local** when asked where to run.
- Open [Shop API docs](http://127.0.0.1:8010/docs). Open [Health](http://127.0.0.1:8010/health) and expect `{"ok":true}`.
- Save the [OpenAPI file](http://127.0.0.1:8010/openapi.json) as `practice-shop.json` and the [accounts CSV](http://127.0.0.1:8010/practice/users.csv) as `practice-users.csv`. The CSV contains the headers `email,password` and 200 seeded accounts. The first is `user001@practice.test` with password `Practice-123`.
- For a small upload fixture, save a PNG, JPEG, or PDF on your machine. The shop allows 1 MiB. Use a file under 256 KiB for PerfAgent's inline multipart editor.
- The shop stores data in memory. Between cases, compare before-and-after readings from [Shop stats](http://127.0.0.1:8010/practice/stats). If you want a clean slate, use **POST /practice/reset → Try it out → Execute** in Swagger while no run is active. It clears test-created users, carts, orders, and tokens, and restores the seeded accounts. Start a fresh sign-in afterwards.

## Try one request from Describe

1. Set the project target to `http://127.0.0.1:8010`. Choose **Create test**, name it **Practice signup**, and select **POST** in Describe.
2. Enter target origin `http://127.0.0.1:8010` and path `/auth/signup`. Paste this practice request body.

   ```json
   {"email":"","password":"Practice-123","name":"Practice User"}
   ```

3. For `email`, choose **Generate a value → Random test email**. Keep the other example values. The sample password is for the local practice API.
4. Set expected status **201**, response field **id**, and keep the default traffic of **1 request/s** over **5 seconds ramp up, 10 seconds hold, 5 seconds ramp down**.
5. Optionally select **Try one request** and confirm the signup. Compare the masked request and response side by side, then use the observed **HTTP 201** and **Require id** suggestions. Choose **Review test plan**. Check the value sources, the three load stages, and the pass rules. Use **Preview two requests** to inspect the rendered body with sensitive values masked. Drafting and previewing send no traffic.
6. Approve, verify, and start the local run. At the top of the report, compare the achieved rate with the target during the hold. The report also shows how many hold seconds were measured and how many were in windows that met the target. Check the HTTP 201 count and the passing `id` check in the evidence below.
7. To see a failure on the same local practice endpoint, go back to **Describe**, change the response field to `missing_signup_id`, and approve the new version. Verify will flag the missing field. You can run the revised workload on the practice shop to see the report distinguish HTTP 201 responses from failed response checks. The downloaded HTML carries the same headline evidence.

To practice file bindings, save a CSV with a `name` header and two synthetic names. Attach it in **Which values change?**, then set the request's `name` source to its `name` column. With two files, confirm that their rows are independent. If rows must match an approved mapping, combine them in one file before uploading. Guided POST accepts up to 10,000 row combinations and a 5 MiB compiled dataset.

If you chose the wrong method, go to **Test Library**, open the saved test and click **Describe**. Correct the method or edit **Test name** right there, then click **Review test plan**. The same test keeps its identity. If it already had a script, approve the changes to generate a new version. Earlier scripts and their reports remain in history.

## 2. Learn the screens with a passing smoke test

1. **Describe.** Select **New test**, name it **8010 catalogue smoke**, choose **Smoke**, and enter `http://127.0.0.1:8010` as the target. Add `GET /health` and `GET /products`. Put `{"page":"1","size":"5"}` in the catalogue request's query parameters. Select **Draft plan**.
2. **Review.** Open **Requests and checks**. On Health, add a JSON field check for `ok` equals `true`. On Products, add a JSON field check for `items` exists. Set a one-user, 10-second smoke workload. Preview the requests, then approve.
3. **Verify.** Check target, workload, and runner. Run the one-user verification first. The two requests should return HTTP 200 and the checks should pass.
4. **Run.** Select **Start load test** and confirm the local runner. Watch requests, virtual users, and latency.
5. **Report.** Check that both endpoints have requests and zero failures. Open **Run charts** and try **Show as table**. Download the HTML and open it to compare the verdict and measurements.

[Describe screen](../screenshots/describe-redesign.png) · [Review screen](../screenshots/review-plan-redesign.png) · [Verify screen](../screenshots/verify-redesign.png) · [Live Run](../screenshots/live-run-redesign.png) · [Report charts](../screenshots/report-run-charts.png)

## 3. Try the guided and expert planning paths

**Guided.** Open [Guided test](http://127.0.0.1:8080/guided). Enter the same target and choose **Test**. Upload `practice-shop.json` and enter the seeded account. Allow requests that create or change data on this local test shop. Start exploration, then open the request details on the proposal. Check that the sign-in token is masked and that skipped requests and failures have explanations. Review the proposed transactions and load before starting. Open the full report and the one-page client summary from the answer. [Connect screen](../screenshots/guided-connect.png)

**Expert.** In **Describe → Requests in this journey → Import requests or a test**, upload `practice-shop.json`. Check the target and imported methods, paths, and examples. Remove helper routes and unrelated requests before drafting an individual journey. Under **Let PerfAgent try these requests**, use the seeded account with the **Test** environment selected. Once exploration finishes, inspect individual request and response details. Choose **Use this journey** to bring the working steps into Review. File uploads, refresh and OAuth workflows need explicit setup. Use the recipes below for repeatable acceptance.

**Optional traffic-driven plan.** From the repository root, create a sample traffic file, upload it to **Find the main transactions**, and choose **Use these transactions** after reviewing the busiest window and weights.

```bash
uv run python -c "from pathlib import Path; from tests.test_transactions import practice_log; Path('practice-access.log').write_text(practice_log(days=1))"
```

## 4. Build the full authenticated checkout in Review

Build this in a fresh test so failures from another recipe do not affect its verdict. You can start by drafting the first request and add the remaining steps in Review. Use **Manage dataset** in Review to upload `practice-users.csv`. Choose unique rows for a short run, or random rows for repeated use of the seeded accounts. For an initial pass use **1 user for 10 seconds**, and then **5 users for 10 seconds**. Configure sign-in to run **Once per virtual user** and set the journey pause to 0.1–0.3 seconds. Polling has its own interval.

For the short checkout, use steps **1, 6, 7, 9, and 10** below. Set `product_id` to the number `1` in step 7, since this version skips catalogue discovery. For the final order read, start with HTTP 200 and a JSON field check that `status` exists. Add the wait for `completed` when you want to test the order lifecycle too.

In Review, open **Follow the test data** to trace the CSV values into sign-in, the saved token into the Authorization headers, the cart ID into the item path and order body, and the order ID into the final request. Select any step in that panel to edit it. The panel shows field names and sources, with credentials and returned tokens handled by the runner.

| Order | Request | Enter in Review | Check or save |
| --- | --- | --- | --- |
| 1 | `POST /auth/login` | JSON `{"email":"${email}","password":"${password}"}` | Status 200. Save JSON field `access_token` as `token`. |
| 2 | `GET /me` | Header `Authorization: Bearer ${token}` | Status 200 and field `email` exists. |
| 3 | `GET /products` | Query parameters `page=1`, `size=5` | Status 200. Save a random item from JSON list `items`, with field `id`, as `product_id`. |
| 4 | `GET /products/${product_id}` | Reuse the saved product ID. | Status 200 and field `id` exists. |
| 5 | `GET /search` | Bearer header, query parameter `q=item` | Status 200 and field `product_ids` exists. |
| 6 | `POST /carts` | Bearer header | Status 201. Save JSON field `id` as `cart_id`. |
| 7 | `POST /carts/${cart_id}/items` | Bearer header, JSON `{"product_id":"${product_id}","quantity":1}` | Status 201. |
| 8 | `GET /carts/${cart_id}` | Bearer header | Status 200 and field `items` exists. |
| 9 | `POST /orders` | Bearer header and `Idempotency-Key: ${uuid}`. Use the JSON body below. | Status 201. Save JSON field `id` as `order_id`. |
| 10 | `GET /orders/${order_id}` | Bearer header. Set the request to wait until JSON field `status` equals `completed`, up to 8 attempts, 0.5 s apart. | Status 200. The wait check should pass. |
| 11 | `POST /orders/${order_id}/receipt` | Bearer header. In **How the body is sent**, choose multipart. Add file field `file`, set its MIME type, and add text field `note` with value `Practice receipt`. | Status 201, field `filename` exists. The generated request supplies its own multipart boundary. |

```json
{
  "cart_id": "${cart_id}",
  "shipping": {
    "name": "Asha Rao",
    "address": {
      "line1": "12 MG Road",
      "city": "Bengaluru",
      "postcode": "560001",
      "country": "IN"
    }
  },
  "payment": {"method": "upi"}
}
```

**Review → Verify → Run → Report.** Preview two iterations to check the request structure and data bindings. Approve, verify, then record the shop's counters before running. Start local load. In Report, inspect the order and receipt steps, the polling check, and the HTTP status counts. Compare the increase in `created.orders` and `created.receipts` with the corresponding endpoint counts. Verify itself can create test data, which is why the baseline counters should be read after Verify.

## 5. Run focused scenarios

For each row, use a separate test or saved copy of the passing scenario. Start with Verify. For an intentional failure, a red check is the expected observation. If you also need a red Report, run a short local workload after confirming the failure is the one you planned. PerfAgent's default HTTP check treats 4xx as failures even when an explicit status check expects that code.

| Scenario | Setup and actions | Expected result |
| --- | --- | --- |
| Sign-up validation and duplicate | Use `POST /auth/signup` with `{"email":"practice-new@practice.test","password":"Practice-123","name":"Practice New"}` for a one-user check. Verify the same request again, then try an invalid email. Use `${randomEmail}` in a repeated success workload. | First 201, duplicate 409, invalid email 422. Verify counts as a real request. |
| Token expires | Start a separate shop with `--port 8011 --token-seconds 3`. Sign in, keep the access and refresh tokens, wait four seconds, and call `/me` with the original token. Refresh and check `/me` again. | The original access token returns 401 after expiry. A fresh token works. |
| Login and authenticated read | Run login and `/me` from the checkout recipe. In a separate case, use a wrong password or remove the bearer header from `/me`. | Login and who-am-I pass with valid credentials. Wrong login or missing token returns 401. |
| One-use refresh token | Capture `refresh_token` as `refresh` on login. Send `POST /auth/refresh` with `{"refresh_token":"${refresh}"}`. Capture its new `access_token` as `token` and check `GET /me`. To test one-use behavior, add a second refresh attempt with the original value. | Refresh and the authenticated read return 200. Reusing the original refresh token returns 401. |
| OAuth2 service account | In Review, open the **Sign-in helper**. Set token URL `/oauth/token`, client ID `practice-client`, secret `Practice-client-secret`, and send credentials in the form body. Enable sending the bearer token with requests. Use `GET /me`. | Verify and Run see `service@practice.test`. The generated script references `PERF_OAUTH_CLIENT_SECRET`. This tests initial token acquisition. Refresh-before-expiry is covered by the automated short-lifetime fixture. |
| Catalogue paging and validation | Use `GET /products?page=1&size=5`, then page 2. Add `GET /products/1`. In a separate negative run use `/products/9999` or list with `size=0`. | Pages have different IDs, detail returns 200, missing ID returns 404, and invalid size returns 422. |
| Search and throttling | Use the sign-in and search recipe with a fixed seeded account shared across VUs. Choose **Rate limit** with a ramped arrival schedule. Try 8/s for 10 s, ramp to 35/s over 10 s, then hold 35/s for 15 s. Set sufficient preallocated VUs, e.g. 25, and zero think time. Use journey starts/s so setup sign-ins are not mistaken for search traffic. | Authenticated search works at low load. HTTP 429 and `Retry-After: 1` appear when that one account exceeds 20 search calls in a second. Report should show 429 separately. |
| Quantity and stock validation | Run login, create cart, then add item. Use quantity `0` or `11`, or product `17` with quantity `1`. | Add-item fails with 422, and the report points to the failing endpoint. Product 17 is out of stock. |
| Cart and order ownership | Create a cart or order as user 001. Sign in as user 002 and save that second token. Attempt to read the first user's ID with the second token. Keep tokens and object IDs in separate captures. | The first user can read their own records. The second user gets 404. |
| Missing order prerequisites | Use the valid nested order body against an empty cart. In a separate verification, omit the idempotency header. Try an invalid postcode or `{"method":"card"}` without `card_last4`. | Empty cart gives 409, missing key gives 400, invalid nested fields give 422. |
| Order replay | Put a fixed key such as `practice-replay-01` on the first and second order steps in one Verify journey. Keep the same cart and body. On a third step use the same key and change shipping city. Reset or use a fresh key before repeating. | New order 201, identical replay 200 with the same ID, changed body 409. The shop counts one created order. |
| Wait succeeds and times out | Run the checkout poll with 8 attempts at 0.5 s. In a copy, use two attempts at 0.1 s. Keep earlier pauses short so polling starts before the order completes. | The first poll reaches `completed`. The shorter poll can return HTTP 200 and still fail the wait check. |
| Multipart happy path and rejection | Upload a valid small image/PDF in the checkout. In a copy, use `text/plain` as the uploaded file's content type. | Receipt accepted with 201 for the image/PDF, rejected with 415 for the text file. The shop's oversized upload case is covered by its direct tests since PerfAgent's inline limit is lower. |
| Raw XML shipping quote | Add `POST /shipping/quote` manually. Choose raw text, content type `application/xml`, and body `<quote><postcode>560001</postcode><weight_kg>2</weight_kg></quote>`. In a copy send the wrong content type. | Valid request returns 200 and `<price>65.0</price>`. Wrong type gives 415. This practice route is deliberately outside the shop's OpenAPI listing. |
| OpenAPI response shape | The built-in spec describes some responses generically. To test the shape feature, use this guide's [catalogue contract fixture](../../tests/fixtures/practice-catalogue-contract.json). Import it, select `GET /products`, and open **Imported JSON response shape** in Review. Then verify and run. | HTTP 200 and the shape check passes for the practice catalogue. The automated mismatch case documents IDs as strings and gets a failed check despite HTTP 200. |
| Practice helpers | Check `GET /health` in the smoke test, download `GET /practice/users.csv`, and read `GET /practice/stats` after a run. Execute `POST /practice/reset` once in Swagger only when you want to clear practice data. | Health shows `ok`, CSV has 200 seeded accounts, and stats match the shop's requests. Reset invalidates old sessions and clears test-created records. |

### Sign-in hurdles: MFA, single sign-on and bot protection (F6)

These imitate what client sites put in front of a load test, so PerfAgent's handling can be practised. They are for this local shop only.

- **MFA accounts.** `mfa001@practice.test` to `mfa020@practice.test`, password `Practice-123`, are listed in [mfa-users.csv](http://127.0.0.1:8010/practice/mfa-users.csv) with the column `totp_seed`. They all share the published practice seed `JBSWY3DPEHPK3PXP` (add it to any authenticator app to read the codes). Never use a published seed on a real account.
  - **API:** `POST /auth/login` answers 401 with `mfa_required` and an `mfa_token`. Send `POST /auth/mfa` with the `mfa_token` and the current 6-digit `code`.
  - **Browser:** `/shop/login` leads to `/shop/mfa`, which asks for the code.
  - A code works once per account. Using it again in the same 30 seconds is refused, as real identity providers do.
- **Practice identity provider.** It runs on the other loopback name, so it has its own origin: open the shop at `http://localhost:8010` and the identity provider is `http://127.0.0.1:8010` (and the other way round).
  - `/shop/sso` signs in as a single-page app would: authorization code with PKCE (S256) at `/idp/authorize`, then the token swap at `/oauth/token`. The access token ends up in `localStorage` as `practice_access_token`.
  - `POST /oauth/token` with `grant_type=password`, `client_id=practice-spa`, `username` and `password` is the resource-owner password grant. MFA accounts are refused, as Entra ID does.
- **Bot protection.** `POST /practice/bot` with `{"mode": "cloudflare", "bypass_header": "X-Load-Test", "bypass_value": "<any value>"}` makes the shop answer like a Cloudflare challenge, unless a request sends that header and value. Other modes are `akamai`, `aws_waf` (405 captcha) and `rate` (429 above `per_second` requests per client). `{"mode": "off"}` or `POST /practice/reset` turns it off. `/practice/`, `/health`, `/idp/` and `/oauth/` are never blocked.
- **Sign-in counts.** `/practice/stats` shows `logins`, `mfa_logins`, `idp_logins`, `browser_logins`, `peak_logins_per_second` and `bot_blocked`, so you can check that a test signs in once per user rather than once per iteration.

## 6. Exercise the performance decisions

Use a **single `GET /products` per journey** in these workloads so journey starts and endpoint requests are easy to compare. Keep these runs on the local shop.

| Test | Suggested local input | What to look for in Run and Report |
| --- | --- | --- |
| Release check | 5 VUs, 20 s, p95 ≤ 500 ms, error rate < 5%. | Passing KPI cards and thresholds. Approve the first complete passing run as baseline, then run the same saved workload under a new release label to see the candidate decision. |
| Planned peak | 5 previous req/s × 2, set a 10 req/s target, 30–45 s with ramp, hold, and ramp-down. | Actual hold throughput, time on target, missed requests or dropped iterations if present, and the planned versus measured stages. |
| Breaking point | Use a separate scratch shop on port 8011 with `--capacity 4`, or restart your own 8010 shop with that flag. Zero think time. Ramp VUs in stages such as 2 → 6 → 12 over 10 s each and try a 50 ms p95 requirement. | Compare the measured stages and request latency against the threshold. If the result never breaches or breaches early, adjust the local stages or requirement and record the measured boundary. |
| Spike | Low steady stage, short rise to a larger burst, then a recovery stage. | Active users, latency and traffic together. Compare recovery measurements with the pre-spike stage. |
| Endurance | 3 VUs held for 60–120 s. | Throughput, late-run latency and errors. This is a short rehearsal of the endurance workflow. |
| Stop and recover | Start the endurance test, navigate away and return to **Runs**, then stop the run. | The same run remains discoverable. Its report shows stopped or partial evidence. |
| Failure report | Run a short `GET /products/9999` test with the normal success checks. | A failed outcome with HTTP 404 counts and a next investigation. Download HTML and compare with the UI. |

## Automated verification

Run from the repository root. The acceptance fixtures start loopback practice shops on scratch ports and use temporary PerfAgent databases.

```bash
uv run pytest -q tests/test_practice_api.py tests/test_practice_api_acceptance.py tests/test_explorer.py tests/test_transactions.py
```

The practice tests cover account behavior, ownership, order validation and idempotency, receipts, and the helper routes. The real-k6 acceptance suite exercises generated PerfAgent runs, checks, captures, authenticated journeys, OAuth token renewal, multipart and XML, bounded polling and response shape checks. [General testing guide](../getting-started/testing-guide.md)
