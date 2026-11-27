# Plan, review, scripts and AI roadmap

[Back to the handoff](model-handoff.md)

Principle: **AI proposes, code decides, the user approves.** AI output is a reviewable change to the plan, never a silently applied edit. Script generation stays deterministic and tested.

| Phase | Work | Status |
| --- | --- | --- |
| **A1** | Server-side review findings (`planner/review.py`): values with no source, captures used too early, header tokens before login, missing checks, duplicate step names, no think time, unused captures, missing or loose pass rules. Shown live in Review; errors block approval. | Done |
| **A2** | Draft a plan without an AI provider: one journey from the supplied requests, in order, with the same deterministic controls. | Done |
| **A3** | Give the planner real evidence: OpenAPI response schemas and status codes, HAR responses, values that flow from one response into a later request (correlation), and call frequency (weights). | Done on the server (`importers/evidence.py`, `planner/evidence.py`); the Describe/Review UI does not yet show or pass the evidence fields |
| **A4** | Truthful rationale per load profile and a list of assumptions labeled *from you*, *inferred* or *default*. | Done on the server (`plan_summary.plan_rationale`, `planner/assumptions.py`, `assumptions` in `POST /api/plan`); UI to show them |
| **A5** | Contract: per-step headers and query parameters, form bodies, HEAD/OPTIONS, per-step think time, per-endpoint pass rules (`http_req_duration{name:…}`), check-pass-rate rule. | Planned |
| **B1** | Review in React: journey/step outline with status per step, always-visible step editor, checks and captures as chips (“saves `order_id` → used in step 3”), shared plan store bridging `planModel`. | Planned |
| **B2** | AI suggestions with Accept / Reject, and “Changes from the AI draft”. | Planned |
| **B3** | “Ask AI to change the plan” → `POST /api/plan/{id}/refine` returns a plan diff to accept or reject. | Planned |
| **C** | Describe: intent first (target, “what do you want to test?”, requests); load presets (Smoke, Average, Stress, Spike, Soak) in plain language with executors under Customize; import chooser (OpenAPI, Postman, HAR, k6, Git); request editor (Params, Headers, Body, Expect); staged drafting progress. | Planned |
| **D1** | k6 output: per-endpoint thresholds, request timeouts, `setup()` login once per test, `handleSummary`, per-journey Trends, form bodies, optional abort on failure. | Planned |
| **D2** | AI script assistant: explain an imported script, extract a draft plan from an imported k6 script (so verify, smoke and Git export work), explain validation errors with a suggested fix. | Planned |
| **E1** | Framework: shared `lib/` helpers, per-environment config (target, budgets, load), `k6 inspect` stage in CI, smoke/load tiers, regenerated README. | Planned |
| **E2** | Locust, JMeter and Gatling: label experimental, fix Locust journey order, document gaps. | Planned |
| **F** | Plan-quality evaluation set to score prompt and planner changes. | Planned |

Order: A1 + A2 → B1 → A3 + A4 → C → D1 → B2 + B3 → D2 → E1 → A5, E2, F.
