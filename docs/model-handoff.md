# PerfAgent product and engineering handoff

**Snapshot:** 27 November 2026, branch `feat/observability`, 21 commits ahead of `origin/feat/observability` (personal remote) and **not pushed**. Last verification: 592 backend tests passed (3 skipped), 24 frontend tests passed, 284 Chrome fixture checks passed, production build succeeded. Nothing has been run against a real GitHub or Azure pipeline yet.

**Read next:** [planning-roadmap.md](planning-roadmap.md) is the active plan for drafting, review, scripts, frameworks and AI.

## Product intent and users

PerfAgent helps someone who has never written k6 describe an HTTP workload, inspect what will be sent, run it on an authorized target, and explain the result to a release stakeholder. Engineers can also bring existing scripts, datasets, repositories and CI. Keep it standalone, usable through its UI, and generic across domains. QuickPizza, commerce and checkout are only examples.

Three questions stay separate and labeled: **Where will k6 run?** (local backend, GitHub Actions or Azure Pipelines), **What receives traffic?** (the test’s target and environment), and **Can this release proceed?** (release budgets against an approved baseline).

Main path: **Describe → Review plan → Verify → Run → Report**.

## Where we are

### Done in this session (since commit `820bb56`)

| Area | What now works |
| --- | --- |
| **CI runs** | GitHub Actions and Azure Pipelines runs are tracked on the server, survive closed tabs and restarts, retry transient provider errors for about 10 minutes, and import exactly one report. GitHub runs can be pinned to the reviewed commit (needs a re-exported workflow). Azure launch suggests branches and agent pools. Azure URLs match regardless of organization casing or legacy `visualstudio.com` hosts. Opt-in live runner telemetry. |
| **Runs and Run page** | **Results → Runs** lists local runs, imported CI results and pipeline runs, with In progress / Needs attention filters. A pipeline Run page shows a five-step progress bar, a next-step sentence, and where it ran, what received traffic and which script. |
| **Release decision** | Report and library lead with **Ready / Blocked / Needs evidence**; the k6 result is secondary. The report explains how the decision is made, opens “Make this run the baseline” when a test has none, and says why a run cannot be a baseline. Verify states which baseline and budgets the next run is judged against. Dashboard has **Release decision by test**. Baselines are per test and environment. |
| **UI redesign** | Page header names test, project and target; slim stepper. Verify is a checklist (syntax and readiness run automatically, no traffic) plus one launch card with **Runs on**. Live run has a progress bar and four primary numbers. Review sections each have one Edit/Done button. Home opens with your work queue. Dashboard view tabs. Report downloads in one menu. |
| **Plan review (phase A1/A2)** | Server-side review findings (`src/perfagent/planner/review.py`): values with no source (would be sent empty), captures used too early, header tokens before login, missing checks, duplicate step names, no think time, unused captures, missing or loose pass rules. Shown live in Review as Must fix / Check / Suggestion; errors block approval in the UI and API. Without an AI key, drafting builds a plan from the supplied requests instead of failing. |
| **Fixes** | Postgres schema drift for `external_runs` (migration `0012`); Run page polling forever; stuck GitHub dispatches; schedules blocked by one bad entry; Azure failure counter; raw-JSON mode hiding Review for later plans; `pyyaml` declared. |

Migrations added: `0012_external_run_telemetry`, `0013_external_run_timestamps`. Both run automatically on startup.

### Known gaps

- **Not verified live:** GitHub and Azure dispatch, artifact import and retry against real accounts. Azure sandbox: organization `sbhargav122002`, project “AI Test setup”. The user enters the PAT in **More → Integrations**; an approved load target is still needed.
- **Drafting quality:** the AI sees only method, path and body, so checks and captures are guesses and most plans have only the default status check. See phase A3/A4.
- **Describe and Review** are still mostly built by `frontend/src/workspace/controller.js` (about 5,300 lines of DOM code). New screens (Runs, Run page, Home queue, release context, per-test decisions) are React.
- **Scripts:** D1 (branch `feat/d1-k6-output`) adds to the LoadModel `request_timeout_seconds`, `step.run_once` (login once in `setup()`), `step.body_format: "form"`, and pass rules with `step`, `journey`, `abort_on_fail` and the `checks_rate` metric. Every k6 script now has request timeouts, a `journey_duration` Trend per journey and `handleSummary` (stdout text plus `summary.json`; `-e PERFAGENT_SUMMARY_FILE=off` skips the file). Review has no UI for these fields yet. Imported scripts cannot be verified, smoke-tested or exported. Locust, JMeter and Gatling exports lag far behind k6.
- **Hosted mode:** identity, MFA, managed execution and PostgreSQL row isolation still need deployment verification. Managed load execution stays disabled.

## What is next

Follow [planning-roadmap.md](planning-roadmap.md). In order:

1. **B1 — Review in React:** journey and step outline with a status per step, always-visible step editor, checks and captures shown as “saves `order_id` → used in step 3”, a small plan store bridging `planModel`.
2. **A3/A4 — Better drafts:** feed OpenAPI response schemas, HAR responses, detected correlations and call frequency to the planner; truthful rationale and labeled assumptions.
3. **C — Describe redesign:** intent first, plain-language load presets, import chooser, request editor, staged progress.
4. **D1 — k6 output:** per-endpoint thresholds, timeouts, login once in `setup()`, per-journey timings.
5. **B2/B3 — AI suggestions** with accept/reject and “Ask AI to change the plan”.
6. **D2 — AI for scripts:** explain imported scripts, turn them into editable plans, explain validation errors.
7. **E — Frameworks**, then A5 contract extensions and F evaluation set.
8. **Live acceptance** on GitHub and Azure whenever the user provides an approved target and connection.

## How the system fits together

React, TypeScript, React Router and Vite implement the UI; FastAPI serves the built SPA and JSON API. Pydantic contracts define the workload (`src/perfagent/contracts/load_model.py`). SQLAlchemy and Alembic persist state (SQLite locally, PostgreSQL supported; the user’s local workspace uses PostgreSQL on port 5433). LangGraph manages conversational drafting. The planner, check suggester and report narrator share a guarded provider interface with redaction (`src/perfagent/guardrails`). Script generation is deterministic Jinja (`src/perfagent/generator`). External runs are reconciled by a background loop (`src/perfagent/api/external_runs.py`); release decisions come from `src/perfagent/api/release_policies.py` and `src/perfagent/analyzer/release.py`.

## Working rules

- **AI proposes, code decides, the user approves.** AI output is a reviewable plan change, never a silent edit.
- Keep Review traffic-free. Show the effect of Verify, smoke and full load before the user starts them.
- Preserve test history, backward-compatible imports, secret redaction and project scoping.
- Tests must never write to the database configured in `.env`; use a temporary SQLite engine like the `client` fixture in `tests/test_api.py`.
- Rebuild the SPA after frontend changes (`cd frontend && npm run build`) and commit the output in `src/perfagent/web/spa`.
- Verify with `.venv/bin/python -m pytest -q`, `cd frontend && npm test && npx tsc --noEmit`, and `PERFAGENT_EDGE_PATH="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" node tests/ui_smoke.cjs` (add `PERFAGENT_SCREENSHOT_DIR=docs/screenshots` to refresh screenshots).
- No push, external account creation or real load run without the user’s explicit approval. The personal remote is `origin`; the company remote needs separate permission.

## Useful entry points

[Planning roadmap](planning-roadmap.md) · [UI field guide](ui-field-guide.md) · [Integrations](integrations.md) · [Architecture](architecture.md) · [Feature tracker](feature-tracker.md) · [Screenshots](screenshots.md) · [Plan review checks](../src/perfagent/planner/review.py) · [Planner](../src/perfagent/planner/planner.py) · [Review UI controller](../frontend/src/workspace/controller.js) · [External runs](../src/perfagent/api/external_runs.py) · [Release policies](../src/perfagent/api/release_policies.py)
