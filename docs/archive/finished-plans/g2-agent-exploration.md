# G2: the agent explores an API

Part of [plan-real-world-testing.md](../../status/plan-real-world-testing.md). G2a done 2 December 2026 (see [G2a results](#g2a-results)). G2b done 3 December 2026 (see [G2b results](#g2b-results)). G2b-2 and G2c next.

## Why

Today a tester builds each request by hand in Review: they read the API docs, work out the sign-in, find which ID comes from which reply, and fix rejected bodies. G2 has PerfAgent do that itself. It sends real requests, one at a time and within strict safety rules, reads each reply, fixes what it can, and hands back a working journey plus a clear record of what it sent and received.

## How it works

Input: the target address, the endpoints from an import (OpenAPI, Postman or HAR), one test account, whether the site is a test, staging or production site, and whether the agent may send requests that create or change data.

1. **Sort the endpoints.**
   - **Order:** sign-in first. Then lists, whose replies give IDs (for example a product ID). Then things that create data (a cart), then things under them (items in that cart), then the rest.
   - **Never tried:** deletes, and paths named like `reset`, `purge`, `logout`, `admin` or `shutdown`. These are listed as "not tried" with the reason.
2. **Send one request at a time.**
   - **Path:** filled from values captured earlier (`/carts/{cart_id}` uses the cart just created).
   - **Body:** taken from the docs' example. The test account fills the sign-in fields. Fields named like a captured value use it. Fields that must be unique, such as a sign-up email, get generated values.
   - **Sign-in token:** sent once captured.
3. **Read the reply and fix what it can,** at most two more tries per endpoint:

   | Reply | What the agent does |
   | --- | --- |
   | `401` before signing in | Tries the endpoint again after the sign-in |
   | `400` naming a missing header, such as `Idempotency-Key` | Adds the header with a generated value |
   | `409` about a duplicate | Makes the unique fields generated |
   | `409` about state, such as an empty cart | Tries again after the other endpoints |
   | `422` naming a missing query parameter | Adds it with a sample value |
   | Anything else | Records the reason and moves on |
4. **Remember what came back.**
   - Tokens (`access_token`, `token`, `jwt`) are captured as `token`.
   - A new record's `id` is captured under the name of what was created (`POST /carts` gives `cart_id`).
   - The first item of a list gives an ID (`GET /products` gives `product_id`).
   - Each capture becomes a rule in the journey.
5. **Hand back:**
   - **A record per request:** what was sent and what came back, with passwords and tokens masked and long replies cut short, the time taken, and a plain sentence such as "Created a cart; kept its ID as cart_id".
   - **A working journey:**
     - sign-in once per virtual user;
     - the requests that worked, in the order that worked;
     - each with a status check and its captures;
     - written in the plan format Review edits and k6 runs.
   - **What did not work, and why.**

## Safety rules (from the plan, section 2a)

- **Reads (`GET`):** always allowed on the target.
- **Sign-in (`POST` to a login or token path):** allowed when an account is given. It reads, it does not create data.
- **Other writes (`POST`, `PUT`, `PATCH`):**
  - only when the site is marked test or staging **and** the person allowed writes for this exploration;
  - one request at a time;
  - on production they are never sent, only listed.
- **Deletes:** never sent.
- **Limits:** at most 60 requests per exploration, 5 seconds each, no redirects followed, at most 64 KB of each reply read.
- **Hosted workspaces:** exploration is blocked until the isolated runner exists, the same as Verify (R6). It then follows the verified-site rule.

## Phases

- **G2a (now):**
  - the exploration engine and `POST /api/explore`;
  - tests against the practice API. From only its OpenAPI spec and one account, the agent must produce a journey that signs in, creates a cart, adds an item, places an order and reads it back, and that journey must run on real k6;
  - safety tests: production, writes not allowed, request cap, masking.
- **G2b:** screens.
  - **"Let PerfAgent try these endpoints"** after an import in Describe, with the request inspector: each request and reply, expandable.
  - **"Use this journey"** opens it in Review.
  - **Verify** shows the same inspector for its one-user check.
- **G2b plan (3 December 2026):**
  - **Backend:** `POST /api/plan` accepts `explored_journey`. The plan then keeps that journey exactly as explored; neither AI nor rules redraft it. The workload settings from Describe still apply.
  - **Describe panel, "Let PerfAgent try these requests"**, under the request list:
    - the site type (test, staging or production);
    - "Allow requests that create or change data", which only applies to test and staging;
    - a test account (email or username, and password);
    - a **Try these requests** button.
  - **Results:**
    - a one-line summary;
    - the request inspector: one row per request with its status, method, address, time and a plain sentence; each row opens to show the request's headers, query and body, and the reply (masked);
    - what did not work and what was not tried, each with the reason;
    - the journey it built, with what each step keeps;
    - **Use this journey**, which drafts the plan from it and opens Review.
  - **Checks:** a backend test that the plan keeps the explored journey, and browser checks for the panel, the inspector and "Use this journey".
  - **G2b-2 (later):** the same inspector for Verify's one-user k6 check. It needs k6 to report each request's content.
- **G2c:** the AI helps where the fixed rules stop:
  - rejected fields the rules can't fix;
  - naming the main transactions (with G3);
  - explaining replies.

  It only sees masked data.

## Done when (G2a)

1. From the practice API's spec and account `user001@practice.test`, exploration builds a journey with these captures, checks and headers:
   - `token` from sign-in;
   - `cart_id`, `product_id` and `order_id`;
   - the `Idempotency-Key` header, discovered from the `400`;
   - a status check per step.
2. That journey runs on real k6 and the practice shop creates real orders.
3. With the site marked production, or writes not allowed, no cart or order is created. Those endpoints are listed as not tried, with the reason.
4. Passwords and tokens never appear in the record.
5. No more than 60 requests are sent.

## G2a results

The engine is `src/perfagent/explorer.py`, exposed as `POST /api/explore` and recorded in Activity as "API explored". Tests are in `tests/test_explorer.py` (9).

**Practice API, from its spec and one account,** in 19 requests:
- signed in and kept the token;
- found the missing `q` search parameter from a `422`;
- found the `Idempotency-Key` header from a `400`;
- held the order back when the cart was empty (`409`) and placed it once an item was in;
- kept `cart_id`, `product_id` and `order_id`;
- reported the receipt upload as not working ("file: Field required"; file uploads are R2);
- never sent `/practice/reset`.

**The journey it built ran on real k6** with 5 users, each signing in with their own account. The run passed, and the shop's own count of orders matched the report.

**Safety:**
- On a production site, or without permission to write, the shop created nothing beyond sign-ins, and carts and orders were listed as not tried with the reason.
- The request limit stops at the cap.
- Passwords and tokens are hidden by field name and by value, including in plain-text replies; a test caught the plain-text case.

**Known limits:**
- **Every working request becomes a step.** Choosing the main transactions is G3.
- **Token refresh is left out of the journey,** because refresh tokens work once.
- **Field errors the rules can't fix** are reported, not fixed (G2c).

## G2b results

- **Describe:** the **Let PerfAgent try these requests** panel (`frontend/src/components/describe/ExplorePanel.tsx`) offers:
  - the site type;
  - permission to write, turned off and disabled for production;
  - a test account;
  - the request inspector, where each row opens to show the headers, query and body sent and the reply;
  - what did not work and what was not tried, with reasons;
  - the built journey, with "Once per virtual user" and "Keeps …" tags;
  - **Use this journey**, whose errors show beside the button.
- **Plan:** `POST /api/plan` with `explored_journey` keeps it exactly. Review says "built by exploring the API" and labels each step "Worked when PerfAgent tried it".
- **Checked in the real app** against the practice shop:
  - importing its spec gave 17 requests;
  - trying them sent 19, of which 15 worked, 1 did not (the file upload) and 1 was not tried (reset);
  - the password never appeared;
  - Review opened with 14 steps;
  - no sideways scrolling on a phone.
- **Bug found by running it twice:** the explorer used a fixed random seed, so its "unique" sign-up email and "fresh" idempotency key repeated on every exploration and the site rejected them. It now uses fresh randomness; a test explores the same shop twice.
- **Browser checks** (8 new): production turns off writes; the request carries the account, site type and permission; counts and rows; an opened row with secrets hidden; failures and skips listed; per-user sign-in and keeps tags; Use this journey sends the journey and opens Review.
