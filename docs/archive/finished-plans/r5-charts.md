# R5 run charts

Live Run and Report show response time by interval with a time-aligned virtual-user series, throughput by virtual-user count, HTTP errors grouped by status class with exact code counts, a latency distribution, check pass rates, sent and received data rates, and an endpoint table sorted by p95 with sparklines. Download HTML for a standalone view made from the same recorded data.

- Use the arrow keys while a chart has focus to inspect intervals. Use **Show as table** for numeric values. The endpoint table displays the full-run p95 beside the trend.
- Points use request completion intervals and widen for longer runs. Percentiles summarize each interval. The throughput-by-users chart omits the newest interval when it may still be filling. Histogram overflow retains the number of requests past the last regular bin and the slowest duration.
- Older reports and summary-only imports can lack timeline detail. They show charts only when the underlying measurements are available.
- The separate stage capacity view remains available. Dashboard release trends and server or browser telemetry overlays remain roadmap items.

Backend tests replay recorded k6 points from the local practice shop. Frontend data tests compare chart wording with the HTML export for the same measurements. Browser checks cover chart rendering, a keyboard readout, the data table, and live Run.
