# QA area B: Describe and Review

App: http://127.0.0.1:8091 (local mode, AI keys blank). Target: practice shop on 8010. Project used: **QA-B Shop** (`4db021f95bfb42ddaf3730d99d3d93a8`).
Plans created: `e7e137d1…` (Quick start + Try), `747101ee…` (Manual, approved), `0d6986e0…` (Quick start without Try).
Scripts: `scratchpad/qa/area-b/s*.cjs`. Screenshots: `scratchpad/qa/shots/b-*.png`. Fixtures: `scratchpad/qa/area-b/fixtures/`.
Load sent to 8010: Try (6 requests), Try one request (1 GET). Nothing else. No outside lookup (`api.ipify.org` was not pressed).

## 1. Summary

- About 45 feature checks: **27 Pass, 12 Partial, 3 Fail, 4 Not tested**.
- **17 bugs: 0 Critical, 4 High, 7 Medium, 6 Low.**
- The main Quick start path works without AI: notes, then the found API description, then 5 requests in order, then the account card, then Try, then Review. Names with HTML are escaped everywhere I checked.
- Describe still breaks for **cURL from a browser** and **Postman collections that use `{{base}}`**. A dropped OpenAPI file on its own gives an empty test.
- On secrets: the **request preview shows real passwords** from the test data file, and the **client secret is saved as a value**.

## 2. Feature results

| Feature | What tested | Result | Evidence |
| --- | --- | --- | --- |
| New test opens Describe | Create test from the project's Tests page | Pass | b-04-describe |
| Quick start, notes (sale scenario) | Notes, Read, 18 operations found, 5 requests chosen, 13 Left out with reasons, account card | Pass | b-05-notes-read |
| Notes without AI | 503 from `/api/guided-post/notes`; the message is shown and the rules path still works | Pass (copy issue) | b-05 |
| Account card | Fill and Use this account; to-do clears; `test-account.csv` stored with password masked (`•••`) in `/api/data` | Pass | s06 |
| Draft survives a reload | Notes, read result and account restored ("Opened as you left it.") | Pass | b-06-after-reload |
| Try them on my site | 5 of 5 requests worked, steps marked Confirmed, Keep these steps | Pass, but the site-kind radios are broken (B-5) | b-08-try-result, b-10 |
| Try one request | Confirm dialog, reply shown, check chips offered | Pass | b-36-try-one |
| Left out → Add | `GET /me` added to the requests | Pass | s33 |
| Question (intent) change | Changed to Breaking point; traffic changed to 20 users, stress shape | Pass (cards clip text, U-5) | b-36-dark |
| Import: HAR | 2 requests, query kept in `query_params`, static `.js` dropped, Authorization/Cookie not shown | Pass | b-16-import-shop_har |
| Import: Postman | `{{base}}` paths broken, query and headers dropped | **Fail** (B-2) | b-16-import-shop_postman_json |
| Import: OpenAPI file only | 18 operations read, 0 chosen, "No requests yet" | Partial (B-7) | b-16-import-shop-openapi_json |
| Import: cURL with query string | No credential: OK. With Authorization or Cookie (browser "Copy as cURL"): refused | **Fail** (B-1) | b-18-curl-auth, b-18-curl-devtools |
| Import: cURL with a JSON password body | Imported; to-do says "Replace hidden values (<…REDACTED>)" | Partial (B-8) | b-17-curl2 |
| Plain URL with query | One-request smoke test, query kept in the path | Pass | b-17-url |
| Edge: empty or whitespace input | "Paste a URL, cURL commands or notes, or drop a file first." | Pass | b-32 |
| Edge: garbage, unicode, 10,000 characters | No crash. Unicode or German notes give 0 requests without AI. Long text is cut silently | Partial | b-32-edge-* |
| Edge: HTML/script in notes, test name, step name, journey name, CSV cells, requirement text, row-maker values | Escaped everywhere; no dialog fired; no injected element | Pass | s20, s21, s22, s32, s33, s34 |
| Manual form | Journey with 2 requests, then Review ("drafted by rules"), then Approve | Pass | b-20-manual-* |
| Conversation (Beta) without AI | Error shown; the message is technical | Partial (B-15) | b-19-conv-sent |
| Review: add step, method, path | Unknown `${var}` and a path without "/" both flagged Must fix | Pass | s21 |
| Review: reorder steps | No control exists in Review | Fail (usability, U-3) | ReviewJourneys.tsx |
| Review: think time | min 5 / max 1 accepted with no message | Partial (B-13) | s21 |
| Review: load profile | Users 0 or −5, duration 0, users 100,000,000: no message; a different value is approved | Fail (B-6) | b-24-* |
| Review: load types and shapes | ramp, spike, soak and stress change the shape | Pass ("1 users" grammar) | s23 |
| Review: pass rules, + Add rule | Rule rows added | Pass | s23 |
| Requirements | Add requirement links nothing without AI; manual linking is offered; HTML escaped | Partial | b-31-requirements |
| Ask AI to change the plan (no AI) | Rules-based proposal "Changed the load to 10 requests per second…" | Pass | s31 |
| Ask AI to suggest checks (no AI) | "Error: OPENAI_API_KEY is not set…" | Partial (B-15) | b-31-suggest-modal |
| Check for improvements | "No improvements found by the fixed rules." | Pass | s31 |
| Test data: upload CSV | Password masked in the card, HTML cell escaped | Pass | s34 |
| Test data: Make rows | Pattern `{n:05}+{run}`, list, number, random letters, env secret; Show sample; Download CSV (env column left out); Use these rows | Pass | b-22-rowmaker-* |
| Test data: row modes | Radios shown; default is unique for made rows | Partial (not set in Review via script) | s22 |
| Request preview | Two iterations shown; **real passwords shown** | **Fail** (B-3) | b-14-cc-preview, b-34-preview-password |
| Sign-in: bypass header | Name and env name accepted; a pasted value is turned into a name | Partial (B-10) | s12 |
| Sign-in: Addresses to allow-list | Panel and text shown; lookup not pressed | Partial | s12 |
| Sign-in: client credentials | Secret saved as a value (B-4) | Partial | s14, s15 |
| Sign-in: test accounts with TOTP | A plain password or seed is refused; the reason shows only in "Before you approve" | Pass (copy issues) | b-13-* |
| Sign-in: browser sign-in steps | Steps, `${env:}`, `${totp:}`, sign-in sites (rejects `javascript:`), local storage key; draft saved with names only | Pass | s30 |
| Browser journeys | Add journey, steps, Up/Down, Type from a hidden value; a plain password into `#password` is refused | Pass | b-28-browser-journey |
| Plan diff | Only offered as "Changes from the AI draft"; no AI draft exists without AI | Not tested | PlanAssistant.tsx:58 |
| Save and Restore draft (Review) | Save and Restore work; Save is refused while any field is invalid | Partial (B-9) | s14, s15, s29 |
| Unsaved-change warning | Full reload: browser beforeunload. In-app navigation: no warning, edits lost | Partial (B-11) | s25 |
| Approve | Approve is blocked by Must fix and moves to Verify when clean | Pass | s13, s24 |
| Secrets in plan JSON and page HTML | Passwords and seeds never in `/api/plans`; client secret is in the draft API (B-4) | Partial | s14 |
| Console and network | Expected 4xx/5xx for validation and AI-off; no page errors | Pass | all |

## 3. Bugs

### B-1 (High) A cURL with any credential header, such as browser "Copy as cURL", is refused
**Steps:** In Quick start, paste `curl 'http://127.0.0.1:8010/search?q=mug&limit=5' -H 'Accept: application/json' -H 'Authorization: Bearer X'`. A DevTools copy with a `Cookie` header fails the same way.
**Expected:** The request is imported. The credential is dropped or replaced with a sign-in step, and the user is told which header was dropped.
**Actual:** 422 and only "Some cURL options change the request and need the advanced editor." The message does not say which option, and there is no screen called "advanced editor". A request fires on every keystroke, which gave 3 to 5 422s in the console.
**Evidence:** b-18-curl-auth.png, b-18-curl-devtools.png, s18.
**Suspected cause:** `importers/curl.py:432-437` adds a "Sign-in values (…) hidden" warning for any secret header, and `api/app.py:944-945` turns any cURL warning into a 422, throwing away the warning text.

### B-2 (High) Postman `{{base}}` variables and query parameters are not resolved
**Steps:** Drop `fixtures/shop.postman.json` (it defines collection variable `base` and URLs such as `"{{base}}/carts"`).
**Expected:** Paths `/carts` and `/auth/login`, on the target from `base`. Query `page=2` and the `Accept` header kept.
**Actual:** The paths become `${{base}}/carts` and `${{base}}/auth/login`. `query_params` is `{}` and headers are `{}`.
**Evidence:** b-16-import-shop_postman_json.png; raw `/describe/read` output in s16.
**Suspected cause:** `importers/endpoints.py:413-423` (`_postman_url_path`) takes `urlsplit("{{base}}/carts").path` without applying `col["variable"]`. `url.query` is never read.

### B-3 (High) The request preview shows real passwords from the test data file
**Steps:** Use Describe's account card (or upload a CSV with a `password` column). Open Review, then Journey tools, then Preview two iterations.
**Expected:** Secret-named columns are masked, as in the data card and `/api/data` (`•••`).
**Actual:** The preview body shows `"password": "Practice-123"` for every iteration.
**Evidence:** b-14-cc-preview.png, b-34-preview-password.png.
**Suspected cause:** `api/app.py:1741-1790`. `request_preview` passes raw `_data_rows(...)` to `preview_requests` and masks only for guided-post. `/api/data` applies `explorer_mask` (app.py:1338/1367).

### B-4 (High) The client credentials secret is typed and saved as a value
**Steps:** In Review, open Sign-in and access, choose Client ID and secret, type a secret, then Save draft. Then `GET /api/projects/{id}/drafts/review?plan_id=…`.
**Expected:** Per bot-protection-and-sign-in.md, a secret is "never typed into PerfAgent"; only `${env:PERF_FILL_*}` names are stored.
**Actual:** The plaintext secret (`QA-SECRET-abc123`) comes back from the draft API and sits in the page's password input value. The hint says "Saved with this plan".
**Evidence:** s14, s15 output.
**Suspected cause:** `frontend/src/components/review/SignInHelper.tsx:76-80` and `contracts/load_model.py:1295`. There is no hidden-name option for `client_secret`.

### B-5 (Medium) The "What kind of site is this?" radios in Try them on my site lose their checked dot
**Steps:** Quick start, then Try them on my site, then click Test, Staging or Production.
**Expected:** The chosen option shows as checked.
**Actual:** All three visible radios show unchecked. The checked state moves to a hidden copy in the Manual form. React state does change (Production turns off writes). The ids `exploreWrites`, `exploreUser`, `explorePassword` and `exploreRun` are also duplicated in the DOM.
**Evidence:** b-10-site-kind-after-click.png, s09.
**Suspected cause:** `ExplorePanel.tsx:152` uses a fixed `name="exploreSite"`. The panel is mounted twice: `DescribeStart.tsx:507` and `TestWorkspacePage.tsx:238`.

### B-6 (Medium) Invalid load values are ignored silently, and a different value is approved
**Steps:** In Review, open Edit load and pass rules. Set Peak users to 0 (or −5, or 100000000), or Duration to 0. Then Approve.
**Expected:** An inline error, and Approve blocked.
**Actual:** No message. The shape still shows the old users. 100000000 gives a 422 from `/api/load-profile` that only reaches the console. The plan approved with 5 users while the field showed 0.
**Evidence:** b-24-users-huge.png, b-24-approve-0users.png; approved plan `747101ee…` has `target_users: 5`.
**Suspected cause:** The `pfUsers`/`pfDuration` handlers in `controller.js` drop invalid input without feedback.

### B-7 (Medium) Dropping an OpenAPI file alone gives an empty test
**Steps:** Quick start, drop the shop's `openapi.json`, add no notes.
**Expected:** A suggested journey, or a clear "pick the operations you want".
**Actual:** "Read shop-openapi.json: 18 operations", then "No requests yet". All 18 are under Left out, and each must be added by hand.
**Evidence:** b-16-import-shop-openapi_json.png.

### B-8 (Medium) cURL with a JSON password still ends in a `<…REDACTED>` to-do
**Steps:** Paste a `curl -X POST …/auth/login --data-raw '{"email":"…","password":"…"}'`.
**Expected:** Per Phase 1, `${email}`/`${password}` and an account card; nothing shown as REDACTED.
**Actual:** To-do: "Replace hidden values (<…REDACTED>) with safe test values". The notes and OpenAPI paths handle this correctly.
**Evidence:** b-17-curl2.png.
**Suspected cause:** `api/app.py:961` uses `redact(body)` on `/api/describe/import` instead of the compose path's account handling.

### B-9 (Medium) Save draft is refused while any field is invalid, and the message does not name the field
**Steps:** In Review, add a browser journey step (it defaults to Click with no selector), then Save draft.
**Actual:** "Fix the invalid Review fields before saving the draft." (PUT 422). A draft cannot hold work in progress.
**Evidence:** s29.

### B-10 (Medium) Pasting the bypass value into "Hidden value name" stores it, uppercased, in the plan
**Steps:** Sign-in and access, Add a bypass header, type `super secret value 123` in Hidden value name.
**Actual:** It becomes `PERF_FILL_SUPER_SECRET_VALUE_123` with no warning.
**Evidence:** s12.
**Suspected cause:** `BotProtection.tsx:41` calls `hiddenName()`. The same happens for browser-journey hidden names: `shop password!` becomes `SHOP_PASSWORD_`.

### B-11 (Medium) Review edits are lost without warning on in-app navigation
**Steps:** Edit a step name in Review, then click Tests in the sidebar, then reopen the test.
**Expected:** A warning, or an automatic draft.
**Actual:** No prompt and the edit is gone. A full reload does show the browser's beforeunload prompt, but the edit is still lost, because the draft is only saved manually.
**Evidence:** s25.

### B-12 (Low) Server validation messages are doubled and use jargon
Examples: "…never as plain text.. Fix the value it names." (double period), "Idp origins: …", and "A page name starts with a letter…" for a *journey* name. The Must fix line says "Fix the value it names" without naming the step.
**Evidence:** s13, s28, s30. Messages are built in the Review findings code that wraps the 422 details.

### B-13 (Low) Think time "5 to 1" is shown but silently saved as 5 to 5
Longest pause below the shortest is not committed and the field keeps showing 1. Cause: `StepEditor.tsx:305-306`.

### B-14 (Low) The Postman Authorization header and the HAR Cookie are dropped without notice in Describe
Good for secrets, but nothing tells the user that sign-in now needs a test account.

### B-15 (Low) The AI-off messages are developer text
"OPENAI_API_KEY is not set; the openai provider needs it (see .env)." appears in Conversation and in Suggest checks (prefixed "Error:"). Quick start's equivalent is "Your notes could not be read with AI (AI suggestions are unavailable. You can enter the settings directly.)." (nested parentheses).
**Evidence:** b-19-conv-sent.png, b-31-suggest-modal.png.

### B-16 (Low) Grammar: "1 rows" and "1 users"
"test-account.csv · 1 rows · Random rows" in the Test data overview; "1 users for 5s" in the load shape.

### B-17 (Low) OpenAPI placeholder text leaks into bodies
`POST /orders` body carries `"note": "string"` from the schema's example type.
**Evidence:** plan `e7e137d1…`.

## 4. Describe usability: where a new user gets stuck

1. **Pasting what they already have fails.** A browser "Copy as cURL" is refused with a vague message (B-1), and Postman collections with `{{base}}` give broken paths (B-2). These are the two most common inputs a tester brings. This is the strongest candidate for "I can't use Describe".
2. **Dropping an API file gives an empty test** (B-7). The user has to find the collapsed "Left out (18)" and press Add 5 times.
3. **Without "Try them on my site", the rules guess wrong.** The sale journey saves `${token}` from the field `token`, but the shop returns `access_token`. It is only flagged as "Check" in Review, so Verify will fail for anyone who skips Try.
4. **Value sources contradict each other.** The `email` field shows "Comes from: Keep example" and warns "Every user sends the same value… Generate it instead". Its value is `${email}` from the data file, and "What the first three virtual users send" shows the literal `"${email}"` for every user (b-05).
5. **Sign-in and access is hard to find.** It sits inside the collapsed "Journey tools" in Review, labelled "sign-in helper", even though the guide says everything is in "Review → Sign-in and access". The request preview is hidden in the same place.
6. **Steps cannot be reordered in Review.** Describe's Try reorders them, but in Review the only way is remove and re-add.
7. **Non-English or vague notes give nothing without AI**, and the reason is only in the AI-unavailable line.
8. **Conversation mode** fails only after the user sends a message. Nothing on the tab says AI is not configured beforehand, and its examples point at `http://127.0.0.1:8000`.
9. **Manual form** starts at 50 virtual users with an error-rate rule of 5%. Quick start uses 10 users and 1%. The defaults differ between modes.

## 5. UX, visual and copy issues

- U-1: The duplicate Try panel ids (B-5) also break label/`for` pairs for screen readers.
- U-2: Notes are sent on every keystroke for cURL/URL. Several 422s pile up in the console while typing.
- U-3: There are no up/down controls for request steps in Review, while browser journeys have them.
- U-4: "Must pass · 0 of 3 requirements measured" drops to 0 whenever the server rejects a field. That reads as if the requirements broke.
- U-5: In Describe's Question picker, the card text is clipped ("Is this release ready at normal traffic?" is cut after "normal") (b-36-dark).
- U-6: "Build plan →" still has an arrow (D10).
- U-7: Dark mode for the Describe drop strip (D11) was not confirmed. The emulated dark scheme did not switch the app theme.
- U-8: `docs/status/describe-review-redesign.md`, named in the brief, does not exist.
- U-9: The new-project form saved `ci: ["jenkins"]` when "Set up later · run locally" was chosen (seen in `/api/projects`; outside area B).

## 6. Not tested, and why

- **Plan diff:** only offered as "Changes from the AI draft", and there is no AI draft with AI off.
- **"Find this computer's address":** it contacts `api.ipify.org`, an outside site.
- **Verify and Run** after approve: area C. The B-3 token guess was not confirmed by a Verify run.
- **JMeter import, and the D1 no-project start:** not run because of time. D1 is also not reproducible because the shared DB already has projects.
- **Real dark-mode theme toggle, and approving with Sign-in methods against the live IdP:** not run.
