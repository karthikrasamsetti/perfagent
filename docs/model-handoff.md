# PerfAgent product and engineering handoff

> **Internal.** A running handoff note between the people and AI agents working on PerfAgent. For product documentation, start at the [README](../README.md) and the [feature tracker](status/feature-tracker.md).

**Picking up after 4 December 2026?** Start with the [short Claude Code handoff](development/claude-handoff.md) for the current status, pending work, and a copy-ready prompt. The notes below retain the earlier project history.

## Current checkout

From 2026-11-30, work happens on `develop` (or short feature branches off it) and is merged into `master` for releases; see [Branches and releases](development/branching.md). `master` and `develop` both start at `f77d5f5`, which includes all of `feat/observability`. Older remote branches are kept for now.

Docs were reorganized on 2026-11-30: `docs/getting-started/`, `docs/guides/`, `docs/reference/`, `docs/development/` and `docs/status/`, with an index at `docs/README.md`. This handoff note stays at `docs/model-handoff.md`. The README was rewritten as the front door (why, how it works, purposes, quick start on `develop`, database, demo, docs map, contributing), and `docs/getting-started/database.md` covers where data lives, SQLite vs PostgreSQL, backup and reset, and test isolation.

Next work follows `docs/status/plan-redesign-and-organizations.md` (agreed 2026-11-30): IBM Plex, light sidebar, the measurement trace as the signature element, and organizations with `org_id` on every tenant row, automatic query filtering, PostgreSQL row-level security and a generated cross-organization test suite. Start with phases D0, D1 and O1. Keep element IDs used by `controller.js` and `tests/ui_smoke.cjs`.

D0 is done (2026-11-30): `frontend/src/design/` holds tokens, base components and the trace; `/design-system` shows them; IBM Plex replaced Geist; legacy colour variables point at the `--pa-*` tokens; all-caps labels and decorative shadows are gone app-wide. 317 browser checks pass (13 new). Next is D1, the shell.

D1 is done (2026-11-30): light sidebar with the project switcher (`#projectPicker` moved from the header), a single **New test** action, Home / Projects / Tests / Runs / Dashboard, and a collapsible **Tools** group (`#sidebarMore`, open by default); the header keeps `#viewTitle`, Help and the account menu; a status bar (`components/StatusBar.tsx`) reads `/api/health`, `/api/run/available` and `/api/workspace/session`; the workflow stepper is one connected track. The `history` view is now titled **Tests**. Organization URLs (`/o/<org>/…`) move to O1 with the organization model. 324 browser checks pass.

D2 is done (2026-11-30): the Report header is question, headline with a ✓/✕/! mark, reasons, and the capacity answer labelled "Under load"; the measurement trace is drawn from `evidence.capacity` (`workspace/reportTrace.tsx`; ramp-downs dropped, steady stages only when there are several, requirement from the approved p95 rule); measurements are one ruled strip; the release decision is a light section; Live run shows four main readings and a quiet secondary line. The HTML export draws the same trace and sentence (`analyzer/trace.py`). A live trace that grows during a run needs per-stage live data and is still to do. 328 browser checks, 53 frontend tests, 776 quick backend tests and 10 real-k6 tests pass.

Visual polish after owner review (2026-11-30): the owner found the flat light look too basic and preferred the dark sidebar. `styles/polish.css` (loaded last) restores a deep navy frame for the sidebar and status bar, adds soft two-level elevation, 12 px corners, a violet glow on primary actions, the workflow track in a raised panel, a tinted status band and solid status mark on the report header, a framed trace, and a raised live-readings strip. Structure and IDs are unchanged. Two new checks catch phone overflow during the tour (an overflowing element zooms the emulated phone out and makes coordinate taps miss).

D3 is done (2026-11-30): the landing page leads with "Know where it breaks before your users do." and an instrument panel that draws a sample breaking-point trace with readouts (held to 15 req/s, broke at 20, p95 255 ms); the prism photo is gone (`assets/release-prism.jpg` deleted); new sections list the seven purposes (from `workspace/testIntents.ts`) and "AI proposes, code decides, you approve"; the footer has Product, Access and Developers links; sign-in and get-access show the compact trace. Header help is an icon button and the account menu is a chip; Home's welcome is a light card. `docs/screenshots/` was refreshed from the browser checks. 332 browser checks pass.

O1 is done (2026-11-30): `perfagent/tenancy.py` holds the current organization in a context variable (`OrganizationContext` middleware sets it per request; local mode defaults to `local`; managed mode raises `OrganizationRequired` without one). `TenantMixin` adds `org_id` to 19 tables; Session-level `do_orm_execute` and `before_flush` hooks filter selects, updates and deletes and stamp inserts, and refuse to write another organization's rows. Migration `0015_organizations` creates `organizations` with `local`, backfills `org_id`, and makes `integration_settings` unique per `(org_id, plan_id)`. `tests/test_organizations.py` covers isolation, bulk writes, joins, relationships, forged rows, hosted mode without an organization, the API, and upgrading old data. Not yet scoped: LangGraph checkpoints, run temp folders, browser storage, metrics (O2/O3/O4). 797 tests pass.

D4 is done (2026-11-30), as a styling pass in `styles/screens.css` plus one wording change: Projects has a slim toolbar and cards with a gradient avatar and divided stats; Describe shows the seven purposes as compact choices (question and "use it" line; full detail on the selected one) and asks "How do you want to build <test>?"; Review's "What will run" summary is sticky beside the editors; the Dashboard is framed with a plain section heading and inline filters; earlier green side bars on headings are gone. 332 browser checks pass.

O2 backend is done (2026-11-30): migration `0016_members` adds `users` (by gateway subject), `memberships` (org, user, role) and `invitations` (hashed one-time tokens, 7 days). `WorkspaceAccess` resolves each managed request to an organization and role (`X-PerfAgent-Org` header or first membership; non-members get 404; people with no organization may only onboard); `.env` members are bootstrapped as owners of `local`. Project grants fall back to the organization role. New routes: `/api/me`, `POST /api/organizations`, members, invitations, accept, change role, remove (last owner protected). `tests/conftest.py` now gives every test a throw-away database unless it opts out with `@pytest.mark.real_engine`. 806 tests pass. O2 screens done the same day: `workspace/organizationScope.ts` adds `X-PerfAgent-Org` to same-origin `/api/` requests (covers the controller's own fetch calls); an organization switcher appears in the sidebar for people in more than one organization (switching reloads `/workspace`); the account chip names the organization and opens **Members and invitations** (`components/organization/MembersDialog.tsx`: members, roles, remove, invite with a one-time link, revoke); an `?invitation=` token is kept through sign-in and accepted when the workspace opens. `/api/health` is now allowed for signed-in members (the status bar showed a false "not reachable"). Verified end to end against a real hosted-mode server with gateway headers in Chrome (switcher, chip, dialog, invite link). Known gaps: in hosted mode the Activity view still requests `/api/traces`, which the managed allowlist blocks (shows a 403 toast); duplicate invitations to the same email are allowed. (Both fixed since: Activity in D5; duplicate invitations on 2026-12-09, a 409 for a waiting invitation or an existing member, checked under a lock on the organization row.)

O3 is done (2026-11-30): `tests/test_cross_organization_routes.py` calls all 121 documented routes as another organization with acme's IDs (no marker may leak, no acme row may change) plus a guard test proving it catches leaks when the filter is off. Migration `0017_row_level_security` enables and forces a PostgreSQL policy on all 19 customer tables; `after_begin` in `db/models.py` declares `perfagent.org_id` / `perfagent.org_bypass` per transaction; migrations run with bypass. Found by PostgreSQL: databases built from the models lacked the `local` organization row (FK error on bootstrap) - now created on demand. Full suite passes on PostgreSQL 16 as a non-superuser (814) and SQLite (810). CI job `backend-postgres` added (first hosted run still to confirm).

D5 is done (2026-11-30): Integrations is a grouped list (On this machine, Run in your CI, Send results here, Source control, Monitoring, Coming later) instead of twelve cards; Activity shows actions in plain words (raw action name as tooltip) with a smaller section heading; Monitoring and other link-buttons are no longer underlined and leftover tinted panels are white. Hosted mode now allows `/api/audit`, `/api/traces` and `/api/usage/total` (organization-scoped), fixing the Activity 403. 333 browser checks, 56 frontend tests and 811 backend tests pass.

O5 (part) is done (2026-11-30): owners can export all organization data as JSON with secrets removed (`GET /api/organization/export`) and permanently delete a hosted organization by typing its address name (`DELETE /api/organization`; scoped deletes child tables first, then invitations, memberships and the organization; `local` cannot be deleted). The members dialog has a "Your organization's data" section for owners. Verified in a hosted browser run. Still open in O5: organization SSO and MFA policy, a usage and limits screen, a deletion waiting period, and a platform console.

Live trace and demo refresh (2026-12-02): `GET /api/runs/{id}` returns `capacity` (stage findings so far, via `stage_findings` on the live samples); the Live run screen draws the trace with `renderReportTrace(..., {live: true})`, keeping not-yet-run stages as empty slots ("1 of 3 stages still to run"). The `/demo` sample reports now carry `evidence` (question, three-step capacity, three requirements, and a stakeholder summary computed from the release decision), so the demo shows the answer-first report and the trace.

What to test next (2026-12-02): `analyzer/next_experiment.py` proposes one follow-up from the report evidence with fixed rules (narrow the limit between the held and broken load, find a floor when the first stage broke, find headroom at 1.5x and 2x when everything held, confirm a throttling limit, repeat a partial run). It is attached as `evidence.next_experiment`. `POST /api/runs/{result_id}/next-experiment` creates a new draft plan with only the load steps changed (user stages or arrival-rate stages; other shapes return 409 and are edited in Review) and opens it in Review; nothing runs until it is approved. The Report shows a "What to test next" card; the demo shows the proposal as text only.

Usage, limits and scheduled deletion (2026-12-02): migration `0018_org_limits_and_deletion` adds `organizations.limits_json` and `deletion_after`. `api/org_limits.py`: `GET /api/organization/usage` (this month), `PUT /api/organization/limits` (owners), `check_run_limits` called before full runs start, `DELETE /api/organization` now schedules deletion 7 days ahead with `POST /api/organization/deletion/cancel`, and `purge_due_organizations()` runs every 15 minutes in the app lifespan. The organization dialog (renamed **Organization settings**) shows usage, limits and a pending-deletion banner. Verified in a hosted browser run.

Verified sites (O4, 2026-12-02): migration `0019_approved_targets` adds `approved_targets` (organization-scoped, with RLS on PostgreSQL). `api/targets.py`: list (everyone; token only for admins), add (admins, HTTPS origin only, returns a one-time token), verify (admins; fetches `/.well-known/perfagent-verification.txt` once, HTTPS, no redirects, 4 KB cap, public addresses only; `fetch_proof` is replaced in tests), remove. Hosted readiness now accepts `PERFAGENT_MANAGED_TARGET_ORIGINS` plus the organization's verified sites and adds an **Organization limits** check. The organization dialog has **Sites you may test** (pending/verified, proof file and line to copy, Verify, Remove, add form); the members table stacks per person on phones (it overflowed sideways before). Verified in a hosted browser run with an `.invalid` site so no real site was contacted. Known gap: the address check and the fetch resolve DNS separately (a rebinding window); pin the checked address when the isolated runner lands. Hosted execution itself still needs the Linux runner.

Next plan (2026-12-02): `docs/status/plan-real-world-testing.md`. The owner doubts PerfAgent handles real complex endpoints (POST with dynamic bodies, checks, chaining); the engine supports them, but real-k6 acceptance only uses a trivial fixture that ignores bodies. R1 is a practice API plus an end-to-end acceptance test and a request inspector in Verify; then complex-request gaps, browser tests, richer charts, the hosted runner, built-in sign-in. The runner machine sizing is in section 4.

G1 practice shop API (2026-12-02): `perfagent/practice_api/` is a FastAPI shop on port 8010.
- **Behaviour:** expiring tokens and refresh; sign-up validation with duplicate `409`; paged catalogue; search rate-limited per user (`429`); cart IDs carried between requests; a nested validated order with an `Idempotency-Key`; order status changing in the background; multipart receipt upload; latency that grows past a configurable capacity. Helpers: `/practice/users.csv`, `/practice/stats`, `/practice/reset`.
- **Importer:** the OpenAPI sampler now uses examples, enums, formats, digit patterns, lengths, minimums, `anyOf` and `allOf`, so imported bodies are accepted.
- **`${uuid}`:** renders as `crypto.randomUUID()` (no jslib download).
- **Real-k6 acceptance** (`tests/test_practice_api_acceptance.py`): a full journey through PerfAgent's API creates real orders, and the shop's own counts match the report. A wrong quantity is caught and named.
- **Findings, fixed the same day:**
  - **Once per virtual user:** steps can now run with `Step.once_per_user`. The k6 script uses a per-VU `PERFAGENT_USER` store and data row `(__VU-1) % rows`, keeps nothing while a capture is empty (so a failed sign-in is retried), and sets `noCookiesReset`.
  - **Review:** the step editor's "How often this request runs" choice offers every iteration, once per user, or once for the test. Review warns when a shared sign-in uses data-file accounts.
  - **CSV parser:** CSV and TSV files are read by `CSV_PARSER` written into the script. `tests/test_k6_data_parser.py` compares it with Python's CSV reader on real k6.
  - **API types:** `frontend/src/api/schema.d.ts` was regenerated; it had been stale since the organization routes were added.

Guide: `docs/guides/practice-api.md`; plan: `docs/status/g1-practice-api.md`.

G2a agent exploration (2026-12-02): `perfagent/explorer.py` with `POST /api/explore`.
- **How it works:** sends imported endpoints one at a time in a sensible order (sign-in, lists, creates, sub-resources, the rest). It fixes what fixed rules can: sign-in first, a missing header named in a `400`, duplicates, a missing query parameter, a request that must wait. It keeps tokens and IDs.
- **What it returns:** masked records, a plan journey (sign-in once per user, captures, status checks), and lists of what failed and what was not tried.
- **Safety:** reads always; sign-in with an account; other writes only on test or staging sites with permission; deletes and resets never; 60 requests at most. It is local-only, like Verify.
- **Proof:** from the practice spec and one account, the built journey runs on real k6 and creates real orders.
- **Next:** G2b (screens: Describe "Let PerfAgent try these endpoints", request inspector, Verify inspector) and G2c (AI help).

G2b exploration screens (2026-12-03):
- **Describe panel:** `components/describe/ExplorePanel.tsx` under the request list. It uses `describeRequests()` and `planFromExploration()` exported from `controller.js`; `doPlan(explored)` adds `explored_journey` and returns an error message or `''`.
- **Backend:** `PlanRequest.explored_journey` keeps the journey exactly (`drafted_by: exploration`, review sources `explored`).
- **Fix:** the explorer now uses `random.SystemRandom()`; a fixed seed repeated "unique" values across explorations.
- **Checks:** 8 new browser checks.
- **Next:** G2b-2 (Verify inspector, needs per-request k6 output) and G2c (AI help).

G3 main transactions (2026-12-03):
- **Engine:** `perfagent/transactions.py` with `POST /api/transactions`.
  - **Reads:** access logs (combined), JSON lines, the aggregate CSV and HAR. Only method, route, status and time are kept.
  - **Routes and noise:** paths are matched to API routes, or IDs become `{id}`. Health checks, static files, OPTIONS/HEAD, admin or helper paths and refresh are left out with reasons.
  - **Transactions:** routes are grouped (browse, search, buy, check an order, account, sign-up, other), and each journey is counted by its best anchor request.
  - **Busiest time:** the busiest minute and a sliding-window busiest hour.
  - **Journeys:** one per transaction from the explored journey, with prerequisite steps (a provider step brings its transaction's earlier steps).
  - **No traffic:** the mix is assumed and questions are asked.
- **Plan:** `PlanRequest.explored_journeys`, with the requests-per-second target split by weight (`_split_rate`).
- **Screen:** `components/describe/TransactionsPanel.tsx` inside the exploration results.
- **Tests:** `tests/test_transactions.py` (9, including a generated two-day log and a real k6 run of four weighted journeys) and 5 browser checks.
- **Known limits:** no session analysis yet; the rate is a whole number of at least one per journey.

G4 guided flow (2026-12-03):
- **Page:** `/guided` is `pages/GuidedPage.tsx` plus `guided.css`, lazy-loaded in `main.tsx`, outside the controller.
- **Chain:** import-endpoints → projects (find by target or create) → explore → transactions → plan (`explored_journeys` and `target_iteration_rate`, or stages, or a smoke run) → generate (with the data file) → run → poll → report.
- **G3 change:** the recommendation adds `peak_journeys_per_second`, and Describe's **Use these transactions** now sets the journey-start rate (`applyJourneyRate`).
- **Finding for R2:** the exact steady-state request count is too strict for multi-step journeys.
- **Checks:** 9 browser checks.

G5, first part (2026-12-03):
- **Landing page:** the health-check section `#health-check` in `LandingPage.tsx`, with a quiet hero link and **Start a guided test** going to `/guided`.
- **Guided answer:** **Download the report to share** uses `/api/runs/{id}/report/download`.
- **Second part (2026-12-03):**
  - **Client summary:** `analyzer/client_summary.py` with `GET /api/runs/{id}/summary`. It is one A4 page, answer first in plain words, with a policy that allows only its Print script by hash.
  - **Links:** from the guided answer and from the workspace report menu (`openClientSummary`).
  - **Offer:** `docs/business/health-check-offer.md`, with prices left for the owner.

All five Claude feature branches are integrated into `feat/observability`. The original React Review work is checkpointed at `3b5badf`. The temporary worktrees have been removed and their branch history is preserved.

**Describe** accepts a target and goal, request imports, request headers and query parameters, response expectations and workload presets. The collection importer carries observed evidence through to drafting. The ten-case offline rules evaluation scores 78%. The rules planner still struggles with dependent requests when the inputs omit evidence of their relationship.

**Review** provides the journey outline, step editor, data bindings, checks, captures, execution options and validation findings. A draft can show assumptions. Ask AI previews a proposal which the user can accept or reject. Changes to the underlying plan invalidate outstanding proposals.

**Verify** can explain k6 scripts and validation errors, and extract a draft to review. Static extraction covers recognizable k6 constructs and reports limitations. Generated k6 and CI frameworks support setup, timeouts, scoped pass rules, early abort and per-journey timings. k6 is the primary supported engine.

**External acceptance** still needs an approved target and connected test pipelines. Hosted identity, MFA and PostgreSQL tenant isolation require deployment verification. See [the planning roadmap](archive/planning-roadmap.md) and [integration walkthrough](guides/integrations.md).

UI rules and agents (2026-12-07, on `develop`, not pushed): `frontend/src/styles/ui-rules.css` (loaded last) applies the unslop skill and the owner's ten design and typography rules: 4px spacing, concentric radius (6/8/12/16), neutral three-layer shadows, dark surface elevation tokens, 60:30:10 colour with violet only on the trace and live numbers, three text levels, heading line height and tracking, visible focus, one motion curve, reduced motion. All app CSS was snapped to the 4px grid; violet washes and emoji are gone. The rules are written down in `docs/development/ui-rules.md`. `landing.css` was not touched (its violet blobs remain), and full dark mode is still to do. Claude Code now has three agents in `.claude/agents/` (scout/Haiku, fixer/Opus, planner/Fable) and a `CLAUDE.md` routing note. 431 browser checks, 84 frontend tests and 986 quick backend tests pass.

Dashboard and dark theme (2026-12-07, branch `feat/dashboard-and-dark-mode`, merged into `develop`, not pushed): the dashboard was rebuilt (release decision first, measurement strip, main column plus attention rail, requirement line on the trend, sentence-case verdicts, sensible number precision). About 510 hard-coded colours in app CSS became tokens (`--pa-surface-2/3`, `--pa-rule-soft`, `--pa-*-ring`, `--pa-action`); `frontend/src/styles/themes.css` holds the light extras and the dark palette; `workspace/theme.ts` applies System/Light/Dark (`perfagent:theme`) while the workspace is mounted; canvas charts take token names and redraw on `perfagent:theme`. Browser checks force the light theme (they had followed the Mac's dark appearance) and add three dark-theme checks; `PERFAGENT_DESIGN_SHOTS`/`PERFAGENT_DESIGN_ALL` save light and dark screenshots. Landing and sign-in stay light; the demo and guided pages were not reviewed in dark.

UI gaps and Describe usable (2026-12-08, branches `fix/ui-gaps` and `feat/describe-compose`, merged into `develop`, not pushed). The owner could not use Describe; a real session (practice shop on 8010, real AI, scratch SQLite) found D1-D11, recorded with the planner's phased plan in `docs/status/describe-usability.md`. Phase 1 is done:
- New test opens Describe directly in the current project. With no project it opens the project form and returns to Describe after saving; with several, it asks which project. The name is optional and is suggested from the journey (a clashing suggested name takes the next number).
- `POST /api/projects/{id}/describe/read` reads notes, an optional file and the project's site together. Without a file it looks for an API description on the project's own saved site only (`describe/discover.py`: at most 4 GETs to well-known paths, no redirects, no credentials, 5 s, 2 MiB, audited as `describe.discovered`). `describe/compose.py` leaves out unsafe operations with reasons, lets the AI choose catalogue numbers (no example values sent; word-match fallback), orders producers before consumers, and wires `${cart_id}`, body `*_id`, `Idempotency-Key: ${uuid}` and sign-in `${email}`/`${password}`. No `<…REDACTED>` values any more; a "Needs a test account" card builds a one-row data file. `/api/data` masks secret columns in sample rows.
- The page shows why each request was picked, a Left out list (Add only for safe ones), saves the unfinished test per project from the first keystroke (`perfagent:quick:new:<project>`), reads a chosen file at once, and no longer shows example JSON in empty bodies. `parse_openapi` records tags, header parameters, content types and `needs_auth`.
- Tour: Help works during a tour; the Run stop highlights the live numbers and fits on phones. Remaining emoji and arrows are gone.
Real-use result: the sale notes give sign-in, GET /products, POST /carts, POST /carts/${cart_id}/items, POST /orders, and Review captures token, cart_id and product_id. 442 browser checks, 91 frontend tests and 1035+ backend tests pass. Next: Phase 2 (try before Review, server-side quick state, reopen any plan), Phase 3 (one Describe page; remove the mode tabs and the hidden name form), landing page unslop, dark review of demo and guided pages, the react-hooks lint warnings. Open owner questions are at the end of the status page.

Manual form and modes (2026-12-08, `feat/describe-manual`): the owner keeps all three Describe modes (Quick start *Recommended*, Manual, Conversation *Beta*). Manual is now one always-open form (`#describeAdvanced` stays a `<details>` so controller IDs are unchanged) with `#manualTestName` and one **Review test plan** (`#planBtn`); the one-request CSV form moved to a collapsed `#describeSingle`. `EndpointSpec.path` turns `{param}` into `${param}` (`planner/spec.py: path_params_as_values`). Planned peak suggests 50 req/s in Manual. Server log lines all carry timestamps (uvicorn loggers propagate to the structlog formatter). 444 browser checks, 91 frontend tests and 1040 backend tests pass.

Describe and Review redesign (2026-12-08, merged to develop): P1 Quick start rail, P2 Manual side by side, P3 Review summary (sentence, checklist with fixes, Summary | Full plan, Ask bar), P4 full plan (issues as quiet rows, one Must pass table with what each rule proves, step jump links, Journey tools) and P5 re-draft in place are done. Describe's "will be measured" now uses the planner's linking rules. Details and progress: `docs/status/describe-review-redesign.md`.

UI audit fixes and Git rework (2026-12-08, branch `feat/ui-audit-fixes`):
- **Audit fixes:** gradient washes removed; Compare runs no longer shows the dashboard behind it; Activity actions are neutral; Verify notes, focus rings, the phone header and status bar, the guided pickers and the Pipeline run card were cleaned up.
- **Projects:** `GET /api/projects` returns `last_run` (verdict and time) per project. Cards show the target host, tests, environment and last run, with a 3px pass/fail rule. The duplicate page heading is gone; Create and Import sit beside the search.
- **Saved Git push access:** this was reviewed by planner and built by fixer.
  - Routes: `GET/PUT/DELETE /api/projects/{id}/git-push` in `api/git_push_access.py`. These are local-only, return `no-store`, and are kept out of `_PROJECT_ROUTES`. The token is Fernet-sealed under `git_push` and is in the `RESERVED_KEYS` of `api/projects.py`. Changing the project repo drops it.
  - `export_git` picks the credential in this order: the one-time token, then saved access for the same repo, then a push-verified token-method GitHub connection. It never silently uses access saved for another repo; that gives a 409.
  - `commit_message` is checked: at most 2000 characters, no control characters.
  - A refused saved token gives a 409 (`GitAuthError`) and is not deleted.
  - Postponed: pushing with the GitHub App token, and managed mode, which first needs per-organization keys.
- **Frontend:**
  - Project settings has a **Git push access** card (`components/ProjectPushAccess.tsx`).
  - The Git form at the bottom of Verify is gone. **Save to Git** now sits in Verify's header and opens `#gitDialog`. The dialog shows:
    - the destination, read only, with **Change destination** to edit it;
    - how it will push;
    - a token field only when one is needed;
    - an editable commit message;
    - pipelines and test data under one disclosure.
  - Jenkins remains in a **Run in Jenkins** disclosure.
  - Element IDs are unchanged.
- **Tests:** compact project header (Create test primary; Dashboard and Project settings as quiet links); each row has Verify script, History, Report and **Save to Git** on one line (`data-git-test` opens the test with the dialog); the Git panel says whether pushes need a token and keeps the folder layout behind a disclosure.
- **Integrations:** the project picker is a slim "Connections for" row once a project is chosen; GitHub Actions is one surface (no card in a card, no green rule); the Git repository panel shows push access; dark-theme radios and checkboxes use `color-scheme: dark`.
- **Project settings:** a `spa.css` rule hid everything except the form and presets, so the Delete project card (and the new push-access card) never showed; both are now allowed. Reusable settings are full-width rows: saved items listed on the left, the add form on the right; saved messages name the item.
- **Kept on Verify on purpose:** Run in Jenkins, because it triggers a build for the open test's script.
- **Checks:** 473 browser checks pass; the full backend suite passes.

Describe tested by real use (2026-12-09), on a scratch server against the practice shop. Notes: "customers log in, browse and search products, add items to the cart and place an order. we expect about 50 people at the same time during a sale, pages should load under 1 second".
- **Fixed:**
  - `readNotes` took "under 1 second" as the duration, so Review failed with a 422. It now ignores response-time phrases, and reads people, customers, visitors and shoppers as users.
  - Describe adds a to-do for rate tests shorter than 5 s, and the server error names Traffic.
  - When notes give people but no rate, the rate is marked as assumed (`rateAssumed`, kept in the draft).
  - `/api/explore` accepts `data_file_id`: with no typed account it signs in with the file's first row, and the journey uses `${column}`. This fixes Try after a reload.
  - Describe keeps Try's journey (`tried`, keyed on the steps) and sends it as `explored_journey`, named after the test. Any edit to the requests drops it.
  - The suggested-name flag survives a reload.
  - `header_before_capture` is no longer raised for the login step itself (server and page).
  - The explorer's journey is now named "Main journey".
  - A saved new project opens `/projects/<id>/tests`.
- **Done since (2026-12-09, `feat/describe-try-run`):** Try them on my site opens in its own panel (`.ds-try`, ExplorePanel `bare`), not inside the six-row request editor; "Change requests" opens the editor when needed.

Readiness checklist and Review hint (2026-12-09, `feat/sample-and-readiness`; planned by planner).
- `GET /api/scripts/{id}/readiness` adds a stable `key` per check (`engine`, `target`, `data`, `version`, hosted `admission` and `limits`), `journeys: [{key, name, tried}]` (`tried` from `review_sources` source `explored`) and `smoke` (latest smoke `RunResultRow` of the plan with the same `workload_version`, or null).
- `frontend/src/workspace/readinessChecklist.ts`: pure `checklistState` and `launchNote` (vitest). Hosted mode (an `admission`/`limits` key) makes journeys and smoke not required ("Checked by your pipeline run").
- Verify markup: six `li.verify-check[data-item][data-state]` rows, `#checkAllBtn`, `#verifyReadyPill`, `#verifyLaunchNote`. Old ids kept (`validateBtn`, `preflightBtn`, `readinessResult` now hidden, `validateResult`, `preflightResult`, `verifySmokeResult`, `verifyLocalHeading`, `verifyTrafficHeading`). The Check readiness button is gone; readiness still runs on arrival and in Check everything.
- controller.js: `verifyChecks` per script, `renderReadinessChecklist()` (exported) after readiness, validate, preflight, smoke and every execution refresh; `checkEverything()` (exported) runs readiness → validate → preflight (local, syntax passed), never `/run`. Icons use `data-state`, not `:has(.note…)`.
- Review: `short_rate_hold` warning when a rate test holds for less than three journeys (pauses between steps), with a suggested length.
- Hosted invitations: one waiting invitation per address and none for members (fixer).
- Verified on the scratch server: after a reload every row was Ready from saved results, and Check everything re-ran readiness, syntax and Verify test.
- **Checks:** 480 browser checks, 110 frontend tests and 1096 backend tests pass.
- Next on this branch: the sample project (done, below).

Sample project (2026-12-09, `feat/sample-and-readiness`; backend and fixtures by fixer).
- `api/sample_routes.py`: `POST /api/sample-project` → `{project_id, plan_id, latest_run_id, created}` (once per organization, same name lock as project creation, audit `sample.added`); `GET /api/sample-project` → `{exists, ...}`; `GET /api/sample-project/practice-shop` → `{running, url, command}` (checks only the fixed `127.0.0.1:8010/health`) or `{running:false, hosted:true}`.
- `sample_project/`: `plan.json`, `practice-users.csv` and four recorded reports (`runs/smoke.json`, `1.3`, `1.4`, `1.5`), re-recorded with `scripts/record_sample_runs.py` (refuses a database outside a temp folder, no AI). The seeder freezes the script itself and writes its `workload_version` into every report, gives every row a new id, marks runs `execution.sample`, and backdates them.
- Projects carry `is_sample` (`sample` is a reserved settings key). Delete removes the sample's own data file. Sample plans (`source_key` `sample:`) are left out of monthly runs, monthly requests, admin totals and the usage page's project and test counts.
- Frontend: `components/HomeSampleOffer.tsx` (Home, empty workspace, *Not now* in localStorage `perfagent:sample-offer`); `controller.js` `sampleOfferMarkup()` on empty Projects, `addSampleProject()`, the *Sample* card badge, `renderSampleBanner()` (`#reportSampleBanner`, `#reportSampleRunYourself`).
- Hosted mode: refused like `POST /api/projects` (403), and a hosted sample could not re-run (its target is localhost). The offer is not shown in hosted workspaces (`perfagent-access-mode` meta is `managed`).
- `feat/sample-for-everyone`: Projects shows `#projectsSampleNote` (with `#projectsAddSample`) under the cards when there are projects but no sample (not hosted, not demo), so existing workspaces can add it too. 487 browser checks pass.
- Follow-ups (`feat/sample-followups`): the usage page's project and test counts leave the sample out too; release budget values show at most two decimals ("-1.37 %"; the API keeps the exact value).
- Verified on a scratch server: add (twice → one project), report with banner, dashboard Ready against 1.4, Run it yourself opens Verify with syntax and smoke already Ready.
- **Checks:** 485 browser checks, 110 frontend tests and 1107 backend tests pass.

Git push with this computer's sign-in (2026-12-09, `feat/git-machine-signin`; backend by fixer).
- `PUT /api/projects/{id}/git-push` accepts `{"method": "machine"}` (local mode only): dry-run push with no token and the machine's credential helper or SSH key; stored as `git_push = {method: "machine", repo_url, host, checked_at, push_checked}` with no credential. Status adds `via: "machine"` and `method`.
- `export_git` order: one-time token → saved token or machine access (same repo) → GitHub connection. Machine access is ignored outside local mode.
- `GitTarget.use_machine_credentials` (default False): without it and without a token, `credential.helper` is cleared (URL-scoped helpers too) and SSH URLs are refused. Export and the git import routes opt in only in local mode. `stdin=DEVNULL` on every git call; `GIT_SSH_COMMAND=ssh -o BatchMode=yes` unless `GIT_SSH_COMMAND`/`GIT_SSH` or a global `core.sshCommand` is set; checks time out at 60 s.
- Frontend: `ProjectPushAccess` offers the two methods with per-host token help (`gitHost`, `TOKEN_HELP`) and a "Why does pushing need a sign-in?" note; the Save to Git dialog and the Tests Git panel name the machine method.
- Verified by real use: the scratch project pointed at the owner's GitHub repo passed **Check and use** with this Mac's sign-in, and the Save to Git dialog hid the token field.
- **Checks:** 476 browser checks, 104 frontend tests and 1093 backend tests pass.

Past Review by real use (2026-12-09, same branch). Same test: Ask PerfAgent to lower the load → Approve → Verify (readiness, Verify test, smoke) → a 30 s run at 5 req/s on the practice shop → Report.
- **Fixed:**
  - Clicking a value in the Review sentence ("50 requests/s", "5 min", the target) now opens that section's editor as well as scrolling to it.
  - Ask PerfAgent failed (502) on "Run at 5 requests per second for 30 seconds": the AI's load shapes failed validation three times. `planner/refine.load_change` now makes plain load changes in code (rate, users, length; no AI call, works without AI set up). Anything else in the instruction still goes to the AI. A rate test under 5 s is refused with a plain message.
  - The change list showed raw dicts for executor settings. `planner/diff.py` now says "Load: length changed from 5 min to 30 s" and "Load: shape changed from ramp to 50/s over 60 s, hold … to …".
  - The Review sentence stayed on the old load after Accept changes (memo on a plan edited in place). It is no longer memoised.
  - The smoke test stopped at 10 s with `gracefulStop: 0`, so a 6-step journey with think time never reached checkout (5 requests, no POST /orders). Smoke now lets the journey finish (steps × (5 s + max think time), 10–120 s).
  - The Start dialog put "Connect an external runner" first, and it had keyboard focus. Start locally is now first and focused; the runner link is a hint under the buttons.
  - The Report said "1 of 3 requirements not met" (Sustains 5 req/s: 3.94) while the traffic panel and the k6 threshold called it met within the in-flight allowance. The traffic requirement now uses the same allowance (`delivery.target_met`) and says so in its limit.
- **Observed, not changed:** a 30 s test with ~12 s journeys only meets the rate within the allowance (7 of 18 hold seconds). Short rate tests with long journeys are inherently uneven; a pre-run hint could suggest a longer test.
- **Checks:** 474 browser checks, 102 frontend tests and 1082 backend tests pass.

Describe phase 2 (2026-12-08, `feat/describe-try`): **Try them on my site** in Quick start starts with the test account from the account card, the project's kind of site (`siteKindFor` on the project environment) and writes allowed when the journey creates data; requests that worked are marked *Confirmed* (`confirmedSteps`). Quick start state is saved with the test (`PUT /api/projects/{id}/drafts/quick?plan_id=`, key `quick:<plan_id>`) as well as in the browser; a saved test reopens on Quick start from that copy, or rebuilt from its plan by `stateFromPlan` (tests with GraphQL, uploads or no purpose open on Manual). Back from Review returns to the form the tester used. Known gap: re-drafting a reopened test with the same name gets a 409 because `/api/plan` always creates a new test (Manual has the same gap). 450 browser checks, 96 frontend tests and 1040 backend tests pass.

## Product intent and users

PerfAgent helps someone who has never written k6 describe an HTTP workload, inspect what will be sent, run it on an authorized target, and explain the result to a release stakeholder. Engineers can also bring existing scripts, datasets, repositories and CI. Keep it standalone, usable through its UI, and generic across domains. QuickPizza, commerce and checkout are only examples.

Three questions stay separate and labeled: **Where will k6 run?** (local backend, GitHub Actions or Azure Pipelines), **What receives traffic?** (the test’s target and environment), and **Can this release proceed?** (release budgets against an approved baseline).

Main path: **Describe → Review plan → Verify → Run → Report**.

## Where we are

### Team briefing and cleanup audit (2026-11-29)

- `docs/briefing/PerfAgent-Briefing.html` and `.pdf` are the team pitch: features, screens, code map, status and next steps. Rebuild them with `docs/briefing/source/build.py`.
- `docs/status/cleanup-audit.md` lists the 26 cleanup items. Items 1–7 were applied on 2026-11-30: `requirements.txt` regenerated from `uv.lock` (verified with a clean pip install), the two pasted patch files and 15 unreferenced screenshots removed, 11 merged or duplicate local branches deleted, local caches cleared, and `.gitignore` extended. A second pass the same day did items 9–13, 15–19, 21, 22, 25 and 26, one commit per group: stale briefs and root notes moved to `docs/archive/`, historical patches removed (still in git history), the feature tracker made the single status source with a short `roadmap.md`, `PROJECT_WORKFLOW.md` and `README-observability.md` moved into `docs/`, example scripts fixed, the unused Locust extra removed, `verify_guardrails.py` moved to `scripts/`, batch-named tests renamed, and a `k6` pytest marker added (`pytest -m "not k6"` for a 45-second local run). Kept on purpose: the `/legacy` workspace (item 8). Still open: remote branch deletion (14, needs approval), the CSS merge (20, needs screenshot comparison), Postgres and `ruff` in CI (23, 24).

### Design system and hands-on testing (2026-11-28)

- `frontend/src/styles/theme.css` is loaded last. It defines semantic tokens (brand violet = next action, ok green, danger red, warn amber, info blue) and remaps legacy `--teal` names; status classes use the semantic tokens.
- `docs/getting-started/testing-guide.md` walks through every scenario against the extended sample target. That target now has `/search` (slow above 15/s), `/limited` (429 above 8/s), `/orders` (missing ID every 10th), `/flash-sale`, `/health`, and login with `/account`. DummyJSON is used for one-user checks only.
- `tests/test_real_k6_acceptance.py` runs peak, breaking point and rate limit on real k6 when it is installed.
- A real run found that capacity skipped step-scoped p95 rules. It now judges rules scoped to the only request, and lists the other scoped rules as not judged per stage.

### Earlier batch (committed as `4230cfd`)

| Area | What now works |
| --- | --- |
| **Test purpose** | `LoadModel.test_intent` (release, peak, breaking_point, spike, endurance, rate_limit or smoke). The Describe picker (`frontend/src/workspace/testIntents.ts`, mirrored by `planner/intents.py`; a test keeps the two in sync) sets the workload and requirement templates. Review and Verify show the question; run metadata stores it. |
| **Capacity by stage (#41)** | `analyzer/capacity.py` judges each planned stage (`planned_stages` in run metadata) from windowed samples against the whole-test p95 and error-rate rules. It gives an answer tailored to the intent and counts HTTP 429 separately. Samples now carry running totals and a latency window, locally and in CI. |
| **Requirement-led report** | When a plan has requirements, the headline leads with them (“1 of 2 requirements not met”, “All N requirements met”). The question and the capacity answer sit in the hero. A requirement scorecard follows the KPI band on the web, and the requirements come first in the HTML export. |

### Previous batch (committed as `b4f6a8f`)

| Area | What now works |
| --- | --- |
| **Earlier uncommitted batch** | Seasonal ramped rate target, independent journey rates, sustained-traffic windows, failure examples with log links, threshold-results heading, percentage check rates, and a first approved-requirements table. Tracker rows 29–33. |
| **Requirement-to-result coverage (#34)** | Describe takes one requirement per line (`PlanRequest.success_criteria`) and stores it on `LoadModel.success_criteria` as `{text, links}`. `src/perfagent/planner/criteria.py` links each statement to a check (`check:<step>:<label>`), pass rule (`threshold:<metric>:<test\|step\|journey>:<name>`) or `traffic`. It adds a check or rule only for exact statements, and it tightens a planner default but never a rule the tester supplied. Review (`ApprovalSummary.tsx`) shows coverage, link and unlink controls, and an Add requirement action backed by `POST /api/plan-criteria/suggest`, which links only and never edits. Findings: `criterion_uncovered`, `criterion_link_missing`. Renaming a step rewrites its links and step-scoped rules. Local runs and the CI collector record `checks_by_scope`. `analyzer/requirements.py` gives each requirement and statement an outcome in Report and HTML ("Release requirements"). The check label is now `Assertion.label`, shared with the k6 generator. |
| **Artifact-only import (#36)** | `POST /api/projects/{id}/imported-results` creates a report-only test with `artifact_only: true`; generating a script from it returns 409. Test Library → **Import k6 result**. |
| **Migration fidelity (#38)** | `extract_plan_report` in `importers/k6_script.py` records preserved / changed / unsupported rows as the extractor converts or skips each construct. Both extract-plan endpoints return `fidelity` and `fidelity_summary`. Verify renders the table (`frontend/src/workspace/migrationFidelity.ts`). The extractor now also keeps regex and findBetween captures, `abortOnFail` and `gracefulStop`. |

### Done in an earlier session (since commit `820bb56`)

| Area | What now works |
| --- | --- |
| **CI runs** | GitHub Actions and Azure Pipelines runs are tracked on the server, survive closed tabs and restarts, retry transient provider errors for about 10 minutes, and import exactly one report. GitHub runs can be pinned to the reviewed commit (needs a re-exported workflow). Azure launch suggests branches and agent pools. Azure URLs match regardless of organization casing or legacy `visualstudio.com` hosts. Opt-in live runner telemetry. |
| **Runs and Run page** | **Results → Runs** lists local runs, imported CI results and pipeline runs, with In progress / Needs attention filters. A pipeline Run page shows a five-step progress bar, a next-step sentence, and where it ran, what received traffic and which script. |
| **Release decision** | Report and library lead with **Ready / Blocked / Needs evidence**; the k6 result is secondary. The report explains how the decision is made, opens “Make this run the baseline” when a test has none, and says why a run cannot be a baseline. Verify states which baseline and budgets the next run is judged against. Dashboard has **Release decision by test**. Baselines are per test and environment. |
| **UI redesign** | Page header names test, project and target; slim stepper. Verify is a checklist (syntax and readiness run automatically, no traffic) plus one launch card with **Runs on**. Live run has a progress bar and four primary numbers. Review sections each have one Edit/Done button. Home opens with your work queue. Dashboard view tabs. Report downloads in one menu. |
| **Plan review (phase A1/A2)** | Server-side review findings (`src/perfagent/planner/review.py`): values with no source (would be sent empty), captures used too early, header tokens before login, missing checks, duplicate step names, no think time, unused captures, missing or loose pass rules. Shown live in Review as Must fix / Check / Suggestion; errors block approval in the UI and API. Without an AI key, drafting builds a plan from the supplied requests instead of failing. |
| **Fixes** | Postgres schema drift for `external_runs` (migration `0012`); Run page polling forever; stuck GitHub dispatches; schedules blocked by one bad entry; Azure failure counter; raw-JSON mode hiding Review for later plans; `pyyaml` declared. |

Migrations added: `0012_external_run_telemetry`, `0013_external_run_timestamps`. Both run automatically on startup.

### Remaining acceptance work

Verify GitHub and Azure dispatch, a threshold-failing report import and retry against authorized live pipelines. Run the AI-backed planner evaluation separately to compare its results with the offline rules benchmark. Exercise hosted identity, MFA and tenant isolation on the deployment.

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

[Planning roadmap](archive/planning-roadmap.md) · [UI field guide](guides/ui-field-guide.md) · [Integrations](guides/integrations.md) · [Architecture](reference/architecture.md) · [Feature tracker](status/feature-tracker.md) · [Screenshots](guides/screenshots.md) · [Plan review checks](../src/perfagent/planner/review.py) · [Planner](../src/perfagent/planner/planner.py) · [Review UI controller](../frontend/src/workspace/controller.js) · [External runs](../src/perfagent/api/external_runs.py) · [Release policies](../src/perfagent/api/release_policies.py)

## Integration on 3 December 2026

The worktrees for R5, R2b, and R2a were integrated into local `develop` in that order. The worktree branches are retained for reference. Final verification passed 959 backend tests, including real k6 against local fixtures, 66 frontend tests, and 371 Chrome checks. Four PostgreSQL checks skipped by the default run passed separately on a temporary PostgreSQL instance. The production SPA build passed.

### R2a advanced steps

Review supports bounded polling, fixed repeats, random selection from a response list, and an OAuth2 client-credentials helper. Local Verify and Run pass the secret at runtime and generated scripts use an environment variable. Managed broker execution still requires worker-side secret delivery. Paced workloads use an explicit in-flight request allowance at the steady-stage boundary. See [R2a advanced steps](archive/finished-plans/r2a-steps.md).

### R2b request bodies and imports

Describe imports cURL and JMeter. Review supports multipart uploads, raw text, and XML with a traffic-free request preview. The practice-shop acceptance test checks both a receipt upload and an XML shipping quote. See [R2b request coverage](archive/finished-plans/r2b-bodies-import.md).

### R5 run charts

The Run and Report screens show interval latency, users, throughput, errors, bandwidth, latency distribution, endpoint trends, and check pass rates when those measurements exist. The HTML report includes the same evidence where available. The headless harness uses focus emulation for keyboard checks. The latency histogram keeps fractional single-sample runs reportable even when a floating-point boundary rounds above the measured value. See [R5 chart coverage](archive/finished-plans/r5-charts.md).

**Earlier handoff checkpoints:**
- `develop` pushed to `f5cd915`.
- Local commit `f5c8993` adds the `guided-connect` screenshot to `ui_smoke.cjs`.
- The screens guide is a private claude.ai artifact (https://claude.ai/artifact/Rvf8epPRD1S7yqeZazrZ5A), built from `PERFAGENT_SCREENSHOT_DIR` captures.

### OpenAPI response shape checks

The OpenAPI importer can create a k6 check for JSON types, required object properties and array items on a single documented success response. The Review step editor shows the imported shape with a remove action. Unsupported schema constraints are listed in the import notice. The real-k6 practice shop test proves a type change fails the check even when the endpoint returns HTTP 200.

Docs refresh (2026-12-09, `docs/refresh`): a stale-content audit of every guide (scripted link and anchor check, then fixes): current labels throughout; single explanations for Verify (ui-field-guide), Describe modes (workflow) and Git credentials (integrations), linked elsewhere; sample project in testing-guide, local-setup, README. `docs/reference/architecture.md` has Mermaid diagrams (system, end-to-end sequence, organizations, Verify, Git push) and module rows for `frontend/`, tenancy, organizations, push access, sample project, practice shop. `docs/guides/screenshots.md` is a step-by-step gallery; screenshots come from `PERFAGENT_SCREENSHOT_DIR=docs/screenshots` browser runs (new captures: verify-checklist, project-push-access, describe-try-on-site, home-sample-offer, projects-sample-offer, projects-sample-line) plus `sample-report.png`/`sample-dashboard.png` from a real scratch run. Diagrams were checked by reading, not rendered locally.

Docs organized (2026-12-09, `docs/organize`): `docs/overview.md` (PerfAgent at a glance) and `docs/diagrams/README.md` (all nine Mermaid diagrams, moved out of `reference/architecture.md` and the screenshot gallery, plus new ones: AI proposes / code decides, running in CI). Screenshots stay in `docs/screenshots/`; the gallery is images only. Finished plans (G1-G4, R2a, R2b, R5, Describe and Review redesign plans) moved to `docs/archive/finished-plans/`, the 29 November briefing to `docs/archive/briefing-2026-11/`; every Markdown link was rewritten to the new paths, and code comments that named those files were updated. `script-history.png` removed (no capture produces it). The guided-tour screenshots still show the old tour text until the owner regenerates them with `PERFAGENT_SCREENSHOT_DIR=docs/screenshots`.

Working rule from 2026-12-09: the owner runs all servers, builds and tests in their own terminals. Do not start anything unless they say "run"; give the exact commands instead.

## Batch of 9 December 2026 (Claude Code, pushed to origin develop)

Merged into `develop` with `--no-ff`, one feature branch each: AI-3 Describe accuracy set, R4 results from JMeter/Gatling/Locust, FEAT-1 Ask about this run, FEAT-3 Verify request inspector, FEAT-4 rules from history, SCR-7 search, SCR-8 first-run checklist, AI-4 report narrative set, CLEAN (bugs 77-79, lint), SCR-4 release timeline, AI-6 AI quality (`/api/ai-quality`, `evaluation/history.py`), SCR-3 requirements library (`analyzer/rule_library.py`, `GET /api/sla/usage`; Review's Apply became *Add to rules* and merges by scope), SCR-2 test data manager (`api/test_data.py`), SCR-5 capacity planner (`analyzer/capacity_planner.py`, `GET /api/plans/{id}/capacity`), purpose in Conversation (`test_intent` on build), HAR fidelity. Details in the CHANGELOG.

Checks run: backend suite 1140 passed (`-m "not k6"`), vitest 126 passed, tsc, eslint and the SPA build clean. **Not run:** the Chrome suite (`node tests/ui_smoke.cjs`) and real-k6 tests; the owner runs those.

Waiting on the owner: the secret store / environments / HMAC design in [development/secret-store-plan.md](development/secret-store-plan.md) has seven questions. Later the same day: imported results into plans (`importers/result_plan.py`, `POST /api/plans/{id}/plan-from-result`, *Make a plan* in the Test Library) and tag-scoped pass rules (`Step.tags`, `Threshold.tag`, `tag_key`, `per_tag` in the aggregator, `_tag_value` in the verdict; `k6 inspect` accepts the generated thresholds). Still open and needing nothing: R3 browser tests and the CSS merge from CLEAN.

CI follow-up (9 December): the Chrome suite and the GitHub Actions frontend job failed because the Dashboard capacity panel crashed on the smoke suite's fallback reply for `/api/plans/<id>/capacity`. Fixed in `5dae090` (reply validated, route mocked, workloads and data-file lists guarded); backend 1147 passed, vitest 126 passed. The owner reruns the Chrome suite and checks the new Actions run.

## Page speed, R3 v1 (10 December 2026, Claude Code, local)

Plan from `planner`, built in `feat/browser-page-speed`. `LoadModel.browser` (`BrowserPlan`: 1-5 `BrowserPage` name/path/wait_for, `vus_per_page` 1-2) and `Threshold.page` with `PAGE_METRICS` (`lcp_p75_ms`, `lcp_p95_ms`, `fcp_p75_ms`, `ttfb_p75_ms`, `cls_p75`, `page_error_rate`); both omitted when unset, so old plans and requirement IDs are unchanged. `k6_renderer` adds one `k6/browser` scenario per page (`pa_page_<i>`, scenario tag `pa_page:<page_key>`), `page.route` blocking of other origins, `page_visit_failed`, `summaryTrendStats` with p(75), and `metric{pa_page:x}` thresholds. `runner/browser_binary.find_browser()` (PERFAGENT_BROWSER_PATH, K6_BROWSER_EXECUTABLE_PATH, PERFAGENT_EDGE_PATH, usual paths); `start_run` refuses pages without a browser, k6 runs in its own process group so Chrome stops with it. Aggregator keeps `pa_page` points out of API numbers and builds `per_page`; both verdicts judge page rules; readiness, preflight (pages must return HTML), managed admission (refused), org VU limits, smoke runs (pages dropped), diff, requirements, rule library and capacity know the page scope. UI: Review *Page speed* section (`renderPages` in the controller), Report *Page speed* table, approval summary scope. Tests: `tests/test_browser_pages.py` (19, one runs `k6 inspect`), practice shop pages, two smoke checks. **Not yet done:** a real browser run against the practice shop (`/shop`) to confirm k6 2.4's browser metric tags; clicks, sign-in, INP, compare table for pages.

## WebSocket steps, ENG-3 part 1 (10 December 2026, Claude Code, local)

Plan from `planner`, built in `feat/websocket-steps`. `Step.kind` ("http" | "websocket") and `Step.ws` (`WebSocketStep`: up to 10 `WsMessage`, `send_interval_ms`, optional `WsExpect` contains/json_field, `reply_timeout_seconds`, `hold_seconds`); omitted when default, so stored plans and requirement IDs are unchanged. A WebSocket step is a GET with only a path, headers and tags; `planned_requests` is 0. `WS_METRICS` (`ws_connect_p95_ms`, `ws_connect_p99_ms`, `ws_reply_p95_ms`, `ws_session_error_rate`) are whole-test or step-scoped to a WebSocket step; HTTP rules may not name one. Plans with a request-rate target refuse WebSocket steps. `k6_renderer.websocket_step_js` uses `k6/ws` (blocking `connect`, so journeys stay synchronous), tags `name` + `pa_ws`, checks "connected" and the reply, adds `ws_reply_time`, `ws_session_failed` and `errors`, and counts the hold as think time. `PERFAGENT_WS_HOLD_MAX_MS=1000` caps holds in Verify and smoke (`k6_process_environment(short_sessions=True)`). Aggregator: `per_websocket`, error-rate denominator = HTTP requests + sessions. Verdict (`_ws_value`, summary labels), HTML table, rule labels, review findings (message values checked; no "no checks" note), preflight handshake (lazy `websockets` import, already in the lock through langgraph-sdk/langsmith), managed admission refusal, other engines refuse. Practice shop `/ws/prices`. UI: step kind select + `StepWebSocket.tsx` (messages, reply, hold, step limits), Report table, `WS` badge. Tests: `tests/test_websocket_steps.py` (24, includes an in-process uvicorn handshake and `k6 inspect`), vitest `stepWebSocket.test.ts`, one smoke check. **Not yet done:** a real k6 run against `/ws/prices`; captures from messages, HAR WebSocket import, binary frames, request-rate plans, hosted runs.

## Fixes after real runs (10 December 2026, Claude Code, pushed to develop)

The owner's real runs found: Verify replayed the Chrome page scenarios as journeys (now skipped by the Verify wrapper); page visits closed before the first paint, so LCP and FCP had no samples and k6 passed the rules at 0 (now `perfagentAwaitPaint` waits for the paint, `summaryTrendStats` adds `count`, and `verdict._no_samples` marks empty metrics unjudged); Verify check lines reused the readiness grid class (now `verify-result-check`) and WebSocket sessions had no row (now `ws_session_failed`/`grpc_failed` points become rows with their checks under them); Review printed rate limits in ms. Second real run: LCP p75 44/48 ms, WebSocket 15 sessions, 0 failed, all 7 rules passed. Pushed as `331ccfe`.

## gRPC steps, ENG-3 part 2 (10 December 2026, Claude Code, local)

Plan from `planner`, built in `feat/grpc-steps`. `Step.kind` gains "grpc" and `Step.grpc` (`GrpcStep`: `message` dict, `metadata` lowercase str→str, `port`, `timeout_seconds` 1-60, `expect_status` from `GRPC_STATUSES`, optional `WsExpect` json_field); omitted when default. The method is `Step.path` (`/pkg.Service/Method`); a gRPC step has no HTTP fields or headers. `Step.is_http` replaces "not websocket" checks. `GRPC_METRICS` (`grpc_p95_ms`, `grpc_p99_ms`, `grpc_error_rate`) are whole-test or step-scoped; `_validate_protocol_steps` is shared with WebSocket (unique names, no request-rate target, rule scopes). Renderer: `GRPC_DECLS` (`k6/net/grpc`, `grpc_failed` Rate, `GRPC_TLS` from the target scheme, `perfagentGrpcAddress(port)`, `perfagentGrpcMatch`), one `grpc.Client` per step made in the init context and connected on first use with `reflect: true`, `invoke` with `name`/`pa_grpc` tags, status and reply checks, `errors` add; `GRPC_METRIC_MAP` thresholds on `grpc_req_duration{name:step}` and `grpc_failed`. Aggregator `per_grpc`, error denominator = HTTP requests + WebSocket sessions + gRPC calls; verdict `_grpc_value` and summary labels; HTML and SPA *gRPC calls* table; rule labels; review note `grpc_reflection`; preflight `_grpc_port_probe` (TCP connect only); Verify rows; admission and other engines refuse; planner keeps gRPC rules. Practice service `practice_api/grpc_prices.py` (descriptor built in code, reflection on, `MISSING` → NOT_FOUND), started with `--grpc-port 8011`; needs the optional `grpc` dependency group (`grpcio`, `grpcio-reflection`; not in requirements.txt or the default sync). UI: kind select option, `StepGrpc.tsx`, `setStepKind`/`parseObject` in `reviewModel.ts`, `gRPC` badges, controller rule scopes and report table. Tests: `tests/test_grpc_steps.py` (26, includes the practice service in-process and `k6 inspect`), vitest `stepGrpc.test.ts`, one smoke check. Real run 10 December against the practice service: Verify passed, load run 13 calls, 0 failed, p95 1.5 ms (after two fixes: the practice service now lists only Prices in reflection, and Verify shows k6's error for failed WebSocket and gRPC steps). **Not yet done:** streaming, .proto upload, reply captures, request-rate plans, hosted runs. CLAUDE.md's ports line does not list 8011 (left for the owner).

## Feature guide, tour text and tracker fixes (10 December 2026, Claude Code, local)

`docs/guides/every-feature-explained.md` explains all 118 features (what, why, where on screen, where in code) with Mermaid diagrams, a code map and a tracker-corrections table; linked from `docs/README.md`. A standalone HTML copy (search and status filters) is a private claude.ai artifact for the owner, not in the repo. Tour (`GuidedTour.tsx`): the Describe stop now names Quick start, Manual form and the imports; the Report stop says the first line gives the answer. Excel Features sheet corrected: 81, 89, 99, 101 and 102 are now Partly; notes on 62 and 77 (backup `PerfAgent-features-and-status-backup-2026-12-10c.xlsx`). Baselines are per test and environment (`release_policies` keyed by `plan_id`, `environment`), and a candidate is only compared when target, tool, mode and workload version match; per-request p95 changes are listed inside that comparison. There is no project-wide release decision across tests and no per-request budget yet.

## Release 0.5.0, request budgets and release coverage (10 December 2026, Claude Code, local)

Version 0.5.0 (pyproject, `__init__`, uv.lock, CHANGELOG) is committed and merged into `develop`; CI was green on 1b02341 and the owner's Chrome smoke run passed. The `master` merge, tag `v0.5.0` and push are for the owner to run. Then `feat/release-coverage-and-request-budgets`: `ReleaseBudgets` gains `max_request_p95_regression_percent` (every request without its own limit; one rule for the worst change) and `request_p95_regression_percent` (name → %, up to 100; one rule each); `request_p95()` reads `snapshot.per_endpoint`; approval refuses request budgets without a workload identity or for a request with no measured p95. `build_timeline` adds `missing` (tests with a release policy for that environment approved before the release's latest run and no run in the release) and counts each as needs_evidence in the decision. UI: report budget form has the per-request field and a *Limits for single requests* list built from the run's requests (`renderRequestBudgetFields`, inputs with `data-request`); `budgetSummary` moved to `components/releaseBudgets.ts`; timeline shows *Not run for this release* with links. `schema.d.ts` regenerated (it was stale, hence the large diff). Tests: `tests/test_release_request_budgets.py`, a vitest, one smoke check.

## CI release gate in the GitHub workflow (10 December 2026, Claude Code, local)

The generated GitHub workflow (`gitexport/templates.py`, `RELEASE_GATE_SCRIPT`) ends with *PerfAgent release gate*, run when `vars.PERFAGENT_RESULTS_URL` is set, `TEST != all` and the tier is load. Standard-library Python posts the summary, `<test>-workload.json`, release and run URL as multipart to the publisher with `Bearer secrets.PERFAGENT_RESULTS_TOKEN`; exits 1 on Blocked, 1 on not-Ready with `PERFAGENT_GATE_STRICT=true`, 1 on HTTP errors, 0 otherwise; writes the decision to `GITHUB_STEP_SUMMARY`. `publish_ci_result` accepts `workload` (64-hex version, 40-hex commit, tier load; else ignored) and answers `release` from `_release_gate` (release_readiness + `gate_report`). Trust note: a publisher token holder could already send any numbers, so its workload identity is trusted to the same degree; the pull import still checks the commit against GitHub. Tests: `tests/test_ci_release_gate.py` (API and the real script against a stub server). Azure, Jenkins and GitLab templates do not have the step yet. Azure (same day): `WORKLOAD_SCRIPT` is shared by GitHub and Azure; Azure's publish step now runs `RELEASE_GATE_SCRIPT` (env mapped from `PERFAGENT_PUBLISH_URL`/`_TOKEN`, `CI_RELEASE` = `Build.SourceVersion`) after a *Record workload identity* step; the script publishes smoke runs without gating. Jenkins and GitLab not done (GitLab's `grafana/k6` image has no Python; Jenkins has Windows agents). Dependabot: uv updates limited to direct dependencies (jiter and uuid-utils bumps could not install); the TypeScript 7 major is ignored. Jenkins and GitLab (same day): `WORKLOAD_PY` and `RELEASE_GATE_PY` hold the script bodies; GitHub and Azure inline them, and every export writes `scripts/workload_identity.py` and `scripts/release_gate.py`. Jenkins gates in `post.always` after archiving (unix only; credential `PERFAGENT_RESULTS_TOKEN`; `PATH+K6` to the cached k6). GitLab adds `perf-<fw>-release-gate` (python:3.12-slim, `needs` the k6 job's artifacts; the k6 job writes `k6-version.txt` and `run-test/env/tier.txt`). The workload script reads `results/k6-version.txt` and `CI_COMMIT_SHA` when present; the gate script skips `TEST=all`.

## Reply captures for WebSocket and gRPC steps (10 December 2026, Claude Code, local)

`feat/protocol-captures`. `Step.extract` is allowed on WebSocket and gRPC steps; `_check_reply_captures` limits sources to `json` and `regex`; a WebSocket step with captures needs `ws.expect` (the matched reply is the one read). Renderer: `REPLY_DECLS` (`perfagentReply(message, text)` gives `{body, json(path)}`, added only when a protocol step captures) and `reply_capture_js`, which runs the usual `extract_code` on `const res = perfagentReply(...)` and, in Verify (`PERFAGENT_VERIFY=1`), checks "<step> captured <var>". gRPC reads `grpcRes.message` after the call; WebSocket reads `data` inside the matched-reply handler. Fixed on the way: the new declaration block must not move `grpc_client_decls` out of the gRPC branch. Planner (`evidence._producer_for`) never picks a WebSocket or gRPC step as a producer. UI: StepEditor's *Values saved for later steps* section is shared by all kinds; for replies `CaptureRow` offers only JSON field and text pattern, and a WebSocket step without a reply to wait for disables *+ Save a value from the reply*. Tests: `tests/test_protocol_captures.py` (model, script, the JS helper under node, planner, and a real Verify run against the in-process practice gRPC service where the second call sends `${sym}`). **Not yet done:** streaming, `.proto` upload, request-rate plans, hosted runs.

## .proto files for gRPC steps (10 December 2026, Claude Code, local)

`feat/grpc-proto-files`. `GrpcStep.proto` (text, omitted when empty). `contracts/script_files.py`: `check_proto` (comments stripped; syntax line first; only `google/protobuf/` imports; package, service (brace-matched body) and rpc must match the step's method; streaming refused; 256 KB), `proto_filename` (`perfagent-<sha256[:12]>.proto`), `embed_lines` / `side_files` / `write_side_files`. The renderer appends one `// perfagent-file <name> <base64>` line per distinct file at the end of the script and calls `grpcClientN.load(null, name)` in the init context with `reflect: false`; `side_files` ignores a line whose text does not hash to its name. Every script writer calls `write_side_files`: `k6_runner`, `validator` (inspect and Verify), `isolated_validation` and `docker_worker` (read-only, data file name may not clash). Git export writes the files beside `loadtest.js` and removes stale `perfagent-*.proto` files (listed in `files` so `git add` stages the removal; the leak scan and zip skip removed paths). Plans may use five different files. Review note `grpc_reflection` only without a file; Verify's reflection help mentions the file. Practice: `build_server(reflection=False)`, `--grpc-no-reflection`, `PRICES_PROTO`, `GET /practice/prices.proto`. UI: `StepGrpc` → `ProtoFile` (add, replace, remove, show, apply to other steps of the same service), `protoSummary` and `grpcService` in `reviewModel.ts`. Tests: `tests/test_grpc_proto_files.py` (checks, script, tampering, review note, Git export, real Verify against the practice service with reflection off, k6 reading Google's Timestamp), vitest. **Not yet done:** streaming, several-file protos (imports between files), protoset upload.
