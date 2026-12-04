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
