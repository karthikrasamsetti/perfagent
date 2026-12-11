# PerfAgent handoff for Claude Code

Updated 9 December 2026. For the current state of the work, read [docs/model-handoff.md](../model-handoff.md) first; the sections below are older notes from 4 December. Start from `develop` on the personal `origin` remote. Use a short feature branch for new work. The company remote requires separate permission.

## Paste this into Claude Code

> Read `docs/development/claude-handoff.md` first. Check the current branch and working tree. Start with the five failing request-capture cases from the AI evaluation. Make one focused change and verify it locally. Keep the tester's explicit endpoint order, checks, and workload. If a required response field is unknown, show that in Review and ask for evidence. We will review screenshots before broad UI changes. Keep the session small and update this handoff before switching tasks. Keep hosted load on approved fixtures and ask before pushing to the company remote.

## Current work (9 December 2026)

The Describe redesign, the Verify readiness checklist, summary-first Review, the dashboard redesign, the dark theme and the sample project are on `develop`. The 9 December batch (requirements library, test data manager, capacity planner, AI quality and more) is described at the end of [docs/model-handoff.md](../model-handoff.md); the secret store waits on the owner's answers in [secret-store-plan.md](secret-store-plan.md). All eight batches of [plan-security-ai-speed.md](../status/plan-security-ai-speed.md) (security fixes, rate limits, AI factory and costs, caching, guardrails, AI evaluation, AI review, app speed) are on `develop`; release 0.5.1 to `master` waits for the owner's go. See [docs/model-handoff.md](../model-handoff.md) and the CHANGELOG for details and next steps.

## Where to pick up

| Priority | Work | Acceptance |
| --- | --- | --- |
| ~~1~~ | ~~AI request capture and ordering~~ | **Done 4 December 2026**, see below. |
| 2 | Screen-by-screen UI review (partly done: Describe, Review, Verify and Dashboard were redone; see model-handoff) | Use one real local checkout through Describe, Review, Verify, Live Run, and Report. Ask the owner which areas feel too basic. Agree what users should see first and what can sit under Advanced before redesigning broadly. |
| 3 | Hosted CI acceptance | Configure a dedicated runner-local GitHub workflow and an Azure demo pipeline with a scoped result publisher. Verify pass, threshold failure, cancellation, and the linked report in both providers. |

**Item 1 result (4 December 2026, Claude Code):** a shared step after every draft (`infer_captures` in `src/perfagent/planner/evidence.py`) captures each `${value}` nothing supplies, from the earlier request that returns it (sign-in for a token, a create for its id, a list for a random item's id). Fields shown by the API description, a sample or the tester's own check are bound as they are; guesses carry `inferred: true`, Review warns (`inferred_capture`) and the step editor shows **Guessed: confirm** until the tester confirms or edits it. A journey that sends a value before capturing it returns to the tester's order; when requests pass values to each other, the journey with the last request runs the whole list. Writes with no check get `status < 400`. Scores: rules planner 80% → 100%; configured AI provider 88.1% → 100% on all 11 cases (one full run, plus checkout twice). Tests: `tests/test_inferred_captures.py`, 404 browser checks.

The five capture cases were `ecommerce-checkout` (product ID), `travel-search-book` (flight ID), `healthcare-appointments` (clinic ID), `iot-telemetry-ingest` (device ID and step order), and `lms-enrollment-stages` (course ID). The configured OpenAI provider scored 81.3% on the first pass and 88.1% on a second pass after normalization and a dependency prompt change. All 10 weight checks and all checks for the explicit checkout case passed on the second pass. These are individual observations from a live provider. [Evaluation protocol](release-verification.md#planner-evaluation-with-a-configured-provider)

GitHub read access worked for the saved personal repository. Its saved workflow mappings target external sites. Azure has no saved connection in the workspace. Real hosted pass, failure, and cancellation remain open. Local integration checks and real k6 pass/failure probes passed. [Hosted acceptance checklist](release-verification.md#hosted-execution-acceptance)

## Screens guide

A private claude.ai page with every screen, its screenshot and the clicks that open it: https://claude.ai/artifact/Rvf8epPRD1S7yqeZazrZ5A (last refreshed 4 December 2026, so some screens may differ; rebuild with `PERFAGENT_SCREENSHOT_DIR=<dir> node tests/ui_smoke.cjs`).

**Run chart polish (fixed 4 December 2026):** "At 1 user" is singular, and the p50/p95/p99 end labels keep 15 px apart, centred on their lines, in the workspace and the HTML report.

## What already works

- **Describe and Review.** The one-endpoint flow accepts URL, cURL, OpenAPI or notes. The user can bind fields, confirm a single loopback sample, compare masked request and response side by side, and review the rate chart. A changed draft requires approval before its new workload runs.
- **Multi-step checkout.** Review's **Follow the test data** panel traces CSV values, the login token, the cart ID and the order ID. Real k6 verified both a successful checkout and a rejected cart-item request. [Practice shop walkthrough](../guides/practice-api.md#4-build-the-full-authenticated-checkout-in-review)
- **Lifecycle and reports.** Home, Runs and Dashboard refresh in place and link to the same saved report. Reports show achieved hold rate, HTTP failures and failed response checks. HTML downloads identify the test and run. The browser test harness exercises download buttons with disk downloads blocked.

## Files and verification

- Planner and evidence: `src/perfagent/planner/{planner,prompts,evidence,review,guided_post}.py`
- Synthetic evaluation cases: `src/perfagent/evaluation/cases/`. Use `--case <id>` to check one case before running the full live evaluation.
- Review and workflow: `frontend/src/components/{describe,review}/`, `frontend/src/workspace/{reviewModel.ts,controller.js}`
- Acceptance: `tests/test_plan_eval_set.py`, `tests/test_practice_api_acceptance.py`, `tests/ui_smoke.cjs`

```bash
uv run pytest -q tests/test_plan_eval_set.py tests/test_planner_evidence.py
uv run python -m perfagent.evaluation.run --planner ai --case iot-telemetry-ingest
npm --prefix frontend test
npm --prefix frontend run build
PERFAGENT_EDGE_PATH="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" node tests/ui_smoke.cjs
```

Run the smallest relevant checks while iterating. Before merging UI changes, rebuild the packaged SPA and run the Chrome suite. Keep tokens in the app or provider configuration. When resuming after the five-hour usage limit, read this page and the current diff first. Track each task's exact test result and stop point here. [Feature tracker](../status/feature-tracker.md) · [Full historical handoff](../model-handoff.md)
