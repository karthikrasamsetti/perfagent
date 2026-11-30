# Show check pass rates as percentages throughout the report

Written against commit `92c0ae2cb23706c14ddc8f637af275312c2a7451` and the local working tree reviewed on 2026-11-28.

**Status: implemented locally.** Threshold results converts both checks_rate and error_rate to percentages. Approved requirements and HTML use the same units. Tracker item 34 still has open business-goal coverage work.

## Original audit evidence

- Surface — Step 5, Report, at `/projects/:projectId/runs/:runId`.
- Problem — A checks_rate threshold can show 95% in Approved requirements and 0.95 in Threshold results for the same measurement.
- Design evidence — format_threshold_value treats checks_rate and error_rate as percentages. src/perfagent/analyzer/requirements.py uses the same convention.
- Governing source — `src/perfagent/analyzer/verdict.py`.
- Presentation owner — frontend/src/workspace/controller.js (renderReportDetails, local formatThreshold).
- Uncertainty — Check older saved reports with missing evidence during acceptance.

## Design decision

Extend the existing error_rate formatting branch to checks_rate so rule limits and actual measurements use the same percentage convention.

## Reuse

format_threshold_value treats checks_rate and error_rate as percentages. src/perfagent/analyzer/requirements.py uses the same convention.

## Changes

1. In frontend/src/workspace/controller.js (renderReportDetails, local formatThreshold), apply the design decision above.
2. Use the existing null guard and number formatting in formatThreshold. Preserve decimal precision and the comparator supplied by the rule.

## Scope

Only the display value changes. Verify existing error percentages, millisecond metrics, and unitless counts. Raw JSON retains the original numeric fractions.

## Validation

- Product and interface — With a ≥ 0.99 limit and a 0.95 measurement, verify the threshold row shows ≥ 99%, 95%, and Fail. Check zero, one, and missing measurements for 0%, 100%, and Unavailable. Compare with the HTML export.
- Responsive check — At 390 px and 1440 px, confirm the wording and values remain readable and the section link reaches the table.
- System — Compare the result against the governing source above.
- Repository — Run `npm --prefix frontend test` and confirm it passes.

## Stop conditions

If the input unit has changed, confirm its contract before applying a conversion.

## Design documentation

After acceptance, record the verified behavior in `docs/performance-testing-workflow.md`.
