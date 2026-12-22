# Speed of our own app: before and after (batch 8, December 2026)

Batch 8 of [plan-security-ai-speed.md](plan-security-ai-speed.md). These numbers come from a scratch copy of the app, never the owner's server on 8080. The copy used local SQLite, the sample project, and that project's 43 KB reports, copied to 300 and to 2,000 saved runs.

## How it was measured

- **Every GET route.** `scripts/profile_api.py <empty folder> --runs N --repeats 5 --json out.json` seeds a throw-away database, calls each route five times, and records:
  - the median time;
  - the number of database queries, read from the new `Server-Timing` header;
  - the response size.
- **Load on our own API.** k6 ran 10 virtual users for 30 seconds against a scratch server on port 8091, with 2,000 runs. The mix was run list, release timeline, rule suggestions, projects and dashboard.

## Routes, median ms

| Route | 300 runs: before | 300 runs: after | 2,000 runs: before | 2,000 runs: after | Queries after |
| --- | ---: | ---: | ---: | ---: | ---: |
| Rule suggestions | 67.2 | 3.3 | 471.7 | 12.9 | 2 |
| Release timeline | 69.4 | 9.1 | 218.1 | 16.8 | 9 |
| Data files | 18.9 | 7.2 | 153.6 | 39.2 | 6 |
| Reporting run list | 27.9 | 10.3 | 76.3 | 10.2 | 2 |
| Run list | 27.0 | 5.6 | 75.1 | 5.6 | 2 |
| Script readiness | 14.2 | 5.8 | 61.7 | 6.0 | 5 |
| Capacity | 16.9 | 9.0 | 44.8 | 8.9 | 2 |
| Reporting trend | 5.8 | 1.6 | 32.3 | 1.6 | 1 |
| Run trend | 5.2 | 1.5 | 27.8 | 1.5 | 1 |
| Plans | — | — | 14.0 | 2.3 | 6 |

The profile found no route making repeated (N+1) queries. The most any route makes is 11.

## Load on our own API (10 users, 30 s, 2,000 runs)

| Measure | Before | After |
| --- | ---: | ---: |
| Requests per second | 8.3 | 40.5 |
| Run list, median | 272 ms | 93 ms |
| Release timeline, median | 1,703 ms | 925 ms |
| Rule suggestions, median | 4,948 ms | 420 ms |
| Projects, median | 23 ms | 5 ms |
| Dashboard, median | 21 ms | 10 ms |
| Failed checks | 0 | 0 |

The load run was taken before the stored run summaries were added. Those summaries brought the timeline and rules down further in the route profile above.

## What changed

- **Stored run summaries.** Each saved run now keeps `run_status`, `run_mode`, `is_sample`, `release_label` and `environment` as columns.
  - The columns are filled from the report on every insert, and again when the report changes.
  - Migration `0024_run_summaries` fills them for existing runs.
  - With these columns, the run list, rule history and release timeline filter in SQL and no longer decode every report.
- **Indexes:**
  - `run_results (org_id, created_at)` and `(org_id, plan_id, created_at)`, which serve the newest-first lists;
  - `traces` on `project_id`, `plan_id` and `run_id`, which serve the AI reports for each run.
- **Faster report decoding.** Saved reports are decoded with orjson (`perfagent/fastjson.py`). If orjson refuses a report, for example one containing `NaN`, decoding falls back to the standard library.
- **Request timing.** Every `/api/` response carries `Server-Timing: app;dur=…, db;desc="N queries"`.
  - Requests slower than `PERFAGENT_SLOW_REQUEST_MS` (default 1000) are logged as `request.slow`.
  - Admins can read the totals for each route at `GET /api/timings`. Routes are listed by their template, never by actual ids.
- **AI steps.** Each user action makes one AI call, so there is nothing to run side by side there. The independent calls are the cases in an evaluation set, and `python -m perfagent.evaluation.run --workers N` now drafts N cases at once.
  - Replies were not streamed: they are validated, structured plans, so nothing useful can be shown before the reply is complete.
- **Frontend bundle.**

  | Bundle | Before | After |
  | --- | --- | --- |
  | Main file | 1.09 MB (308 KB gzipped) | 824 KB (227 KB gzipped) |
  | React vendor chunk | part of the main file | 256 KB (81 KB gzipped) |

  The vendor chunk changes rarely, so the browser keeps it across releases. The *AI quality* and *AI spend* tabs now load when opened. The legacy controller keeps every page mounted, so whole pages cannot be split off yet.

## Not done

- Most of what remains in the main file is `controller.js`. Splitting it waits for the move of the remaining legacy screens to React.
- The rate-limit counters and the `/api/timings` totals are kept in each process separately.

## Follow-up after the 22 Dec 2026 QA (area F)

The QA found that two list routes had gone back to one query per row, and that nothing was compressed. Fixed on `fix/qa-b5-speed`:

- **Compression.** Gzip (level 6) for JS, CSS, HTML and JSON of 1 KB or more when the browser asks. Partial (Range) replies, event streams, images, fonts, zip, PDF and Office files are sent as they are. The security headers and `Server-Timing` still apply.
  - First visit: about 1.55 MB of JS and CSS becomes about 0.40 MB.
- **No N+1 again.** Query counts are now pinned by `tests/test_app_speed_qa_b5.py` at 1 and at 20 projects:

  | Route | Before | After |
  | --- | --- | --- |
  | `GET /api/projects`, 21 projects | 43 queries (1 + 2 per project) | 3 |
  | `GET /api/plans`, 42 tests with release budgets | 107 queries | 7 |

  The project list counts tests with one grouped query and finds each project's last run with one window query. The test list counts scripts with one grouped query and loads the latest runs and their baselines in one query.
- **Health check.** The schema head is read once per process, and the database checks share one connection. Before, each call re-read all migration files.
- **Uploads.** `POST /api/data`, the data-file refresh, the Describe column read and the endpoint imports parse files in a worker thread, so a large upload no longer stalls other requests.
- **Fewer duplicate calls in the browser.** `/api/projects` and `/api/workspace/session` are shared between parts of the page that ask within 1 s. Any change and any workspace update forgets the shared answer. Home reads pipeline runs from the shared active-runs poller instead of polling `/api/external-runs` a second time, so an idle Home makes 6 fewer requests a minute.
- **Bundle.** The workspace is now its own chunk. Landing and sign-in no longer download it.

  | Built file | Before | After |
  | --- | --- | --- |
  | Entry (`index-*.js`) | 964 KB (267 KB gz) | 21 KB (8 KB gz) |
  | Workspace (`App-*.js`, loaded on workspace routes) | in the entry | 933 KB (256 KB gz) |
  | Vendor | 255 KB (81 KB gz) | unchanged |
  | CSS | 334 KB (60 KB gz) | unchanged, same order |

Still open: the Runs page polls `/api/runs` and `/api/external-runs?project_id=` beside the shared poller, and polling does not slow down when nothing is pending. `controller.js` is still most of the workspace chunk.
