# Identify the interval used to measure throughput

Written against commit `92c0ae2cb23706c14ddc8f637af275312c2a7451` and the local working tree reviewed on 2026-11-28.

**Status: implemented locally.** The finished Report and HTML export both select the hold caption for the steady-state HTTP rate. Partial runs retain their own caption. Tracker item 31 still has open per-journey and live CI work.

## Original audit evidence

- Surface — Step 5, Report, at `/projects/:projectId/runs/:runId`.
- Problem — A finished ramped HTTP run shows “Measured averages across the run” immediately above its steady-state rate.
- Design evidence — traffic_delivery divides steady_requests by the hold duration and labels that row “Steady-state HTTP request rate”.
- Governing source — `src/perfagent/analyzer/report_evidence.py`.
- Presentation owner — frontend/src/workspace/controller.js (renderTrafficDelivery) and src/perfagent/analyzer/report.py (render_report_html).
- Uncertainty — Check older saved reports with missing evidence during acceptance.

## Design decision

Use “Steady-state HTTP throughput is measured during the hold.” for the finished report when its rates include the steady-state HTTP row.

## Reuse

traffic_delivery divides steady_requests by the hold duration and labels that row “Steady-state HTTP request rate”.

## Changes

1. In frontend/src/workspace/controller.js (renderTrafficDelivery) and src/perfagent/analyzer/report.py (render_report_html), apply the design decision above.
2. Use the rate rows already supplied by traffic_delivery. Match the existing steady-state row in both renderers. Keep the provisional, partial and whole-run branches.

## Scope

The live panel also consumes renderTrafficDelivery. Verify its provisional message while running. Keep collection, thresholds and target calculations out of scope.

## Validation

- Product and interface — For a 36-second hold with 4,500 requests, confirm 125 req/s and the hold caption in both the report and downloaded HTML. Also compare a constant-rate run, an interrupted run, and historical data without hold evidence.
- Responsive check — At 390 px and 1440 px, confirm the wording and values remain readable and the section link reaches the table.
- System — Compare the result against the governing source above.
- Repository — Run `.venv/bin/python -m pytest -q tests/test_reporting.py` and confirm it passes.

## Stop conditions

If the interval cannot be established from saved evidence, retain the existing applicable caption.

## Design documentation

After acceptance, record the verified behavior in `docs/performance-testing-workflow.md`.
