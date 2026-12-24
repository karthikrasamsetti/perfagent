# PerfAgent product and engineering handoff

> **Internal.** A running handoff note between the people and AI agents working on PerfAgent. For product documentation, start at the [README](../README.md) and the [feature tracker](status/feature-tracker.md).

**Picking up after 4 December 2026?** Start with the [short Claude Code handoff](development/claude-handoff.md) for the current status, pending work, and a copy-ready prompt. The notes below retain the earlier project history.

## Bench design system, phase 10: Verify (24 December 2026, same branch)

- `bench.css` Verify pass: the failed row is not washed; notes are neutral with status rules; `.verify-fix` is a breach hairline note; `.verify-ai-change` is a raised card with an accent rule; the workload summary is a ruled row; `section.release-context` is neutral with a caution rule. `ReleaseContext.tsx` uses `<strong>` for "Needs evidence", not `<em>`.
- Run dialog centring, found by the smoke diagnostic: the dialog is a `.card` and took the card's 24px bottom margin, which pushed it up (32px when short, 4px at full height). `dialog.card { margin: auto }` in `bench.css` fixes it.
- Live run: `#runPill` uses `pill running` (neutral, with the live dot) instead of `pass`; the live figures sit on hairlines; `.pa-link-button` underlines only on hover.
- Home: the demo headline line height is fixed (the lines overlapped); the queue cards align to the start. Committed after Verify: `59a271c`.
- Projects, Runs and Pipeline run (`bench.css`): the project grid minimum is 320 px; the card meta is a three-column ruled grid; the mark is neutral; Saved filters is a row; the pipeline run figures are ruled at 24 px. Committed after Home: `080fd9e`.
- Settings (`bench.css`): teal top bands removed (connection inspector, members/git dialog heads, stage cards); delete-project card has a breach rule and an outlined button; toasts are compact; `.card > h2/h3:first-child` has no top margin. `landing.css`: the access pages have the dotted ground and a drawn chevron.
- The owner allowed Claude to run the build, the tests and the smoke itself while away (24 December, evening).

## Bench design system, phase 9: Describe (24 December 2026, same branch)

- `Bench.tsx` has no SVG gradient; the fill is `.bench-area`, a flat tint. The bench has a graticule. `.ds-suggested` is neutral and dashed. The `.ds-card-panel` caret is removed and the panel gets an accent leading rule. The rail detail is on its own line (`.ds-rail-detail`). "Recommended" uses the accent tint.
- Committed before this phase: `6969b35`.
- Phase 9b: the panel rule has higher specificity (`.card.ds-panel`), `.ds-linked` uses accent text, the traffic shape is a quiet tint, and dialog close buttons sit on the title row (`bench.css`). Describe was committed as `8d37515`.

## Bench design system, phase 8: dashboard lower half (24 December 2026, same branch)

- `dashboard.css` Pass 3 covers the rail status rules (regression is caution), the regression figure rows, quiet row actions, target ellipsis, ruled capacity facts, a neutral capacity answer and the hairline run picker.
- The smoke test now saves `dashboard-lower-1.png` (trend and rail) and `dashboard-lower-2.png` (comparable runs to recent runs).
- Committed checkpoint before this phase: `5789a47`. New doc screenshots wait in the scratchpad for the next build.

## Bench design system, phase 7: landing grounds and two smoke fixes (24 December 2026, same branch)

- The landing page is no longer flat white. The hero has a dotted paper ground that fades out. The sentence-to-verdict section is a graphite Scope band (`data-band="scope"`, with tokens scoped in `landing.css`). Purposes sit on paper (`.public-ground`).
- Smoke "Live metrics fit at 390 px": the large live and report figures changed from mono to Mona Sans (`bench.css`, `polish.css`).
- Smoke "Run dialog stays centered": selects inside a `dialog` stay native (`controls.css` uses `.app select:not(dialog *)`). The cause is not confirmed. Check this on the next smoke run.
- Review (phase 7b): journey step tools are icon buttons (`.journey-tool`, `data-tool`) in one row; the step number is a disc; the value-source pair has fixed widths. "What will run" is neutral (`bench.css`). Smoke line 2777 still finds a `linear-gradient` on the plot, as a single-hue tone shift.
- Report (phase 7c): the release decision is flat under the header band. It keeps `borderTopWidth` 1px for the smoke. Evidence is ruled columns; the how-to and baseline disclosures are hairline rows (`bench.css`).
- Phase 7d: `sweepChart` skips the first draw; the dashboard context facts are in sans; the double divider under the report header is gone; the Download chevron is drawn in CSS.
- The dashboard screenshot can catch the trend chart mid-sweep (700 ms, motion on). That is not a bug.
- Nothing is committed yet. The owner runs the build, vitest and the smoke.

## Bench design system, phase 6: landing v3 (24 December 2026, same branch)

The owner asked for a bigger name and logo, research, and something unique on the landing page.

- **Research** (Evil Martians' study of 100 dev tool landing pages, Veza Digital's devtool examples, oversized-wordmark trend pieces):
  - show the product working in the first screen, ideally something a visitor can try;
  - keep the copy plain;
  - include a code moment;
  - a large wordmark makes the brand stick.
- **Brand.** The nav mark is 36px and the name 22px/600. The nav is 80px tall and the headline goes up to 76px.
- **Break it yourself.** A slider under the hero trace runs the sample stage by stage (5 to 25 req/s). Unrun stages are `value: null`, which `Trace` already supports. The readouts move from their old value to the new one. A `role=status` chip says "Holds at N req/s" or "Breaks at 20 req/s", and the break dot pings when a stage breaks. The first load still plays the full run, so the smoke checks for the marker and caption still hold.
- **From a sentence to a verdict.** A new section after the hero shows what you write, the k6 test PerfAgent builds and checks (an illustrative excerpt of the options and thresholds), and the answer, linking to the sample report.
- **Wordmark.** The footer ends with "PerfAgent" set at up to 248px, crossed by the dashed requirement line with an "under 200 ms" tag.

## Bench design system, phase 5: dropdowns and controls (24 December 2026, same branch)

- The phase 4 smoke run passed end to end. Review renders again, so the route race fix worked.
- **Budget meter fix.** Release rules from the backend use `≤`, not `<=` (`analyzer/release.py`), so the meter had not drawn. `budgetMeter()` now accepts `<`, `<=` and `≤`.
- **Dropdowns.** New `styles/controls.css`, loaded after `motion.css`. Every single select becomes a customizable select (`appearance: base-select`, behind `@supports`), with a raised list, hover rows, a teal check, a turning chevron and a fade-and-drop. The sidebar project switcher has a graphite list with a status dot, the name, and the result and date on a second line. `controller.js` writes option markup (`.pp-dot`, `.pp-name`, `.pp-sep`, `.pp-meta`) whose text is still "Name · Result · Date". Projects with no runs now read "Name · No runs yet". The closed field shows only the name, using `option.label` on the selected option.
- **Checkboxes, radios and sliders** are tinted teal and use a pointer cursor; date pickers get a calmer calendar icon.

## Bench design system, phase 4: route race fixed, dashboard pass (24 December 2026, same branch)

- **Smoke failure, found and fixed.** After phase 3, eleven Review checks failed, and every Review screenshot showed "Page unavailable · Test not found". Cause: `App.tsx` remembered only the last path the workspace had published (`skip`). When two publishes landed before React handled the first, that first one was treated as a real navigation, so `applyRoute` reloaded the new test from the server. The fixture returns 404 for it. The motion layer shifted render timing enough to expose the race. `skip` is now a queue (`published`). The app's own paths are skipped in order, and any other path clears the queue.
- **Dashboard.**
  - One band above the answer: facts, tabs and filters over a hairline. The tab help text is kept for screen readers only.
  - The two deciding figures sit on hairlines instead of in a box within the box.
  - Release budget rows now show a meter (`budgetMeter()` in `controller.js`): measured value on a scale of 0 to twice the limit, with a dashed limit mark. The report shows it too.
  - Table rows and the attention card respond to hover.
- **Motion helpers.** `workspace/motion.ts`:
  - `settleFigures` handles the verdict headline, the evidence and the strip. Figures settle in once, flash when they change and stay still on an unchanged refresh. The text is always final.
  - `sweepChart` sweeps the trend chart in left to right when its data changes.
  - Unit tests are in `motion.test.ts`.

## Bench design system, phase 3: motion and landing v2 (24 December 2026, same branch)

The owner checked phase 2 (all fixes visible in the fresh screenshots) and asked for more animation, small details and a better landing, then to go screen by screen.

- **Motion system.** New `styles/motion.css`, loaded after `bench.css`, with `--pa-ease-out` and `--pa-dur-1/2/3` in `tokens.css`. It covers press scale, arrow nudges, focus-ring settle, card and row hover, disclosures, stepper fill, bars, status chips, the live dot, view fade, toast rise, dialog pop and menu drop. Every animation is gated on `prefers-reduced-motion: no-preference`, and a new `design.test.ts` check enforces this. The toast shadow was cut down so the stack no longer clips it into a grey band.
- **The trace plays its run** (`design.css`, `.pa-trace-animate`, used by the landing, the design page and saved report traces). The load steps rise and the line climbs to the requirement. The red part follows, the break dot pings once and the marker appears.
- **Landing v2.**
  - The hero readouts count up in step with the trace; screen readers get the final value.
  - The hero text rises in once.
  - Sections fade up once as they enter the viewport (an IntersectionObserver adds `.is-in`; only with `[data-motion]`).
  - The three workflow steps sit on a track that fills teal, like the app stepper.
  - The budget result fades between met and breached.
  - The hero's bottom gap is smaller, and the double hairline after the health check is gone.
  - The landing preview images were refreshed from the latest smoke run.

## Bench design system, phase 2: landing and leftovers (24 December 2026, same branch)

The owner had run every check (pytest 2,284 passed and one flaky k6 timing test that passed alone, lint 0 errors, vitest 248 passed, build, smoke screenshots in `/tmp/bench-shots`). They asked for more polish and, above all, a new landing page.

- **Landing, sign-in and get access.** `pages/landing.css` was rewritten in Bench: a paper page, graphite ink and one teal action. The one rich object is the hero instrument, a Scope (dark) trace with a dotted graticule. Purposes are now a ruled list instead of seven equal cards. Principles and the health check sit as three numbered columns under one rule. The budget result uses the status tints with a leading rule. Violet, navy, glows and the hover lift are gone. Single-sentence headlines lost their periods. The preview screenshots `docs/screenshots/release-comparison.png` and `release-dashboard.png` were replaced with Bench captures from the smoke run; recopy them after the next run.
- **App fixes from the screenshots.**
  - The page title no longer shows a focus box after navigation.
  - The dashboard verdict sentence drops its final period.
  - Large figures (dashboard evidence and strip, capacity facts, landing readouts) are set in Mona Sans with tabular figures; mono stays for small meta.
  - Standalone links (tables, lists, card heads, status bar) underline only on hover.
  - The Describe summary box lost its violet line and its shadow.
  - The guided page band is graphite.
  - The `.test-focus` and dashboard heading gradients were flattened, as were the project mark glow, the selected intent card, the Explore panel, the project intro and the run progress bar.
  - In the report, the decision panel under the header is neutral, so a blocked release shows one red band instead of two. The decision facts are a plain ruled row instead of a caution-yellow box.
- **Smoke checks changed:**
  - The landing headline check expects no period.
  - The workflow cards check expects no hover lift.
  - The report decision panel check expects a 1px top border.

## Bench design system, phase 1 (24 December 2026, branch `feat/bench-design-system`)

The owner rejected the violet + IBM Plex + navy look and asked for design R&D. Three directions were drawn as the real dashboard ([board](https://claude.ai/artifact/V8dJUYhmDLiARvLeED3ALx)); the owner picked **Bench** for light and **Scope** as the dark theme. Rules: [ui-rules.md](development/ui-rules.md).

- **One token file.** `frontend/src/styles/tokens.css` now holds every colour, font, radius and shadow for both themes. Root-level token blocks were removed from nine stylesheets (139 tokens were declared in up to four places). `design.test.ts` fails if any other stylesheet declares tokens at `:root`.
- **Shell and base.** `shell.css` was rewritten for the graphite frame (34px nav rows, off-white New test, square account initial, 36px header controls, no pills). The new `bench.css` holds base components (type, buttons, fields, cards, tables, chips, notes, readouts). Both load last. The shell half of `polish.css` and dead navy rules in `spa.css`/`workbench.css` were deleted; glows, gradients and hover lifts were removed elsewhere.
- **Fonts.** Mona Sans + JetBrains Mono (variable, `@fontsource-variable`), replacing IBM Plex. **The packages must be installed** (see below).
- **Dashboard.** The trend chart leads the main column and is taller; the totals strip and recent runs follow the evidence (CSS `order`, no markup change). Verdict has a leading status rule and mono figures.
- **Charts.** Canvas and SVG charts use chart tokens; the requirement line is the dashed line with a solid value tag. Scope uses channel colours (p50 cyan, p95 yellow, p99 magenta) and a dotted graticule. Python HTML exports use Bench light values.
- **Logo** redrawn flat (SVG and 64px PNG). Landing page violet washes removed; the full landing restyle is still to do.
- **Not verified yet:** nothing was built or run in this session (the owner runs commands). Smoke checks that pinned the old look were updated (graphite sidebar, New test colour, Mona Sans, teal primary, Scope backgrounds).
- **Next:** install fonts, build, run checks, review light/dark screenshots; then Describe, Review, Live run and Report in Bench, then fold the remaining old stylesheets into `bench.css` and screen files.

## Describe: Quick start reads a written test plan (23 December 2026)

The owner pasted a written plan (Catalogue Browse on the practice shop) into Quick start and got `GET /` at 50 req/s: written request lines were ignored once the site address became a one-request start, the project's `127.0.0.1` site did not match the typed `localhost`, the load profile was not read, and "planned peak" picked the rate-based purpose.

- `describeRules.readNotes` now returns requests (method plus path or full URL, `{a-b}` and ranged `{name}` as `${randomInt(a,b)}`), users/VUs, ramp-up/hold/ramp-down stages, think time and a "No errors" rule. The plan text is the fixture in `describeStart.test.ts` and in `tests/ui_smoke.cjs`.
- `DescribeStart.read()` uses note requests ahead of the URL fallback and the OpenAPI pick; users with stages pick Release check; note rules replace template rules on the same metric only. The Traffic card shows the stages and pause; `planFields` sends `stages` (while users and duration still match) and `think_time`.
- `PlanRequest.think_time` (optional) sets every journey's pause. `discover.same_site` treats localhost, 127.0.0.1 and ::1 as one site. The read's `source` carries `looked_on` (discovery ran) or `project_site` (it did not), and the page words the message from that.

## F8 secret store and environments (23 December 2026, built)

Built in five batches from [plan-f8-secret-store.md](status/plan-f8-secret-store.md) on `feat/f8-secret-store`; user guide [secrets-and-environments.md](guides/secrets-and-environments.md). Owner chose all recommended answers (item H).

- **Store (B1):** `secret_store/` (`keys`, `keyfile`, `crypto`, `store`); AES-GCM with associated data `v1|org|project|environment|purpose|name`; `PERFAGENT_SECRET_KEYS` or local `secret.key` (hardened helper shared with `github_connection._credential_key`); managed without keys → 503. Tables `project_environments`, `project_secrets` (migration `0029_environments_secrets`, RLS; it also turns plain draft client secrets into `${kept:client_secret}`). Routes in `api/secret_store.py`: GET viewer, writes editor + `require_role(admin)`; values never returned; `Cache-Control: no-store`.
- **References (B2):** `contracts/secret_refs.py`; `${secret:NAME}` ≡ `${env:PERF_FILL_NAME}`; allowed only in headers, bodies, raw bodies, `auth.client_secret` and F6 fill places; golden test keeps old plans byte-identical. Non-k6 renderers raise `SecretsNeedK6`. Redaction keeps references; AI outputs with invented references are refused.
- **Run time (B3):** `secret_store/resolve.py`: environment row → project-wide row → `os.environ` (local only); hosted refused; origin, limits (`--rps` from `max_rps`), unedited-script and production (`RunOptions.confirm_environment`, 409 `{needs_confirmation, environment, message}`) checks. `RunState.scrub`/`secret_forms` mask values everywhere; cleared after the report saves. Main test greps every output of a stub-k6 run.
- **B-4 and adopt (B4):** marker `${kept:client_secret}` in plan and draft responses, swapped back on save/approve; new plain values refused; `POST .../secrets/adopt`; readiness `plain_secrets` (warn).
- **UI (B5):** `ProjectEnvironments.tsx` on Project settings (replaces the presets Environments card), import banner, `InsertSecret`, `ClientSecretSource` in SignInHelper, `ProductionConfirm` in the run flow; controller presets read the API.
- **Also:** global `RequestValidationError` handler keeps only `loc`, `msg`, `type` (no input echo).
- **Deviations to know:** hosted viewers get 404 (not 403) on write routes, like all editor routes; Verify and Try in browser are not held to user/rate limits or production confirmation; values under 4 characters get no encoded masking; only `auth.client_secret` has Move to secret store (headers later).
- **F8.1:** HMAC signed requests, APM keys in the store, Move for header values, JMeter/Gatling plan headers (they write none today).
- **Still open:** owner checklist item Q (use the store on the practice shop).

## QA run of 22 December 2026: 74 of 75 bugs fixed (23 December 2026)

A seven-area browser and API test of develop at `1d1e7db` found 75 bugs ([report](status/qa-2026-12-22/README.md)). Six fix batches merged into develop: batch 1 Describe and Review (`ad2992b`), 2 secrets and safety (`54cf738`), 3 exports and CI (`64b36bc`), 4 verdicts (`872ecb0`), 5 speed (`9b018ad`), 6 shell (`69091d6`). The [bug tracker](status/qa-2026-12-22/bugs.md) has the batch and merge for each bug. **Open:** B-4 (client credentials secret stored as a value) waits for F8.

- **Re-run:** [qa-runbook.md](development/qa-runbook.md), [test-cases.md](status/qa-2026-12-22/test-cases.md) (385 cases, empty "Next run" column) and `tests/qa/` scripts (`QA_BASE`, `QA_CHROME`, `QA_OUT`; they refuse ports 5173 and 8080).
- **Behaviour changes to know:** `PERFAGENT_INVITATIONS_REQUIRE_EMAIL` now defaults to true; viewers cannot call AI routes in hosted mode; `/docs` is a custom route with its own CSP (Swagger checked in Chrome; `/redoc` is off); the workspace is a lazy chunk; `requestJson` shares some GET answers (`SHARED_URLS`, `SHARED_PATTERNS` in `api/client.ts`) for 1 s (`SHARED_FOR_MS`), so tests that stub `fetch` must wait past it; the chat file sits beside a custom SQLite `DATABASE_URL`; GitLab exports run the job as root (`image.docker.user`, GitLab 16.7+).
- **Follow-ups done (`fix/qa-followups`):** shared reads now also cover `/api/plans?project_id=`, `/api/scripts/{id}/readiness` and `/api/usage/total` (Verify's own Check button passes `cache: 'no-store'`); `followWorkspaceUpdates` takes `idle`/`idleInterval` (30 s) and the active-runs poller and Runs page back off when nothing moves (`isIdle` in `workspace/activeRuns.ts`); `redoc_url=None`; `/docs` checked in headless Chrome (Swagger renders, no CSP errors); `schema.d.ts` regenerated; `ui-rules.md` now says public pages are dark navy in every theme. The Runs page still reads its own two project-filtered URLs (different from the global poller's), by design.
- **Checks at the final merge:** backend 2105 passed, 11 skipped; vitest 222 passed (51 files); tsc clean; eslint 10 warnings (baseline); UI smoke 619/619 with Chrome.

## F7 share link for the client (22 December 2026, built)

F7 is built in batches 1–5 ([plan-f7-share-link.md](status/plan-f7-share-link.md); user guide [share-with-client.md](guides/share-with-client.md)). Hosted only.

- **Storage:** `ShareLinkRow` (migration `0028_share_links`, RLS like 0019): `kind` run or releases, `token_hash` (sha256, unique), the rendered `html` snapshot (≤1.5 MB), `render_version`, `expires_at`, `revoked_at`, `view_count`, `last_opened_at`, `last_audited_at`. Project delete removes them; organization purge covers the table.
- **Pages:** run links use `_client_report_html(..., share=True)` in `api/app.py`, which renders `client_summary` with a neutral `<title>`, noindex and no run-id `title`. Release links use `analyzer/release_comparison.py` over `build_timeline()` for one environment (latest 6, no ids).
- **API** (`api/share_links.py`): `POST/GET /api/projects/{id}/share-links` (editor/viewer), `DELETE …/{link_id}` (editor), `PUT /api/organization/sharing` (admin; stored as `limits_json["share_links"] = false`, kept by `PUT /api/organization/limits`). Local mode: create is 403, the list says `hosted: false`.
- **Public page** `GET|HEAD /share/{token}`: `access.PUBLIC_SHARE` lets exactly 43 token characters through without the gateway. Lookup in `unscoped()`, then organization (exists, not being deleted, sharing on) and source checks; counter and `share.opened` audit run inside `organization(link.org_id)` (the anonymous default would be `local`). Every refusal is `share_links.not_found()`, byte-identical. Headers: no-store, `X-Robots-Tag`, `Referrer-Policy: no-referrer` (`BrowserWriteProtection` now keeps a route's own policy), `SUMMARY_POLICY` plus `frame-ancestors 'none'`. Limits in `share_links.opens`: 30/min per address, 120/min per link. `HideShareTokens` filters `uvicorn.access`.
- **UI:** `components/ShareLinkDialog.tsx` (report header and Release timeline; reads hosted mode when it opens), `ProjectShareLinks.tsx` (Project settings → *Client links*), `workspace/shareLinks.ts` (+ test). Vite proxies `/share`.
- **Tests:** `tests/test_share_links.py` (14, including the uniform-404, narrow-path, organization-isolation, rate-limit and log checks), the cross-organization route test seeds a link, 6 smoke checks.
- **Still open:** owner item P (open a link on 8090 as a client would). Deferred: password-restricted links, copying a link later (needs F8), notify on open, shared rate-limit store.
- **Next in the 3b order:** S5 only if needed; F8 (secret store) waits for owner item H.

## F6 bot protection and single sign-on (22 December 2026, built)

F6 is built in batches 1–6 ([plan-f6-bot-protection-sso.md](status/plan-f6-bot-protection-sso.md); user guide [bot-protection-and-sign-in.md](guides/bot-protection-and-sign-in.md)).

- **Names, never values.** Bypass headers, passwords and TOTP seeds are `${env:PERF_FILL_*}` names or data columns. `runner/process_environment.wanted_names()` is the one list of names a plan reads. `browser_fill_environment()` passes their values to k6, now including Verify (`preflight_script(fill_env=…)` was missing them).
- **Bot protection:**
  - `LoadModel.access.bypass_header` holds a `{name, env}` pair, and the project default sits in `settings_json["bot_bypass"]`.
  - `generator/k6_bot.py` checks every reply. Blocks feed `perfagent_bot_blocked`, and a user aborts once more than 20% of at least 20 requests are blocked.
  - The runner sets `stopped_reason` to `bot_protection`. Verify marks the journey `blocked_by` and shows a banner instead of the AI fix, and reports add a finding.
- **Sign-in:** `LoadModel.auth` is a discriminated union: `client_credentials` (the default for old plans), `sign_in` and `browser_capture`.
  - `sign_in` (`generator/k6_signin.py`):
    - per_user, pool (signed in in `setup()`) or shared sessions;
    - a rate cap spaced from the scenario start, with `setupTimeout` sized to it;
    - refresh, and an MFA ticket followed by a TOTP code made with `k6/crypto`.
  - `browser_capture` (`runner/browser_capture.py`):
    - before k6, a generated k6 browser script signs each account in once, kept to the target and the IdP origins, and reads local storage, session storage or a cookie;
    - sessions are written to `perfagent-sessions.json` in the run folder, which the load script opens in init;
    - captured tokens are added to the log mask, and the folder is removed with the run;
    - Verify signs one account in.
- **Readiness** (`runner/access_readiness.py`):
  - `access_values` replaces `journey_values`: names set, seeds base32;
  - `sign_in` checks a shared session against the test length, MFA accounts against users, pool time, and a repeating step that calls the sign-in URL;
  - `bot` follows the newest run of the same workload version;
  - the frontend shows all three as the **Sign-in and access** row.
- **Load addresses:** `GET /api/projects/{id}/load-addresses` (`runner/load_addresses.py`). `PERFAGENT_EGRESS_ADDRESSES` holds hosted addresses, and a local lookup to `api.ipify.org` happens only with `lookup=true`.
- **CI export:**
  - `hidden_value_names()` become required secrets;
  - for browser sign-in, `tests/<t>/perfagent-capture.js` reads the CSV, and `scripts/browser_sign_in.py` (standard library only) runs from `run-tests.sh` and `.ps1`;
  - the sessions file is gitignored and deleted after each test;
  - the leak scan includes `PERF_FILL_*` values.
- **Practice shop:**
  - MFA accounts (`/practice/mfa-users.csv`, seed `JBSWY3DPEHPK3PXP`);
  - a PKCE IdP on the other loopback name (`/shop/sso`, `/idp/authorize`);
  - bot modes through `POST /practice/bot`.

  All are hidden from the OpenAPI.
- **Tests:**
  - backend `test_practice_sign_in_hurdles`, `test_bot_protection`, `test_sign_in_sessions`, `test_browser_capture`, `test_access_readiness` and `test_f6_export`, with real k6 and Chrome where it matters;
  - 613 smoke checks;
  - vitest readiness row.
- **Known limits:** k6 only. There is no refresh for captured sessions; a test longer than `lifetime_seconds` stops with "sessions expired". `${totp:}` works in sign-in and typed steps, not in arbitrary request bodies.
- **Still open:** owner checklist items N (a real bot-protected site) and O (a real IdP with TOTP).
- **Next in the 3b order:** F7, the share link (built; see above).

## F5 test data at scale (21 December 2026, built)

F5 is built in batches 1–6 ([plan-f5-test-data.md](status/plan-f5-test-data.md)).

- **Generator** (`data/generate.py`, standard library only, so CI runners can run it): `DataFile.generator` holds `rows` (≤100,000), `seed`, `start` and up to 12 columns of kind pattern (`{n}`, `{n:06}`, `{run}`), pick, number, text or env (`PERF_FILL_*`).
- **Runs** (`data/run_data.py`): the snapshot keeps only the spec, `data_version` is its hash, and `start_run` makes the rows tagged with `run_id[:8]`. Every app path (preflight, validate, Try in browser, readiness, preview) goes through `rows_for_run`.
- **Bug fixed:** per-user rows used `__VU`, which repeats on every machine. Now `exec.vu.idInTest`; unique per-user mode stops instead of wrapping.
- **Uploads:** 25 MiB and 100,000 rows (`data/stats.py`), column repeat counts in `DataFileRow.stats_json` (migration 0027), Docker worker 32 MiB.
- **Rows needed** (`data/rows_needed.py`): readiness row `data_rows` ("Enough rows"); a full run with an exact shortage gets 409. API: `POST /api/data/generate`, `/api/data/generate.csv`, `/api/data/rows-needed`.
- **CI export:** `tests/<t>/data.spec.json`, `scripts/make_data.py --test`, run by `run-tests.sh`, `run-tests.ps1` and `validate-tests.sh`; k6 exit 108 sets `stopped_reason` "aborted".
- **UI:** Review → Test data → **Make rows** (`workspace/generatedRows.ts` holds the checks; the form lives in `controller.js` `rowMakerHtml`). Typing refreshes only the status so focus stays; adding, removing or changing a column's kind rebuilds the form. The Verify data row joins `data_rows`: short is a fix, a thin margin shows while ready.
- **Known gap:** asking AI to redraft the plan keeps an uploaded file but drops made rows; add them again.
- **Tests:** 1,940 backend (including real k6 over two segments), 613 smoke checks, 100 vitest in `src/workspace`.
- **Still open:** owner checklist item M, a full run with made rows on a real app.
- **Next in the 3b order:** F6 (built 22 December, see above).

## F4 client report (21 December 2026, built)

F4 is built in batches 1–6 ([plan-f4-client-report.md](status/plan-f4-client-report.md)).

- **Branding** (`analyzer/branding.py`): `ReportBranding` holds the company, prepared-by, client and footer text, the accent and the logo.
  - The logo is checked by hand: PNG (CRC, IHDR first, no APNG) or JPEG (SOF, EOI), 16–2000 px, at most 100 KB, with metadata removed.
  - The accent must have at least 4.5:1 contrast on white.
  - Branding is stored under the reserved project setting `report_branding`.
  - Routes are in `api/report_branding.py` (GET/PUT, POST/DELETE logo).
- **Client report** (`analyzer/client_summary.py`): two `<main class="page">` pages.
  - Page 1: the verdict, the release line (only when ready or blocked), the load-machine caution, 5 tiles with their rule, up to 3 findings, what was tested (host name only) and what we recommend.
  - Page 2: the details.
  - The phone layout is `@media screen` only, because A4 (about 794 px) is narrower than its 820 px breakpoint.
  - `app._client_report_inputs` and `_project_branding` load the branding; the full report download uses the same lookup.
- **Full report** (`report._brand_parts`): a header bar, the accent on `th` and `h2`, the footer, and `img-src data:` only when there is a logo. Without branding the output is byte-identical.
- **PDF** (`analyzer/pdf.py`): `print_pdf` runs headless Chrome with a temporary profile, the sandbox on and one PDF at a time; the process group is killed after 60 s, and the output must start with `%PDF-` and be at most 15 MB.
  - `GET /api/runs/{id}/summary.pdf` returns 403 in hosted mode, 409 without Chrome, 429 when busy and 502 on a Chrome failure.
- **UI:**
  - `components/ProjectReportBranding.tsx` with a live header preview; `workspace/reportBranding.ts` holds the checks.
  - The Download menu has **Client report (HTML)** and, in local mode outside the demo, **Client report (PDF)** (`controller.downloadClientPdf`).
  - New tokens `--pa-print-*` in `themes.css` keep the preview white in every theme.
- **Tests:** 1,888 backend (including a real-Chrome two-page check), 607 smoke checks, 177 vitest.
- **Still open:** owner checklist item L, a look at a branded PDF.
- **Next in the 3b order:** F5, test data at scale (plan notes are ready).

## F3 load regions (21 December 2026, built)

F3 is built in batches 1–6 ([plan-f3-load-regions.md](status/plan-f3-load-regions.md)); the planner agent drafted the design.

- **Batch 1 fixed a real S3 bug.** `CiEvidence` refused the merge's `parts`, `approximate_metrics` and `missing_parts`, so no split run could be imported. Golden copies of the CI files in `tests/fixtures/ci_templates/` now prove that frameworks without regions export byte for byte as before.
- **Where regions live.** They sit in project settings under `load_regions` (`gitexport/regions.py`), and are checked both on save and at export. They are written into the CI files as fixed, checked values:
  - GitHub: `matrix.include` with `runs-on: ${{ matrix.runs_on }}`;
  - Azure: one job per region on its pool;
  - both: a `plan` job that sets `PERFAGENT_START_AT`.
- **Collector:** explicit `PERFAGENT_SEGMENT` within `PERFAGENT_SEGMENT_SEQUENCE`, plus the `region` tag.
- **Merge:** `merge_regions` gives a `share` (actual) and a `planned_share` per region, and `start_spread_s`.
- **Import:** the snapshot gets `per_region`, the run gets `execution.regions`, and imported runs get `diagnostics.findings` from `region_findings`.
- **Dispatch:** GitHub and Azure refuse `parts > 1` when a project has regions.
- **UI:**
  - Project settings → Load regions (`workspace/loadRegions.ts`);
  - a **Load from** line in place of Machines;
  - a **By region** table in the run view and the HTML report.
- **Tests:** 1,850 backend, 600 smoke checks, 173 vitest.
- **Still open:** the owner's live run from two regions (checklist item K).

The owner's to-do list is now [owner-checklist.md](getting-started/owner-checklist.md).

## Real-app acceptance (17 December 2026, started)

The owner asked whether PerfAgent is proven on real sites. It is not: every end-to-end proof used sites we built. [plan-real-world-acceptance.md](status/plan-real-world-acceptance.md) lists what is proven and what is not, and sets the bar before 0.6.0. `real-world/docker-compose.yml` runs Juice Shop (8021), Gitea (8022), Keycloak (8023, realm in `real-world/keycloak/`) and Saleor (8024, `--profile shop`), all on 127.0.0.1. The compose file was checked with `docker compose config` but not yet started here; the owner starts it. The owner works through [real-world-check.md](getting-started/real-world-check.md) and pastes the notes table; each bug gets a reproducing test before its fix. Public practice sites (Petstore, restful-booker, QuickPizza) get one user only. 0.6.0 waits for this. The plan's section 5 is the tracker. S1 (bounded `stats/samples.py` in the aggregator and timeline, adaptive refresh, orjson) and S2a/S2b (`runner/load_machine.py`: open-files limit, "This machine" readiness row) are done; S2c is done too (`LoadMachineMonitor` in `runner/load_machine.py`, `snapshot.load_machine`, a finding in `analyzer/diagnostics.py`). S3 is built: `gitexport/collect_k6.py` (segment flags from `PERFAGENT_PART`/`PERFAGENT_PARTS`, log histograms when split), `gitexport/merge_k6.py` (shipped as `scripts/merge_k6.py`), GitHub matrix and Azure `parallel` with a `results` job that uploads `perf-results-<fw>` and runs the gate, and `parts` on both dispatch endpoints (sent only when above 1). `tests/test_split_run_merge.py` proves it with real k6. A live pipeline run by the owner is still needed. R4a/R5a (`fix/same-address-requests`): eval cases 12–15 for the real apps; `planner/spec.step_endpoints(scenarios, endpoints)` maps `id(step)` to the supplied `EndpointSpec` (by step name without the ` (n)` suffix, then by n-th on that address per journey) and replaces every `(method, path)` lookup in `planner.py`, `evidence.py`, `assumptions.py`, `criteria.py`, `review_sources.py` (refine keys by method, path and name first); `_step_name` moved to `spec.endpoint_step_name`; `draft_plan` also compares counts per address and the prompt shows `[step name: ...]` for shared addresses; `evidence._exact_producer` binds `Extract(var, path=field)` when an earlier HTTP step's known reply fields end in exactly `var`. `plan_set` gained `own_bodies` and `blocking_findings`. ZAP baseline (scratch server 8091, stopped): 0 FAIL, 63 PASS; F1 APM (plan: `docs/status/plan-f1-apm.md`). Batch 1 (`feat/apm-1-sources`): `observability/sources/base.py` (`STANDARD_METRICS`, `Window`, `Series` with `error`, `SourceError(safe_message)`, `ServerMetricsSource` protocol with `vendor` and `baseline_seconds`), `sources/http.request_json` (no env proxies, no redirects, identity encoding, 2 MB cap, 5 s; managed mode pins non-vendor hosts to `targets._public_addresses`, vendor hosts via `fixed_hosts`; 401/403/429/3xx give safe messages), `sources/prometheus.PrometheusSource` (injectable `transport`, `__repr__` hides the token). `correlation.correlate(target, start, end, *, source=None)` uses `configured_source(target)` (global Prometheus only so far) and `summarise()` returns `source`, `baseline_seconds`, `pending`, `errors`, and per metric `key`, `unit`, `run_peak`, `per_minute`, `error` besides the old fields. Tests: `tests/test_server_metrics_sources.py`. Batch 2 (`feat/apm-2-project-settings`): `observability/project_settings.py` (`VENDORS` registry of `Vendor(label, config model, secrets, required, build)`, `PrometheusConfig`, `seal`/`credentials` with the GitHub Fernet key via `_key()`, `public_view`, `build_source`, `project_source(project_id)` returns None in managed mode); `api/apm_settings.py` routes GET/PUT/DELETE `/api/projects/{id}/apm` and POST `.../apm/test` (bodies parsed by hand, 422 names field and reason only; omitted keys keep the saved ones for the same vendor; test limited to once per 10 s per project, rate-limit kind `fetch`; audit `apm.connected`/`apm.disconnected`). `apm` is in `projects.RESERVED_KEYS` (never returned, kept when the project form saves). `app._run_project_id(script_id)` feeds `correlate(..., project_id=)`; the project source wins over the global Prometheus. Batch 3 (`feat/apm-3-verdict`): `diagnostics.server_findings(server, timeline, load_machine)` (client per-minute p95 from `snapshot.timeline.points`, request-weighted; worst minute vs first quarter ≥30%; cause if server p95 rose ≥ half as much at that minute, CPU ≥85% at that minute or on average, or DB time ≥30% higher; else "outside the measured service" when server p95 exists; error rate peak ≥ max(1%, 2× baseline); `pending` → info; no data → info with reasons; busy load machine → inconclusive only). `app._add_server_findings` replaces earlier server findings by title (the old per-metric info findings are gone; the table shows those numbers) and re-sorts by severity. `POST /api/runs/{run_id}/server-metrics/refresh` (editor, `fetch` rate limit, audit `run.server_metrics_refreshed`) re-runs `correlate` with the saved `execution.run_start_ts/run_end_ts` and the plan's project, and rewrites `diagnostics` in `report_json`. `report._server_chart` is an SVG (client p95, server p95, CPU dashed on a 0–100 right scale). Tests: `tests/test_server_verdict.py`. Batch 4 (`feat/apm-4-frontend`): `frontend/src/components/ServerMetrics.tsx` (`ServerMetricsConnection({projectId, local, onStatus})`, Prometheus form with measure rows from `STANDARD_METRICS` or own names, Test connection/Save as submit buttons by `value`, Change settings/Disconnect, hosted message) shown by `IntegrationsPage` under the **Server metrics** option (was Monitoring) with the dashboards card; `workspace/serverChart.ts` (`SOURCE_LABELS`, `clientMinutes`, `serverChart`) used by `controller.js`, which adds the source heading, per-metric error rows, `server.errors` note and `data-act="refresh-server-metrics"` (`refreshServerMetrics` posts, then reopens the saved report). Line colours: client `--pa-chart-p95`, server `--pa-chart-sent`, CPU `--pa-chart-0` dashed (match the HTML report). Smoke fixtures `apmSaved`/`apmBodies`; the report section is inside the closed **Diagnosis & baseline comparison** details. Batch 5 (`feat/apm-5-datadog`): `sources/datadog.py` (`SITES`, `API_HOSTS` as `fixed_hosts`, `DatadogSource(site, queries, api_key, app_key, *, transport)`, `GET https://api.<site>/api/v1/query?from&to&query`, `DD-API-KEY`/`DD-APPLICATION-KEY`, pointlist ms to s, nulls skipped, `status: error` gives the reason (200 chars), more than one series asks to aggregate, `_scale` turns time-family units into ms for `latency_p95_ms`/`db_time_ms` only when the query has no `*` or `/`, `baseline_seconds=600`). `project_settings`: `QueriesConfig` base, `DatadogConfig(site: Literal[SITES])`, `Vendor.key_labels`/`key_label()` used in the 422 messages. `request_json` now says "refused the request (HTTP 400). Check the query." Frontend: `VENDOR_FORMS` (label, query label, key fields, example queries as placeholders) and `DATADOG_SITES` in `ServerMetrics.tsx`; key inputs are `apmKey-<name>`; switching vendor resets queries to that vendor's saved ones or none. Tests: `tests/test_server_metrics_datadog.py`, Datadog cases in `tests/test_apm_settings.py`. Batches 6–8 (`feat/apm-6-8-vendors`), F1 complete: `base.wants_ms(key, query)` (ms keys `latency_p95_ms`/`db_time_ms`, no `*` in the query) is the shared conversion rule (Datadog now uses it too, `/` no longer blocks). `sources/newrelic.py` (`REGIONS` us/eu, POST `/graphql` with `API-Key`, `GRAPHQL` uses `$nrql: Nrql!` variable, appends ` SINCE <ms> UNTIL <ms> TIMESERIES n minute(s)` with at most 360 buckets, `percentile` nests `{"95": v}`, GraphQL `errors` give the reason, `RESERVED_CLAUSES` refused by `NewRelicConfig`). `sources/dynatrace.py` (GET `/api/v2/metrics/query`, `metricSelector`, `from`/`to` ms, `resolution=1m`, `Api-Token`; `builtin:service.*` times /1000 unless `toUnit`; more than one data item asks for `:splitBy()`; host is the client's, pinned in managed mode). `sources/azure.py` (`GUID`/`TENANT` checks, `_sign_in` client credentials at `login.microsoftonline.com/<tenant>/oauth2/v2.0/token` scope `https://api.loganalytics.io/.default`, 4xx becomes "Azure sign-in failed. Check the tenant ID, client ID and client secret…", POST `/v1/workspaces/<id>/query` with `timespan` ISO interval; first datetime column, `value` column or first number; repeated timestamp means more than one series). Registry entries `newrelic`, `dynatrace`, `azure` with `key_labels`. Frontend: `VENDOR_FORMS` now has `fields` (`url`/`text`/`select`), `keyHint`, `unitHint`; input ids from `fieldId(name)` (`apmUrl`, `apmSite`, `apmRegion`, `apmAccountId`, `apmTenantId`, `apmClientId`, `apmWorkspaceId`); `savedWhere` for the connected line. Tests: `tests/test_server_metrics_vendors.py`, vendor cases in `tests/test_apm_settings.py`. Live check per vendor still needs read-only accounts (Azure could use the demo org once a service principal and Log Analytics workspace exist). `schema.d.ts` not regenerated: a fresh openapi-typescript run rewrites ~350 unrelated lines, so find the original generation options before batch 4. Tests: `tests/test_apm_settings.py`. Note 17 Dec: a full test run stalled once at load average 36–43 (machine-wide, `airportd` busy); it passed in 3 min once the load dropped. Describe real apps (`feat/describe-real-apps`): describe cases 14–16; `describe/compose.py` gained `_description_words` (GET only, `DESCRIPTION_STOP` drops verbs, sign/user/admin words), `_own_param_path` (rank ignores parent params), `_parent_of` (a GET item is a dependency of paths under it), `SIGN_OUT_WORDS`/`SIGN_OUT` (a non-admin POST sign-out is un-left-out only when the kept notes say sign/log out, chosen by `choose_by_words`, sorted last). `RULES_FLOOR` is 0.98. Tests: `tests/test_describe_real_apps.py`. R5e (`security/r5e-strict-csp`): `CONTENT_SECURITY_POLICY` is now `script-src 'self'`; `LEGACY_CONTENT_SECURITY_POLICY` (with `'unsafe-inline'`) only on `/legacy` (and `/` when no SPA build exists); the client summary route sends `client_summary.SUMMARY_POLICY` as a header because header and meta policies both apply. `workspace/controller.js` writes `data-act="..."` (plus `data-rule`, `data-framework`, `data-test`, `data-run`, `data-plan`, `data-section`, `data-token`) and `listenForActions(workspaceEvents.signal)` runs `ACTIONS[type][name]` from capture listeners for click/change/input/mousedown. Property assignments (`el.onclick = fn`) are fine under CSP. `tests/ui_smoke.cjs` serves `WORKSPACE_CSP`/`LEGACY_CSP` and records `Log.entryAdded` CSP violations as page errors; `test_response_headers` keeps those strings equal to the Python ones and fails on any `<tag ... on*="` in `frontend/src`. `BrowserWriteProtection` adds `Permissions-Policy`, COOP `same-origin`, CORP `same-site` (`tests/test_response_headers.py`). The "DNS rebinding window" note under verified sites is out of date: `fetch_proof` already pins the address. F2 browser journeys (plan: `docs/status/plan-f2-browser-journeys.md`), batches 1–5 merged: contract `BrowserStep`/`BrowserJourney`/`fill_source` and journey thresholds in `contracts/load_model.py`; k6 rendering in `generator/k6_renderer.py` (`browser_journey_js`, `perfagentStep` prints `PERFAGENT_STEP {j,s,ok,ms,error}` when `PERFAGENT_VERIFY=1`, tags `pa_flow`/`pa_step`); `runner/process_environment.browser_fill_environment` passes only referenced `PERF_FILL_*`; CI export strips browser checks; `per_flow` in the aggregator, journey verdicts and the report section. Batch 5: practice shop HTML journey `/shop/login` (cookie `practice_session`, path `/shop`) → `/shop/search?q=` → POST `/shop/cart` → `/shop/cart` → POST `/shop/checkout` → `/shop/orders/{id}`; counters `browser_logins`/`browser_orders`. `tests/test_practice_shop_journey.py` walks it in real Chrome with k6 (k6 locators are strict, so pick one element, e.g. `li:first-child .add-to-cart`). Batch 6: `runner/browser_try.py` (`try_journeys(model, content, *, browser_path, data_filename, data_content)` runs a wrapper `export * from './loadtest.js'` that keeps only `pa_flow` scenarios as per-vu-iterations 1×1, `--log-format raw -e PERFAGENT_VERIFY=1`; `step_lines`, `journey_results` give per step `status` ok/failed/not_run and a `screenshot` data URL from `perfagent-try-<j>.png`, which `perfagentStep` writes on a failed step in verify mode; data cells and fill values are hidden). `POST /api/scripts/{id}/browser-try` (local only, editor, `run` rate limit, audit `script.browser_tried`, `JOURNEY_BROWSER_MISSING`). Readiness: `Browser for journeys` and `journey_values` (`_journey_values_check`). Tests: `tests/test_browser_try.py` (real Chrome run included). Batch 7 (F2 complete): Review section `#reviewJourneysOverview`/`#journeysPanel` drawn by `renderJourneys()` in `workspace/controller.js` (`JOURNEY_LIMITS`, `STEP_KINDS`, `STEP_FIELDS`, `fillSource`, `newJourneyStep` resets a step to the fields its kind uses, `dropEmptyBrowser` keeps `browser` while pages or journeys remain, journey rules hidden from the rule list); Verify row `data-item="browser"` (hidden without journeys, optional, not in `checklistState`) with `#browserTryBtn` (`data-act="try-browser"`), `tryInBrowser`/`renderBrowserTryRow`, results in `#browserTryResult` (screenshot only when it matches a PNG data URL). Styles: `.journey-*` in `workspace.css`, `.browser-try-shot` in `workbench.css`. Smoke: 4 checks plus `review-journeys` and `verify-try-in-browser` screenshots. Guide: feature 119; tracker row 74. Still to do: a live journey on a real app.

## UI refinement review fixes (17 December 2026)

Branch `ui/review-fixes`, after a review of batches 2–6:
- `format.ts`: `formatPercent` never rounds a non-zero rate to 0% (two significant digits under 1%, `<0.01%` below that); `formatTick(value, step)` labels chart axes; `formatDuration` picks ms or s after rounding.
- `GET /api/home/queue` in `app.py`: recent (8), attention (20, last 7 days, not passed or errored, not stopped), drafts, latest Git check per provider, latest push result per project and active local runs, each filtered with `project_grants` through `notifications._restrict`. Registered in `project_access._WORKSPACE_ROUTES` and `docs.py`. `HomeQueue.tsx` uses it plus `/api/projects` and `/api/external-runs`.
- `copy.ts`: `runVerdict` returns `'error'` ("Run error", fail tone) for crashed runs; Home and Runs compare verdict values, not labels. Named AI buttons (`askAiWhy`, `askAiChecks`, `askAiData`, `askAiImprove`, `askAiChange`).
- `ExternalRunRow.finished_at` (migration `0026`, backfilled, indexed with `org_id`) is set once by `update_run` when a conclusion is stored; notifications order and filter by it. Migration `0025` downgrade uses `batch_alter_table`.
- Notification bell: per-item read ids in `perfagent.notifications.read` until every unread item is open; external desktop-alert links open a new tab; a desktop alert consumes the started-run marker.
- Checks: ruff, pytest 1,572, Vitest 167, smoke 577.

## UI refinement batch 6, items 6–10

The notification bell stores per-project preferences in this browser and namespaces hosted preferences by organization and member. The feed returns the 90% budget warning only for authorized admins and owners. Saved Runs filters are browser-local and project-scoped. The workspace supports a keyboard shortcuts sheet and hosted report links explain the existing project access requirement. [UI refinement plan](status/plan-ui-refinement.md)

## UI refinement batch 6, items 1–5

Home draws attention from saved reports, unapproved plans, external run tracking, and the latest recorded Git file checks. Provider access is checked when the user runs the existing recheck action. Audit links are built from existing saved records and known GitHub commit URLs. The report API supplies the previous saved result for the same plan, mode, target, and environment. The existing rerun route loads the saved script into Verify, with a new release label left for the user to choose. [UI refinement plan](status/plan-ui-refinement.md)

## UI refinement batch 5

Runs reads measured duration from the saved snapshot. Imported k6 summaries retain duration when the artifact records it. The external run API exposes measurements from the linked result, scoped to the same organization and plan. Verify names explicitly failed smoke-test rules and links to the saved report. The workspace also shares a dialog close control and focuses the page heading when navigation changes screens. [UI refinement plan](status/plan-ui-refinement.md)

## UI refinement batch 4

`frontend/src/copy.ts` holds shared action labels, response-check wording and run verdicts. External run APIs include `report_verdict` from the saved result. CI pipeline conclusions and report readiness describe pipeline progress separately from the load-test verdict. [UI refinement plan](status/plan-ui-refinement.md)

## UI refinement batch 3

The compact header puts Search, Help and theme controls under More. Review shortcuts scroll on small screens, and Describe wraps request values in a scrollable table. Successful request samples supply their observed status to the check editor. `frontend/src/format.ts` provides shared measurement formatting for React and the workspace controller. AI settings unwrap provider errors to identify refused credentials. [UI refinement plan](status/plan-ui-refinement.md)

## UI refinement batch 2

`api/notifications.py` projects project-scoped audit and external-run records into one feed. The hosted read watermark is stored on the member's organization row via migration `0025_notifications_seen`. Jenkins records with a plan ID can be linked to their project. Older records without that link remain in Activity.

`NotificationBell.tsx` uses the shared workspace update channel and browser permissions. The dashboard and status bar share the active-run poll in `workspace/activeRuns.ts`. The active-run response includes the latest virtual user count. [UI refinement plan](status/plan-ui-refinement.md)

## UI refinement batch 1

`frontend/src/components/Toasts.tsx` owns timed confirmations and exposes `notify` through the controller bridge. The stack follows native modal dialogs so Git results can be read and dismissed while the dialog is open. Save to Git returns a commit URL for recognized GitHub remotes. GitHub reuses its prelaunch check. Azure uses a local, rate-limited recheck endpoint that compares the selected script with file metadata from one Azure Repos revision.

Report layout now uses the release decision in the hero and puts the decision card directly below it. Verify has one primary action. Live run shows the test name and an enabled danger action while the run is active. The next batch covers the notifications bell and status bar live run. [UI refinement plan](status/plan-ui-refinement.md)

Batch 1 review fixes (branch `ui/batch-1-fixes`): the release decision leads the report hero only for `ready` or `blocked`; `needs_evidence` (every run without budgets) keeps the run's own headline, capacity answer and reasons, plus a quiet "No release decision yet. <reason>" line. `releaseDecisionMarkup(decision, titleId, {reason})` hides the card's repeated reason in the report. Toasts de-duplicate by kind and text, and `dismissStaleErrors()` runs in `showView`. The "Saved" toast stays only in `saveWorkspaceDraft`; redundant Watch actions removed. Checks: Vitest 153, smoke 537.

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

## gRPC streams (10 December 2026, Claude Code, local)

`feat/grpc-streaming`. `GrpcStep.streaming` ("none" | "server" | "client" | "both"), `messages` (client/both, 1-50; `message` must then be empty), `listen_seconds` (1-300) and `min_replies` (server/both only); a listening step refuses `grpc_p95_ms`/`grpc_p99_ms` rules (k6 records no `grpc_req_duration` for a stream ended by its deadline). `check_proto` compares the rpc's `stream` keywords with the step's type. Renderer: `GRPC_STREAM_DECLS` (`perfagentGrpcStream` returns a Promise: `count`, last `message`, `matched` for the reply check, numeric `status`, since stream errors carry plain codes and `grpc.Status*` are objects; with `listening`, code 4 at the stream's own `timeout` counts as OK). k6 cannot cancel a stream and `client.close()` does not end it (the iteration never finishes), so listening uses the stream `timeout` param, capped by `PERFAGENT_GRPC_LISTEN_MAX_MS` (1000 in `short_sessions`). A journey with a stream is `export async function` and runs its body in `await (async function () { ... })()` because `group()` refuses async functions without k6's experimental `async-metric-context`; journeys without streams are unchanged. The Verify wrapper's default is async: async journeys are tagged `pa_verify` (via `exec.vu.metrics.tags`) and awaited, others keep `group('verify__…')`; `_journey_of(tags)` reads both. `_attach_session_errors` keeps "status X" when k6 gave no message; Verify suggests changing the call type when a single call ends INTERNAL/UNIMPLEMENTED (what grpcio answers to a unary call on a stream method). Review now resolves `${name}` in gRPC message(s) and metadata. Practice: `StreamPrices`, `RecordPrices` (TradeSummary), `WatchPrices`, `TickPrices` (endless, 200 ms), 64 workers. UI: `StepGrpc` call type select, messages list, listening time, reply count; `setGrpcStreaming` and `parseMessageList` in `reviewModel.ts`. Tests: `tests/test_grpc_streaming.py` (real Verify across all stream kinds plus a unary journey, failed streams, a live stream reconnecting over several iterations, exported script `k6 inspect`). Note for tests: the generated script writes `summary.json` itself, so a test's `--summary-export` must use another name. **Not yet done:** per-message timing, sending messages over time (all are written at once), streams in request-rate plans and hosted runs.

## Security review and batch 1a fixes (11 December 2026, Claude Code, local)

`feat/security-review`. Plan: `docs/status/plan-security-ai-speed.md` (security review, rate limiting, AI factory and costs, caching, guardrails, AI evaluation, AI review after generation, app speed). Findings: `docs/security/review-2026-12.md` (6 high, 10 medium, 11 low; organization isolation held up). Batch 1a fixed: `generator_js` writes `randomFrom` items with `json.dumps`; `BrowserWriteProtection` refuses, in local mode, any Host other than localhost / 127.0.0.1 / ::1 / `PERFAGENT_ALLOWED_HOSTS` / trusted-origin hosts (400, websocket close 1008; `tests/conftest.py` allows `testserver`); `DataFile.filename` goes through `safe_runner_data_filename` and `source_format` is one of `DATA_FORMATS`; redaction gained `is_secret_key` (word-split names, `_NOT_SECRET_TAILS` such as `token_url`), cookie headers, HAR/Postman name-value items, escaped JSON, Bearer anywhere, AWS/GitHub/Slack/Google/Stripe keys, PEM blocks, IBAN, `+` phone numbers and one-way URL userinfo; `GuardedProvider` restores identifiers before a secrets-only output scrub (`redact_text(identifiers=False)`); `safe_error` keeps AI failures to type and attempt count in traces, chat state and logs; `guardrails/collection.slim_collection` trims a pasted HAR to its requests in chat; chat collections are capped at 5 MB. Tests: `tests/test_security_fixes_1a.py`, `tests/test_browser_security.py`. Review incident: one empty trace row was written to the `.env` database by a review agent (left for the owner). Batch 1b (`feat/security-1b`): `publish` clones with `--config core.symlinks=false` and `--`, `_repository_links` + `_refuse_replacing_links` stop an export that would write through or replace a mode-120000 path (also when a linked folder makes `mkdir` fail); `_SSH_URL` user part must start alphanumeric; Gatling `_scala()` escapes every literal and `_comment()` flattens comments, non-numeric status checks are dropped; JMeter `_literal()` writes `$` as `${__char(36)}`, `_gen_to_jmeter` maps only known generators with integer arguments, `_x()` escapes quotes; `defusedxml` is a dependency and both XML readers use `forbid_dtd=True`; `MAX_SCRIPT_BODY_CHARS` (4 MB) on script upload and edit. Also `fix/saved-plan-tolerance`: the plan list reads `test_name` from raw JSON (`_stored_test_name`) and an app-wide `ValidationError` handler answers 422 with the reason (one owner plan from 2026-12-03 has rate stages 4→6 against a 3 req/s target; left untouched). Batch 1c (`feat/security-1c`): `project_access._EXECUTION_ROUTES` (preflight, explore, Jenkins) are refused in managed mode, the script run route is in `_PROJECT_ROUTES` (editor) behind `require_local_execution`, and `_ORGANIZATION_WIDE` routes need `grants.whole_organization`; `Principal.email` from `X-PerfAgent-Email` ties `accept_invitation` to the invited address (`perfagent_invitations_require_email`), and `accept_path` is `/sign-in#invitation=` (frontend reads the hash first); git `_Git._safety()` (protocol allow-list, no redirects when hosted), `GIT_LFS_SKIP_SMUDGE`, hosted `validate_target` needs an allow-list and global addresses; `ManagedEgress` requires `is_global` (`allow_private` for tests); `targets.fetch_proof` pins the checked address with `sni_hostname` and streams 4 KB; CSP and HSTS in `BrowserWriteProtection`; health trimmed when hosted; Query bounds on list limits; guardrail debug logs counts and a hash; AI keys are `SecretStr`. Findings 5 and 6 were corrected to latent (the hosted route allow-list already refused them). Deferred: 10 (OAuth client secret) to the secret store work. Batch 1d (`feat/security-1d`): *Security scans* job in `release-checks.yml` runs pip-audit (orjson PYSEC-2026-4403..4406 ignored, no fix yet), npm audit (high), bandit `-ll -ii` (reviewed `# nosec` on the k6 and Locust Jinja environments, the k6 download and the worker socket folder; keep the reason on its own line, bandit reads words after `nosec` as test IDs) and gitleaks over full history (`.gitleaks.toml` allow-lists `tests/`, frontend test files and `docs/guides/integrations.md`). The gitleaks step has not run yet, so its first CI run may need an allow-list entry. Batch 2 (`feat/rate-limits`): `api/rate_limits.RateLimit` middleware sits inside `WorkspaceAccess` (so `state.principal` and `state.organization` key the counters; local mode uses one `local` key) and refuses with 429 + `Retry-After`. `_ROUTES` maps write routes to kinds (ai, fetch, upload, run, invitation, publisher); every non-GET `/api/` request also counts as `write`. Token buckets in `RateLimiter` (per process, 20k keys max); a refused request consumes nothing. Settings `perfagent_rate_limits_enabled` and `perfagent_rate_limits` (overrides, 0 = off); `tests/conftest.py` turns limits off and `tests/test_rate_limits.py` turns them on per test (including a check that every listed path is a real route). `/api/organization/usage` returns `rate_limits`, shown read-only in `MembersDialog`. Not done: shared store for several servers. Batch 3a (`feat/ai-factory`): `providers/factory.py` replaces `openai_provider.py`/`anthropic_provider.py`. `build_provider()` returns `GuardedProvider(RoutedProvider(settings))`; the router reads the job from `tracing.current_step()` via `STEP_JOBS` (planning, describe, reports, review), takes `models_for(job)` (`PERFAGENT_AI_MODELS`, else `PERFAGENT_AI_MODEL`, else `LLM_PROVIDER` + model; then `PERFAGENT_AI_FALLBACKS[job]` or `["default"]`), and on a failure records a trace (`safe_error` + next model) and tries the fallback. All adapters are built in `__init__` so a missing key still raises `ValueError` at `build_provider()` (callers fall back to rules on that). One `ModelAdapter` over Instructor for every provider: OpenAI SDK with base URL for openrouter/gemini/ollama/compatible (ollama and compatible use `Mode.JSON`), `AzureOpenAI`, `Anthropic`/`AnthropicBedrock`/`AnthropicVertex`, `instructor.from_bedrock` (boto3, optional). `extract_usage` reads Bedrock dict usage. Router `name` is the planning provider, so `/api/plan` still reports `guarded:openai`. Tests: `tests/test_ai_factory.py`. No live call to the new providers yet (no keys). Batch 3b (`feat/ai-costs`): `ai_prices.py` (`DEFAULT_PRICES`, longest-name match, `provider:model` and `provider:*` keys, saved overrides in `<home>/ai-prices.json`, unknown = None, never a guess); `Usage` gained `provider` and `price_known`. Migration `0020_trace_costs` adds `job`, `provider`, `cost_usd` (nullable = unknown), `project_id`, `plan_id`, `run_id` to traces. `tracing.AISubject` middleware reads project/plan/run ids from the path; `tracing.attribute()` tags a request's traces after a test is created (`create_plan`, chat build); narrate calls `set_subject(run_id=...)`. `GuardedProvider` records provider and priced cost, and calls `ai_budget.check_budget()` before sending (raises `AIBudgetReached`); `RateLimit` refuses AI routes with 403 and the budget message. The cap is org limit `max_ai_cost_usd_per_month` (whole dollars). `api/ai_costs.py`: `GET /api/ai-costs` (month, 6-month history, by job/model/project, top runs; job falls back to `job_for_step(step)` for older traces), `GET/PUT /api/ai-prices` (PUT local only). Frontend: `components/AiSpend.tsx` as the *AI spend* tab on Activity, price table editor inside it. Tests: `tests/test_ai_costs.py`, smoke check `AI spend shows the month...`. Batch 3c (`feat/ai-settings`): `api/ai_settings.py` `GET /api/ai-settings` (jobs with model and fallback, `_provider_state` builds each provider's client offline to report what is missing, `_address` shows base URL or region, never keys) and `POST /api/ai-settings/test` (only configured models; `GuardedProvider(make_adapter(...))` in a 2-worker pool with a copied context and a 30 s wait; failures map to `_HINTS` by error type plus `safe_error`). Both need `require_role(..., "admin")` (local = owner), are on the hosted allow-list, and the test counts as an `ai` rate-limit request. Frontend `components/AiSettings.tsx` on `AdminPage`. Tests: `tests/test_ai_settings.py`, smoke checks for the card and a test click. Batch 3 done. Batch 4a (`feat/caching`): `guardrails/cache.py` stores replies in `ai_cache` (`AICacheRow`, tenant table with RLS, migration `0021_ai_reply_cache`, which also adds `traces.saved_usd`). Only `CACHEABLE_STEPS` (explain_script, explain_validation, narrate, ask_about_run, ci_analysis); Describe, suggestions, drafting, chat never. Key = sha256(org, `RoutedProvider.cache_identity()` models, response model name + schema, system, redacted user). `GuardedProvider` looks up after redaction and before the budget check; a hit records a trace with status `cached`, cost 0, `saved_usd`; a miss stores the raw (pre-restore) reply; both go through `_finish` (restore, scrub). `/api/ai-costs` counts `ok` and `cached` (`SERVED`) and returns `cached_calls`, `saved_usd`. `ModelAdapter.prompt_cache` (anthropic only, `perfagent_ai_prompt_caching`) sends the system prompt as a block with `cache_control`; `Usage` gained `cache_write_tokens`/`cache_read_tokens`, priced at 1.25x/0.1x input. `/api/ai-settings` returns `cache`; `DELETE /api/ai-cache` (admin). Tests: `tests/test_ai_reply_cache.py`. 4b: `_FrontendAssets.file_response` sets `public, max-age=31536000, immutable` on `_HASHED_ASSET` names and `no-cache` on others; `_spa_html()` now returns an `HTMLResponse` with `no-cache`. Stored run summaries and a parsed spec/HAR cache were measured and left out (numbers in `docs/status/plan-security-ai-speed.md`). Tests: `tests/test_static_caching.py`. Batch 4 done. Batch 5 (`feat/guardrails-5`): `guardrails/injection.py` has `find_injections` (patterns: ignore_instructions, new_role, reveal_prompt, chat_markup, role_label (needs instruction words, so YAML `system: x` is not flagged), exfiltrate, hide_from_user), `quote_injections` (wraps spans in «quoted data: ...», keeps the text), `DATA_NOTICE` (appended to every system prompt), `hosts_in` and `remove_unverified_links`. `GuardedProvider.structured` order: redact → find/quote injections on the redacted text → input cap (`perfagent_ai_max_input_chars`, refused before sending, trace status `blocked`) → cache lookup (key uses the sent system/user) → budget → call → output cap (`perfagent_ai_max_output_chars`, on `model_dump_json`, traced as `blocked` with tokens) → `_finish` (restore, then `_remove_unverified_hosts` with allowed = hosts in the original user and system prompts; if removal breaks validation (for example `token_url`), raises `AIGuardrailError`; then the secrets scrub) → trace with `guard`. Per call `last_guard`; per provider `flagged`, `blocked_hosts`, `guard_report()`. `plan_summary.guardrail_summary(provider)` adds `flagged`, `blocked_hosts`, `warning` to the old redaction summary (assist routes and plan routes use it; the controller's `showGuardrail` and the conversation's guard bar show the warning). `providers/factory.local_only_problem` (`perfagent_ai_local_only`; ollama/compatible only, base URL host must resolve to loopback/private/link-local via `is_private_address`) is checked in `RoutedProvider._adapter` and in the AI settings test; `/api/ai-settings` returns `guard` and puts the local-only refusal in `problem`. Traces gained `guard_json` (migration `0022_trace_guard`; written only when something happened). `guardrails/report.guardrail_report(run_ids, plan_id)` and `GET /api/runs/{run_id}/guardrails` (matches the saved result id, its live run id and the run's plan id; viewer in `_PROJECT_ROUTES`). Frontend: `components/RunGuardrails.tsx` under *Ask about this run* on the report, and a *Guardrails* note in `AiSettings.tsx`. Tests: `tests/test_guardrails_5.py`; `test_security_fixes_1a` now expects an invented host to be removed. Smoke checks for the report section and the settings note. Batch 6 (`feat/ai-eval-6`): `plan_set._check_script` (`script_valid`, default on: `generator.render(model, 'k6')`, then `validate_script` only if `k6_binary.find_k6()` finds k6, never provisioning) and `_check_think_time` now needs 0.5–30 s; `CaseResult.model` keeps the drafted plan for the judge. `evaluation/metering.Meter` wraps a provider and sums calls, tokens, priced cost (unknown price → `unpriced_calls`) and seconds. `evaluation/judge.py`: `CRITERIA` (journeys_realistic, names_clear, load_fits_goal, checks_meaningful; 0–2), `judge_plan` with step `eval_judge` (job review). `evaluation/compare.py`: `configured_models`, `provider_for` (one model, no fallback, local-only respected), `evaluate_with(set, provider, cases, judge=)` adds `usage` (+ per case) and `judge`, `compare_models`, `format_comparison`. CLI `run.py`: `--models all|a,b`, `--judge`, `--judge-model`, routed through `_run_models`. `history.save_result(..., model=)` stores `model`, `usage`, `judge_score`; `score_drops` (≥ 0.05 against the previous run of the same set/planner/model) and `latest_by_model`; `/api/ai-quality` returns `models` and `drops`, shown in `AiQuality.tsx`. Tests: `tests/test_ai_evaluation_6.py`. Batch 7 (`feat/ai-review-7`): `planner/improve.py` `RULES` (`_share_sign_in` → `once_per_user` on a POST sign-in first step that saves a value; `_add_checks` → `json_path exists` for saved JSON fields when a step has no checks; `_fresh_values` → generators for email/name/username keys and email-looking values in POST/PUT/PATCH bodies, never on sign-in paths; `_save_value` → POST /things then /things/<literal id> gets `Extract(var=thing_id, path='id', inferred=True)` and `${thing_id}`; `_think_time` → 1–3 s outside 0.5–30 s, not for rate-based load). `rule_suggestions` edits a deep copy, revalidates, drops anything that adds a blocking review finding or changes nothing, and uses `diff_dicts` (falls back to the title as the change label, since the diff ignores `once_per_user`). `ai_suggestions` (step `framework_review`, job review) returns title/why/instruction only. Routes `POST /api/plans/{plan_id}/improvements` and `/improvements/ai` (editor; the AI one is an `ai` rate-limit kind, audits `plan.improvements_suggested`). Frontend `components/review/PlanImprovements.tsx` under the Review plan assistant: rules accept their `proposed`, AI ones *Preview change* through `/api/plan/{id}/refine`; accepting checks the plan is unchanged since the suggestion and drops the other rule suggestions (they were computed on the old plan). Tests: `tests/test_plan_improvements_7.py`; smoke checks list and accept. Batch 8 (`feat/app-speed-8`):
- **`api/timing.py`:**
  - Engine cursor listeners count queries per request through a contextvar.
  - `RequestTiming` (pure ASGI, outermost, `/api/` only) adds `Server-Timing`, keeps in-process stats by route template, and logs `request.slow` above `PERFAGENT_SLOW_REQUEST_MS`.
  - `GET /api/timings` is admin only.
- **`fastjson.loads`:** stdlib `json.loads` since 17 Dec (orjson 3.13.0 has PYSEC-2026-4403..4406, no fix; 4403 is key-cache poisoning in `loads`). `tests/test_fastjson_safety.py` fails if any module imports orjson. It is used for every `report_json` read and for k6 output lines.
- **`RunResultRow` summary columns:** `run_status`, `run_mode`, `is_sample`, `release_label` and `environment`.
  - The `before_insert`/`before_update` listener `_summarise_run` fills them through `run_summary()`.
  - Migrations: `0023_speed_indexes` (trace indexes) and `0024_run_summaries` (columns, backfill, org/created indexes). 0024 is idempotent, because an early 0023 had been applied to the owner's Postgres; see below.
- **SQL-only lists:** `rule_history.history_rows`, `release_timeline.build_timeline` and `list_runs` filter on the columns.
- **Evaluation in parallel:** `plan_set.run_set(workers=)`, plus `--workers` in `evaluation/run.py`. `Meter` is thread-safe.
- **Frontend:** a vendor chunk is set in `vite.config.ts`, and `ActivityPage` lazy-loads AiQuality and AiSpend.
- **Profiling tool:** `scripts/profile_api.py`. Numbers are in `docs/status/app-speed-2026-12.md`.
- **Tests:** `tests/test_app_speed_8.py`.
- **Incident:** a test imported `get_engine` at module level, which bypassed the conftest patch and opened the `.env` database. That upgraded the owner's Postgres to an early 0023 (trace indexes only, no data changed).
  - Fixed: the test now uses `models.get_engine()`, and conftest sets `DATABASE_URL` to a temp SQLite file as a second net. 0024 brings that database up to date on the next app start.

Release 0.5.1 is on `master`, tagged `v0.5.1` and pushed.

**Verify AI fix** (`feat/verify-ai-fix`):
- **Failed replies:**
  - In verify mode only, the generated script calls `perfagentFailedReply(name, res)` in the failure branch (`FAILED_REPLY_HELPER` in `k6_renderer.py`, added when the plan has HTTP steps). It prints `[PA_REPLY] <encodeURIComponent(JSON)>` with the name, status, content type and the first 2 KB of the body.
  - `verify_reply.attach_replies` (called in `preflight_script`) parses those lines and masks them: data-file cells and the OAuth secret become `‹hidden›`, then `redact_value`/`redact_text` run. It attaches `reply` to request rows by name and status, in order; a 200 that failed a check also gets one. Replies are never stored.
- **Diagnosis:**
  - `planner/verify_diagnosis.py`: `AiVerifyDiagnosis` (kind test|data|environment|app, cause, evidence, confidence, fix_title, instruction, next_step). The instruction is cleared unless the kind is `test`.
  - `weakening(before, after)` reports removed steps or checks, changed pass rules or requirements, and TLS turned off.
  - Route `POST /api/scripts/{script_id}/diagnose` (editor role; `ai` rate-limit kind; step `verify_diagnosis` → review job). It diagnoses against the frozen snapshot model, then runs `propose_change`, the refine core now shared with `/api/plan/{id}/refine`. Edited or imported scripts get a note and no proposal.
- **Applying a fix:**
  - `GenerateBody.approved_from` ("review" | "verify_fix") changes the `plan.approved` audit summary.
- **Frontend:**
  - `workspace/verifyFix.ts`: `diagnosisHtml`, an LCS `scriptDiff`, `replyHtml`.
  - In the controller: `diagnoseJourney`, `applyVerifyFix` (refuses if the script id, plan or unsaved Review edits differ; confirms weakening changes), `approveFromVerify`, `undoVerifyFix`, `openVerifyFixInReview`. *Open in Review* dispatches `perfagent:review-ask`, which `PlanAssistant` takes.
  - `showGenerated(j)` is pulled out of `doGenerate`.
  - CSS is in `workbench.css` (`.verify-ai*`, `.verify-reply`, `.verify-diff`, `.verify-fix-applied`).
- **Tests:** `tests/test_verify_ai_fix.py` (12, including a real k6 run against a local stub) and `verifyFix.test.ts`. Four smoke checks cover the failure → diagnose → apply → re-verify flow.
- **Next:** steps 3 and 4 are done (below).

**Verify AI fix, steps 3 and 4** (`feat/verify-ai-fix-2`):
- **Script fixes:** `planner/script_fix.py`.
  - `AiScriptFix` holds up to 8 `{old_text, new_text}` edits. Step `verify_script_fix` maps to the review job.
  - `apply_edits` refuses any edit whose text is not in the script exactly once.
  - `script_weakening` flags fewer `http.*(` calls or `check(` calls, a changed `thresholds` block, an added `insecureSkipTLSVerify: true`, or a new 4xx/5xx `r.status ===`.
  - Scripts over 60k characters get no proposal.
- **Routes:** `api/assist_routes._diagnose(script_id, journey, source=)` is the shared core.
  - A test-kind diagnosis on an edited or imported k6 script returns `script_proposal {content, summary, edits}`. Failures become `note`. Nothing is saved.
  - New route `POST /api/scripts/{script_id}/diagnose-run` takes `{result_id}`. It is registered in rate limits (ai), project_access (editor) and docs.
    - The run must belong to the script's plan; otherwise it returns 409, and also 409 when the run passed.
    - `verify_diagnosis.journey_from_run(report)` turns `per_endpoint`, `checks` and the failed verdict rules into a journey with a `run` context. `build_prompt` passes that context to the model, and the system prompt explains it.
  - `_failed_rows` is now the public `failed_rows`.
- **Frontend:**
  - `diagnosisHtml(result, index, scriptBefore)` renders `script_proposal` as a diff with **Save change and verify again**. `index` can be `'smoke'`.
  - In the controller:
    - `showSavedScript(j, content)` is shared with `ensureScriptId`. New functions `applyScriptFix` and `renderSmokeAi` (`#verifySmokeAi` in the smoke checklist row, keyed by run and script). `smokeDiagnosis` and `diagnosisFor(key)` are new.
    - `verifyFixNotice.kind` is `'plan'` or `'script'`, and a script undo saves `before` again.
    - `rememberSmoke` is exposed in actions, and `smokeDiagnosis` in properties. The outcome keeps `resultId` (= run id).
  - `scriptDiff` lists removed lines before added ones. `rememberSmoke` renders its box before the checklist hides it, so the outcome is no longer shown twice.
  - The verify AI CSS is scoped to `:is(.verify-inspector, .verify-smoke-ai)`.
- **Evaluation:** `evaluation/verify_set.py` with 15 cases in `verify_cases/`; case 08 is a smoke `run_report`.
  - Cases 09–15 (2026-12-12): a stale id from the data file, a 200 with an error body, an HTML sign-in page, a wrong capture that breaks the next step, a 201 vs 200 check, a value the test lacks, and a timeout.
  - `provider_diagnoser` runs the product's second pass (`sourced_instruction`) when the instruction uses a value missing from `available_values`.
  - The evidence check scores specific tokens.
  - Scores: rules floor 82% (80% right kind); gpt-4o 98% before the scorer fix, where the one miss was a correct paraphrase.
  - Checks: kind, evidence (60% of the words appear in the journey), instruction (`expect.mentions`) and not_weakening.
  - `rules_diagnoser` is the floor (91%: right kind, never names the fix).
  - Wired into `run.py --set verify`, `compare.evaluate_with` and `/api/ai-quality` (`SETS["verify"]`).
- **Tests:**
  - `tests/test_verify_script_fix.py` (8) and `tests/test_verify_eval.py` (4).
  - `test_verify_ai_fix` now expects no plan change for an edited script.
  - `verifyFix.test.ts` adds a script-change case.
  - Smoke: 4 new checks for smoke run → AI → script diff → save → re-verify.
- **Live run (2026-12-11, owner):** gpt-4o-2024-11-20 scored 100% (8/8 right kind), about 8.6k tokens in all, 1–3 s per case; saved with `--save`. The set is now too easy to tell models apart. Next cases to add: ambiguous 404 (wrong path or stale id), a 200 with an error body or an HTML sign-in page, a failure one step after a wrong capture, and a check expecting 200 when the site correctly returns 201.
- Smoke runs keep no reply bodies, so a smoke diagnosis works from counts only.

**Real use against the practice shop (2026-12-12, `fix/describe-real-use`, scratch server on a temp SQLite database, gpt-4o):**
- **Describe try:** GET /products and POST /auth/login worked; token and password were hidden.
  - `sample_request._fields` now lists secret-named leaf fields (names only) and still skips secret-named objects.
  - `tryModel.dottedPath` turns the AI's `items[0].x` into `items.0.x` (these were dropped before).
  - `check_suggest` prompt: dotted paths only, and no `not_contains` on common words.
- **Verify (planted bug: add to cart without product_id):**
  - `verify_help.suggest_fixes` now uses the connection hint only when there is no status. k6 sets `error_code` 1400–1599 on every 4xx/5xx, so real failures were labelled "did not answer".
  - The diagnosis context has `values_the_test_has`.
  - When a proposal's new review errors are `unresolved_value`, `_diagnose` calls `sourced_instruction` (one extra AI call) and refines again. In the real run this added `GET /products` saving `items.0.id`; after applying, Verify passed all 4 requests.
  - `apply_refine_controls` keeps step think time unless the instruction mentions think, pause, wait, delay or sleep.
  - The refine AI occasionally returns an invalid plan 3 times (InstructorRetryException). The diagnosis then shows with a "try again" note.
- **Smoke:**
  - Edited and imported scripts cannot run smoke tests, so smoke fixes are always plan changes.
  - Without replies, the AI guessed `cart_id` wrongly. Now `outcome.failedRequests` (error_rate > 0) shows **Verify and ask AI why** (`verifyThenDiagnose`: doPreflight, then diagnose the first failed journey). The run-based `diagnose-run` is kept for rule-only failures.
  - The prompt says not to guess fields without replies.

**Describe: Try one request** (`feat/describe-try-request`):
- **Backend:**
  - `try_request.py` and `POST /api/describe/try-request` (local only; `fetch` rate-limit kind; audited as `api.sampled`). It takes `target`, `method` (no DELETE), `path`, `query`, `headers`, `body` and `data_row`.
  - It sends once: no redirects, proxies or retries, 10 s timeout, 256 KB read. `${...}` tokens are filled through `request_data.resolve`; captured values that can't be filled are listed in `unresolved`.
  - It returns `request` (headers, secret query values and data values hidden), `response` (via `verify_reply.mask_reply`, which now takes a `limit`; 8 KB here) and `fields` (`sample_request._fields`).
  - `sample_request` (the one-request-with-data-file form) no longer requires a loopback target, only the project's own origin.
- **Frontend:**
  - `components/describe/tryModel.ts`: `sendTry`, `toAssertion`, `checkLabel`, `suggestionsFrom` (keeps status, json_path exists/eq/ne/gt/lt with numeric gt/lt, body_contains and not_contains; drops duplicates) and `suggestChecks` (sends the masked reply to `/api/suggest-checks`).
  - `TryExchange.tsx` with `tryExchange.css`.
  - Describe's `Check` type is wider, and `DescribeStart` uses `toAssertion`.
  - `RequestPanel` uses `sendTry` and switches to the Checks tab after a try.
  - Manual: `addEndpoint` rows have `[data-try-endpoint]`, `.endpoint-checks` and a hidden `.draftChecks` (JSON assertions, added in `readEndpoints`, saved and restored with Describe drafts).
  - The controller exports `endpointTryInput` and `addEndpointCheck`. `ManualTry.tsx` is portalled to `document.body` and mounted after `ManualBench`.
- **Tests:** `tests/test_describe_try_request.py` (stub site) and `tryModel.test.ts`. The smoke test covers the Quick start try → chip → AI suggestion flow and the Manual try → dialog → row checks flow. The AI quality and AI spend smoke checks now wait for their on-demand tabs.

**Release 0.5.2** (12 December 2026): Describe Try one request (both sides, AI checks), the Verify AI fix (plan and script fixes, smoke failures), the 15-case Verify evaluation set and the fixes from real use against the practice shop. `release/0.5.2` bumps the version; merged to `master` and tagged `v0.5.2` once CI on `develop` is green.

### Phase 11: Scope (dark) pass and quiet shared states

Reviewed every design shot in dark. Fixed accent overuse: ink disclosures and list names, surface-step selection with an accent rule (Review steps, integrations, Describe options), ruled notes in both themes, quiet Activity tabs, plain report links on Compare runs, neutral connection icons, off-white landing nav call to action in dark, and one ground for the guided flow in dark. Build, vitest 252/252 and smoke with light and dark shots pass.

Phase 11 follow-up: Home queue cards and stacked form pairs on mobile no longer double their gaps; Recent runs figures are tabular; the smoke test now captures `dashboard-lower-3` (Recent runs). Full pytest 2285 passed, 11 skipped; lint 0 errors (10 old warnings); vitest 252/252; smoke 0 failed checks. Ready for the owner to check before merging into develop.

### Phase 12: landing page rebuilt as one story

The landing follows one sample test from sentence to verdict. New: a full-width background trace in the hero; "One test, start to finish" (four steps, pinned frames, a filling rail) replacing the sentence-to-verdict band, the workflow cards and the AI principle; purposes with load shapes; the release budget merged with "A passing test can still block a release" (bars, threshold, slider) replacing the screenshot; a typed address health check. Smoke landing checks updated (journey, rail, purpose shapes, reduced motion). Build, vitest 252/252, lint 0 errors (10 old warnings), smoke 0 failed checks.
