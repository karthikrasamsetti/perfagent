# PerfAgent monitoring

[Back to PerfAgent](../../README.md) · [Operations](../reference/operations.md)

PerfAgent's **Run** page shows live test metrics. The project **Dashboard** and **Report** pages show saved results and release comparisons. The **Monitoring** page opens external dashboards. Use the bundled Grafana dashboard to chart PerfAgent traffic, or link an existing service dashboard for CPU, memory, database, and application metrics.

## Start local monitoring

1. Open Docker Desktop. From the repository root, start the stack.

   ```bash
   GRAFANA_ADMIN_PASSWORD='your-local-password' docker compose -f docker-compose.observability.yml up -d
   ```

   Use a password of your choice. Grafana initializes its admin password when its data volume is first created.

2. Keep the local PerfAgent backend running on port 8080. On Docker Desktop for macOS, Prometheus can reach it through `host.docker.internal`.

   ```bash
   uv run uvicorn perfagent.api.app:app --host 127.0.0.1 --port 8080
   ```

3. In PerfAgent, open **Monitoring → Open Grafana live dashboard** and sign in as `admin`. You can also open the dashboard directly. [Grafana Live Run](http://127.0.0.1:3000/d/perfagent-live)
4. Check that the `perfagent` scrape target is **UP**. It should show `host.docker.internal:8080/api/metrics`. The endpoint status inside PerfAgent confirms that the backend responds. The targets page confirms that Prometheus can scrape it. [Prometheus targets](http://127.0.0.1:9090/targets)
5. Run an approved k6 test for about a minute and watch the live charts. Select your environment or leave it on **All**. Local k6 publishes combined traffic across journeys. Prometheus scrapes every five seconds, so a very short run may have few samples.

If the target is **DOWN**, check the backend port and fetch the metrics endpoint from the host. If Grafana opens but charts are empty, check the scrape target, the time range, and whether PerfAgent has run k6 traffic since startup. [Local metrics endpoint](http://localhost:8080/api/metrics)

The bundled **History & Coverage** Grafana dashboard requires a PostgreSQL data source with access to the `run_records` table. The PerfAgent Dashboard and Report already show saved run history with the configured application database.

## Compare each test with the server's own numbers

Each project can read its server's metrics from the monitoring it already has. The report then says whether the server was the bottleneck. This works when PerfAgent runs on your own machine. Hosted PerfAgent needs a secret store first.

1. Open **Integrations**, choose the project, then choose **Server metrics**.
2. Pick the **Source** and fill in its details (see below).
3. Under **What to read**, give one query per measure. The report judges six standard measures: server p95 response time, error rate, throughput, CPU, memory and database time. Each query must return one series. Any other name you choose is shown in the report but not judged.
4. Select **Test connection**. PerfAgent reads the last 15 minutes and shows how many points each query returned, or why it returned none. Nothing is saved.
5. Select **Save**. The next test of this project is compared with these metrics.

Keys are sealed on this machine and never shown again. To change a key, select **Change settings** and type the new one. Leave a key field empty to keep the saved key.

| Source | What to enter | Key to create |
| --- | --- | --- |
| Prometheus | The Prometheus address and PromQL queries | Optional bearer token, read-only |
| Datadog | Your Datadog site (the address you sign in at, such as `datadoghq.eu`) and Datadog metric queries | An API key, and an application key scoped to `timeseries_query` |
| New Relic | The data region (US or EU), the account ID and NRQL queries | A user key (`NRAK-…`) of a user with read-only access |
| Dynatrace | The environment address, such as `https://abc12345.live.dynatrace.com`, and metric selectors | An access token with only the `metrics.read` scope |
| Azure Monitor | The directory (tenant) ID, the application (client) ID of an app registration, the Log Analytics workspace ID behind Application Insights, and KQL queries | A client secret of that app registration, which has the **Log Analytics Reader** role on the workspace |

Datadog query examples, for a service tagged `service:shop`:

| Measure | Query |
| --- | --- |
| Server p95 response time | `p95:trace.http.request{service:shop}` |
| Error rate | `100 * sum:trace.http.request.errors{service:shop}.as_count() / sum:trace.http.request.hits{service:shop}.as_count()` |
| Throughput | `sum:trace.http.request.hits{service:shop}.as_rate() * 60` |
| CPU | `avg:system.cpu.user{service:shop} + avg:system.cpu.system{service:shop}` |

New Relic examples. Leave out `SINCE`, `UNTIL`, `TIMESERIES`, `FACET` and `LIMIT`: PerfAgent adds the time range and the minutes.

| Measure | Query |
| --- | --- |
| Server p95 response time | `SELECT percentile(duration, 95) FROM Transaction WHERE appName = 'shop'` |
| Error rate | `SELECT percentage(count(*), WHERE error IS true) FROM Transaction WHERE appName = 'shop'` |
| Throughput | `SELECT rate(count(*), 1 minute) FROM Transaction WHERE appName = 'shop'` |
| Database time | `SELECT average(databaseDuration) FROM Transaction WHERE appName = 'shop'` |

Dynatrace examples. Add `:splitBy()` so each selector gives one series.

| Measure | Selector |
| --- | --- |
| Server p95 response time | `builtin:service.response.time:filter(eq("dt.entity.service","SERVICE-…")):splitBy():percentile(95)` |
| Error rate | `builtin:service.errors.total.rate:splitBy()` |
| CPU | `builtin:host.cpu.usage:splitBy()` |

Azure Monitor examples. Each query returns a time column and one number per minute.

| Measure | Query |
| --- | --- |
| Server p95 response time | `AppRequests \| summarize value = percentile(DurationMs, 95) by bin(TimeGenerated, 1m)` |
| Error rate | `AppRequests \| summarize value = 100.0 * countif(Success == false) / count() by bin(TimeGenerated, 1m)` |
| Throughput | `AppRequests \| summarize value = count() by bin(TimeGenerated, 1m)` |
| Database time | `AppDependencies \| where DependencyType == "SQL" \| summarize value = avg(DurationMs) by bin(TimeGenerated, 1m)` |

Units for response time and database time:
- Datadog and New Relic report durations in seconds. PerfAgent converts them to milliseconds unless the query multiplies (`*`), for example `* 1000`.
- Dynatrace reports built-in service times in microseconds. PerfAgent converts them unless the selector uses `:toUnit(…)`.
- Azure Application Insights reports `DurationMs` in milliseconds already.

A query that returns several series (grouped `by {…}` in Datadog, `FACET` in New Relic, split dimensions in Dynatrace, or more than one row per minute in KQL) is refused with a reason. Aggregate it to one series.

The report compares the run with the ten minutes before it (two minutes for Prometheus). Monitoring data often arrives a few minutes late. If the report says the server metrics may be incomplete, open it again later and select **Refresh server metrics**.

## Link dashboards and collect service metrics

Use **Open in new tab** for Grafana or Prometheus pages that block framing or require their own sign-in. **Try embedded preview** is available for URLs served with compatible framing and authentication settings.

For report correlation, configure `PERFAGENT_PROMETHEUS_URL` with the approved Prometheus base URL and `PERFAGENT_OBSERVABILITY_TARGET` with the exact test target base URL. Set `PERFAGENT_PROMETHEUS_QUERIES` to a JSON object mapping display labels with units to PromQL expressions. Each expression must return one time series. If needed, set `PERFAGENT_PROMETHEUS_TOKEN` on the backend. Reports compare the two minutes before the run with measurements during the run. Service metrics such as CPU and memory require an instrumented service or host exporter.
