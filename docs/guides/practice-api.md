# Practice shop API

A small shop backend that behaves like a real one. Use it to learn PerfAgent, to show PerfAgent to someone, or to check a change, without sending load to anyone else's site. It runs only on your machine.

## Start it

```bash
uv run python -m perfagent.practice_api          # http://127.0.0.1:8010
```

| Option | Default | Meaning |
| --- | --- | --- |
| `--port` | 8010 | Where it listens |
| `--capacity` | 40 | How many requests it handles at once before responses slow down |
| `--token-seconds` | 900 | How long a sign-in token lasts |

Its API description is at <http://127.0.0.1:8010/openapi.json>, with interactive docs at `/docs`. Everything is kept in memory; restarting it, or `POST /practice/reset`, starts fresh.

## What a test has to get right

| Step | Request | What the shop checks |
| --- | --- | --- |
| Sign in | `POST /auth/login` with `email` and `password` | Wrong details get `401`. The reply has `access_token` (send it as `Authorization: Bearer …`) and `refresh_token` |
| New cart | `POST /carts` | Returns `201` and the cart's `id`, which the next steps must use |
| Add item | `POST /carts/{cart_id}/items` with `product_id` and `quantity` | Quantity must be 1 to 10. The product must exist (IDs 1 to 50) and be in stock (17 and 34 are not). Errors return `422`, naming the field |
| Place order | `POST /orders` with a nested body (below) and an `Idempotency-Key` header | Every field is validated. Card payments need `card_last4`; UPI and cash on delivery must not send it. The same key and body returns the same order; the same key with a different body gets `409`. An empty cart gets `409` |
| Check order | `GET /orders/{order_id}` | Status moves from `pending` to `processing` to `completed` over about two seconds |

The order body looks like this:

```json
{
  "cart_id": "${cart_id}",
  "shipping": {"name": "Asha Rao",
               "address": {"line1": "12 MG Road", "city": "Bengaluru", "postcode": "560001", "country": "IN"}},
  "payment": {"method": "upi"}
}
```

Other endpoints:
- **Sign-up and refresh:** `POST /auth/signup` rejects an email that is already used (`409`). `POST /auth/refresh` works once per refresh token.
- **Catalogue:** `GET /products` and `GET /products/{id}`, paged, with `total` and `next_page`.
- **Search:** `GET /search?q=`, signed-in only, limited to 20 a second per user, then `429` with `Retry-After`.
- **Receipt upload:** `POST /orders/{id}/receipt`, a multipart PNG, JPEG or PDF of at most 1 MB.

## Test accounts and the shop's own counts

- **Test accounts:** `GET /practice/users.csv` gives 200 ready-made accounts (`user001@practice.test` to `user200@practice.test`, password `Practice-123`). Upload it as the test's data file and use `${email}` and `${password}` in the sign-in step.
- **The shop's own counts:** `GET /practice/stats` shows what the shop actually received: responses per endpoint and status, and how many sign-ins, carts and orders were created. Compare these with PerfAgent's report. They should agree.

## Try it in PerfAgent

1. **Start PerfAgent and the practice API.**
2. **Describe:** create a test with target `http://127.0.0.1:8010`. Import `http://127.0.0.1:8010/openapi.json`, saved as a file; PerfAgent fills each request body from the API's own examples. Upload `users.csv` as the data file.
3. **Review:** build the journey above.
   - Capture `access_token` as `token` from sign-in, `id` as `cart_id` from the new cart, and `id` as `order_id` from the order.
   - Use `${randomInt(1,16)}` for the product, `${uuid}` for the idempotency key, and `${randomFrom(upi,cod)}` for the payment method.
4. **Verify, then run.** Ten seconds with five users is enough to see real orders created. Then compare the report with `/practice/stats`.
5. **Find the breaking point.** Run a breaking-point test, or start the API with `--capacity 10`. Responses stay flat up to the capacity and then slow down steeply. Measured on 2 December 2026 with capacity 10: median 20 ms at 10 requests at once, 94 ms at 40, and 362 ms at 80.

## Known limits (planned)

- **Sign-in run once is shared** by every virtual user, so all of them shop as one account. Signing in once per virtual user, each with their own account, is planned first in R2.
- **Waiting until the order is `completed`** needs a wait-until step (R2). For now, check that the order has a status.
- **CSV data files download a small parser** (`jslib.k6.io/papaparse`) when the test starts, so the machine running k6 needs internet access. Bundling it is planned with the hosted runner (R6).
