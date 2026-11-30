# Repository cleanup audit

[Back to PerfAgent](../README.md) · [Feature tracker](feature-tracker.md)

Audit of `feat/observability` at `f9a3060` on 29 November 2026. Each item lists the evidence and the recommended action.

**Status (30 November 2026):** items 1–7 and the `.gitignore` additions are done, and all tests pass. Items 8–26 are still open.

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

## Delete after confirming

| # | Path(s) | Evidence | Action |
| --- | --- | --- | --- |
| 8 | Legacy workspace `src/perfagent/web/index.html` (264 KB), served at `/legacy` | Kept as a fallback during the React migration, which is long finished. Also referenced by `App.tsx`, two tests, the smoke test and `frontend-development.md`. | Remove the page, the route, the tests and the links together |
| 9 | `docs/archive/patches/` (5 patches, about 717 KB) | The same content is in git history. | Delete or move out of the repo |
| 10 | `design-plans/` (3 files) | All three are implemented; nothing links to them. | Delete or archive |
| 11 | `UI_REVIEW.md`, `SPA_MIGRATION.md` at the root | Stale: they say 415 tests and seven pages. | Delete or archive |
| 12 | `examples/` scripts | Old Phase 1 demos that print `locust -f …` for a k6 file. | Fix the wording or delete |
| 13 | `locust` optional dependency in `pyproject.toml` | Nothing imports or runs Locust. | Remove and re-lock |
| 14 | Remote branches `origin/feat/{conversational-chat, merge-git-integration, modernize-ui-and-readme, postgres, simpler-ui}`, `origin/git_integration` | Already merged into `master`. Local `master` is behind `origin/master`. | Delete if they are yours; fast-forward `master` |

## Consolidate documentation

| # | Docs | Problem | Action |
| --- | --- | --- | --- |
| 15 | `roadmap.md`, `planning-roadmap.md`, `feature-tracker.md` | Three status sources. The planning roadmap is now a changelog. | Make the feature tracker the single source; keep a short "what's next" roadmap |
| 16 | `PROJECT_WORKFLOW.md`, `README-observability.md` at the root | They duplicate `docs/`, and one says the app opens on Projects. | Move into `docs/` and correct them |
| 17 | `README.md` docs table | Missing the testing guide, generators, release verification and observability. | Add them, with the testing guide prominent |
| 18 | `docs/model-handoff.md` | An internal AI-agent handoff note. | Label it internal or move it to `docs/internal/` |
| 19 | `landing-design.md`, `workspace-screen-design.md` | Implemented design briefs. | Archive, or merge into `ui-field-guide.md` |

## Keep, but improve

| # | Item | Action |
| --- | --- | --- |
| 20 | Five stylesheets with 125 selectors defined more than once, and about 150 selectors that appear unused | After item 8, prune `workspace.css` and merge `redesign.css` with `theme.css`; check with the browser smoke test |
| 21 | Tests named after old batches: `test_batch1.py`, `test_batch3.py`, `test_trackA.py`; also `test_generator.py` vs `test_generators.py` | Rename by area |
| 22 | Real-k6 tests take about 109 s of the 172 s suite | Add a `k6` marker for quick local runs; keep the full set in CI |
| 23 | 3 Postgres tests never run automatically | Add a Postgres service to CI |
| 24 | CI workflow | Hard-codes the `feat/observability` branch and has no `ruff` step; fix after merging to `master` |
| 25 | `verify_guardrails.py` at the root | Move to `scripts/` or fold into pytest |
| 26 | Experimental Locust, JMeter and Gatling generators | Keep, but say clearly in the UI and the pitch that only k6 runs live |

## `.gitignore` additions (done)

Added: `.env.*` (keeping `.env.example`), `*.log`, `frontend/dist/`, `.mypy_cache/`, `.coverage`, `htmlcov/`, `.claude/`, `*.sqlite`, `*.sqlite3`.

Still open: the global `*.csv` rule could hide test fixtures. Narrow it, or add `!tests/fixtures/**/*.csv`.
