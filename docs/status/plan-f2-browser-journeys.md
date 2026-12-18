# F2: multi-step browser journeys

Status: built (batches 1–7, 18 December 2026). A live check on a real site is still to do.

Goal: besides timing single pages, a test can walk a real browser through a journey on the site under test, such as sign in, search, add to cart and buy, while the API load runs. The report shows how long each step took and how often the journey failed. It is part of [plan-real-world-acceptance.md](plan-real-world-acceptance.md) section 3b, item 2. The planner agent drafted the design on 18 Dec.

## What exists

- **Pages** (`BrowserPlan.pages`, at most 5): each opens a path, waits for an optional element and records Web Vitals through k6 browser.
  - Pages run locally only: `runner/admission.py` refuses them in hosted mode.
  - Other origins are blocked by `perfagentSameOriginOnly`.
- **Verify** never opens a browser. Smoke runs drop `model.browser`.
- **Aggregator:** points tagged `pa_page` stay out of the API numbers.
- **Sign-in values** for API journeys come from a data file column (`${column}`). Plans store the column name, never the value.

## Decisions (v1)

- **Steps.** A journey (`BrowserJourney`) has 1–15 steps of these kinds:
  - `goto` (path);
  - `click` (selector, optional `navigates`);
  - `fill` (selector, value);
  - `press` (selector, key: Enter, Tab, Escape, ArrowDown);
  - `wait_for` (selector);
  - `expect_text` (selector, text).

  The first step is `goto`. A plan has 0–3 journeys, with 1–2 users each, and 0–10 s between steps.
- **Pages or journeys.** `BrowserPlan` needs at least one page or one journey. Plans without journeys serialize exactly as before.
- **Names.** Page and journey names share one tag namespace, so they must be unique across both.
- **Selectors.** CSS only, at most 200 characters, no control characters, no XPath. Quotes are allowed, since everything enters the script through `json.dumps`. The page selector rule is relaxed the same way.
- **Typed values.** A fill is plain text, `${column}` (a data file column) or `${env:PERF_FILL_NAME}` (read from PerfAgent's own environment at run time and never stored).
  - A fill that looks like a password must use a column or an environment reference.
  - The script also refuses plain text typed into `input[type=password]`.
- **Same origin, fail closed.**
  - Without `page.route`, a journey stops instead of running unguarded.
  - After each step the page must still be on the site under test, or the step fails with "Left the site under test".
  - Third-party payment pages are therefore out of reach in v1: end the journey before payment.
- **Users.** At most 10 browser users in total (pages × users per page + journey users). Local runs only, like pages.
- **CI export** leaves pages and journeys out of the exported script, with a note, until runners have Chrome.
- **Data rows.** Browser journeys take data rows by user number.
- **Metrics.**
  - `browser_step_duration` (tag `pa_step`) and `browser_journey_duration` (without the pauses between steps) are Trends.
  - `browser_journey_failed` is a Rate. Scenario tag `pa_flow`.
  - Web Vitals apply per journey in v1, not per step.
- **Pass rules.**
  - `journey_p95_ms` and `journey_error_rate`, with `browser_journey` set.
  - `step_p75_ms` and `step_p95_ms`, with `browser_journey` and `browser_step` set.
  - LCP, FCP, TTFB and CLS can also apply to a journey.
- **Try in browser.** Runs each journey once (1 user, 1 run, 120 s cap) against the practice shop or a verified site.
  - It reports each step's time or error, and a screenshot of the failed step.
  - Built (batch 6): nothing is stored. The screenshot comes back in the answer as a PNG data URL and the temporary folder is removed, so there is nothing to delete later.
  - Local only, like Verify. It runs against the plan's own target; journeys still cannot leave that site.
  - Readiness adds **Browser for journeys** and **Journey values** (every `PERF_FILL_*` name the journeys type is set).

## Batches

| # | Batch | Status |
| --- | --- | --- |
| 1 | Contract (`BrowserStep`, `BrowserJourney`, journey pass rules), relaxed selectors, plan diff | Done |
| 2 | k6 script: one scenario per journey, step timing, origin check after each step, password guard, `__ENV.PERF_FILL_*`, thresholds | Done |
| 3 | Runner: pass only the referenced `PERF_FILL_*` names, hosted refusal, user cap, CI export drops browser checks | Done |
| 4 | Results: `per_flow` in the aggregator, verdict scopes, report and run view sections | Done |
| 5 | Practice shop pages: sign in, search, add to cart, checkout (HTML, cookie session) | Done |
| 6 | Try in browser: endpoint, step lines, screenshot, readiness check | Done |
| 7 | Review UI: journeys editor with step rows, value source picker, limits, Try in browser | Done |

Each batch merges on its own with tests. Real k6 browser runs against the practice shop are skipped when k6 or Chrome is missing.

## Open questions for the owner

1. Should named extra origins (such as a payment provider) be allowed per verified site?
2. Should a journey that submits an order need an explicit confirmation before a load run on a client site?
3. Is 10 browser users in total the right cap? Each takes about 300 MB.
