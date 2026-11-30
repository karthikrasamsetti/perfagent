# Repository cleanup audit

[Back to PerfAgent](../../README.md) · [Feature tracker](feature-tracker.md)

Audit of `feat/observability` at `f9a3060` on 29 November 2026. Each item lists the evidence and the recommended action.

**Status (30 November 2026):** 21 of the 26 items are done, plus the `.gitignore` additions, and all tests pass. Item 8 (the `/legacy` workspace) is deliberately kept for now. Items 14, 20, 23 and 24 are open; see [Still open](#still-open).

**Already clean:**
- **Tracked files:** no databases, logs, `.env` files or caches are tracked.
- **Code markers:** no TODO or FIXME markers in source or tests.
- **Links:** no broken links or heading anchors in Markdown.
- **Frontend:** every frontend file is imported somewhere.
- **Built SPA:** no stale bundles remain.
- **Tests:** 782 pass and 3 are skipped (Postgres only).

## Done (30 November 2026)

| # | Item | Result |
| --- | --- | --- |
| 1 | `requirements.txt` was out of date (missing `cryptography` and `prometheus-client`) | Regenerated from `uv.lock`. A clean `pip install -r requirements.txt` now imports the app; the old file failed with `No module named 'prometheus_client'`. |
| 2 | `src/perfagent/api/app_additions.py`, a pasted patch never imported | Removed |
| 3 | `src/perfagent/db/models_run_records_addition.py`, a pasted patch never imported | Removed |
| 4 | 15 pre-redesign screenshots in `docs/screenshots/` that nothing referenced (about 2.4 MB) | Removed |
| 5 | Local branches `a3a4-master-base-unused` and `worktree-wf_*` (×5), identical to `origin/master` | Deleted |
| 6 | Local branches `feat/a3-a4-planner-evidence`, `feat/b3-d2-ai-assist-api`, `feat/d1-k6-output`, `feat/e1-e2-frameworks`, `feat/f-eval-set`, fully merged | Deleted |
| 7 | Local clutter: `logs/`, `.pytest_cache/`, `.ruff_cache/`, `__pycache__/`, `frontend/dist-demo/`, `tsconfig.tsbuildinfo` (about 22 MB) | Removed; the app recreates `logs/` on start |

## Done (30 November 2026, second pass)

| # | Item | Result |
| --- | --- | --- |
| 9 | `docs/archive/patches/` (5 patches, about 717 KB) | Removed; still in git history at `5522ab8` (see [archive](../archive/README.md)) |
| 10 | `design-plans/` (3 shipped plans) | Moved to `docs/archive/design-plans/` |
| 11 | Stale root notes `UI_REVIEW.md`, `SPA_MIGRATION.md` | Moved to `docs/archive/` |
| 12 | `examples/` scripts told users to run k6 files with `locust -f` | Now print `k6 run`; the output passes `k6 inspect` |
| 13 | Unused `locust` optional dependency | Removed with 22 packages it pulled in; runtime dependencies unchanged |
| 15 | Three status sources | Feature tracker is the single source; `roadmap.md` is a short "what's next" list; older roadmaps archived; planner evaluation instructions moved to `architecture.md` |
| 16 | `PROJECT_WORKFLOW.md`, `README-observability.md` at the root | Moved to `docs/project-workflow.md` (corrected) and `docs/observability.md` |
| 17 | `README.md` docs table incomplete | Leads with the testing guide and briefing; adds projects, monitoring, generators, release verification and this audit |
| 18 | `docs/model-handoff.md` | Labelled as an internal note (path kept) |
| 19 | Implemented design briefs `landing-design.md`, `workspace-screen-design.md` | Moved to `docs/archive/` |
| 21 | Tests named after old batches | Renamed by area: `test_trends_and_sla_profiles.py`, `test_tracing_and_graphql.py`, `test_token_fields_and_yaml_import.py`, `test_locust_generator.py`, `test_data_generators.py` |
| 22 | Real-k6 tests dominate the suite time | `k6` marker added to the 8 real-k6 tests; `pytest -m "not k6"` runs the rest in about 45 s; CI runs everything |
| 25 | `verify_guardrails.py` at the root | Moved to `scripts/verify_guardrails.py`; still passes |
| 26 | Experimental generators not labelled | No change needed: the UI already shows "Locust (experimental)" and the like from `generator/catalog.py` |

## Kept on purpose

| # | Item | Why |
| --- | --- | --- |
| 8 | Legacy workspace `src/perfagent/web/index.html`, served at `/legacy` | Kept as a fallback for now. Retiring it later means removing the page, the route, two tests, the smoke check and the links in `frontend-development.md` together |

## Still open

| # | Item | Why it is not done yet | Action |
| --- | --- | --- | --- |
| 14 | Remote branches `origin/feat/{conversational-chat, merge-git-integration, modernize-ui-and-readme, postgres, simpler-ui}`, `origin/git_integration` | Deleting them changes GitHub, so it needs explicit approval | Delete on approval; fast-forward local `master` |
| 20 | Five stylesheets with 125 selectors defined more than once and about 150 that look unused | Merging them can change how screens look, and the smoke test checks layout but not every pixel | Do it as its own change with before-and-after screenshot comparison of every screen |
| 23 | 3 Postgres tests never run automatically | Needs a CI change that can only be checked by a hosted run | Add a Postgres service to CI with the first hosted run |
| 24 | CI has no `ruff` step | `ruff` currently reports about 1,700 existing findings, so adding the step now would fail every build | Fix or baseline the findings first, then add the step |

## `.gitignore` additions (done)

Added: `.env.*` (keeping `.env.example`), `*.log`, `frontend/dist/`, `.mypy_cache/`, `.coverage`, `htmlcov/`, `.claude/`, `*.sqlite`, `*.sqlite3`.

The global `*.csv` rule hides nothing today (no CSV fixtures exist). If CSV fixtures are added, add `!tests/fixtures/**/*.csv`.
