# F8: secret store and project environments

> **Internal.** Build plan for F8, written 23 December 2026 by the planner from a read of the code. It supersedes the design parts of [secret-store-plan.md](../development/secret-store-plan.md) (9 December 2026); the owner's decisions are recorded at the end of that file (all recommendations accepted).

**Core decision:** `${secret:NAME}` and `${env:PERF_FILL_NAME}` are two spellings of one value. A store secret named `API_KEY` reaches k6 as `PERF_FILL_API_KEY`, so F6, the export lists, CI secret mapping and the `.env` fallback all keep one set of names. Signed requests (HMAC) move to **F8.1**.

Three existing gaps this plan closes:
- Verify replies do not hide `PERF_FILL_*` values (`runner/validator.py:_hidden()` only passes the OAuth secret and data rows).
- AI redaction's `_APIKEY` pattern (`guardrails/redaction.py`) would rewrite a reference such as `${secret:API_KEY_FOR_PAYMENTS_PROD}`.
- An edited script could read any `__ENV.PERF_FILL_*` the run supplies and send it anywhere.

## 1. Corrections to the 9 December plan

1. Migration `0029_environments_secrets` (down_revision `0028_share_links`), following 0028: `if table not in inspect(...)`, `org_id server_default "local"`, RLS ENABLE, FORCE, DROP POLICY IF EXISTS, CREATE POLICY.
2. No FK to projects (like `share_links`); `api/projects.py` project delete removes the rows by hand.
3. Projects have only viewer and editor roles (`api/project_access.py:_OrganizationGrants`). Write routes are editor in `_PROJECT_ROUTES` plus `organizations.require_role(request, "admin")` in the handler; local mode `membership()` is owner, so it passes.
4. Hosted execution is already blocked by `require_local_execution`. Decision 3 becomes a guard in the managed path of `k6_runner.start_run`: refuse any plan that references a secret.
5. F6 already reads `${env:PERF_FILL_*}` (whole-value headers `k6_corr._HEADER_ENV`, `BypassHeader.env`, `fill_source`, TOTP seeds, env columns in made data) via `process_environment.browser_fill_environment`. The `PERF_SECRET_*` prefix is dropped.
6. The OAuth secret also passes through `k6_runner.start_run`, `_request_log_secrets`, the preflight in `api/app.py` and `framework.render_export_script` (`OAUTH_SECRET_ENV`).
7. Environment presets are in localStorage (`controller.js`, `perfagent.environments`) and `ProjectPresets.tsx` on project settings; the Environments card replaces that card, no new route.
8. `model.environment` is used by the release timeline (lowercased), `ci/release_gate.py`, share links, `framework.py` CI config and new-plan defaults. Environment matching ignores case; names are unique ignoring case.
9. "Move to secret store" is a server route (`adopt`), so the value never passes through the browser.
10. JMeter, Gatling and Locust renderers refuse plans with secret references in F8.
11. HMAC (`Step.signing`, the shop's signed endpoint, test vectors) moves to F8.1.

## 2. Design

### Data model (`db/models.py`, `TenantMixin`)

`ProjectEnvironmentRow` (`project_environments`): `id`, `project_id` (indexed), `name` (1–40), `name_lower`, `target_base_url`, `extra_origins_json` (sign-in / IdP origins, at most 5), `data_file_id`, `max_users`, `max_rps` (nullable), `production` (bool), `created_by`, `created_at`, `updated_at`. Unique `(org_id, project_id, name_lower)`.

`ProjectSecretRow` (`project_secrets`): `id`, `project_id`, `environment_id` (`""` = every environment), `name` (`^[A-Z][A-Z0-9_]{0,39}$`, so `PERF_FILL_`+name fits F6's limit), `purpose` (`request` or `apm`; only `request` is ever supplied to a run), `ciphertext`, `key_id`, `version`, `created_by`, `updated_by`, `created_at`, `updated_at`. Unique `(org_id, project_id, environment_id, purpose, name)`. No `hint` column (decision 2).

### Keys and encryption (`src/perfagent/secret_store/`)

- `keys.py`: setting `perfagent_secret_keys` (`SecretStr`), comma-separated base64 32-byte keys; first encrypts, all decrypt. Local mode without it: `<perfagent_home or ~/.perfagent>/secret.key`, created by a shared hardened helper `keyfile.py:load_or_create(path, generate, check)` (0700 folder, temp file then link, `O_NOFOLLOW`, owner uid, no group/other bits) that `github_connection._credential_key` also uses. Managed mode never uses the key file: routes 503, runs needing a secret refused, app still starts.
- Do not reuse the Fernet key shared by GitHub/Azure/git-push/APM tokens (no associated data, lives under `Path.home()`, no hosted supply). Those stay on Fernet in F8.
- `crypto.py`: AES-GCM, 12-byte random nonce, associated data `v1|org_id|project_id|environment_id|purpose|name`; store `base64(nonce||ct)` and `key_id` (first 8 hex of sha256(key)); `decrypt` picks by `key_id`, raises `SecretUnreadable`.

### Routes (`api/secret_store.py`; each in `_PROJECT_ROUTES` and `api/docs.py`)

| Route | Project role | Extra check |
| --- | --- | --- |
| `GET /api/projects/{project_id}/environments` | viewer | – |
| `POST /api/projects/{project_id}/environments` | editor | admin |
| `PUT /api/projects/{project_id}/environments/{environment_id}` | editor | admin |
| `DELETE /api/projects/{project_id}/environments/{environment_id}` | editor | admin; 409 while it has secrets unless `?with_secrets=true` |
| `POST /api/projects/{project_id}/environments/import` | editor | admin; body `{presets:{name:{target}}}` |
| `GET /api/projects/{project_id}/secrets` | viewer | – (name, environment_id, version, dates only) |
| `POST /api/projects/{project_id}/secrets` | editor | admin |
| `PUT /api/projects/{project_id}/secrets/{secret_id}` | editor | admin; replaces value, version + 1 |
| `DELETE /api/projects/{project_id}/secrets/{secret_id}` | editor | admin |
| `POST /api/projects/{project_id}/secrets/adopt` | editor | admin; "Move to secret store" |

- `adopt` takes `{plan_id, field, name, environment_id}`, `field` one of `auth.client_secret`, `headers.<name>`, `scenarios.<i>.steps.<j>.headers.<name>`. The server reads the plain value from `PlanRow`, encrypts it, rewrites the field to `${secret:NAME}` and saves the plan.
- `value: str` with no constraints; the handler checks length 1–8000; any 422 is built by hand without `input`.
- Every handler checks the row's `project_id` matches the path. Responses send `Cache-Control: no-store`.
- Audit: `secret.set`, `secret.replaced`, `secret.deleted`, `secret.adopted`, `environment.*`, name and environment name only.

### References (`contracts/secret_refs.py`)

- `${secret:NAME}` ≡ `${env:PERF_FILL_NAME}`. `env_name(name)`, `refs_in(model) -> set[str]` (PERF_FILL_ names).
- Allowed: plan and step header values (whole or inside text such as `Bearer ${secret:X}`), JSON body string values and `raw_body`, `auth.client_secret` (whole value), and every place F6 accepts `${env:PERF_FILL_*}` (`_FILL_ENV`, `fill_source`).
- Refused by a `LoadModel` after-validator: `target_base_url`, step `path` and `query_params`, `token_url` and sign-in URLs, assertions, extracts, names, thresholds, data-generator patterns, browser `goto` paths.
- Rendering (`generator/k6_corr.py`): `_HEADER_ENV` and `body_expr` accept both spellings; `_template_text` renders `${(__ENV.PERF_FILL_X || '')}`; literal `${` stays escaped so old plans render identically. `k6_renderer`: a reference `client_secret` reads `__ENV.PERF_FILL_X`; a legacy plain value stays on `PERF_OAUTH_CLIENT_SECRET`.
- JMeter, Gatling, Locust: `generate_script` refuses with 422 "Secrets can be used in k6 tests only for now" when `refs_in(model)` is not empty.

### Run-time resolution (`secret_store/resolve.py`)

`resolve(project_id, model, *, script_content, generated_unedited) -> Resolved(env, store_used, environment)`, for each name in `wanted_names(model) ∪ refs_in(model)`:

1. Managed or hosted run with any wanted name: 400 "Hosted runs cannot use secrets yet."
2. Environment whose `name_lower == model.environment.lower()`.
3. If found: that environment's row, then the project-wide row (`purpose=request` only).
4. Local mode only: `os.environ[PERF_FILL_NAME]` (today's `.env` behaviour).
5. Missing: 400 listing names and where to set each. Store holds the name but the plan has no environment: "Pick an environment for this test so the secret store can send NAME."
6. If any value came from the store, refuse unless: every origin the plan sends to (target, `token_url`, sign-in, MFA, refresh, browser sign-in sites) is the environment target's origin or an `extra_origins` entry; `peak_users <= max_users` and the rate is within `max_rps`; the script is unedited (`render(model,"k6")[1] == script_content`); and for full and smoke runs on a `production` environment, `RunOptions.confirm_environment` equals the environment name (else 409 `{needs_confirmation, environment}`).

Callers: `app.run_script` (passes `secret_env` to `start_run`; the runner never touches the DB), `api_preflight`, `api_browser_try` (`browser_try.py`), and `access_readiness.access_values_check` ("set in secret store (staging)" / "set in .env").

### Process and masking

- Values reach k6 only through `Popen(env=)` via `fill_env`.
- `RunState._log_secrets` gains every resolved value of 4+ characters plus base64, URL-encoded and JSON-escaped forms.
- `validator._hidden` and `preflight_script` hide `fill_env` values (fixes the existing gap).
- `run_checkpoints.checkpoint_run`, `_finish_report` and the live `run_status` response go through `run.scrub(text)`.
- `_fill_env`, `_oauth_client_secret` and `_log_secrets` are cleared in `_save_completed_run` after the report is saved (kept if finalising fails, for the retry).

### Export (`gitexport/framework.py`)

- `hidden_value_names` and `wanted_names` include `refs_in(model)`, so CI mapping, `secret_guard` and `required_secrets` work unchanged; references are not literals for `literal_secret_warnings` or `is_secret_header`.
- `render_export_script` uses `OAUTH_SECRET_ENV` only for a legacy plain `client_secret`.
- The plan environment's store values are added to the export's `forbidden` set (decrypted in memory only).
- Organization export: `ciphertext` and `key_id` in `organizations._DROPPED_COLUMNS`.

### AI redaction

- `redact_text` and `remove_secrets` leave a value that is exactly a reference (`^\$\{(secret|env):[A-Z0-9_]+\}$`) untouched.
- After planner, refine, improvements and edit: if `refs_in(output) - refs_in(input)` is not empty, 422 "The AI added a secret it was not given."

### B-4 fix

- The contract still accepts a plain `client_secret` so old plans and snapshots validate. New `secret_refs.plain_secret_fields(model)`.
- Draft PUT (`projects.save_workspace_draft`) replaces a plain value with `${kept:client_secret}`; `GET /api/plans/{id}` and drafts return the marker; plan save and approve swap it back from the saved `PlanRow`. A newly typed plain value is refused with 422 without echoing it.
- The migration scrubs `workspace_drafts.payload_json` (`auth.client_secret` becomes the marker).
- Existing plans keep their value until "Move to secret store"; readiness and Review warn "The client secret is plain text in this plan and in N saved versions." Snapshots are not scrubbed (decision 5).
- SignInHelper's password field becomes a picker: store name, `.env` name, or "Move to secret store".

## 3. Batches

| Batch | Scope | Depends on | Files |
| --- | --- | --- | --- |
| **B1 Store core** | Keys, crypto, tables, migration (with draft scrub), routes, org export, project delete | – | `config.py`, `secret_store/{keys,keyfile,crypto,store}.py`, `db/models.py`, `migrations/0029_environments_secrets.py`, `api/secret_store.py`, `api/project_access.py`, `api/docs.py`, `api/app.py` (router), `api/organizations.py`, `api/projects.py` (delete), `github_connection._credential_key` |
| **B2 References** | Syntax and allowed places, rendering, export, non-k6 refusal, AI redaction and invented refs | – (parallel with B1) | `contracts/secret_refs.py`, `contracts/load_model.py`, `generator/k6_corr.py`, `generator/k6_renderer.py`, jmeter/gatling/locust renderers, `gitexport/framework.py`, `guardrails/redaction.py`, planner/refine/improvements output checks |
| **B3 Run time** | Resolution, origin/limits/unedited/production checks, masking, clearing | B1, B2 | `secret_store/resolve.py`, `runner/process_environment.py`, `runner/k6_runner.py`, `runner/validator.py`, `runner/browser_try.py`, `runner/access_readiness.py`, `api/run_checkpoints.py`, `api/app.py` |
| **B4 B-4 and adopt** | Draft marker, plan GET/save, adopt route, plain-secret warning | B1, B2 (after B3 for `app.py`) | `api/projects.py`, `api/app.py`, `api/secret_store.py`, `runner/access_readiness.py` |
| **B5 Frontend** | Environments card, secrets table, import banner, SignInHelper picker, Insert secret, production dialog, API types, SPA build | B1, B4 | `components/ProjectEnvironments.tsx`, `ProjectPresets.tsx`, `controller.js`, `review/SignInHelper.tsx`, header/body editors, run flow, `api/schema.d.ts` |

APM moving to the store (`purpose=apm`) is optional and goes to F8.1 unless time allows; hosted APM stays off.

### Tests per batch

- **B1:** crypto round trip, wrong key, rotation, ciphertext copied to another org/project/name fails; key file too open, symlink, creation race; managed without key → 503 and app starts; no value in any response including 422; cross-project ids 404; org isolation; viewer refused writes; hosted editor without admin 403; org export has no ciphertext; project delete removes rows; migration upgrade/downgrade.
- **B2:** syntax and every refused place; golden renders and `workload_version` unchanged for plans without references; header, body, raw body and `client_secret` rendering; export `required_secrets`, guard and GitHub/Azure/Jenkins/GitLab mapping; non-k6 refusal; redaction keeps `${secret:API_KEY_FOR_PAYMENTS_PROD}`; AI-invented reference refused.
- **B3:** value only in `Popen` env (never command line, `loadtest.js`, snapshot, metadata, checkpoint, report, audit); masked in stderr (plain, base64, URL-encoded), preflight replies and live status; resolution order; `.env` never used when managed; missing names listed; no-environment message; origin mismatch (target, `token_url`, IdP); limits; edited script gets no store values; production 409 without or with a wrong confirmation; managed path refused; values cleared after report.
- **B4:** REV-24 and REV-40 (draft GET has no value); marker restore on save; new plain value refused; `adopt` rewrites the plan without returning the value; old snapshots still run.
- **B5:** fields never filled from the server; run blocked until the typed name matches; import banner; UI smoke.

## 4. Security review

| Threat | Covered by |
| --- | --- |
| Editor changes target or `token_url` to exfiltrate | Origin check |
| Editor edits the script to send `__ENV` elsewhere | Unedited-script check |
| Editor changes an environment's target | Environment writes need admin |
| APM keys named in a plan | `purpose=apm` never resolved for runs |
| Cross-tenant row swap | AES-GCM associated data plus RLS |
| 422 echo | Hand-built errors; test over-long, invalid UTF-8 and wrong-type values and grep every response |
| Value smuggled as a reference name | 40-char uppercase name regex; names are audited (accepted) |
| Target echoes a body containing the secret | Accepted editor-level risk; documented. Masking covers PerfAgent's own outputs |
| Same-user processes read k6's environment | Documented risk, unchanged |

**Must not ship:** any response, log, checkpoint, report, audit row, export or AI prompt containing a value (grep test across a full run); managed mode falling back to the key file or reading `.env` for runs; old plans rendering differently (`workload_version` drift breaks baselines); store values given to edited or imported scripts.

## 5. Owner-visible changes

CHANGELOG: project environments (target, limits, production with typed-name confirmation); encrypted secret store with `${secret:NAME}` in headers, bodies and the OAuth client secret, never shown, admins only in hosted; `PERF_FILL_*` names from the store with `.env` as local fallback; client secret no longer saved in plans (B-4) with "Move to secret store"; browser presets move into the project; exports list store secrets as CI secrets; JMeter, Gatling and Locust exports refuse plans that use secrets; hosted runs with secrets refused for now; Verify replies hide `PERF_FILL_*` values.

Docs: `docs/reference/operations.md` (`PERFAGENT_SECRET_KEYS` format, rotation, key id, lost key, managed 503, key file, backups); new `docs/guides/secrets-and-environments.md`; `bot-protection-and-sign-in.md` (store as an alternative to `.env`); `integrations.md` (required CI secrets); mark `secret-store-plan.md` superseded; `plan-f1-apm.md` APM note; `qa-2026-12-22/bugs.md` B-4 fixed; model-handoff and status pages.
