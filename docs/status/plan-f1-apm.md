# F1: server metrics from the client's monitoring

Goal: when a load test is slow, the report shows whether the cause was the client's server, using the client's own monitoring. Prometheus is supported already. F1 adds Datadog, New Relic, Dynatrace and Azure Monitor. It is part of [plan-real-world-acceptance.md](plan-real-world-acceptance.md) section 3b.

> **F8 (23 Dec 2026):** the secret store exists ([plan](plan-f8-secret-store.md)); moving APM keys into it (`purpose=apm`) is planned for F8.1. Until then APM keys stay sealed as before and hosted APM stays off.

## Decisions

- **Settings are per project.** A project is one client app, so the settings live in `ProjectRow.settings_json["apm"]`. The key is sealed with the same key as the GitHub and Azure tokens.
- **Local mode only, until the secret store (R5c) exists.** Hosted mode shows "Needs the secret store". Every read of a key goes through one function, `apm_credential(project_id)`, so the secret store replaces that function and nothing else.
- **The old global Prometheus settings (`PERFAGENT_PROMETHEUS_*`) keep working** as the fallback.
- **Server numbers are not sent to the AI narrative in this version.**

## Shared shape

`observability/sources/` holds one module per source. Each source returns `Series` with standard names: `latency_p95_ms`, `error_rate_pct`, `throughput_rpm`, `cpu_pct`, `memory_pct` and `db_time_ms`. Each name is optional, and a Prometheus query may use its own name instead.

`observability/correlation.correlate` gives the following for each metric:
- the baseline mean, from 2 minutes before the run for Prometheus or 10 minutes for vendors;
- the mean and peak during the run;
- a value for each minute of the run.

It also gives `pending` when the last minute has not arrived yet (vendor data is often 1–5 minutes late), and `errors` with safe messages.

Outbound calls go through `sources/http.request_json`, which:
- uses no environment proxies;
- does not follow redirects;
- caps replies at 2 MB and refuses compressed replies;
- times out after 5 s.

In hosted mode, a vendor's fixed API host is used as is. Any other address must resolve to public addresses only, and the connection is pinned to the checked address, as the verified-site check does.

| Vendor | API | Auth |
| --- | --- | --- |
| Prometheus | `/api/v1/query_range` | Bearer token (optional) |
| Datadog | `GET /api/v1/query` on the chosen site | API key + application key |
| New Relic | NerdGraph NRQL, US or EU | User key + account ID |
| Dynatrace | `/api/v2/metrics/query`, `resolution=1m` | API token with `metrics.read` |
| Azure | Log Analytics query API (KQL over `AppRequests`, `AppDependencies`, `AppPerformanceCounters`) | Service principal, Log Analytics Reader |

## Verdict (batch 3)

`diagnostics.server_findings` checks these in order:
1. The load machine was the bottleneck (S2c), so server numbers are not conclusive.
2. Client p95 rose by 30% or more, and server p95 rose by at least half as much, CPU averaged 85% or more, or database time rose: **the server was the bottleneck**. The finding gives the numbers.
3. Client p95 rose while server p95 stayed flat: the delay is outside the measured service (network, load balancer, gateway, or a tier that is not monitored).
4. The server error rate rose: a warning.
5. No data: an info finding with the reason.

## Batches

| # | Batch | Status |
| --- | --- | --- |
| 1 | `sources/{base,http,prometheus}.py`, `correlate` reworked (peak, per minute, pending, errors), report and SPA table show the real baseline length and the peak | **Done** 18 Dec |
| 2 | Project settings API: GET/PUT/DELETE `/api/projects/{id}/apm`, POST `.../apm/test` (dry query over the last 15 min, at most once per 10 s), local only | **Done** 18 Dec |
| 3 | Verdict findings, `POST /api/runs/{id}/server-metrics/refresh`, chart in the HTML report | **Done** 18 Dec |
| 4 | Frontend: **Server metrics** card on Integrations (Prometheus form, test, save, change, disconnect), report section with source, per-metric reasons, chart and **Refresh server metrics** | **Done** 18 Dec |
| 5 | Datadog: `sources/datadog.py` (v1 query API on a fixed list of sites, both keys in headers, trace seconds to ms), settings and form fields, user guide | **Done** 18 Dec |
| 6 | New Relic: NerdGraph NRQL (US/EU), NRQL as a GraphQL variable, PerfAgent adds `SINCE/UNTIL/TIMESERIES` (wider buckets past 6 h), seconds to ms | **Done** 18 Dec |
| 7 | Dynatrace: Metrics API v2 at `resolution=1m`, `Api-Token`, built-in service microseconds to ms unless `:toUnit` | **Done** 18 Dec |
| 8 | Azure Monitor: client-credentials sign-in, Log Analytics KQL over the window, one time column and one number per minute | **Done** 18 Dec |

**F1 is complete** (18 Dec). It still needs a live check against each vendor with a read-only account (open question 1).

Tests never touch the network: each vendor gets recorded-shape fixtures (ok, empty, partial, 401, 429) served through `httpx.MockTransport`.

## Open questions for the owner

1. Acceptance needs a read-only account for each vendor. Only Azure has the demo org.
2. Clients should create read-only keys. A checklist in the docs is planned.
3. Reports keep the client's server series. Check data residency and retention with each client.
4. Should server numbers go to the AI narrative later? That needs `evaluate_report` to allow them.
