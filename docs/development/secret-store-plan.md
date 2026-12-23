# Plan: secret store, project environments and signed requests (R2, SCR-1)

Status: **superseded by [plan-f8-secret-store.md](../status/plan-f8-secret-store.md)** (23 December 2026). The owner answered the questions (all recommended, see Decisions).
Written 2026-12-09 from a read of the code; no code has changed yet.

## What exists today

- `cryptography>=44` is already a dependency, so no new package is needed. There is no encryption-key setting yet.
- Plans hold secrets as plain text: `auth.client_secret` and fixed auth headers sit in `PlanRow.load_model_json`, so they are also copied into `ScriptSnapshotRow` and into the `workload_version` hash.
- Two patterns already work and can be reused:
  - The OAuth client secret already reaches k6 as `PERF_OAUTH_CLIENT_SECRET` through `process_environment.k6_process_environment`.
  - Run logs are already masked by `RunState._log_secrets`.
- Environment presets live only in the browser (localStorage, see `ProjectPresets.tsx`), and `model.environment` is a free string.

## Commit 1: data model, key and API (backend only)

### Encryption key

- Add the setting `perfagent_secret_keys`: base64 32-byte keys, comma-separated. The first key encrypts; every key can decrypt, which allows key rotation.
- In local mode, with the setting unset, use the key file `<perfagent_home or ~/.perfagent>/secret.key`:
  - create it with `O_CREAT|O_EXCL` and mode 0600, inside a folder with mode 0700;
  - if creation races with another process, re-read the file the other process wrote;
  - if the file's permissions are too open, fix them.
- In managed mode, never fall back to the key file. If the key setting is missing, the secret routes return 503 and runs that need a secret are refused. The app itself still starts.

### Encryption

- Use AES-GCM, with associated data `org_id|project_id|environment_id|name`. This stops an encrypted value from being copied to another organization's row and still decrypting.
- Store `base64(nonce || ciphertext)` together with a `key_id`: the first 8 hex characters of sha256(key).

### Tables

Migration `0020_environments_secrets` follows `0019_approved_targets`. On PostgreSQL it enables and forces row-level security on both tables, like 0019.

`project_environments`:

| Column | Notes |
|---|---|
| `id`, `org_id` | |
| `project_id` | FK, delete cascades |
| `name` | 1 to 40 characters |
| `target_base_url` | |
| `data_file_id` | may be empty |
| `max_users`, `max_rps` | may be empty |
| `created_at`, `updated_at` | |

Unique: `(org_id, project_id, name)`.

`project_secrets`:

| Column | Notes |
|---|---|
| `id`, `org_id` | |
| `project_id` | FK, delete cascades |
| `environment_id` | `""` means every environment |
| `name` | must match `^[A-Z][A-Z0-9_]{0,63}$` |
| `ciphertext`, `key_id` | |
| `hint` | |
| `version` | |
| `created_by`, `updated_by` | |
| `created_at`, `updated_at` | |

Unique: `(org_id, project_id, environment_id, name)`. `environment_id` uses `""` instead of NULL because NULLs are always distinct in a unique constraint, so NULL would allow duplicate project-wide secrets.

The organization export drops `ciphertext` and `key_id`. Deleting a project deletes both tables' rows.

### Routes

All routes are under `/api/projects/{project_id}/`. Each goes into `_PROJECT_ROUTES` and the docs, as viewer for GET and editor for everything else.

- `environments`: GET, POST
- `environments/{id}`: PUT, DELETE
- `environments/import`: POST, copies the browser presets into the project
- `secrets`: GET, POST
- `secrets/{id}`: PUT, DELETE

Rules for these routes:

- **Values are write-only.** No response ever contains a value, only `name`, `hint`, `version` and dates.
- **Rows must match the path.** Every handler checks that the row's `project_id` equals the `project_id` in the path.
- **Validation errors must not echo the value.** `value` is a plain `str`, with its length checked in the handler, because FastAPI's 422 responses include the input.
- **Changes are audited by name only.**

## Commit 2: references, running, masking, export and HMAC

### References in plans

- A plan refers to a secret as `${secret:NAME}`.
- References are allowed only in:
  - header values;
  - the body and the raw body;
  - `auth.client_secret`;
  - `signing.secret`.
- References are refused in paths, query strings, target URLs, assertions, extracts and names, because k6 copies URLs and names into samples and reports.

### Rendering

- Each reference renders as `(__ENV.PERF_SECRET_NAME || '')`.
- Scripts and snapshots hold only references. Values never enter `workload_version`, so they never affect it.

### Running

1. Find the environment that matches `model.environment`.
2. Look for a secret for that environment first, then for a project-wide one. If any secret is missing, refuse the run with 400 and name it.
3. Check that the target, and the OAuth token URL, have the same origin as the environment's target.
4. Enforce the environment's limits.

Values reach k6 only through `Popen(env=…)`. They are never passed on the command line, written to `loadtest.js`, or stored in snapshots or metadata. They are cleared when the run ends.

### Masking

- Run logs mask each value and its base64 and URL-encoded forms.
- The report and the checkpoint are scrubbed before they are saved.
- AI redaction keeps `${secret:…}` references intact and refuses references the AI invents.

### Export

Exported scripts read `__ENV.PERF_SECRET_*`, and these names are listed as required secrets in the export.

### Signed requests

Add `Step.signing`:

- algorithm: `sha256` or `sha512`;
- `secret`: a `${secret:NAME}` reference;
- secret encoding: text, base64 or hex;
- header and prefix;
- output: hex or base64;
- timestamp header and format;
- `string_to_sign`, built from the tokens `{method} {path} {query} {body} {body_sha256} {timestamp}`.

Multipart bodies are refused. The script builds the body string, signs it with `k6/crypto` `hmac`, and sends exactly that string. A Python reference signer provides the test vectors. The practice shop gets `POST /api/signed/orders` for an end-to-end check.

## Commit 3: the Environments screen

- Add a project route `/projects/:id/environments`. It shows one card per environment: target, data file, max users and max req/s. Each environment has a table of its secrets, and there is an "All environments" group.
- Secrets are entered in password fields with Replace and Delete. Fields are never filled in with the saved value.
- The browser presets move into the project:
  - an import banner offers to add them;
  - "Forget browser presets" removes them from the browser.
- The controller's preset functions read from and write to the API instead of the browser.
- In Review, add:
  - an *Insert secret* picker;
  - *Move to secret store* for plain-text values;
  - a Signing editor on each step.

## Tests

- **Encryption:** round trip, wrong key, a value copied to another organization or project, the key-file permissions and the creation race, and managed mode without a key.
- **API:** no value in any response (including 422s), hints, cross-project IDs, cross-organization isolation.
- **References:** syntax, refused places, and unchanged fingerprints for old plans.
- **Runner:** the value reaches `Popen`'s env, and never the command line, script, snapshot, metadata, checkpoint, report or audit log. The value is masked in stderr.
- **Origin and limits:** a mismatched origin is refused and environment limits are enforced.
- **Export and AI:** neither ever contains a value.
- **HMAC:** test vectors, rendering, and multipart refused.

## Risks

- The key file sits next to the database, so it only protects leaked database dumps. If the key is lost, every secret has to be set again.
- Other processes run by the same OS user can read a process's environment.
- Old plans and snapshots still hold plain-text secrets unless they are scrubbed.
- Imported k6 scripts keep their own `__ENV` variables.

## Questions for the owner

1. In hosted mode, who may set secrets: any editor, or admins only?
2. Should the screen show the last 4 characters of long values, or only "set"?
3. Should hosted runs that use secrets be refused in the first version? The Docker worker has no safe way yet to pass values.
4. Should secrets be sent only to their environment's site? Recommended: yes. This means a plan must pick an environment before it can use secrets.
5. Should plain-text secrets be scrubbed from existing snapshots? Snapshots are meant to be immutable.
6. Is it fine to refuse secrets in URL query strings for now? This blocks APIs that take a key in the URL.
7. Should a production environment need an extra confirmation, or be blocked from load?

## Decisions (owner, 23 December 2026)

The owner accepted every recommendation:

1. In hosted mode, only admins (and owners) may set secrets.
2. The screen shows only "set", never any characters of a value.
3. Hosted runs that use secrets are refused in the first version, until the Docker worker can pass them safely.
4. Secrets are sent only to their environment's site; a plan must pick an environment before it can use secrets.
5. Existing snapshots are not scrubbed; they stay as they are and the screen warns about plain-text values.
6. Secrets in URL query strings are refused for now.
7. A production environment needs an extra confirmation where the person types the environment's name before load starts.
