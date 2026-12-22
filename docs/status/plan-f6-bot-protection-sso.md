# F6: bot protection and single sign-on on the client's site

Status: planned 21 December 2026 by the planner agent. This is item 6 of [plan-real-world-acceptance.md](plan-real-world-acceptance.md) §3b.

Goal: a test can get past the client's bot protection the way the client allows, and sign in many virtual users through their SSO, with MFA where it is on. It does this without hammering the identity provider. When bot protection blocks the load, Verify, smoke and the report say so in plain words. They do not show a wall of 403s.

**Out of scope here: PerfAgent's own sign-in.** Organization SSO and MFA for PerfAgent users is O5 in [plan-redesign-and-organizations.md](plan-redesign-and-organizations.md). F6 is only about signing in to the **client's site under test**.

## Problems found while planning

- **The client secret sits in the plan.** `ClientCredentialsAuth.client_secret` is stored in `load_model_json` and only masked when shown. F6 does not repeat this: every new secret is a `${env:PERF_FILL_*}` reference.
- **Plan headers are plain text.** `LoadModel.headers` values are stored as typed. The export swaps auth-like headers for `PERF_HEADER_<NAME>` (`gitexport/framework.py`), but the plan and the snapshot still hold the value. A bypass header must never be typed in.
- **CI may not ask for `PERF_FILL_*` values.** No file under `gitexport/` mentions `PERF_FILL_`. Batch 5 checks that the names journeys and env columns use reach `required_secrets`, and fixes it if they do not.
- **Sign-in runs per user but has no limit.** The sign-in helper (`auth_helper_js` in `generator/k6_renderer.py`) fetches one token per virtual user. Nothing caps how fast those sign-ins go, and there is nothing for user sign-in (only client credentials).
- **A block looks like any other failure.** A WAF challenge shows up as generic 403/503 errors. `planner/verify_diagnosis.py` then sends it to the AI as if the plan were wrong.

## What exists (reuse)

- **Hidden values.** `fill_source()` and `${env:PERF_FILL_NAME}` in `contracts/load_model.py`.
  - `browser_fill_environment()` and `k6_process_environment()` in `runner/process_environment.py` pass only the names a plan uses.
  - `k6_runner.py` adds those values to `_log_secrets`, so they are masked in logs.
- **Readiness checks.** `_journey_values_check` and `_rows_check` in `api/app.py`, shown by `frontend/src/workspace/readinessChecklist.ts`.
- **Sign-in helper.** `auth_helper_js` refreshes a token before it expires. `setup_func` and `_setup_js` run `run_once` steps once per test.
- **Browser journeys.** `perfagentFillEnv` and `perfagentSameOriginStrict` keep the browser on the site. `runner/browser_try.py` already runs a short headless k6 browser run.
- **Export.** `render_export_script`, `secret_guard` and the last-line "nothing secret in any file" scan in `gitexport/framework.py`.
- **Review.** `frontend/src/components/review/SignInHelper.tsx`.
- **Practice shop.** `practice_api/app.py` has `/auth/login`, `/auth/refresh`, `/oauth/token` (client credentials only), `/shop/login` and `/practice/stats`.

## Decisions

### 1. Bypass headers and allow-listing

- **Header values can name a hidden value.** A `LoadModel.headers` value may be exactly `${env:PERF_FILL_NAME}`. The plan stores only the name.
  - The renderer emits `perfagentFillEnv('PERF_FILL_NAME')`.
  - A literal value on a header that looks like a bypass header (`x-*bypass*`, `*waf*`, `*bot*`, `cf-access-*`, `x-akamai-*`) gets a Review warning: "Put this in .env as PERF_FILL_…".
- **New field `LoadModel.access`** (left out when unset, so old fingerprints stay the same): `{bypass_header: {name, env}, send_to: "target"}`.
  - The header goes only to requests on the target origin. It never goes to the identity provider or to other hosts.
  - Browser journeys send it with `page.setExtraHTTPHeaders`. That is safe because the same-origin route already blocks every other host.
- **Project default.** `settings_json["bot_bypass"] = {name, env}`. Review pre-fills new plans from it. It holds names only, never values.
- **Addresses to allow-list** (`runner/load_addresses.py`, `GET /api/projects/{id}/load-addresses`):
  - **Local mode:** the public address is looked up only when the user clicks "Find this computer's address". That makes one request to a documented echo service, and the UI says which one before the click.
  - **Hosted or managed:** the operator lists the addresses in the setting `PERFAGENT_EGRESS_ADDRESSES`.
  - **CI and regions (F3):** text explaining that hosted GitHub, Azure and GitLab runners use wide ranges that change. Prefer the bypass header, or use self-hosted runners with fixed addresses.
- **Detecting a bot block** (`generator/k6_bot.py`, JS added to every k6 script). It runs only on responses with status 403, 405, 429 or 503, or on HTML returned where JSON was expected. It looks at headers first, then the first 2 KB of the body. Vendor markers:
  - **Cloudflare:** `cf-mitigated: challenge`, or `server: cloudflare` with `cf-ray`, or "Just a moment...".
  - **Akamai:** `server: AkamaiGHost`, or "Access Denied" with "Reference #".
  - **AWS WAF:** `x-amzn-waf-action` (challenge or captcha).
  - **Azure Front Door:** `x-azure-ref` on a 403 with "The request is blocked".
  - **Imperva:** `x-iinfo` or "Incapsula incident".
  - **Generic:** a captcha iframe or `challenge-platform` on an API step.

  Each hit adds 1 to the counter `perfagent_bot_blocked{vendor, name}`.
  - Journeys check the page title and body for the same markers when a step fails.
- **Stop early.** Once 100 requests have gone and more than 20% are blocked, the test stops through `exec.test.abort` with the message "Blocked by bot protection (Cloudflare)". The runner sets `stopped_reason = "bot_protection"`.
- **Reporting.** `analyzer/report_evidence.py` and `report.py` add a finding: "Blocked by bot protection: Cloudflare challenged 312 of 4,000 requests on Search. Ask the client for a bypass header or to allow-list the load machines."
  - Verify and smoke show the same line. `verify_diagnosis.journey_from_run` marks the journey `blocked_by`, and the AI fix is not offered.
  - The client summary (F4) shows it as a caution: "the result is not about the site's speed".

### 2. MFA test accounts (TOTP)

- **New fill source `${totp:PERF_FILL_NAME}`.** The value is a base32 seed, and the code is made at the moment it is used. Defaults are RFC 6238: SHA-1, 6 digits, 30 seconds.
  - A plan may override digits (6 or 8), period (30 or 60) and algorithm (SHA-1 or SHA-256). These sit on `access.totp`.
  - Per-account seeds can come from a data column: `${totp:column}`. Data files are stored in PerfAgent's database, so Review warns, and the column is masked like other secret columns.
- **How k6 makes the code.** It uses `k6/crypto` `hmac('sha1', seedBytes, counterBytes, 'binary')`. k6 has no TOTP built in.
  - A small base32 decoder and the RFC dynamic truncation go in `generator/k6_totp.py` (about 30 lines of JS).
  - If fewer than 3 seconds are left in the current window, it waits for the next code.
  - Tests check it against the RFC 6238 SHA-1 vectors and against a Python standard-library `hmac` version.
- **API steps.** Any step body, header or form field may hold `${totp:…}`.
- **Journeys.** A `fill` step may type `${totp:…}`. The rule against typing a password in plain text treats it as hidden.
- **Replay rule.** Real identity providers refuse the same code twice for one account. So one account signs in at most once per code window. Readiness warns when users per account and sign-ins per window would break this.

### 3. Session reuse and the token pool

- **`LoadModel.auth` becomes a union** keyed on `kind`. `client_credentials` keeps working unchanged. Every kind gets `session`:
  - **`per_user`** (the default): each virtual user signs in once and reuses the token or cookie. It refreshes `refresh_before_seconds` before expiry, using the refresh token when there is one, and signs in again otherwise.
  - **`pool`**: `setup()` signs in `pool_size` accounts from the data file and returns their tokens. User n takes `pool[(exec.vu.idInTest-1) % pool_size]`.
    - If a refresh token is refused because another user already used it, that user signs in again with its pool account. Refresh tokens that work only once are why this is needed.
    - With several machines (S3) or regions (F3), each machine's `setup()` signs in only its share of the accounts. The share is picked by the same `idInTest` and segment rules F5 uses.
  - **`shared`**: one sign-in in `setup()` for the whole test. Only for tests shorter than the token's lifetime. Readiness fails otherwise.
- **New kinds:**
  - **`password`**: a sign-in request already in the plan (the app's own `/login`), marked as the sign-in step. Its token or cookie is extracted as today.
  - **`oidc_password`**: resource-owner password grant against `token_url`.
  - **`browser_capture`**: see section 4.
- **Sign-in rate cap.** The default is 5 sign-ins per second for each machine. The maximum is 50, unless the identity provider's origin is verified or in the managed allow-list.
  - The script spaces the sign-ins.
  - `setupTimeout` is set to the pool size divided by the rate, plus 30 seconds.
- **Tracking.** Sign-in requests get the tag `perfagent_signin`. Report evidence shows "Sign-ins: 200 (one per user), 0 failed".

### 4. OIDC and SSO flows for API tests

- **Order of preference shown in Review:**
  1. Client credentials, when the API accepts service tokens.
  2. The app's own sign-in request (`password`).
  3. **`oidc_password`**, only where the identity provider allows it for test accounts:
     - Keycloak "Direct access grants";
     - Okta's resource-owner password grant;
     - Entra ROPC, which only works without MFA or federation.
  4. **`browser_capture`**: the general answer for authorization code with PKCE, MFA and SAML.
- **`browser_capture` (the default for SSO sites).**
  - **Before k6 starts:** PerfAgent runs a short headless sign-in journey with the `browser_try` machinery. It signs in up to `pool_size` accounts (cap 500) at the sign-in rate cap. For each one it captures the chosen cookies, or the token read from `localStorage`/`sessionStorage` by key.
  - **Where the result lives:** a `sessions.json` file in the run folder. It is opened in the script's init stage, never stored in the database or the snapshot, masked in logs, and deleted when the run ends.
  - **When captured tokens expire mid-test:** users stop with "session expired" and the run says so.
  - **Future option:** refreshing through the captured refresh token, when the identity provider gives one.
- **Out of scope:**
  - Writing an authorization-code-with-PKCE flow by hand in k6 HTTP. Every provider's login HTML is different.
  - SAML for API load, except through `browser_capture`.
  - Push, SMS and WebAuthn/passkey MFA: use TOTP test accounts or the identity provider's MFA exemption for test accounts.
  - CAPTCHA solving.
  - Any way around bot protection the client did not give.
  - Locust, Gatling and JMeter output: they get a comment and an export warning. F6 is k6 only.

### Safety rules

- **The identity provider is never the load target.** Readiness fails when a step that repeats every iteration hits the identity provider's origin, unless the plan sets `access.idp_load_allowed`. That needs the origin verified (local) or in the managed allow-list (hosted).
- Sign-ins are capped by the rate cap above, and sign-in failures count in the error rate. When more than 50% of the first 20 sign-ins fail, the test stops with "Sign-in is failing; check the account values."
- Bypass headers, seeds, captured sessions and tokens never go into plans, snapshots, exports, logs, reports or AI prompts. The export's last-line scan also checks the `PERF_FILL_*` values present in the environment.

### Readiness (follows `_journey_values_check`)

- **`access_values` "Sign-in and access values".**
  - Every `PERF_FILL_*` name in headers, `${totp:}`, `oidc_password` and journeys must be set. This folds in today's journey-values check.
  - A TOTP seed must decode as base32.
- **`sign_in` "Sign-in plan".**
  - Pool size or rate against `setupTimeout`.
  - `shared` sessions against the token lifetime.
  - The TOTP replay rule.
  - The identity provider not being loaded.
- **`bot` "Bot protection".**
  - A warning when the latest Verify or smoke run of this version was blocked and there is no bypass header.
  - It fails after a run that stopped with `bot_protection` and nothing has changed since.

### F8 later

- Everything here is a name, never a value.
- F8 changes only the resolver. `browser_fill_environment()` becomes `plan_secret_values(model)`: it reads the secret store first and `.env` second, and returns the same `{name: value}`.
- The `client_secret` of client credentials moves to a `PERF_FILL_` reference at the same time.

## Batches

| Batch | Work | Files | Status |
| --- | --- | --- | --- |
| 1 | Practice shop: TOTP, OIDC and bot modes (below), with tests | `practice_api/app.py`, `practice_api/idp.py` (new), `tests/test_practice_sign_in_hurdles.py`, `docs/guides/practice-api.md` | Done. MFA accounts are `mfa001`–`mfa020`, not `user181`–`user200`, so the shared users.csv keeps working |
| 2 | Bypass header and bot detection: `${env:}` header values, `access.bypass_header`, `k6_bot.py`, early stop, report finding, Verify and smoke `blocked_by` | `contracts/load_model.py`, `generator/k6_renderer.py`, `generator/k6_bot.py`, `templates/k6.js.j2`, `runner/k6_runner.py`, `runner/process_environment.py`, `analyzer/report_evidence.py`, `analyzer/report.py`, `analyzer/client_summary.py`, `planner/verify_diagnosis.py` | Done. The early stop is judged per virtual user (more than 20% of its first 20+ requests), since k6 has no cheap global count. The F6 practice routes stay out of the shop's OpenAPI |
| 3 | TOTP, session reuse and pool: the auth union, `per_user`/`pool`/`shared`, rate cap, `setupTimeout` | `contracts/load_model.py`, `generator/k6_signin.py`, `generator/k6_renderer.py`, `generator/k6_data.py`, `planner/review.py` | Done. One `sign_in` kind covers the app's own sign-in and the OIDC password grant (form fields); TOTP in the sign-in MFA step and in journey fills (`${totp:…}`); body-wide `${totp:}` in other steps is left out |
| 4 | `browser_capture` and readiness: the pre-run capture, `perfagent-sessions.json`, the three checks, load addresses | `runner/browser_capture.py` (new), `runner/access_readiness.py` (new), `runner/load_addresses.py` (new), `runner/k6_runner.py`, `runner/validator.py`, `generator/k6_signin.py`, `api/app.py`, `api/projects.py`, `api/docs.py` | Done. Chrome signs `pool_size` accounts in (each at most once, spaced to the rate) and the sessions file is read in the script's init stage; Verify signs one in. Verify now passes the plan's `PERF_FILL_*` values too. `access_values` replaces `journey_values`. The identity-provider rule checks repeating steps that call the sign-in URL (plan steps cannot reach another origin). The bypass header default is saved on the project; Review pre-fills it in batch 6 |
| 5 | CI export: `PERF_FILL_*` names in `required_secrets`, the browser sign-in pre-step, allow-list warnings | `gitexport/framework.py`, `framework_files.py`, `templates.py`, `gitexport/browser_sign_in.py` (new), `runner/browser_capture.py` | Done. Header, bypass, sign-in and browser sign-in names are required CI secrets (journeys are not exported; generated data names stay in the data warning). `perfagent-capture.js` reads accounts from the test's CSV/TSV; `scripts/browser_sign_in.py` runs it from run-tests (sh and ps1), so `collect_k6` and every CI get it; the sessions file is gitignored and deleted after the test. The leak scan also checks the `PERF_FILL_*` values set where PerfAgent runs. Allow-list note when the export has regions and no bypass header |
| 6 | UI, docs and build | `SignInHelper.tsx` (Sign-in and access: bot protection, method picker), `BotProtection.tsx`, `SignInMethods.tsx` (account and browser sign-in), `reviewModel.ts`, `readinessChecklist.ts` (Sign-in and access row), Verify blocked banner (`controller.js`), Project settings bypass default, `schema.d.ts`, guide, `src/perfagent/web/spa` | Done. 613 smoke checks pass in real Chrome, including the new F6 check |

Each batch can be tested on its own. Batch 1 is first so batches 2 to 5 have a target on port 8010.

### Practice shop additions (port 8010, batch 1)

- **MFA accounts.** `mfa001` to `mfa020@practice.test` are MFA accounts, with their own `/practice/mfa-users.csv`. Their shared practice seed is the documented constant `PRACTICE_TOTP_SEED`; it is practice only and published in `practice-api.md`.
  - **API:** `/auth/login` returns 401 `{"mfa_required": true, "mfa_token": …}`, and `POST /auth/mfa {mfa_token, code}` returns the tokens.
  - **Browser:** `/shop/login` leads to `/shop/mfa` with a code field.
  - A code used once for an account is refused again within its window, as real identity providers do.
- **Practice identity provider under `/idp/`:**
  - `grant_type=password` on `/oauth/token`;
  - `/idp/authorize` with an HTML login form, PKCE S256 and a redirect with a code, swapped at `/oauth/token` with `grant_type=authorization_code`.
  - Reach it as `http://127.0.0.1:8010` while the target is `http://localhost:8010`. That gives a separate identity provider origin on the same port.
- **Bot mode.** `POST /practice/bot {mode: off|cloudflare|akamai|aws_waf|rate, bypass_header, bypass_value}`. It is cleared by `/practice/reset`, and `/practice/`, `/health` and `/idp/` are exempt.
  - Requests without the header get that vendor's markers: status, headers and challenge HTML.
  - `rate` returns 429 above N requests per second per client.
- **Sign-in counts.** `/practice/stats` adds `logins`, `mfa_logins`, `idp_logins` and `peak_logins_per_second`. Tests can then assert that sign-ins equal the users, not the iterations.

### Test strategy

- **Unit tests:**
  - TOTP JS against the RFC 6238 vectors, run with real k6;
  - bot markers for each vendor against captured fixtures;
  - the renderer emits no value, only `__ENV` names;
  - the export's leak scan catches a planted bypass value and a planted seed.
- **Real k6 against port 8010:**
  - bot mode `cloudflare` without the header stops early with `bot_protection`, and with the header passes;
  - per-user sessions sign in 20 times for 20 users over 3 minutes with tokens that last 60 seconds and refresh;
  - a pool of 10 with users that refuse reused refresh tokens;
  - an MFA journey through `/shop/mfa`;
  - `browser_capture` through `/idp/authorize`.
- Readiness and route tests in `tests/test_api_*`. A UI browser check on Review and Verify, in light and dark.

### Docs and owner checklist

- **New guide** `docs/guides/bot-protection-and-sign-in.md`. It explains:
  - what to ask the client for (a bypass header, or allow-listed addresses);
  - the vendor recipes (a Cloudflare WAF skip rule on a header, an Akamai bypass list, an AWS WAF scope-down, Front Door custom rules);
  - test accounts with TOTP seeds, and how to ask the identity provider team for rate headroom;
  - why the identity provider is never loaded.
- **Updates** to `docs/guides/integrations.md` (CI secrets), `docs/getting-started/owner-checklist.md` and `docs/model-handoff.md`, and the status pages.
- **Owner checklist items:**
  - try a real Cloudflare-fronted test site with and without the bypass header;
  - sign in to a Keycloak or Okta developer tenant with a TOTP test account, using `browser_capture` and `oidc_password`.

## Risks

- `k6/crypto` is deprecated in favour of WebCrypto. If it is removed, `k6_totp.py` switches to `crypto.subtle`, which is async.
- Vendors change their markers. Detection is a hint: an unknown block is still reported as plain 403s.
- Captured browser sessions can be tied to the machine's address or browser fingerprint. Then a capture on one machine fails on another: on S3, capture on each machine.
- Running `setup()` sign-ins on many machines multiplies the load on the identity provider. The cap is per machine, so readiness shows the total.

## Open questions and defaults

1. Should bypass settings be per plan or per project? Default: per plan, pre-filled from a project default that holds names only.
2. Should PerfAgent look up this computer's public address? Default: only on a click, with the echo service named first.
3. At what point should a block stop the test? Default: more than 20% blocked after 100 requests.
4. What is the default sign-in method for SSO sites? Default: `browser_capture`, with `oidc_password` offered when the identity provider allows it.
5. What is the default session mode? Default: `per_user`. A pool is chosen when accounts are fewer than users.
6. What is the sign-in rate cap? Default: 5 per second per machine, at most 50 unless the identity provider's origin is verified.
7. May TOTP seeds come from data files? Default: yes, with a warning and masking. `PERF_FILL_*` is recommended.
8. How big can a `browser_capture` pool be? Default: up to 500 accounts.
9. Should Locust, Gatling and JMeter get F6? Default: no, an export warning only.
10. Should the client-credentials `client_secret` move to a `PERF_FILL_` reference now? Default: no, it moves with F8.
