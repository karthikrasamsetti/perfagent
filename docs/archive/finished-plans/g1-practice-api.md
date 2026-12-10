# G1: the practice shop API

Part of [plan-real-world-testing.md](../../status/plan-real-world-testing.md). Done 2 December 2026 on `feat/g1-practice-api`. See [Results](#results).

## Why

PerfAgent's real-k6 tests use a tiny server that ignores request bodies, so nothing yet shows that a PerfAgent test handles a real API end to end. The practice API behaves like a real shop's backend: it requires sign-in, validates every field, rejects duplicates, and links one request to the next. It is the proof, the demo for prospects, and the sample for the guided flow.

## What it does

Run it with `uv run python -m perfagent.practice_api`. It listens on `http://127.0.0.1:8010`, with its OpenAPI spec at `/openapi.json`. Data is kept in memory and resets on restart.

| Area | Behaviour a test must handle |
| --- | --- |
| Sign-up `POST /auth/signup` | Validates email and password; `409` when the email is already used |
| Sign-in `POST /auth/login`, `POST /auth/refresh` | Returns bearer and refresh tokens. Bearer tokens expire (default 15 minutes) |
| Catalogue `GET /products`, `GET /products/{id}` | Paged results with `total` and `next_page`; `404` for unknown IDs |
| Search `GET /search?q=` | Signed-in only; limited to 20 requests per second per user, then `429` with `Retry-After` |
| Cart `POST /carts`, `POST /carts/{id}/items`, `GET /carts/{id}` | Returns the new cart ID (`201`), which later steps must use. Quantity must be 1 to 10 and the product must exist and be in stock (`422` with field errors). Another user's cart answers `404` |
| Order `POST /orders` | Nested body: cart ID; shipping name and address (line 1, city, postcode, country); payment method (card, UPI or cash on delivery) with card details only for card. An `Idempotency-Key` header is required: the same key and body returns the same order, and the same key with a different body gets `409`. An empty cart gets `409` |
| Order status `GET /orders/{id}` | Changes from `pending` to `processing` to `completed` over about two seconds, like a background job |
| Receipt upload `POST /orders/{id}/receipt` | Multipart file: PNG, JPEG or PDF, at most 1 MB |
| Under load | Each request takes a small base time. Once more requests are in progress than the configured capacity, every extra one adds waiting time. Tests see a clear point where it breaks |
| Test helpers under `/practice/` | `users.csv` (200 ready-made accounts), `stats` (what the server actually received and created), `reset` |

## Done when

1. Unit tests cover every behaviour in the table.
2. Importing the practice API's own OpenAPI spec gives sample bodies that the API accepts. The importer currently fills fields with `"string"` and `0`; it must understand enums, formats (email, date), choices (`anyOf`) and minimums.
3. A real-k6 acceptance test runs a full shopping journey through PerfAgent's own API, with these steps:
   1. The plan is drafted, generated, run and reported.
   2. Each user signs in once with a row from `users.csv`.
   3. Each user creates a cart, adds a random product and quantity, places an order with a nested body and a fresh idempotency key, and checks the order.

   The server's own counts must then confirm that real orders were created, with no validation errors. The report must pass.
4. A second real-k6 test sends a wrong quantity. The report must name the failing step, and the server must have counted the `422` responses.
5. Docs: a guide (`docs/guides/practice-api.md`), the README, and the handoff note.

## Not in G1

- **Showing each request and response in Verify:** that is G2, agent exploration.
- **Steps that wait until a status changes:** that is R2. Until then, the journey reads the order once and checks that it has a status.

## Results

All five "done when" items are met:
- `tests/test_practice_api.py`: 11 tests covering every behaviour, plus importing the API's own spec.
- `tests/test_importers.py`: a new sampler test.
- `tests/test_practice_api_acceptance.py`: two real-k6 runs.

**First real run** (5 users, 10 seconds): 25 carts, 25 items, 25 orders and 25 order checks. The shop's own counts matched the report exactly, with no `4xx` or `5xx`. The cart ID and order ID were carried between requests, and each order had a fresh idempotency key.

**Wrong quantity:** every add-item request got `422`. The report marks "add item" as the failing step, and no order was created.

**Fixed along the way:**
- **Importer:** imported bodies used `"string"` and `0`, which a validating API rejects. The importer now uses the spec's examples, enums, formats, digit patterns, minimum lengths, minimums, `anyOf` and `allOf`.
- **`${uuid}`:** no longer downloads a helper library when the test runs.

**Found, then fixed the same day:**
- **Shared sign-in:** a run-once sign-in was shared by all virtual users (one sign-in for 5 users). Steps can now run once per virtual user; the acceptance run shows 5 sign-ins with 5 different accounts.
- **CSV parser download:** CSV data downloaded `papaparse` when the test ran. The parser is now written into the script.
