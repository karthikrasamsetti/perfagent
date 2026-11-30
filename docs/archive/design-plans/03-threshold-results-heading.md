# Give the full threshold table an accurate heading

Written against commit `92c0ae2cb23706c14ddc8f637af275312c2a7451` and the local working tree reviewed on 2026-11-28.

**Status: implemented locally.** The results table and its navigation link both say “Threshold results”. The table retains failed-first ordering and individual verdicts. Tracker item 33 still has open cross-runner acceptance work.

## Original audit evidence

- Surface — Step 5, Report, at `/projects/:projectId/runs/:runId`.
- Problem — When one threshold fails, the heading says “Thresholds that need attention” even though the table includes passing rules.
- Design evidence — The report navigation and the reportHighlights region both use “Threshold results”. The user’s failed checkout report displayed a passing latency rule under the failure-only heading.
- Governing source — `frontend/src/pages/TestWorkspacePage.tsx`.
- Presentation owner — frontend/src/workspace/controller.js (renderReportDetails, reportHighlights).
- Uncertainty — Check older saved reports with missing evidence during acceptance.

## Design decision

Render “Threshold results” as the heading in all verdict states.

## Reuse

The report navigation and the reportHighlights region both use “Threshold results”. The user’s failed checkout report displayed a passing latency rule under the failure-only heading.

## Changes

1. In frontend/src/workspace/controller.js (renderReportDetails, reportHighlights), apply the design decision above.
2. Reuse the existing navigation label and retain failed-first ordering, row verdicts, and the verdict headline at the top of the report.

## Scope

The saved report table is the consumer. Keep the release-budget table, navigation target and existing failure-investigation section intact.

## Validation

- Product and interface — Open a mixed report with six HTTP 404s and passing p95. Follow Threshold results and confirm the matching heading, failed error-rate row first, and passing latency row second. Check all-pass and empty-rule states.
- Responsive check — At 390 px and 1440 px, confirm the wording and values remain readable and the section link reaches the table.
- System — Compare the result against the governing source above.
- Repository — Run `npm --prefix frontend run build` and confirm it passes.

## Stop conditions

If the table is changed to show only failed rules, re-evaluate the heading against that narrower content.

## Design documentation

After acceptance, record the verified behavior in `docs/performance-testing-workflow.md`.
