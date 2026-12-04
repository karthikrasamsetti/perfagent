# Plan: redesign the Describe page

Agreed with the owner on 4 December 2026. Mockup: https://claude.ai/artifact/Tuh6ZGt38fH6MBYFgQ1TvN (private). Only the first page changes; Review, Verify, Run and Report keep their design.

## Why

Describe has two forms that build the same test:
- the quick start ("What do you want to test?");
- a second, older form under "Advanced requests and workloads".

They lead to two different looks of Review. People can't tell which to use.

## The new page

One page, built from the quick start:

1. **Start box.** Paste a URL, cURL commands or notes, or drop a file (OpenAPI, Postman, HAR, JMeter, CSV of accounts, access log). The seven test purposes appear as chips. **Read input** fills everything; nothing is sent to the site.
2. **What PerfAgent found.** A short list of what was read, assumed and still to confirm.
3. **Your test.** Five cards, each with a one-line summary and **Change**:
   - **Question:** one of the seven purposes, picked from the words.
   - **Requests:** the journey; each request opens a panel.
   - **Test data:** a CSV of accounts or one shared account.
   - **Traffic:** a chart and a sentence, with presets; exact stages, the executor and traffic from a log under **More options**.
   - **Must pass:** plain-language lines, each marked linked or not measured.
4. **Request panel** (one per request):
   - **Body and data:**
     - Layout A: the example body, plus a field table where each field shows where it comes from: Keep example, Data file column, Generate (email, UUID, number range, text, time, date, counter, list), Earlier response, or Secret.
     - Under it, layout C: what users 1 to 3 send.
     - PerfAgent picks a source for each field and marks it Suggested.
   - **Checks:** layout 2. The reply from **Try one request** sits beside the list of checks. Clicking a field name checks that it exists; clicking a value checks that it equals that value. PerfAgent suggests checks from the reply and the requirements. **Suggest more with AI** sends the masked reply through the guarded provider.
   - **More:** headers, query parameters, body type, saved values, wait until ready, repeat, how often it runs, and the pause after it.
5. **Ask PerfAgent to change it.** One box replaces "Suggest a check with AI", "Ask AI to change this plan" and the planning conversation mode. Every AI change can be undone and shows what changed.
6. **Footer.** A readiness line lists what blocks a good test, each item linking to its place, then **Review test plan**. The draft saves automatically.

**Review always opens as a summary first.** **Edit full plan** opens the full editor.

## Added on request

1. **"Why this?"** on every suggested value: a one-line reason.
2. **Unique values.** A sign-up email, order ID or idempotency key left as "Keep example" is flagged ("every user sends the same value; the site will reject repeats"), with a one-click switch to Generate.
3. **Data file check:**
   - shows the columns and the row count;
   - warns when there are fewer rows than users;
   - maps columns to body fields by name.
4. **Readiness bar** in the footer (see above).
5. **Journey mix** in the Traffic card when traffic or a log is given (from G3).
6. **Templates:** Login API, e-commerce checkout and public page smoke, plus **Copy a past test**.
7. **Undo** for every AI change.
8. **Machine-size hint:** the virtual users needed for the target rate, and whether this machine can run it.

## Try one request

The confirmation says plainly that it **sends one real request to the server**. It names the host, method and URL, and shows the masked body with each field's source. It says whether the request may create or change data, and that nothing else is sent.

After sending, the request and the reply appear side by side, masked. Checks can be added from the reply with one click, and AI can suggest more through the guarded provider. Secrets are hidden before the AI sees anything; the AI sees field names and masked values only.

## Build phases

Each phase ends with its tests, the browser checks and screenshots for the owner.

| Phase | Scope |
| --- | --- |
| P1 | Try one request: clear confirmation, request and reply side by side, click-to-check, AI-suggested checks. Review always opens as the summary first. |
| P2 | New page shell: the start box with file drop and purpose chips; What PerfAgent found; the five cards wired to the existing plan API; footer with readiness. |
| P3 | Request panel: Body and data (A + C), Checks (layout 2), More. |
| P4 | Additions 1 to 8. |
| P5 | Remove the old advanced form and the conversation mode. Every element ID used by `controller.js` and `tests/ui_smoke.cjs` is either moved or its check rewritten. |

## Rules

- **Nothing is sent to a site** without a click on a Try button.
- **Fixed rules still win:** no data changes on production, no deletes, verified sites only.
- **AI never decides pass or fail.**

## Progress (4 December 2026)

**P1 is done**, merged and pushed. Try one request now:
- states that it reaches the real server and names the host;
- lists each field's value source, masked;
- offers **Suggest more checks with AI**, which goes through the guarded provider using the masked reply only.

The files involved are `components/describe/GuidedPostForm.tsx` (the dialog, `hostOf`, `suggestFromSample`) and `components/describe/SampleExchange.tsx`.

**P2 is done** on `feat/describe-redesign` (commit `d346f1a`). It is not yet merged or pushed.
- `components/describe/DescribeStart.tsx` and `describeStart.css` hold the new start page:
  - the start box, file drop and seven purpose chips;
  - **What PerfAgent found** and the five cards;
  - the readiness footer;
  - **Review test plan**, which calls `controller.draftFromDescribe(fields)`.
- `draftFromDescribe` posts the same body as the older form. It shares `applyDraftedPlan(j)`, which was taken out of `doPlan`.
- Reading the start box uses existing endpoints only: `/api/describe/import` (files and cURL) and `/api/guided-post/notes` (notes, through AI).
- The purpose comes from `purposeFromWords()`. Workloads come from `TEST_INTENTS` in `workspace/testIntents.ts`, and the preset numbers match the old form's presets in `controller.js`.
- `components/review/PlanSummary.tsx` makes Review open every non-guided plan as a summary, with **Edit full plan**.
  - It reuses the `.guided-review[data-compact]` CSS rule that hides the full editor.
  - **Always open the full plan** is saved in `localStorage` under `perfagent:review-full`.
- The older forms still sit under the new page, under the heading "Or use the previous forms". P5 removes them.
- Browser checks: 415 pass. `tests/ui_smoke.cjs` pins `perfagent:review-full` so the older Review checks see the full editor; the new checks follow "Describe redesign (P2)". The keyboard check "Keyboard can return to Describe" failed once and passed on the rerun, so it can be flaky.

**P3 is done** (4 December 2026). Clicking a request in the Requests card opens `components/describe/RequestPanel.tsx`:
- **Body and data:**
  - an editable body, plus a field table where each field has a source (Keep example, Data file, Generate, Earlier reply);
  - a "Why this?" reason for each suggestion;
  - a warning with a **Generate it instead** fix when a value that must be unique is left as the example;
  - a preview of what users 1 to 3 send.
- **Checks:** **Try one request**, with the same clear confirmation as P1. Clicking a field in the reply adds an `exists` check; there are AI suggestions and Expect-status buttons.
- **More:** headers for the request.

The Test data card attaches a CSV through `/api/data` and shows its columns, row count and a warning when there are fewer rows than users. It offers the row mode; `attachDescribeDataFile` hands the file to Review.

On drafting, `withSuggested` and `bodyWithSources` write each source into the body as a plan token: `${column}`, `${randomEmail}`, `${randomInt(1,3)}` or `${product_id}`. The planner's `infer_captures` adds the capture for an earlier-reply value, and the k6 renderer turns the tokens into real values. Browser checks: 422 pass.

**P3 limits:**
- Try one request in the panel covers GET and POST only.
- Data-file and earlier-reply values use the example value for that single try.
- Wait-until, repeat, how often a request runs, and body types stay in Review's step editor.

**P4 is mostly done** (4 December 2026). Done:
- **1. "Why this?"** for each field (P3) and for the picked question.
- **2. Unique-value warnings** with a fix (P3).
- **3. Data file check** (P3).
- **4. Readiness footer** (P2).
- **6. Templates:** Login API, E-commerce checkout, Public page smoke.
- **8. Machine-size hint** in the Traffic card.

Reading a new input now replaces the requests. The pure rules live in `describeRules.ts` and `requestSources.ts`, with unit tests in `describeStart.test.ts`.

Still open:
- **5. Journey mix:** reuse G3's `TransactionsPanel` with a traffic file in the Traffic card.
- **7. Undo for AI changes:** this comes with the P5 Ask box.
- **Copy a past test.**

Checks: 423 browser checks and 71 frontend tests pass.

**P5 is done** (4 December 2026), with one deliberate limit.
- **Older forms hidden:**
  - The single-request form and "Advanced requests and workloads", including its "Open planning conversation" button, are no longer shown. The new page is the only way in.
  - They stay in the DOM inside `.describe-older`, because `controller.js` still reads their fields for Import script, Import from Git and saved Describe drafts.
  - `localStorage['perfagent:legacy-describe']='1'` shows them again; the Chrome suite sets it so their older checks keep running.
  - **Deleting that markup** and moving the controller off its fields is the remaining clean-up.
- **Try them on my site** (exploration, then the journey mix from a traffic file) now lives in the Requests card. `ExplorePanel` and `TransactionsPanel` take the page's own requests and draft through `draftFromDescribe`. A journey rate from traffic replaces the purpose's load settings.
- **Ask PerfAgent to change it** sits on the Review summary (`PlanAssistant`). It proposes a change, shows the difference, and changes nothing until the tester accepts; that is the undo.
- **Checks:**
  - `tests/test_describe_start_contract.py` checks every purpose's request shape against the real planner.
  - Totals: 974 backend tests, 71 frontend tests and 425 browser checks pass.

**Not built:** "Copy a past test" (P4.6). The Tests library already opens a past test to edit; a one-click copy is still to do.

**Owner review fixes (5 December 2026):**
- Describe has tabs again: **Quick start** (the new page), **Conversation** (when AI chat is on) and **Manual form** (the complete older form, single request and advanced).
  - A new test opens on the tab the tester last clicked; Quick start is the default.
  - Opening a saved test shows the form it was made with, filled with its details. The manual-form refill is `fillManualFromPlan` in `controller.js`, and `?step=1` now works for every test.
- The sample requests the workspace used to put into the manual form at start-up are gone.
- The new page no longer shows sample text: the example links are gone, and the templates appear only before reading and use the project's own site.
- A URL or cURL command is read as it is typed. Notes still wait for **Read input**, because they go to AI.
- The `perfagent:legacy-describe` flag is gone; the Chrome suite selects the Manual form through `perfagent:describe-mode`.

## Next steps for the next agent

**P3: request panel (done; kept for reference).** In `DescribeStart`, clicking a request in the Requests card opens a panel with three tabs (mockup v3, layouts A+C and checks 2).

- **Body and data:**
  - Flatten the example body as `bodyFields()` does in `GuidedPostForm.tsx`.
  - Give each field a source:
    - **Keep:** the literal value.
    - **Data file:** `${column}`. Upload the CSV with the existing dataset flow; see `/api/guided-post/columns`, and check how Review attaches `data_file` with `currentDataFileId` in `controller.js`.
    - **Generate:** the generator tokens in `src/perfagent/generator/generators.py`, for example `${randomEmail()}`, `${uuid}`, `${randomInt(1,3)}`.
    - **Earlier response:** `${var}`; the planner's `infer_captures` adds the capture.
  - Write the tokens into `example_body` before drafting.
  - Show users 1–3 as a preview. `/api/request-preview` can render samples from a draft load model.
- **Checks:**
  - **Try one request** per step: reuse `sampleDescribeRequest` and the confirmation dialog from P1.
  - Clicking a field name in the reply adds a `json_path exists` check; clicking a value adds `eq`.
  - **Suggest more checks with AI:** `/api/suggest-checks` with the masked reply.
  - Send the checks as `assertions` on each endpoint.
- **More:** headers, query parameters, body type, wait-until, repeat and run-once. Each maps to an existing `Step` field in `contracts/load_model.py`.

**P4: additions 1–8** (listed above). The "why this?" reasons can come from the same rules that pick the suggestions:
- `purposeFromWords`;
- the field-source picker;
- `infer_captures` in `src/perfagent/planner/evidence.py`.

**P5: remove the older forms.**
- Remove `GuidedPostForm` and `#describeAdvanced`, with its "Open planning conversation" button.
- Replace them with an **Ask PerfAgent to change it** box that calls the existing refine endpoint (`/api/plan/{id}/refine`) and supports undo.
- Rewrite every `ui_smoke.cjs` check that uses `.guided-post` or `#describeAdvanced`, and keep every element ID that `controller.js` still reads.

**Checks for every phase** (see `docs/model-handoff.md`):
- `.venv/bin/python -m pytest -q -m "not k6"`;
- `cd frontend && npm test && npx tsc --noEmit && npm run build`;
- the Chrome suite.

Commit the rebuilt SPA. Push only with the owner's approval.
