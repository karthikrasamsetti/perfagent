# PerfAgent handoff for Claude Code

Updated 4 December 2026. Start from `develop` on the personal `origin` remote. Use a short feature branch for new work. The company remote requires separate permission.

## Paste this into Claude Code

> Read `docs/development/claude-handoff.md` first. Check the current branch and working tree. Start with the five failing request-capture cases from the AI evaluation. Make one focused change and verify it locally. Keep the tester's explicit endpoint order, checks, and workload. If a required response field is unknown, show that in Review and ask for evidence. We will review screenshots before broad UI changes. Keep the session small and update this handoff before switching tasks. Keep hosted load on approved fixtures and ask before pushing to the company remote.

## Where to pick up

| Priority | Work | Acceptance |
| --- | --- | --- |
| 1 | AI request capture and ordering | Reproduce the five failures with fixtures first. Bind an earlier response only when the field and its producer have evidence. Keep producer and consumer in the same journey. Missing evidence must show a clear Review finding before approval. |
| 2 | Screen-by-screen UI review | Use one real local checkout through Describe, Review, Verify, Live Run, and Report. Ask the owner which areas feel too basic. Agree what users should see first and what can sit under Advanced before redesigning broadly. |
| 3 | Hosted CI acceptance | Configure a dedicated runner-local GitHub workflow and an Azure demo pipeline with a scoped result publisher. Verify pass, threshold failure, cancellation, and the linked report in both providers. |

The five capture cases are `ecommerce-checkout` (product ID), `travel-search-book` (flight ID), `healthcare-appointments` (clinic ID), `iot-telemetry-ingest` (device ID and step order), and `lms-enrollment-stages` (course ID). The configured OpenAI provider scored 81.3% on the first pass and 88.1% on a second pass after normalization and a dependency prompt change. All 10 weight checks and all checks for the explicit checkout case passed on the second pass. These are individual observations from a live provider. [Evaluation protocol](release-verification.md#planner-evaluation-with-a-configured-provider)

GitHub read access worked for the saved personal repository. Its saved workflow mappings target external sites. Azure has no saved connection in the workspace. Real hosted pass, failure, and cancellation remain open. Local integration checks and real k6 pass/failure probes passed. [Hosted acceptance checklist](release-verification.md#hosted-execution-acceptance)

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
