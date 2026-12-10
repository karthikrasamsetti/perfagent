# Describe: usability findings and plan

Status: Phase 1 done on `develop` (2026-12-08); Phases 2 and 3 open. Top priority (owner, 2026-12-07: "Describe is still not working as expected; I am not able to use it").

## How this was found

A real session, not fixture checks: a fresh workspace, a scratch backend with real AI, and the practice shop on port 8010 (which publishes `/openapi.json`). The task was the one a tester would bring: "Check the shop holds up during a sale: people browse products, add to cart and order."

## Findings, in the order a tester meets them

| # | Where | What happens | Why it matters |
| --- | --- | --- | --- |
| D1 | New test, no project | A red "Create or open a project first." toast; nothing else. | The first click fails. |
| D2 | New test | A separate "Create a test" form asks for name and purpose, then Describe asks for the name again. | Two starts for one thing. |
| D3 | Describe, before the first read | Reloading `/tests/new?stage=setup` drops back to the name form; everything typed is lost. | Work disappears. |
| D4 | Quick start, notes only | The AI reads the load numbers, but no requests are found ("No requests yet"), although the project's site publishes an API description. | Describing the test in words gives a test with nothing in it. This is the main failure. |
| D5 | Quick start, notes plus the site address | The test becomes one `GET /`; what the notes said is dropped. | Pasting the site address makes it worse. |
| D6 | Quick start, a file | Choosing a file does nothing until Read input is clicked again; a file then overrides the notes. | Looks broken. |
| D7 | OpenAPI import | All 18 operations become one journey in file order, including sign-up, OAuth token, `/practice/reset`, `/health` and a CSV download. No way to choose. | Not a test of "browse, cart, order". |
| D8 | OpenAPI examples | Example passwords and emails are masked as `<FIELD_REDACTED>` and then block Review until every body is edited by hand. The reason shows only as a "To do" line at the bottom. | The tester is stuck with no clear next step. |
| D9 | Request bodies | Requests without a body show placeholder JSON (`{"email":"user@example.test"}`). | Looks like real data. |
| D10 | Modes | Quick start, Conversation and Manual form overlap; Conversation still shows emoji and arrows. | Unclear where to start. |
| D11 | Details | Drop strip is white in dark mode; notes use a code font; the intro line is repeated. | Polish. |

## Goal

A tester types what they want to test, in words, for a project whose site is known, and gets a reviewable plan with the right requests in the right order, in one page, without hand-editing JSON. Every guess is marked and can be tried on the site before Review.

## Plan

Planned with the `planner` agent on 2026-12-07.

### What the tester gets

New test opens Describe directly, in the current project. There is no separate name form. The tester types, for example, "Check the shop holds up during a sale: people browse products, add to cart and order", and presses Read.

PerfAgent then:

- fetches the API description from the project's own site (one read-only GET);
- picks the operations the notes describe;
- orders them with the ids linked between steps.

The page then shows:

- **Requests:** sign in, `GET /products`, `POST /carts`, `POST /carts/${cart_id}/items` and `POST /orders`, each marked *Suggested* with a "Why this?" line.
- **Left out (13):** the operations not used, each with an Add button.
- **Needs a test account:** one card with email and password fields, or a CSV upload.
- **Traffic** and **Must pass**, as today.

Review is then available without editing any JSON. Work is saved from the first keystroke.

### Root causes

| # | Cause |
| --- | --- |
| D1 | `showNewTestForm` stops with an error when no project is open (`controller.js`). |
| D2 | A separate `#newTestForm` and `startNamedTest`; Describe asks for the name again. |
| D3 | Only the name survives a reload. The draft is saved only after the first read, keyed by name, without the notes. |
| D4 | Notes give requests only when they literally say `GET /x`; `/api/guided-post/notes` returns only load numbers; nothing looks for the target's `/openapi.json`. |
| D5 | Any URL in the notes becomes `GET <path>`, and then the steps in the notes are skipped. |
| D6 | A chosen file only sets state; the auto-read watches the text only; a file switches the notes off. |
| D7 | `describe_import` returns every operation in file order. Header and path parameters are ignored, so `Idempotency-Key` and `{cart_id}` are not wired. Response evidence is dropped. |
| D8 | `redact()` turns example secrets and emails into `<…_REDACTED>`; readiness then blocks Review, and the reason shows only in the footer. |
| D9 | The body placeholder is example JSON. |
| D10 | Three overlapping tabs; Conversation still had emoji (removed on `fix/ui-gaps`). |

### Phase 1: the sale scenario works end to end (done 2026-12-08)

**Backend**

1. **`parse_openapi`** also records tags, path and header parameters, request and response content types, and whether the operation needs auth. These are additive fields only.
2. **`describe/discover.py`** fetches the API description, and nothing else, from the project's saved target:
   - The origin comes from the server, never from the request.
   - It tries at most 4 fixed paths, with GET only.
   - It sends no cookies or auth, follows no redirects, waits at most 5 s and reads at most 2 MiB.
   - Managed mode allows verified origins only.
   - Each fetch is written to the audit log.
3. **`describe/compose.py`** turns the operation list into a journey:
   - **Leaves out** reset, health, DELETE, OAuth token, form or multipart bodies and non-JSON replies, each with a reason.
   - **Chooses:** the AI picks catalogue indices with a reason for each. It is never given example values and never invents paths. Without AI, a keyword match does the choosing.
   - **Orders:** sign-in comes first when it is needed, and each step that produces an id comes before the steps that use it.
   - **Wires values:** `{cart_id}` becomes `${cart_id}`, `*_id` fields in bodies come from earlier steps, and `Idempotency-Key` becomes `${uuid}`.
   - **Handles secrets:** they become `${email}` and `${password}` plus a "needs a test account" item. Nothing is ever shown as `<…_REDACTED>`.
4. **`POST /api/describe/read`** takes the notes, a file and a URL together and returns the steps, the left-out operations, what is needed, the load and a question. `/api/describe/import` stays for now.
5. **`/api/data`** masks secret-named columns in sample rows.

**Frontend**

1. **`DescribeStart`**:
   - Read sends everything at once.
   - A URL on the same site is only a hint.
   - Choosing a file reads it.
   - Steps show *Suggested* and "Why this?".
   - The page has the Left out list and the account card.
   - Readiness items show in the card they belong to.
   - An empty body shows "No body".
2. **Draft (D3):** the draft is keyed by project, saves the notes from the first keystroke and is restored on `/tests/new`.
3. **New test:**
   - With one project, it opens Describe directly.
   - With several projects, it shows an inline picker.
   - With none, it goes to the project form and returns.

### Phase 2: try before Review, reopen anything

- `/api/explore` checks that the target is the project's own site. Writes stay off for production.
- Explore starts with the composed journey; a step that worked changes from *Suggested* to *Confirmed*.
- Quick state is saved on the server. A new `stateFromPlan` lets older plans open on the same page.

### Phase 3: three clear ways in (owner decision, 2026-12-08)

The owner wants all three Describe modes kept, each clearly labelled:

- **Quick start**, marked *Recommended*. It stays the default.
- **Manual form**, kept and fixed. It needs its own real-use pass, just as Quick start had.
- **Conversation**, marked *Beta*.

The old Create a test name form still goes (New test already skips it), and the rest of D11 gets fixed.

### Tests

- **pytest:**
  - Discovery: origin only, GET only, no redirects, no credentials, size cap, managed rules.
  - Compose: against the practice shop's own spec, in-process. Gives the sale journey, unsafe operations end up in Left out, invented indices are dropped, the result matches without AI, and no `_REDACTED` appears.
  - Chain: compose, then plan, gives captures and no blocking review items.
- **vitest:** draft keyed by project, a same-site URL does not become `GET /`, account readiness, Add from Left out.
- **Browser checks:**
  - New test lands on Describe.
  - Read gives 5 suggested steps and a Left out list.
  - The account card enables Review.
  - Reloading keeps the notes.
- **Acceptance** against the practice shop on 8010: draft, approve, run Verify once, and confirm at least one cart and one order were created.

### Open questions for the owner

- Should managed mode (verified HTTPS sites) get discovery later? Describe is hidden there today.
- The password from the account card is stored as a test data file, like an uploaded CSV. Is that acceptable?
- Specs above about 150 operations: ask the tester to name an area (tag) first.

## Phase 1 result (2026-12-08)

Real use, scratch backend with real AI and the practice shop:

1. New test with no project opens the project form. Saving it returns to Describe.
2. The notes typed before Read survive a reload.
3. Read input finds the shop's API description (18 operations) and the AI picks sign-in, `GET /products`, `POST /carts`, `POST /carts/${cart_id}/items` and `POST /orders`. 13 operations are left out, each with a reason.
4. The only to-do is the test account. Filling the card clears it.
5. Review opens with `token`, `cart_id` and `product_id` captured, the Authorization header added and Approve available.

Two decisions taken while building, for the owner to confirm:

- An address typed in the notes is the test's target, as before. Discovery reads only the project's saved site, never another one.
- A request on another site gets no API search: the test starts from that one request.

Still open from the findings: D10 (label the three modes, fix Manual) and the rest of D11 are Phase 3. Trying the journey before Review is Phase 2.

## Manual form (2026-12-08)

Real use with the sale journey found:

| # | What happened | Fix |
| --- | --- | --- |
| M1 | Manual was two forms stacked: a one-request form with its own notes box and **Review test plan**, and a collapsed multi-request form with its own purpose, traffic and pass rules and a different button, **Draft test plan**. The journey worked only in the hidden form. | The owner chose one form. The requests list is open, with a test name field and one **Review test plan** button. The one-request CSV form sits below, collapsed. |
| M2 | Planned peak left requests per second empty, and drafting failed with "must be a whole number". | 50 is suggested, as in Quick start, and the calculator stays open. |
| M3 | `/carts/{cart_id}/items` failed with "Endpoint coverage mismatch". | Path parameters become `${name}` when the request reaches the planner. |
| M4 | "Open planning conversation" was inside Manual. | Removed; Conversation is its own tab, marked Beta. |

After the fixes, the sale journey built by hand reaches Review with `token` and `cart_id` captured.

## Phase 2 result (2026-12-08)

- Try them on my site uses the Describe account, site kind and journey; tried on the practice shop: 6 requests sent, 5 worked, every step Confirmed.
- Quick start state is kept with the test on the server; a test drafted, cleared from the browser and reopened came back "as you left it".
- Older tests open on Quick start rebuilt from the plan; tests Quick start cannot show open on Manual.
- Not done: `/api/explore` project-origin check (still an owner question). Re-drafting a reopened test with the same name is refused (409); needs a "replace this test's draft" route.
