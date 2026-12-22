# Area F: performance of PerfAgent itself, front-end speed, reliability, load-result accuracy

Tested 2026-12-22 against the scratch instance on 127.0.0.1:8091 (local mode, throw-away SQLite at `scratchpad/qa/qa.db`), with the sample project plus my own `QA-F` project. Load went only to 8091 (at most 10 clients, 30 s) and to the practice shop on 8010 (3 users, 30 s per run). Other agents used 8091 and 8010 at the same time, so the figures carry some noise. Front-end figures are medians of 3 cold loads per route with the browser cache off; Slow 4G is the median of 2.

Scripts and raw output are in `scratchpad/qa/area-f/`. Screenshots are `scratchpad/qa/shots/f-*.png`.

## 1. Summary

- **Locally the app is fast.** With no throttling, every main route was ready in 96–370 ms (median, overlay gone). LCP was 108–444 ms, TTFB 2–13 ms. Long tasks were at most one per load, 54–72 ms.
- **The server never compresses anything (F-1, high).** Asked for gzip/br, it still sends the first load raw: 963 KB main JS, 255 KB vendor and 334 KB CSS, about 1.55 MB, which gzips to about 404 KB. On Slow 4G the landing page took **11.5 s** to be ready and the workspace **10.7 s**, almost all of it download.
- **The main bundle grew to 963 KB (258 KB gz).** That is up from 824 KB (227 KB gz) in `docs/status/app-speed-2026-12.md`, +17%.
- **Two N+1 queries in list routes (F-2, F-3).**
  - `GET /api/projects` makes 1 + 2×projects queries: 45 queries at 22 projects. Every workspace page calls it 4 times.
  - `GET /api/plans` makes about 1 query per plan: 73 queries at 65 plans. The status doc says no route repeats queries; that is no longer true.
- **Duplicate API calls on every page (F-4).** Each workspace page load fetches `/api/projects` 4×, `/api/workspace/session` 2× and `/api/external-runs` 2×. Verify also fetches `readiness` 3×. That is 21–36 API calls per page.
- **Idle polling:** an idle workspace makes **36 API requests a minute**; the project Runs page makes 30. `/api/external-runs` is polled twice every 10 s (F-5). A live run polls `/api/runs/{id}` every 500 ms (about 2.1 req/s, 2.8 KB each).
- **API under load.** At 10 concurrent clients the API served 311 req/s with no errors. p95 was below 71 ms on every key route except `/api/health` (p95 267 ms, F-6). At 1 client, medians were 0.9–5.7 ms.
- **The load engine's results are exactly right.**
  - Across 6 runs (normal, stopped mid-way, two pairs run at the same time), the report's request count, error rate, p95, p90, p99, max and req/s equalled k6's own `--summary-export` to two decimals.
  - The practice shop's own counter agreed (`GET /search 401`: 9 = 9 failed requests).
  - A stopped run was saved as `stopped` / inconclusive with its partial numbers intact.
- **Reliability held up.**
  - Double-clicking Approve sent 1 generate request; double-clicking Start locally sent 1 run request and made 1 run.
  - A refresh mid-run reattached to the live run in 147 ms, and back/forward kept the run.
  - A 50-request plan saved in 10 ms and loaded in 2 ms (Review ready in about 0.9 s).
  - A 100,000-row CSV (4.9 MB) uploaded in 0.44–0.68 s; Make rows with 100,000 × 12 columns took 0.70–0.99 s (11.5 MB).
  - Large uploads block the event loop for up to about 0.4 s (F-7).
- **No meaningful leak in 3 minutes idle.** Heap after GC went 4.25 → 4.80 MB, DOM nodes 6,064 → 6,116 and listeners 881 → 886. Over 10 minutes the heap levelled off at 5.07 MB.

## 2. Measurements

### 2.1 Front-end, no throttling (median of 3 cold loads, cache disabled)

"Ready" means the `.spa-loading` overlay is gone. API counts are total/unique.

| Route | Ready ms | TTFB | DCL | Load | LCP | Long tasks (n / total ms) | API calls | JS / CSS transferred | API KB | Opinion |
|---|---:|---:|---:|---:|---:|---|---|---|---:|---|
| `/` landing | 403 | 4 | 68 | 68 | 444 | 0 / 0 | 0 | 1,207 KB / 342 KB | 0 | fine locally; heavy bytes |
| `/workspace` | 187 | 4 | 74 | 75 | 204 | 1 / 54 | 23 / 18 | 1,192 / 326 | 27 | ok; duplicates |
| `/projects` | 193 | 6 | 89 | 89 | 212 | 1 / 60 | 21 / 17 | same | 25 | ok |
| project home | 300 | 9 | 100 | 100 | 224 | 1 / 59 | 25 / 21 | same | 30 | ok |
| project dashboard | 355 | 13 | 104 | 104 | 424 | 1 / 72 | 32 / 25 | same | 43 | `plans?project_id=` fetched 4× |
| project runs | 171 | 5 | 53 | 53 | 120 | 0 | 27 / 23 | same | 48 | ok |
| test Describe (step 1) | 195 | 3 | 41 | 41 | 108 | 0 | 34 / 30 | same | 77 | ok |
| test Review (step 2) | 213 | 4 | 43 | 43 | 228 | 0 | 33 / 29 | same | 76 | ok |
| test Verify (step 3) | 370 | 5 | 69 | 70 | 144 | 0 | 36 / 30 | same | 86 | `readiness` 3× |
| Report (`/runs/{id}`) | 210 | 4 | 47 | 48 | 112 | 0 | 28 / 24 | same | 122 | ok |
| `/integrations` | 96 | 2 | 42 | 43 | 108 | 0 | 21 / 17 | same | 42 | ok |
| `/activity` | 101 | 3 | 40 | 40 | 112 | 0 | 22 / 18 | same | 82 | `usage/total` 2× |

Duplicates seen on every workspace route: `GET /api/projects` ×4 (×3 on Activity), `GET /api/workspace/session` ×2, and on Home `GET /api/external-runs` ×2.

The fresh-profile guided tour dialog was open during these loads. It covers the page and may be the LCP element on some routes.

### 2.2 Throttled

| Route | Condition | Ready ms (runs) | LCP ms (median) | Long tasks (median n / total) | Opinion |
|---|---|---|---:|---|---|
| landing | CPU 4× | 544, 506, 740 | 656 | 2 / 121 ms | ok |
| workspace | CPU 4× | 483, 439, 546 | 416 | 2 / 205 ms, max 138 | ok |
| Review | CPU 4× | 709, 1,685, 906 | 892 | 2 / 232 ms, max 145 | acceptable |
| Report | CPU 4× | 843, 610, 1,090 | 500 | 4 / 386 ms, max 147 | acceptable |
| landing | Slow 4G (562 ms RTT, about 1.26 Mbit/s down) | 11,505, 11,500 | 11,548 | 0 | **poor**: 1.55 MB uncompressed |
| workspace | Slow 4G | 10,650, 10,651 | 10,664 | 0 | **poor** |

DCL under Slow 4G was 10.6 s on both routes: the page waits for the 963 KB module script. At the same link speed, the gzipped 404 KB would take about 2.6 s plus round trips. That figure is an estimate from the measured gzip size, not a measurement.

### 2.3 Built bundle (`src/perfagent/web/spa/assets`)

| File | Raw | gzip -9 | brotli | Served as |
|---|---:|---:|---:|---|
| `index-trsTXZlL.js` | 963,560 B | 263,888 B | 209,301 B | raw (no `Content-Encoding`) |
| `vendor-D5PuM3e5.js` | 255,498 B | 80,027 B | 69,298 B | raw |
| `index-DEuW9-JG.css` | 333,731 B | 59,456 B | 48,085 B | raw |
| landing images (2 PNG) | 318 KB | n/a | n/a | loaded on `/` |

The assets carry `Cache-Control: public, max-age=31536000, immutable`, so repeat visits are served from cache. `index.html` is `no-cache`. API JSON is uncompressed as well; a report is 75 KB.

### 2.4 Polling on an idle page (headless Chrome, page visible)

| Page | Minutes | API requests/min | Breakdown per minute | Heap after GC, start → end | DOM nodes | JS listeners |
|---|---:|---:|---|---|---|---|
| `/workspace` | 3 | 36 | external-runs 12, projects 6, home/queue 6, runs 6, notifications 6 | 4.25 → 4.80 MB | 6,064 → 6,116 | 881 → 886 |
| project Runs | 3 | 30 | external-runs 12, runs 12, notifications 6 | 4.32 → 4.88 MB | 6,434 → 6,469 | 892 → 897 |
| `/workspace` | 10 | 36 | same as the 3-minute run | 4.29 → 5.07 MB (4.86 at 3 min, 5.05 at 7.5 min, 5.07 at 10 min) | 6,144 → 6,222 | 892 → 904 |

The heap grew in the first 3–4 minutes, then flattened. No leak worth reporting. DOM nodes (+78) and listeners (+12) kept rising slowly; a longer soak would tell whether they settle.

During a live run the page polls `GET /api/runs/{id}` every 500 ms: 21 polls in 10 s, 2,810 B each, server time 5.4 ms with 0 queries.

### 2.5 API latency, k6 against 8091

Each iteration fetched 16 key GET routes. The data was small: 22 projects, 65 plans, about 15 runs (sample project plus other agents' items).

| Route | 1 client: med / p95 ms | 10 clients: med / p95 ms | Server queries per request (avg / max, `/api/timings`) | Opinion |
|---|---|---|---|---|
| `/api/projects` | 3.4 / 9.5 | 19.9 / 54.5 | 10.5 / 11 at the time; **45** at 22 projects | N+1 (F-2) |
| `/api/plans?project_id=` | 3.4 / 9.6 | 23.8 / 59.0 | 5.8 / 19; unfiltered **73** at 65 plans | N+1 (F-3) |
| `/api/runs` | 3.1 / 8.1 | 19.4 / 52.5 | 2 | ok |
| `/api/home/queue` | 4.6 / 12.8 | 27.5 / 65.1 | 6 | ok |
| `/api/notifications` | 2.0 / 6.1 | 13.9 / 37.9 | 3 | ok |
| `/api/plans/{id}` | 1.8 / 5.6 | 16.7 / 42.7 | 2 | ok |
| `/api/projects/{id}/dashboard` | 1.8 / 5.1 | 15.0 / 38.6 | 4 | ok |
| `/api/projects/{id}/release-timeline` | 5.0 / 12.1 | 23.3 / 65.4 | 6 | ok |
| `/api/runs/{id}/report` (75 KB) | 3.6 / 10.6 | 21.1 / 59.4 | 4 | ok |
| `/api/plans/{id}/rule-suggestions` | 1.6 / 5.8 | 16.0 / 48.6 | 2 | ok |
| `/api/plans/{id}/capacity` | 3.6 / 10.2 | 21.2 / 53.7 | 2 | ok |
| `/api/reporting/runs` | 4.4 / 12.6 | 21.3 / 68.2 | 2 / 8 | ok |
| `/api/projects/{id}/data-files` | 3.1 / 10.6 | 24.2 / 70.7 | 6 | ok |
| `/api/workspace/session` | 0.9 / 3.8 | 10.7 / 37.1 | 0 | ok |
| `/api/ai-settings` | 2.3 / 7.0 | 20.0 / 59.0 | 1 (first call 1,035 ms, cold) | ok |
| `/api/health` | 5.7 / 16.5 | **102.5 / 266.7** | 3 | slow under load (F-6) |
| **All** | 8.5 req/s, 0 failed | **311 req/s, 0 failed of 9,392** | | |

In the 1-client run, one request recorded 12 min 15 s. The server's own maximum for that route was 248 ms. The same 12-minute gap stalled a Chrome launch (log times 19:24 → 19:36), so this was the machine pausing, not PerfAgent. It is excluded from conclusions; the medians and p95 are unaffected.

Other server-side figures from `/api/timings`:

- `POST /api/data`: average 249 ms over 11 calls.
- `POST /api/data/generate.csv` with 100,000 rows: average 798 ms.
- `GET /api/ai-quality`: average 332 ms, max 965 ms.
- `/api/(unmatched)` had no 5xx.

### 2.6 Large data and plans

| Action | Measured | Opinion |
|---|---|---|
| Upload 50,000-row CSV (2.4 MB), 3× | 506, 452, 226 ms | good |
| Upload 100,000-row CSV (4.9 MB), 3× | 443, 494, 682 ms | good |
| Other requests during the 100k upload (`/api/workspace/session`, normally 14–25 ms) | max 304–416 ms | event loop blocked (F-7) |
| Make rows preview, 100,000 rows × 12 columns | 1.5–13 ms | good |
| Make rows `generate.csv`, 100,000 × 12 (11.5 MB, 100,001 lines) | 703, 766, 988 ms | good |
| Create a 50-request plan (`POST /api/plan`, no AI) | 10 ms, 10 queries | good |
| Load a 50-request plan (`GET /api/plans/{id}`) | 2 ms ×3, 2 queries | good |
| Approve (generate) a 50-request plan | 4–5 ms, 47 KB script | good |
| Review page of the 50-request plan, ready and network idle | 960, 868, 890 ms | good |

## 3. Bugs and slow spots

### F-1: The server does not compress JS, CSS or JSON (High, performance)

- **Steps:** `curl -sD- -o/dev/null -H 'Accept-Encoding: gzip, br' http://127.0.0.1:8091/assets/index-trsTXZlL.js`
- **Measured:**
  - The response has `content-length: 963560` and no `Content-Encoding`. `/api/*` JSON is uncompressed too.
  - A first visit moves about 1.55 MB of JS and CSS. Gzipped it would be about 404 KB, or about 327 KB with brotli.
  - On Slow 4G, landing was ready at 11.5 s and the workspace at 10.7 s.
- **Expected:** compressed static assets and JSON, giving roughly 4× fewer bytes on first load.
- **Suspected cause:** `src/perfagent/api/app.py` has no `GZipMiddleware`. `_FrontendAssets(StaticFiles)` at app.py:271–286 serves files as-is; there are no precompressed `.gz`/`.br` files and the build does not make them. Hosted deployments may compress at a proxy, but local mode and any proxy without compression ship raw bytes.

### F-2: N+1 queries in `GET /api/projects`, called 4 times per page (Medium)

- **Steps:** read the `Server-Timing` header of `GET /api/projects`, add 10 projects, read it again.
- **Measured:**
  - 5 projects gave 11 queries, 15 gave 31, and 22 gave 45. That is exactly 1 + 2 × projects.
  - Each workspace page load calls the route 4 times (§2.1), so 180 queries per page view at 22 projects.
- **Expected:** a constant number of queries, as batch 8 promised for list routes.
- **Suspected cause:** `src/perfagent/api/projects.py:996-997` runs a `count()` of plans and `_last_run()` (projects.py:1004-1013) for every project inside the list comprehension. A grouped count and a window or `max(created_at)` subquery would fix it.

### F-3: N+1 query in `GET /api/plans` (Medium)

- **Measured:** 14 plans gave 19 queries; 65 plans gave 73.
- **Expected:** a constant number of queries.
- **Suspected cause:** `src/perfagent/api/app.py:1965` uses `"script_count": len(r.scripts)`, which lazy-loads the scripts relationship once per plan. Each governed plan also gets `s.get` plus `release_readiness` with a full report decode (app.py:1949-1955). Fix with `selectinload` or a grouped count subquery.

### F-4: Duplicate API calls on every page load (Low–Medium)

- **Measured:**
  - Every workspace route fetches `GET /api/projects` 4× and `GET /api/workspace/session` 2×.
  - Home also fetches `/api/external-runs` 2×, the project dashboard `/api/plans?project_id=…` 4×, Verify `/api/scripts/{id}/readiness` 3×, and Activity `/api/usage/total` 2×.
- **Expected:** one fetch per resource per page view, shared through a cache.
- **Suspected cause:** independent fetches with no shared cache:
  - `/api/projects`: `frontend/src/workspace/controller.js:5931`, `components/NotificationBell.tsx:72`, `components/HomeQueue.tsx:38`, `components/HomeSampleOffer.tsx:19` and `components/HomeFirstRun.tsx:22`.
  - Session: `components/StatusBar.tsx:78` and `components/WorkspaceAccount.tsx:41`.

### F-5: An idle workspace polls 36 times a minute; `/api/external-runs` is polled twice (Low)

- **Measured:**
  - Idle `/workspace`: 36 API requests a minute. `external-runs` alone is 12/min, two pollers on the same 10 s interval. Idle project Runs: 30/min, with `/api/runs` at 12/min.
  - Per open tab that is 2,160 requests an hour. Hidden tabs do stop, as designed.
- **Suspected cause:** `frontend/src/workspace/activeRuns.ts:25` and `components/HomeQueue.tsx:39` both fetch `/api/external-runs` every 10 s via `followWorkspaceUpdates` (`workspace/updates.ts:59`, `interval = 10000`). On Runs, `pages/RunsPage.tsx` and `activeRuns.ts` each poll.
- **Suggestion:** let one shared poller fan out to subscribers. When the queue shows nothing pending, poll less often (for example every 30–60 s).

### F-6: `GET /api/health` is the slowest route under load (Low)

- **Measured:**
  - 1 client: median 5.7 ms, about 3× the other routes.
  - 10 clients: median 102.5 ms and p95 266.7 ms, against 15–28 ms for every other route. Server average over 1,111 calls was 77.7 ms.
  - The SPA calls it on each page load (`components/StatusBar.tsx:78`), and container health checks call it repeatedly.
- **Suspected cause:**
  - `src/perfagent/api/app.py:333` calls `head_revision()`. That runs `ScriptDirectory.from_config(...)` (`src/perfagent/db/migrate.py:41-43`) on every request, which re-reads and parses 29 migration files. The work is CPU-bound and holds the GIL.
  - It also opens two connections: `SELECT 1` plus `current_revision`.
- **Suggestion:** cache `head_revision()` for the life of the process; the code cannot change while it runs.

### F-7: Large data uploads block the server's event loop (Low)

- **Steps:** upload a 100,000-row CSV (4.9 MB) to `POST /api/data` while another client calls `/api/workspace/session` every 50 ms.
- **Measured:** that client's requests rose from 14–25 ms (median) to a maximum of 304–416 ms during each upload. With 50,000 rows the maximum was 141–255 ms.
- **Expected:** other users unaffected.
- **Suspected cause:**
  - `src/perfagent/api/app.py:1298-1299`: `upload_data` is `async def` but runs `load_data`, `column_stats` and the DB write synchronously on the event loop.
  - The same pattern is in `refresh_data_file` (`src/perfagent/api/test_data.py:166`).
  - Fix with `await run_in_threadpool(...)` or a plain `def` endpoint after reading the upload.

### F-8: The main bundle grew 17% since the batch 8 speed work (Low)

- **Measured:** the main file is 963,560 B (258 KB gz). `docs/status/app-speed-2026-12.md` records 824 KB (227 KB gz).
- **Suspected cause:** `controller.js` plus the F1–F7 features (journeys, client report, share links, sign-in), all in one chunk. Only AiQuality, AiSpend, DesignSystemPage, GuidedPage and LandingPage are split off.
- **Note:** the landing page (`/`) also downloads the whole 963 KB workspace bundle and 334 KB of CSS, although it makes no API calls.

### Observations (not bugs)

- **Run-start rate limit.** Run starts are limited to 10 a minute per identity (`src/perfagent/api/rate_limits.py:32`). In local mode every tab and agent shares one identity, so my starts returned 429 for up to about 30 s while other agents were starting runs.
- **Back after starting a run.** History goes from `?step=4&run=<id>` back to `?step=4` without the run id; forward restores it. The run was unaffected.
- **Run rate.** The report's req/s equals k6's `http_reqs.rate`, which counts the graceful-stop tail. 18 requests in a 30 s test read 0.52–0.53 req/s, not 0.6. This matches k6, but a reader may expect the planned duration.
- **Ramp start.** A ramp from 0 to 3 users sends nothing for the first about 10 s; the timeline shows 0 requests there. This is how k6's `ramping-vus` behaves.
- **Chat database location.** The scratch server holds `perfagent_chat.db` open in the repo root (`/Users/.../perfagent/perfagent_chat.db`), not in the scratch folder. A QA instance's chat data can therefore land in the working copy's chat database. Seen with `lsof`; I did not check whether any chat writes happened.

## 4. Load-engine accuracy

The plan was QA-F accuracy: `GET /products` then `GET /search?q=shoe` (which needs sign-in, so it returns 401), ramping from 0 to 3 users over 30 s with 1–3 s think time, against the practice shop. k6's raw summary was the run's own `perfagent-summary.json`, copied from the run's temp folder before PerfAgent removed it.

| Run | Kind | Report: requests / error rate / p95 ms | k6 raw: requests / failed rate / p95 ms | Practice shop counter | Match |
|---|---|---|---|---|---|
| `76bed565…` | full | 18 / 0.5 / 19.59 | 18 / 0.5 / 19.5908 | `/search 401` +9 | exact |
| `0e935310…` | full | 18 / 0.5 / 22.61 | (not captured) | `/search 401` +9 | counter exact |
| `32f0ce3c…` | stopped at 12 s | 1 / 0 / 17.83, status `stopped`, verdict inconclusive | 1 / 0 / 17.828 | no `/search` | exact; saved correctly |
| `54415926…` (B) | about 3 s overlap with A | 18 / 0.5 / 18.75 | 18 / 0.5 / 18.7451 | | exact |
| `e6c2614e…` (A) | about 3 s overlap with B | 16 / 0.5 / 21.75 | 16 / 0.5 / 21.749 | | exact |
| `1abccb64…` | started at the same moment as the next run | 16 / 0.5 / 18.95; p90 18.57, max 19.9, avg 17.06, rps 0.50 | 16 / 0.5 / 18.952; p90 18.5655, max 19.9, avg 17.056, rate 0.506 | | exact |
| `f1df4dbb…` | started at the same moment as the previous run | 18 / 0.5 / 19.07; p90 18.70, max 19.34, rps 0.53 | 18 / 0.5 / 19.0709; p90 18.701, max 19.342, rate 0.537 | | exact |
| `bc09b785…` | started from the UI with a double-click | 16 / 0.5 / 20.69, finished | | | one run created |

- **Summary.** In 7 runs with a raw or counter reference, PerfAgent's request count, error rate and percentiles were identical to k6's to within rounding. Two simultaneous runs did not mix their results.
- **Run list.** The list showed exactly the 8 runs started, with the right status (`finished` ×7, `stopped` ×1).
- **Shop counters.** The practice shop's `/products` counter cannot be used as a reference, because other agents were sending `/products` at the same time. `/search 401` was unique to my plan and matched exactly.
- **Scale.** This shows parsing accuracy at small scale only (16–18 requests). It does not cover the histogram mode above 10,000 samples per series.

## 5. Recommendations, ranked by impact

1. **Compress responses (F-1).** Add `GZipMiddleware(minimum_size=1024)`, or better, emit `.br`/`.gz` at build time and serve them with `Content-Encoding`. First load drops from about 1.55 MB to 0.33–0.40 MB; on Slow 4G that is an estimated 11 s down to about 3 s.
2. **Remove the N+1 in `/api/projects` and `/api/plans` (F-2, F-3).** Then add a test that pins the query count at 1 and at 20 rows, so the batch 8 "no N+1" claim stays true. With 200 projects, today's code would run about 1,600 queries per workspace page view.
3. **Share list fetches across components (F-4, F-5).** One cache or store for projects, session and external runs would remove about 5 calls per page view and about 12 requests a minute per idle tab. Back off polling when nothing is pending.
4. **Cache `head_revision()` (F-6).** This is a one-line fix for the slowest route under load.
5. **Move upload parsing off the event loop (F-7)** in `POST /api/data` and in the data-file refresh.
6. **Split the landing page and the heavy report/review code out of the main chunk (F-8).** At minimum, `/` should not need the 963 KB workspace bundle.
7. **Raise or scope the run-start limit for local mode,** or show the wait time in the UI.

## 6. Not tested, and why

- **Share link "Make link" double-click.** Share links work only in hosted workspaces; this instance is local mode. Approve and Run double-clicks were tested.
- **Make rows inside a real run with 100,000 rows,** and the Enough rows check at that size. Only the API generation was timed: a 100,000-row run against the shop would exceed the ≤5 users / ≤45 s limit.
- **Large-history performance.** I did not reseed 300 or 2,000 runs as the status doc did. Route timings here reflect about 15 runs, so absolute numbers are not comparable with that doc.
- **The histogram accuracy mode above 10,000 samples per series** needs far more load than allowed.
- **Server CPU and memory profiling** (py-spy or similar) was not done. The causes above come from code reading plus `Server-Timing` query counts.
- **Firefox and Safari:** headless Chrome only.
- **The existing pytest, vitest and UI-smoke suites** were not rerun, as instructed.
