# Changelog

Notable changes, newest first. Dates are when the work reached `develop`.

## Unreleased (develop)

### Added
- **Requirements library (SCR-3):** Project settings → Pass-rule sets now works as a library of reusable requirements across projects. Each set lists its rules ("p95 ≤ 800 ms, error rate < 1%") and the tests whose pass rules include it, with whether each test's latest finished full run meets it, judged from what the run measured even if the test's own limit is looser. Tests and runs open from the list. In Review, **Add to rules** (was *Apply*) adds a set's rules: a rule for the same measure and request replaces yours, your other rules stay (it used to replace them all). `GET /api/sla/usage`.
- **AI quality (AI-6):** Activity → **AI quality** shows how plans, Describe and report narratives score on the fixed evaluation sets without AI (scored live, cached ten minutes) and with AI (from runs saved with `python -m perfagent.evaluation.run --set … --planner ai --save`), the score history, the checks that failed, and AI calls, tokens, cost and cost per test created over the last 30 days, by step. `GET /api/ai-quality`; no AI call is made to show it.
- **Release timeline (SCR-4):** the project dashboard lists every release label and environment, newest first, with its release decision (Ready, Blocked, Needs evidence) and, per test, the latest full run's p95 (with the change from the previous release), error rate and throughput, each linking to its report. Smoke runs and runs without a release label are left out. `GET /api/projects/{id}/release-timeline`.
- **Report narrative check (AI-4):** `python -m perfagent.evaluation.run --set report` scores narratives over eight fixed runs: every figure traces to the run, the headline states the computed outcome, a failed run names the rule it missed, and the measured p95 is quoted. `--planner ai` scores the model's own narrative before the live fallback replaces an ungrounded one; the template scores 100% and CI holds it there.
- **First-run checklist on Home (SCR-8):** once a workspace has a project, Home shows *Get to your first report*: look at a finished test (the sample), create a project, describe the first test, verify and run it. It shows progress ("2 of 4 done"), opens the next step directly, counts only your own projects, has no sample step in hosted workspaces, and disappears when every step is done or you choose Hide.
- **Search (SCR-7):** **Search** in the header, or ⌘K / Ctrl K anywhere, jumps to any project, its dashboard or runs, any test, the last 50 runs with a report (verdict, release, environment and time) and every main screen. Typing ranks names that start with the words first; ↑ ↓ and Enter move and open.
- **Pass rules from history (FEAT-4):** Review → Pass rules → **Suggest from earlier runs** proposes p95, p99 and error-rate limits from the test's last full runs (at least three; smoke, stopped and sample runs are left out). Each says what it is based on ("from 41 to 52 ms, median 47 ms; 70 ms leaves about 35% headroom") and the rule the test has now; **Use this limit** updates the plan, which still needs approval.
- **Request inspector and Fix it in Verify (FEAT-3):** Verify test lists every request of each journey with its step name, method and path from the plan, status and time, and any connection error. A request that failed gets a plain *Fix it* note: a 404 on a path with `${cart_id}` points to Follow the test data, a 401 after a failed sign-in blames the sign-in, a refused connection, unknown host, timeout or certificate error names the cause, and 400/409/422/429/5xx each say what to change. A journey whose replies came back but whose checks failed, or that stopped early, says so. Reply bodies are still not kept; an unnamed request's URL is shown without credentials or query.
- **Ask about this run (FEAT-1):** every saved report has an *Ask about this run* box with suggested questions (Did it pass? What was slow? Which requests failed? What changed since the previous run?). Answers come from the run's own numbers; with AI they are written in plain words, and an AI answer that quotes a figure or a verdict not in the run is replaced by the report's own answer. `POST /api/runs/{id}/ask`; viewers may ask; nothing is saved.
- **Results from other tools (R4):** Test Library → **Import a result** reads JMeter (`.jtl`, CSV or XML), Gatling (`simulation.log`) and Locust (`*_stats.csv`) results as well as k6 summaries, up to 50 MB. JMeter and Gatling give exact percentiles, a per-request table with status codes and a timeline; Locust gives its own totals. Attached to a test, its whole-test latency and error-rate rules judge the run; the report says which tool produced it. No traffic is sent.
- **Describe accuracy score (AI-3):** `python -m perfagent.evaluation.run --set describe` scores Describe on 13 cases across eight domains: requests found, nothing extra, order, nothing unsafe, ids wired between steps, and a question instead of a guess for vague notes. Works with or without AI; CI holds the no-AI score at 95% or more.
- **Docs organized for everyone:** a five-minute [overview](docs/overview.md); all diagrams on one page, [PerfAgent in diagrams](docs/diagrams/README.md) (nine pictures, big picture first); screenshots kept separately in `docs/screenshots/` with the [gallery](docs/guides/screenshots.md); a shorter docs index with a *Start here* section. Finished plans and the November team briefing moved to the [archive](docs/archive/README.md).
- **Guided tour matches today's screens:** the Describe, Review and Verify stops describe Quick start, the summary-first Review and the readiness checklist.
- **Browser checks never hang:** every browser call has a 60 s limit and a run a 20 min ceiling (`PERFAGENT_UI_STEP_TIMEOUT_MS`, `PERFAGENT_UI_RUN_TIMEOUT_MS`); a stuck run fails with the name of the last check and closes its browser.
- **Lighter development server:** start the backend with `--reload-dir src` so the reloader watches only Python code (the whole-folder watcher kept a CPU core 60-80% busy).
- **Docs refreshed:** every guide uses today's button names and flow (Check everything, Preview two iterations, Review test plan, Try them on my site, Summary | Full plan); one explanation each for Verify, Describe modes and Git push access, linked from the rest; a *Try the sample project* section; architecture diagrams (system at a glance, one test end to end, organization isolation, Verify checklist, Git push access); and a step-by-step screenshot gallery with 69 current screens, including real sample-project runs.
- **Release budget values are rounded:** the dashboard's release budget table shows at most two decimals, for example "-1.37 %".
- **Sample project:** an empty workspace offers *Add the sample project* on Home and Projects (never added by itself); people who already have projects get a quiet *Add the sample project* line under their project cards until they add it. One click adds "Sample shop": a checkout journey on the practice shop with a smoke run and three recorded release runs (1.3, 1.4, 1.5), a report, a trend, a recorded 5% throughput regression and a Ready release decision. Its card is marked Sample, its report says it was recorded and offers **Run it yourself** (opens Verify when the practice shop is running, otherwise shows the command). Adding it twice gives one project; the sample is not counted in usage (runs, requests, projects or tests) and is not offered in hosted workspaces; deleting it removes everything it added.
- **One readiness checklist in Verify:** load engine, target, test data, script syntax, each journey and an optional smoke test, each marked Not checked, Checking, Ready or Needs a fix with a plain reason, and fixes only where something needs one. **Check everything** runs the checks that send no load (setup, syntax, then each journey once) and never starts a run. *Ready to load* shows only when every required check passed; the line under Start load test says what is still open. After a reload Verify remembers the last Verify test and smoke run for that script version. Journeys that worked in Describe's Try are noted, but still need Verify test.
- **Review warns when a rate test is too short:** if the steady part is shorter than three passes through the journey (with its pauses), Review says the measured rate will lag and suggests a length, for example "Run for at least 1 min".
- **Push to Git with this computer's Git sign-in:** Project settings → Git push access offers *Use this computer's Git sign-in* (any host: GitHub, Azure DevOps, GitLab, Bitbucket, others; https or SSH; nothing stored; checked with a dry-run push) or *Save an access token*, with the narrowest token to create for each host and a short "Why does pushing need a sign-in?".
- **Save to Git without a token every time:** save push access once in Project settings (encrypted, checked that it can push). **Save to Git** now sits in Verify's header and opens a dialog with the project's destination, an editable commit message, and a one-time token field only when needed.
- **Project cards show the latest run:** verdict and when, plus the target host, tests and environment.
- **Save to Git from the test list:** each test row has Save to Git, and the Git panel says whether pushes need a token.
- **Describe: try before Review, reopen anything:** Try them on my site uses the test account and marks requests that worked as Confirmed. Quick start is saved with the test, so a saved test reopens on the page it was made on, in any browser.
- **Describe that works from plain notes:** New test opens Describe directly. Notes such as "people browse products, add to cart and order" find the API description on the project's own site, pick the matching requests in a working order with ids passed between steps, explain each choice, and list what was left out. A test-account card replaces hidden `<…REDACTED>` values. Unfinished tests survive a reload.
- **Dark theme:** System, Light or Dark from the header or the account menu. A designed dark palette (layers, tuned status colours, readable actions), not an inversion; charts follow the theme.
- **Dashboard redesign:** the release decision leads, one strip of measurements, the trend with the requirement line, comparable runs as one panel, and a side column for running work and what needs attention. Filters open as a popover.
- **Describe redesign:**
  - A **Quick start** tab: paste a URL, cURL or notes, or drop an OpenAPI, Postman, HAR or JMeter file.
  - The test appears as five editable cards.
  - Each request has a panel for where its values come from, checks from a real reply, and headers.
  - Templates, a readiness footer and a machine-size hint.
- **Review summary first:** Review opens on the plan as one sentence, a **Before you approve** checklist with fixes in place (open the step, attach test data), and what we send and how load is applied. **Summary | Full plan** is remembered. **Ask PerfAgent to change it** is always open on the summary. The full plan shows issues once as quiet rows, one Must pass table that says which requirement each rule proves, jump links inside the step editor, and rarely used tools under **Journey tools**.
- **Clearer Try one request:** the confirmation says it reaches the real server, and AI can suggest checks from the masked reply.
- **Advanced steps:** wait-until steps, repeats, random item from a list, OAuth client credentials with token refresh, and form, multipart and XML bodies.
- **Run charts** in the workspace report, the live run and the HTML report.
- **Delete project:** confirmed by name, refused during a run, recorded in Activity.
- **API-only backend:** set `PERFAGENT_FRONTEND_URL` and the backend serves only the API.
- **Contributor tooling:** ESLint for the frontend; ruff formatting and linting in CI; pre-commit hooks, Dependabot, issue and pull-request templates; `CONTRIBUTING.md` and `SECURITY.md`.

### Changed
- **Tests, Integrations and Project settings redesigned:** a compact project header and one-line row actions on Tests; a slim project bar and one surface per connection on Integrations; saved environments and pass-rule sets as rows beside their add form in Project settings.
- **Login token header:** a header on every request that uses the login token no longer marks the login step *Must fix* in the browser before the server review answers; it is a *Check*, as the server says.
- **Describe modes labelled:** Quick start is *Recommended*, Manual form comes next, Conversation is *Beta*.
- **Manual form is one form:** test name, purpose, the list of requests, traffic and pass rules, with one **Review test plan** button. The one-request form with CSV fields is below it under "One request with a data file".
- **Planned peak suggests 50 requests per second** in the Manual form as well (it was left empty and blocked drafting).
- **Path parameters:** a path typed as `/carts/{cart_id}/items` becomes `${cart_id}` automatically (it failed with "Endpoint coverage mismatch", and k6 would have sent the braces).
- **Server log:** every line has a time, including the web server's start, stop and request lines (they had none).
- **Guided tour:** Help works during the tour, and the Run stop fits on phones.
- **Planner:** finds where each sent value comes from, and marks guesses for the tester to confirm. AI planner evaluation 100% (was 88%); rules planner 100% (was 80%).
- **Python dependencies updated:** anthropic 2, openai 3.65, FastAPI 0.165, SQLAlchemy 2.1, Pydantic 2.14, pytest 9.
- **Frontend dependencies updated:** Vite 8.4, Vitest 5.1.2.

### Fixed
- **Review findings follow test data (bug 78):** changing only the data file's columns or shared headers now refreshes Review's findings.
- **Members list loads reliably (bug 79):** opening Organization settings before the account details arrived left the members and sites lists empty; they now load as soon as the workspace is known to be hosted.
- **Browser checks on slow machines (bug 77):** a check that only reads the page retries for up to 3 s before it fails (`PERFAGENT_UI_CHECK_RETRY_MS`); checks that click or change something still run once.
- **Lint:** 15 React warnings down to 9 (typed text in Review inputs, the pipeline run time, the router reference).
- **Describe reads notes more carefully:** clauses that say what users do not do ("Nobody buys anything") no longer add a cart and an order; "browse" chooses reads only, never "add item to cart"; "enrol" finds `/enrollments`; a request that reads an item (a menu) comes before one that only refers to it (an order); `/courses` gives `course_id` (it gave `cours_id`) and `status` stays `status`.
- **Invitations:** an organization can no longer send a second invitation to an address that already has one waiting, or invite an existing member; both get a plain message.
- **Git never uses the server's own credentials by accident:** a push or read with no token now clears the credential helper unless the project chose this computer's sign-in in local mode; SSH addresses are refused outside local mode; git never waits for a prompt (closed input, `BatchMode` for SSH unless your gitconfig sets `core.sshCommand`); access checks time out after 60 s.
- **Past Review, found by a real run:** Ask PerfAgent can change the load ("5 requests per second for 30 seconds") without the AI failing, and lists the change in words; the Review sentence updates after Accept; clicking the load in the sentence opens its editor; the smoke test reaches the last step of long journeys; Start locally is the focused choice in the run dialog; the Report no longer says a rate requirement failed when k6 and the traffic panel say it was met.
- **Try them on my site** opens its own panel instead of the full request editor.
- **Describe, found by using it on the practice shop:**
  - Notes like "pages should load under 1 second" no longer make a 1-second test that Review refused. Describe also catches a too-short test before Review, and the error says to change it under Traffic.
  - "50 people", "customers", "visitors" and "shoppers" are read as users. When notes give people but no rate, the traffic line says the requests per second is an assumption.
  - After a reload, Try them on my site signs in with the attached test account (read on the server; the password never stays in the browser).
  - Review uses the journey Try proved instead of drafting again and guessing ids. Once everything works, the editor closes with a confirmation.
  - A suggested test name that clashes is renamed after a reload too.
  - The login step no longer shows a "normal for a login request" note under Before you approve.
  - The traffic line no longer says "over 0 min".
- **Projects:** a new project opens its Tests page after saving.
- **Project settings:** the Delete project card was hidden by a leftover style rule and now shows.
- **Dark theme:** radio buttons and checkboxes no longer show as bright white circles.
- 58 of 63 bugs found by hand testing in December 2026. The worst was that a test using a CSV of accounts could not be approved. The full list is in the features workbook.

## 0.4.0
- Organizations, members, verified sites and usage limits; PostgreSQL row-level security.
- Guided client test, one-page client summary and health-check offer.
- Exploration of requests and main transactions from traffic logs.
