### Backend packages (`src/perfagent/`)

| Package | What it does | Key modules |
| --- | --- | --- |
| `contracts/` | `LoadModel`, the tool-neutral test definition every stage reads and writes | `load_model.py`, `artifacts.py` |
| `planner/` | Turns a request into a validated plan, with or without AI; review findings; requirement linking; plan diffs and AI change proposals | `planner.py`, `spec.py`, `criteria.py`, `review.py`, `refine.py`, `profile.py`, `intents.py`, `assumptions.py`, `evidence.py`, `diff.py`, `validation_help.py` |
| `importers/` | Reads OpenAPI, Postman, HAR and existing k6 scripts; migration fidelity | `endpoints.py`, `evidence.py`, `k6_script.py` |
| `generator/` | Renders a plan into k6 (live) and Locust, JMeter, Gatling (experimental) | `k6_renderer.py` + `templates/k6.js.j2`, `k6_corr.py`, `k6_data.py`, `generators.py`, `catalog.py` |
| `runner/` | Runs k6 locally with live metrics; finds or downloads k6; validates scripts; isolated managed worker with brokered egress | `k6_runner.py`, `k6_binary.py`, `validator.py`, `admission.py`, `docker_worker.py`, `managed_egress.py`, `worker_*.py` |
| `stats/` | Aggregates raw k6 points into live and final metrics | `aggregator.py` |
| `analyzer/` | Fixed-rule verdicts, requirement results, capacity by stage, traffic delivery, failure evidence, release decisions, HTML report; AI narrative | `verdict.py`, `requirements.py`, `capacity.py`, `report_evidence.py`, `report.py`, `release.py`, `baseline.py`, `diagnostics.py`, `ci_summary.py`, `ci_evidence.py`, `narrator.py`, `intent.py` |
| `api/` | FastAPI app: 113 documented routes, project access, browser security, CI dispatch and tracking, release policies, schedules | `app.py`, `projects.py`, `docs.py`, `external_runs.py`, `github_actions.py`, `azure_pipelines.py`, `release_policies.py`, `run_inputs.py`, `run_checkpoints.py`, `schedules.py` |
| `gitexport/` | Builds and publishes a Git-ready k6 framework with CI templates; imports tests back; CI evidence collector | `framework.py`, `templates.py`, `publisher.py`, `importer.py`, `collect_k6.py` |
| `ci/` | Jenkins client; CI release gate command | `jenkins.py`, `release_gate.py` |
| `chat/` | LangGraph conversation that refines a draft into a plan | `graph.py`, `service.py`, `draft.py`, `planning.py` |
| `guardrails/` | Wraps every AI call: redacts secrets and personal data, scrubs output, records traces | `__init__.py`, `redaction.py`, `output.py` |
| `providers/` | OpenAI and Anthropic adapters behind one interface (replaced by `factory.py` in 2026-12) | `openai_provider.py`, `anthropic_provider.py`, `base.py` |
| `evaluation/` | Ten-domain planner evaluation and number-checking of AI narratives | `plan_set.py`, `plan_eval.py`, `report_eval.py`, `run.py` |
| `db/` | SQLAlchemy models (SQLite or PostgreSQL) and 14 automatic Alembic migrations | `models.py`, `connection.py`, `migrate.py`, `migrations/` |
| `data/` | Parses uploaded test-data files (CSV, TSV, JSON, JSONL) | `loader.py`, `filenames.py` |
| `observability/` | Prometheus metrics; before-and-during service metric comparison | `metrics.py`, `hooks.py`, `correlation.py` |
| `reporting/` | Role-scoped run views (partly unused, see cleanup) | `service.py`, `recorder.py`, `flow_inventory.py` |
| `sample_target/` | Local mock site for safe hands-on testing | `app.py` |
| top level | Settings, audit log, AI usage and traces, request-data preview, preflight, plan summaries | `config.py`, `audit.py`, `usage.py`, `tracing.py`, `request_data.py`, `preflight.py`, `plan_summary.py`, `check_suggest.py`, `dynamize.py` |

### API routes by area (113)

| Area | Routes | Examples |
| --- | --- | --- |
| Planning | 19 | `POST /api/plan`, `POST /api/plan-review`, `POST /api/plan-criteria/suggest`, `POST /api/plan/{id}/refine` |
| Integrations | 32 | GitHub connection and dispatch, Azure Pipelines, external runs, CI result publishers, schedules |
| Reports & history | 14 | `GET /api/runs/{id}/report`, `/report/download`, release policies, `POST /api/projects/{id}/imported-results` |
| Scripts | 9 | `POST /api/plan/{id}/generate`, `/scripts/{id}/validate`, `/scripts/extract-plan`, `POST /api/preflight` |
| Runs | 7 | `POST /api/scripts/{id}/run`, `GET /api/runs/{id}`, `POST /api/runs/{id}/stop` |
| Conversation | 7 | `/api/chat/sessions` and messages |
| Git · Jenkins | 6 · 5 | export, import, scan; trigger, status, setup job |
| Request data · SLA · Observability · System | 4 · 3 · 4 · 3 | data upload, request preview; SLA profiles; audit, usage, traces, metrics; health, session, tools |

The full list with access levels is served at `/docs` (OpenAPI) from `api/docs.py`.

### Frontend (`frontend/src/`)

| Area | What it holds |
| --- | --- |
| `pages/` (12) | Landing, Home, Projects, Test Library, Test workspace (all five steps), Dashboard, Runs, Pipeline run, Integrations, Monitoring, Activity, Admin |
| `components/` (20) and `components/review/` (6) | Sidebar, Topbar, guided tour, execution destination dialog, pipeline forms, project presets; Review: approval summary, journeys, step editor, request data, AI plan assistant |
| `workspace/` | `controller.js` (5,311 lines, the original imperative controller), plus typed modules: `reviewModel.ts`, `planStore.ts`, `testIntents.ts`, `capacityReport.ts`, `migrationFidelity.ts`, `journeyWeights.ts`, `trafficSummary.ts` |
| `demo/` | Fake backend and fixtures for `/demo` |
| `styles/` | `workspace.css`, `spa.css`, `workbench.css`, `redesign.css`, `theme.css` (design system, loaded last) |
| `api/schema.d.ts` | Generated API types (`npm run api:types`) |

### Tests and tooling

| Item | What it covers |
| --- | --- |
| `tests/` (78 files, ~680 test functions) | API and access (14), planner (12), generators (15), runner and k6 (10), analyzer and reports (9), AI assist and chat (5), guardrails (3), Git, CI and Jenkins (4), import, DB and other (6) |
| `tests/test_real_k6_acceptance.py` | Real k6 against a loopback site: peak requirements, breaking point, rate limit. Real-k6 tests carry the `k6` marker; `pytest -m "not k6"` skips them |
| `tests/ui_smoke.cjs` | 304 checks in headless Chrome at desktop and phone width; writes screenshots |
| `scripts/verify_guardrails.py` | Feeds realistic secrets through the AI guardrails and confirms none reach the model |
| `.github/workflows/release-checks.yml` | Backend, real k6, frontend, build and Chrome checks on every pull request |
| `deploy/managed-worker.Dockerfile` | Pinned, no-network k6 worker image for managed execution |
| `docker-compose.observability.yml` | Local Prometheus and Grafana |
| `pyproject.toml` / `uv.lock` | Python 3.11+, FastAPI, Pydantic, SQLAlchemy, Alembic, LangGraph, Instructor, OpenAI, Anthropic |
| `frontend/package.json` | React 19, React Router 7, Vite 8, Vitest |
