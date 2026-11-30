# Plan, review, scripts and AI roadmap

> **Archived on 30 November 2026.** Kept for history; see the current [roadmap](../status/roadmap.md) and [feature tracker](../status/feature-tracker.md).

[Back to the handoff](../model-handoff.md)

Principle: **AI proposes, code decides, the user approves.** AI output is a reviewable change to the plan, never a silently applied edit. Script generation stays deterministic and tested.

| Phase | Work | Status |
| --- | --- | --- |
| **A1** | Server-side review findings (`planner/review.py`): values with no source, captures used too early, header tokens before login, missing checks, duplicate step names, no think time, unused captures, missing or loose pass rules. Shown live in Review; errors block approval. | Done |
| **A2** | Draft a plan without an AI provider: one journey from the supplied requests, in order, with the same deterministic controls. | Done |
| **A3** | Give the planner real evidence: OpenAPI response schemas and status codes, HAR responses, values that flow from one response into a later request (correlation), and call frequency (weights). | Integrated; Describe passes imported evidence into drafting |
| **A4** | Truthful rationale per load profile and a list of assumptions labeled *from you*, *inferred* or *default*. | Integrated; fresh drafts expose labeled assumptions in Review |
| **A5** | Contract: per-step headers and query parameters, form bodies, HEAD/OPTIONS, per-step think time, per-endpoint pass rules (`http_req_duration{name:…}`), check-pass-rate rule. | Integrated on `feat/observability` |
| **B1** | Review in React: journey/step outline with status per step, always-visible step editor, checks and captures as chips (“saves `order_id` → used in step 3”), shared plan store bridging `planModel`. | Integrated on `feat/observability` |
| **B2** | AI suggestions with Accept / Reject, and “Changes from the AI draft”. | Integrated on `feat/observability` |
| **B3** | “Ask AI to change the plan” → `POST /api/plan/{id}/refine` returns a plan diff to accept or reject. | Integrated on `feat/observability` |
| **C** | Describe: intent first (target, “what do you want to test?”, requests); load presets (Smoke, Average, Stress, Spike, Soak) in plain language with executors under Customize; import chooser (OpenAPI, Postman, HAR, k6, Git); request editor (Params, Headers, Body, Expect); staged drafting progress. | Integrated on `feat/observability` |
| **D1** | k6 output: per-endpoint thresholds, request timeouts, `setup()` login once per test, `handleSummary`, per-journey Trends, form bodies, optional abort on failure. | Integrated; execution options and pass-rule scope are editable in Review |
| **D2** | AI script assistant: explain an imported script, extract a draft plan from an imported k6 script (so verify, smoke and Git export work), explain validation errors with a suggested fix. | Integrated on `feat/observability` |
| **E1** | Framework: shared `lib/` helpers, per-environment config (target, budgets, load), `k6 inspect` stage in CI, smoke/load tiers, regenerated README. | Integrated on `feat/observability` |
| **E2** | Locust, JMeter and Gatling: label experimental, fix Locust journey order, document gaps. | Integrated on `feat/observability` |
| **F** | Plan-quality evaluation set to score prompt and planner changes: 10 domain-diverse requests in `src/perfagent/evaluation/cases/`, each with expectations (captures resolved, checks on writes, think time, load matches the request, no blocking review findings, weights add up). Scorer in `evaluation/plan_set.py`, CLI `python -m perfagent.evaluation.run`, rules planner held to a minimum score in `tests/test_plan_eval_set.py`. | Done |

Order: A1 + A2 → B1 → A3 + A4 → C → D1 → B2 + B3 → D2 → E1 → A5, E2, F.

### Scoring the planner (phase F)

```bash
.venv/bin/python -m perfagent.evaluation.run                  # rules-only drafting, no AI
.venv/bin/python -m perfagent.evaluation.run --planner ai     # the AI provider configured in .env
.venv/bin/python -m perfagent.evaluation.run --json result.json --min-score 0.7
```

The command prints a score per case, which expectations were not met, a pass count per expectation and an overall score (the mean of the case scores). Run it before and after a prompt or planner change and compare. `--planner ai` goes through the guarded, redacting provider and exits with a clear message when no provider is configured; a case the planner fails on scores 0. To add a case, drop a JSON file with `id`, `domain`, `description`, `request` (a `PlanRequest`) and `expect` into `src/perfagent/evaluation/cases/`; the expectation names are listed at the top of `plan_set.py`. The rules planner scores about 78% today; it never invents captures, so cases whose requests need a captured value (`${order_id}`, a login token) stay below 100% until drafting improves (A3/A4).
