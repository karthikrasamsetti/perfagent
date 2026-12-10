# G3: find the main transactions and the traffic mix

Part of [plan-real-world-testing.md](../../status/plan-real-world-testing.md). G3a and G3b done 3 December 2026; see [Results](#results).

## Why

Exploration (G2) builds a journey from every request that worked, including health checks and helper pages. A realistic load test runs what customers actually do, in the proportions they do it, at the rate of the busiest time. G3 works that out from the client's own traffic. When there is none, it asks two questions instead of guessing silently.

## What it reads

| Evidence | Gives |
| --- | --- |
| A web server access log (nginx or Apache combined format), or JSON lines with method, path and time | Each request's route and time |
| The aggregate CSV PerfAgent already accepts (`window_start, window_seconds, method, route, requests`) | Counts per route and window |
| A HAR recording | Each request's route and time from one real session |
| Nothing: API docs and the explored journey only | Which transactions exist, but not how often. The mix is marked as assumed and the person is asked for their busiest hour |

**Privacy:** only the method, route, status and time of each line are used. IP addresses, user IDs, query values and bodies are dropped while reading, nothing from the file is stored, and nothing is sent to the AI.

## How it works

1. **Routes.** Concrete paths are matched to the API's routes (`/orders/o4ff…` becomes `/orders/{order_id}`). Without docs, segments that look like IDs (numbers, UUIDs, long hex or letter-and-digit codes) become `{id}`.
2. **Ignore noise.** These are listed separately with their counts:
   - health and readiness checks, and metrics;
   - static files (scripts, styles, images, fonts) and `favicon` or `robots`;
   - `OPTIONS` and `HEAD` requests;
   - admin and test helper paths;
   - token refresh.
3. **Group routes into transactions** in plain words:
   - Sign in: once per user, a prerequisite and not part of the mix.
   - Sign up.
   - Browse products: lists and details.
   - Search.
   - Buy: cart and checkout.
   - Check an order.
   - View account.
   - Anything else, grouped by its first path segment, such as "Other: /reviews".
4. **Busiest time.** Requests are counted per minute. The tool reports:
   - the busiest minute (peak requests per second);
   - the busiest hour (average requests per second in it);
   - each transaction's share of journeys, counted by its defining request (for Buy, placing the order; for Search, the search) during the busiest hour.
5. **Journeys.** With an explored journey, each transaction becomes its own journey. It includes the steps the transaction needs to get there: sign-in for the token, the product list for `product_id`, the cart for `cart_id`. Each journey's weight is its share.
6. **Recommendation.**
   - **Traffic target:** the busiest minute's request rate for a peak test, or the busiest hour's average for an ordinary release test.
   - **Per-journey rates:** add up to that target.
   - **Evidence:** each figure states its source, for example "1,830 of 24,600 requests in the busiest hour".

## Phases

- **G3a (now):** the engine (`perfagent/transactions.py`) and `POST /api/transactions`. Tests use a generated access log for the practice shop with a known daily curve and mix. The busiest hour, peak rate, shares and per-transaction journeys must come out right, and the journeys must run on real k6.
- **G3b (now, after G3a):**
  - **Describe:** a **Main transactions** step after exploration. Upload traffic, or answer "busiest hour: how many orders, searches and visits?".
  - **Proposal:** the transactions with their shares, the busiest-time rates with evidence, and what was ignored.
  - **Use these transactions:** drafts a plan with one weighted journey per transaction, and can apply the recommended traffic target.
- **Later:**
  - sessions from logs that carry a session or user ID, for real paths through the site;
  - analytics exports (Google Analytics, Adobe);
  - naming unusual transactions with AI (G2c).

## Done when (G3a and G3b)

1. From a generated week of practice-shop access logs (browse 60%, search 25%, buy 10%, order check 5%, peak at 20:00), G3 finds:
   - the busiest hour and minute;
   - shares within two percentage points;
   - health, static and helper requests ignored;
   - ID paths matched to the right routes.
2. With the explored journey, each transaction's journey includes exactly the prerequisite steps it needs, and runs on real k6.
3. With no traffic, the mix is marked assumed and the result says what to provide.
4. Describe shows the proposal, and **Use these transactions** opens Review with weighted journeys.

## Results

- **Engine:** `src/perfagent/transactions.py`, exposed as `POST /api/transactions`.
- **Screen:** `frontend/src/components/describe/TransactionsPanel.tsx`, inside the exploration results.
- **Plan:** `POST /api/plan` accepts `explored_journeys`. With a requests-per-second target, the target is split across journeys by weight; each journey gets at least 1, and the parts add up to the target.
- **Two days of generated practice-shop logs** (51,633 lines):
  - busiest hour starting 19:59 UTC;
  - shares of 61%, 23%, 10% and 5% against the true 60%, 25%, 10% and 5%;
  - 17,280 health checks, static files, preflight requests and a helper page left out with reasons;
  - order and cart IDs matched to `/orders/{order_id}` and `/carts/{cart_id}/items`.
- **Per-transaction journeys** from the explored journey:
  - Buy gets sign-in, the product list (for `product_id`) and the cart steps;
  - Check an order also gets the cart, item and order steps it needs;
  - Search gets only search.

  The four journeys ran together on real k6 with no `4xx` or `5xx`, and created real orders.
- **No traffic:** the mix is marked "Assumed", and the screen asks busiest-hour questions. Answers replace the assumption.
- **Real app:** a 25,874-line log gave the same mix. **Use these 4 transactions** opened Review with 4 weighted journeys, and Review says "Journeys are split by weight: Browse products 61% …". No sideways scrolling on a phone.
- **Corrected after looking:**
  - one time zone on screen (your time), with no UTC time in the evidence text;
  - no bar for 0% rows;
  - two decimal places;
  - an even rate split (weights first, then at least 1 each).
- **Known limits:**
  - **No sessions yet.** Without session IDs in logs, a product-list view inside a purchase counts as browsing; reading sessions is later work.
  - **Low-traffic sites are tested above their peak.** The traffic target is a whole number of at least one per journey, so a busiest minute below that is rounded up, and the screen says so.
