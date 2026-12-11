# Plan: security, AI platform, caching, rate limits and speed

Written 2026-12-11. The owner asked for this work after 0.5.1. Items are in build order.
Each batch is a branch from `develop`, merged with `--no-ff`. The owner runs live checks
that need keys or servers.

## Where we stand today

| Area | What we have now | Gap |
|---|---|---|
| AI providers | Anthropic and OpenAI only, chosen by `llm_provider` ([providers/__init__.py](../../src/perfagent/providers/__init__.py)) | No OpenRouter, Gemini, AWS Bedrock, Azure OpenAI or in-house models. One model for every job. No fallback. |
| AI cost | Rough cost per call from a hand-written price list ([usage.py](../../src/perfagent/usage.py)), shown in the audit trail | Prices are hard-coded. No totals per project or organization. No budget cap. |
| AI guardrails | Every call goes through `GuardedProvider`, which hides emails, tokens, keys, card numbers, internal hosts, private IPs and secret fields, and cleans replies ([guardrails/](../../src/perfagent/guardrails/)) | No prompt-injection check on content the AI reads. No size caps per call. No "local AI only" mode. Leak paths (logs, audit trail, debug flag) not audited. |
| AI evaluation | Test sets for planning, Describe and reports; last live score 88.1% ([evaluation/](../../src/perfagent/evaluation/)) | Scored on one model. No per-parameter scores. No cost or speed columns. No model comparison. |
| Review after generation | Fixed review notes on the plan ([planner/review.py](../../src/perfagent/planner/review.py)) | No improvement pass on the generated script or framework. |
| Caching | Settings are cached. The k6 binary is cached on disk. | Every AI call is new. Finished-run summaries are worked out again on every view. Provider prompt caching is not used. |
| Rate limiting | Only the practice shop and the managed worker's outbound traffic ([managed_egress.py](../../src/perfagent/runner/managed_egress.py)) | Our own API has none: sign-in, AI endpoints, uploads and URL fetching are all unlimited. |
| Security testing | Unit tests, CI release gate, Dependabot | No code scan, no package audit in CI, no secret scan, no review for server-side request forgery or path escapes. |
| Speed of our app | Not measured | No profile of API endpoints, database queries, AI step time or frontend bundle size. |

## Do we need caching and rate limiting?

**Rate limiting: yes, before anyone hosts PerfAgent.**
- AI endpoints cost money. One looping user or script can spend the month's budget.
- Endpoints that fetch a URL (explore, imports, sample requests) could be used to scan other machines.
- Sign-in needs limits against password guessing. The gateway may also do this; ours is the backstop.
- On one person's laptop the need is low. The limits are on by default but generous.

**Caching: yes, in the right places.** Cache only things that cannot go stale, and always key by organization so one organization never sees another's cached data.
- Repeated AI calls with the same input save money and time. The cache key is the model plus a hash of the already-redacted prompt.
- Provider prompt caching (Anthropic `cache_control`, OpenAI automatic) cuts the cost of our long system prompts.
- A finished run never changes, so its summary can be stored once.
- Do not cache live run data, anything permission-dependent without the user in the key, or secrets.

## Build order

### P0 — Batch 1: security review (find first, then fix)
**Status (2026-12-11):** done. Batches 1a to 1d fixed and merged to `develop` (see `docs/security/review-2026-12.md`); finding 10 waits for the secret store work. semgrep was left out for now; bandit covers the Python code.

1. Automatic scans:
   - bandit and semgrep on the Python code;
   - pip-audit and npm audit on the packages;
   - gitleaks on the git history.

   Add the scans that pass cleanly to CI.
2. Manual review:
   - **Server-side request forgery:** every place we fetch a user-given URL.
   - **Script injection:** user values inside the generated k6 JavaScript.
   - **Path escapes:** uploads, `.proto` and data files, zip exports and Git export.
   - **Organization isolation:** on every route.
   - **Sign-in and sessions:** session cookies, request-forgery protection, CORS and security headers.
   - **Uploads:** size limits on every upload.
3. AI leak audit:
   - exactly what leaves the machine to the AI provider;
   - what we store in logs, the audit trail and the database;
   - what the guardrail debug flag writes.
4. Deliverable: `docs/security/review-2026-12.md`, findings ranked by severity. Then fixes in separate commits. The `planner` agent reviews any change to sign-in or user data.

### P0 — Batch 2: rate limiting
**Status (2026-12-11):** done in `feat/rate-limits` (`api/rate_limits.py`, `tests/test_rate_limits.py`). The shared store (Redis) for several servers is not built yet: counters are per process.

- One small limiter in our app, keyed by user and organization. It runs in memory, with a shared store (Redis) as an option for several servers.
- Limits on:
  - sign-in attempts;
  - AI endpoints (calls per minute, plus the budget from batch 3);
  - URL fetching;
  - uploads;
  - starting runs.
- A clear 429 reply that says when to try again, shown in the UI.
- Settings with safe defaults, and an admin page that shows them.

### P1 — Batch 3: AI factory and clear costs
**Status (2026-12-11):** 3a (adapters, model per job, fallback) done in `feat/ai-factory`; 3b (price table, AI spend page, monthly cap) done in `feat/ai-costs`; 3c (AI models card with connection tests on the Administration page) done in `feat/ai-settings`. Not done: live calls to each new provider (no keys here); editing models from the screen (they stay in `.env`).

- **Adapters:**
  - an OpenAI-compatible adapter set by base URL. It covers OpenRouter, Azure OpenAI, Gemini, and in-house servers (Ollama, vLLM, LM Studio).
  - a native Anthropic adapter, also covering Claude on Bedrock and Vertex;
  - a Bedrock adapter for the other AWS models.
- Each adapter checks structured replies the same way, with a retry when a reply does not parse.
- **Model per job:** planning, Describe, reports and the reviewer, each with a fallback model.
- **Price table:** a file that can be edited from the admin page. Unknown models show "price unknown" instead of a guess.
- **Cost pages:** cost per run, project, organization and month. An optional monthly cap stops AI calls when it is reached and says so plainly.
- **Settings page:** lists configured providers and tests each connection without showing the key.
- **No new framework dependency:** thin adapters only.

### P1 — Batch 4: caching
**Status (2026-12-11):** done in `feat/caching`. 4a: AI reply cache, saved on the spend page, Anthropic prompt caching. 4b: hashed frontend files cached for a year, pages `no-cache`.

Measured before building the other two, and left out because they would not pay for themselves yet:

| Item | Measurement (local SQLite, sample reports of 43 KB) | Decision |
| --- | --- | --- |
| Stored run summaries | 300 runs: run list 28 ms, reporting list 29 ms, release timeline 73 ms. 2,000 runs: 76, 78 and 225 ms. Report page 2 ms. | Done in batch 8 (summary columns; see app-speed-2026-12.md). A shared parsed-report cache would need a deep copy per read, costing about what parsing does. |
| Parsed spec and HAR cache | OpenAPI of 219 KB (162 operations): 2 ms. HAR of 4 MB (2,000 requests): 29 ms. | Not needed. |

- **AI reply cache** (as above):
  - a time-to-live and an on/off setting;
  - counted in the cost page as "saved".
- **Provider prompt caching** on our long system prompts.
- **Stored summaries** of finished runs for the dashboard, Compare and Report screens.
- **Parsed spec and HAR cache,** keyed by file hash.
- **Static files:** hashed frontend files sent with long browser caching; `index.html` never cached.

### P1 — Batch 5: stronger guardrails
- **Prompt injection:** detection in HAR files, explored pages and API specs. Suspicious text is quoted as data and flagged to the user.
- **Unverified hosts:** the AI may not add a host the user has not verified.
- **Size caps:** on what goes into and comes out of each AI call.
- **"Local AI only" mode:** only in-house models are allowed, so no data leaves the customer's network.
- **Guardrail report** per run: what was hidden and what was blocked.

**Status (2026-12-11):** done in `feat/guardrails-5`. The work is in:
- `guardrails/injection.py`: injection patterns, quoting and the host rule;
- `GuardedProvider`: the data notice, the size caps and host removal after restore;
- `providers/factory.local_only_problem`;
- `traces.guard_json` (migration `0022_trace_guard`);
- `guardrails/report.py` and `GET /api/runs/{run_id}/guardrails`, with the *Guardrails* section on the report.

The injection check is pattern based. It lowers the risk but cannot remove it, which is why replies are still checked by schemas, the output scrub and the host rule.

### P2 — Batch 6: AI evaluation with parameters
- **Fixed checks for each case:**
  - the script validates;
  - endpoints are real;
  - checks and saved values are correct;
  - think time is realistic;
  - pass rules are sensible;
  - cost, time and tokens.
- **AI judge** only for parts that need judgement, with a fixed scoring guide.
- **Model comparison:** run the same set on every configured model, with a table of score, cost and speed.
- **Run history,** so a drop in score shows up.

**Status (2026-12-11):** done in `feat/ai-eval-6`. The work is in:
- `plan_set`: the `script_valid` check (k6 inspect only when k6 is installed; it is never downloaded for this) and realistic think time;
- `evaluation/metering.py`: cost, tokens and time per run;
- `evaluation/judge.py`: four criteria, 0 to 2 each;
- `evaluation/compare.py`: `--models`, `--judge` and `--judge-model`;
- `history.score_drops` and `latest_by_model`;
- the *Models compared* table and the drop warning on *AI quality*.

Live model comparisons need keys, which aren't in `.env` here.

### P2 — Batch 7: AI review after generation
- Cheap fixed rules first:
  - repeated steps that should be shared;
  - missing checks;
  - hard-coded data that should be test data;
  - missing saved values;
  - unrealistic think time.
- Then an optional AI pass that suggests framework improvements.
- Each suggestion shows the change, and the user accepts or rejects it. Nothing changes without approval.

**Status (2026-12-11):** done in `feat/ai-review-7`. The work is in:
- `planner/improve.py`: the five fixed rules, each offered only if its plan validates and adds no blocking finding, plus the AI pass, which returns instructions;
- the improvements routes in `assist_routes.py`;
- *Improve this test* on Review (`components/review/PlanImprovements.tsx`). AI suggestions are previewed through the refine endpoint, and accepting checks the plan has not changed since.

### P2 — Batch 8: speed of our own app
- **Profiling:**
  - time every API endpoint;
  - find slow and repeated database queries;
  - add missing indexes;
  - trim large responses.
- **Load test our own API** on a scratch copy (never the owner's 8080), and record a baseline.
- **AI steps:** parallel calls where steps are independent; streaming where the user waits.
- **Frontend:** bundle size, and splitting heavy screens so they load on demand.
- **Deliverable:** before-and-after numbers in `docs/status/`.

**Status (2026-12-11):** done in `feat/app-speed-8`. Numbers are in [app-speed-2026-12.md](app-speed-2026-12.md). At 2,000 runs, rule suggestions went from 472 ms to 13 ms, the release timeline from 218 ms to 17 ms and the run list from 75 ms to 6 ms; our own API under load went from 8.3 to 40.5 requests per second. The changes:
- stored run summaries and new indexes (migrations 0023 and 0024);
- orjson for reading saved reports;
- request timing (`Server-Timing`, `GET /api/timings`, slow-request log);
- `--workers` for evaluation sets;
- a React vendor chunk and lazy *AI quality* and *AI spend* tabs.

### After these
- Kafka steps.
- The protocol follow-ups.
- The items on the [roadmap](roadmap.md).

## What the owner provides
- Keys in `.env` for live provider checks: OpenRouter, Gemini, AWS, Azure OpenAI, and the address of an in-house model server if there is one. Everything is built and tested against mocked providers first.
- A "go" for 0.5.1 before batch 1 starts.
