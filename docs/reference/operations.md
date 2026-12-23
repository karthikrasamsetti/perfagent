# Operations and API reference

[Back to PerfAgent](../../README.md)

## Database — SQLite or Postgres

One setting decides where everything is stored (plans, scripts, runs, reports, audit,
traces, saved integrations and chat conversations):

| `DATABASE_URL` in `.env` | Result |
|---|---|
| *(not set)* | SQLite — a local file `perfagent.db` (plus `perfagent_chat.db` for conversations). Nothing to install. |
| `postgresql://user:password@host:5432/perfagent` | Postgres — a shared database server, for hosting. |

**Switching to Postgres**

1. Create an empty database and a user that owns it (psql or pgAdmin):
   ```sql
   CREATE USER perfagent WITH PASSWORD 'choose-a-password';
   CREATE DATABASE perfagent OWNER perfagent;
   ```
2. Add the URL to `.env` (URL-encode special characters in the password, e.g. `@` → `%40`):
   ```
   DATABASE_URL=postgresql://perfagent:choose-a-password@localhost:5432/perfagent
   ```
3. Run `uv sync`, then start the app. It creates every table on first start — there is
   nothing to run by hand. Postgres starts empty; data in an existing `perfagent.db` is not copied.
4. Check it: open `/api/health` — it shows `"backend": "postgresql"` and
   `"schema_up_to_date": true`.

To go back to SQLite, remove `DATABASE_URL`.

**What is handled for you on Postgres**

- Timestamps are stored as UTC whatever the server's time zone is.
- Text longer than its column is trimmed instead of failing the request (Postgres enforces
  lengths; SQLite never did), and NUL bytes are removed.
- Connections are pooled (`DATABASE_POOL_SIZE`, default 5) and checked before use, so a
  database restart does not break the app.
- Chat conversations are stored in the same Postgres database (LangGraph's own tables).
  `CHAT_CHECKPOINT_DB` overrides where they go.
- The password is never logged or shown.

**Changing the schema (developers)**

Tables are managed by Alembic migrations in `src/perfagent/db/migrations/`. The app applies
them on start-up; a database created before migrations existed is adopted as it is.
When you change a model in `db/models.py`, write the migration:

```bash
uv run alembic revision --autogenerate -m "add X to Y"
```

Review the generated file and commit it. A test fails if the models and migrations disagree.

**Running the test suite against Postgres**

```bash
# PowerShell:  $env:PERFAGENT_TEST_DATABASE_URL="postgresql://user:password@localhost:5432/perfagent_test"
PERFAGENT_TEST_DATABASE_URL=postgresql://user:password@localhost:5432/perfagent_test uv run pytest -q -n auto
```

Use a separate, empty database for this. Each test gets its own schema, removed at the end.

---

## Organizations and data separation

Every customer record (projects, tests, scripts, runs, reports, audit entries, AI traces, saved settings and conversations) belongs to exactly one organization through an `org_id` column. The data layer enforces this, not individual endpoints ([`src/perfagent/tenancy.py`](../../src/perfagent/tenancy.py) and `TenantMixin` in `db/models.py`):

- Every ORM select, update and delete is filtered to the current organization.
- New records are stamped with the current organization; saving a record that belongs to another organization raises an error.
- Each HTTP request runs as one organization. In local mode that is the built-in `local` organization, so a single-user workspace needs no setup.
- In managed (hosted) mode, code that runs without an organization cannot read or write customer data at all; it fails instead of returning everything.
- `tenancy.unscoped()` lifts the filter for platform tasks that must see every organization. Use it only for that.

Upgrading creates the `organizations` table and assigns all existing data to `local`.

### Members and roles in hosted workspaces

In managed mode the sign-in gateway says who the person is; PerfAgent decides which organization and role each request acts in ([`api/organizations.py`](../../src/perfagent/api/organizations.py)):

| Role | Can |
| --- | --- |
| Viewer | Read projects, tests and reports |
| Member | Also create, change and run tests |
| Admin | Also invite people, change roles and remove members |
| Owner | Also grant or remove the owner role. Every organization keeps at least one owner |

- A request acts in the organization named by the `X-PerfAgent-Org` header, or the person's first organization. Asking for an organization you are not a member of returns 404.
- People listed in `PERFAGENT_WORKSPACE_MEMBERS` become owners of the local organization the first time they sign in, so existing deployments keep working.
- Someone who belongs to no organization yet can only call `/api/me`, accept an invitation or create an organization.
- Invitations are one-time tokens that expire after seven days; only a SHA-256 hash is stored.
- An invitation only works for the address it was sent to. The gateway must send the person's verified email in `X-PerfAgent-Email` (after stripping any client-supplied value); without it, accepting is refused with 403 and the invitation stays open. This is the default (`PERFAGENT_INVITATIONS_REQUIRE_EMAIL=true`). Set it to `false` only behind a gateway that cannot send a verified email: then anyone who holds the link can accept it, so treat invitation links as passwords.
- `PERFAGENT_PROJECT_GRANTS` still applies to the people it names; everyone else gets project access from their role (viewer reads, member and above edit).
- AI features spend the organization's AI budget, so they need the member role or higher (or an editor grant in `PERFAGENT_PROJECT_GRANTS`). Viewers get 403 on every AI route (script and validation explanations, *Ask about this run* and the rest).

### Export and deletion

Owners can download everything their organization owns as JSON (`GET /api/organization/export`, or **Members and invitations → Download all data**). Token hashes are dropped, and any key that names a secret (token, secret, password, credential, API key, `Authorization`, `Cookie`, session and the like, using the same check as the AI guardrails) is replaced with `[removed]`, as is the value of a `{"name": "Cookie", "value": ...}` pair. Text keeps everything except Authorization, Cookie and Bearer values, secret query parameters, logins in URLs and known key formats (AWS, GitHub, Slack, Google, Stripe, JWT, private keys). Owners can also delete a hosted organization (`DELETE /api/organization`) by typing its address name. Deletion is scheduled seven days ahead; any owner can cancel it until then (`POST /api/organization/deletion/cancel`). A background task then removes every project, test, run, report, setting, member and invitation in it, and nothing in other organizations. The built-in local organization cannot be deleted.

### Usage and limits

`GET /api/organization/usage` reports this month's runs, requests sent, AI tokens and cost, plus projects, tests and members. Owners can set optional limits (`PUT /api/organization/limits`): runs per month, virtual users in one run, requests per second in one run, and run length. A run that would exceed a limit is refused before it starts, with a message naming the limit and the planned value. All of this is under **account chip → Organization settings**.

### Sites you may test

In hosted mode, load only goes to sites the organization has proven it controls. An admin or owner adds a site's HTTPS address under **Organization settings → Sites you may test** (`POST /api/organization/targets`) and receives a one-time line such as `perfagent-verification=…`. They publish it at `https://<site>/.well-known/perfagent-verification.txt`, then choose **Verify** (`POST /api/organization/targets/{id}/verify`). PerfAgent fetches that one file over HTTPS, without following redirects, reading at most 4 KB, and only when every address the site resolves to is public. Private, loopback, link-local and other internal addresses are refused, so verification cannot be used to probe internal networks. Members and viewers see the list but not the token. Removing a site (`DELETE /api/organization/targets/{id}`) stops further hosted load to it.

Verify's readiness checklist reads `GET /api/scripts/{id}/readiness` (load engine, target, test data, journeys, last Verify test and smoke run). Hosted readiness accepts a target when it is a verified site of the current organization or listed for the project in `PERFAGENT_MANAGED_TARGET_ORIGINS`. It also shows an **Organization limits** check against the owner's limits. Hosted execution itself still waits for the isolated Linux runner; until then these checks show what would be admitted.

### Defence in depth

- **PostgreSQL row-level security** (migration `0017_row_level_security`): every customer table has a policy that only returns or accepts rows whose `org_id` matches the organization the transaction declares. The app declares it at the start of each transaction, so even raw SQL cannot cross organizations. Run PerfAgent as an **ordinary database role**: superusers and roles with `BYPASSRLS` skip every policy. SQLite has no row-level security; the ORM filter protects it.
- **Every route is tested against another organization**: `tests/test_cross_organization_routes.py` seeds one organization with marked records and calls all documented routes as another with those IDs. No response may contain the marker and no record may change. A companion test switches the filter off to prove the check catches leaks. New routes are covered automatically.
- CI runs the whole suite on PostgreSQL with row-level security as an ordinary role.

### Client share links

Hosted workspaces can make read-only client links (`/share/<token>`, [guide](../guides/share-with-client.md), [`api/share_links.py`](../../src/perfagent/api/share_links.py)). It is the one page that serves customer data without sign-in, so:

- **Gateway:** pass `GET` and `HEAD` on `/share/*` through to PerfAgent without asking for a sign-in. PerfAgent itself lets through only exactly `/share/` plus a 43-character token. Any other `GET` or `HEAD` under `/share/` gets the same not-found page as an unknown link, without reading the database; other methods still need the gateway's headers.
- **Client addresses:** opens are limited per client address (30 a minute) and per link (120 a minute), in each process. Behind a proxy, run uvicorn with `--proxy-headers --forwarded-allow-ips=<proxy address>`, or every client shares one limit.
- **Storage:** only the token's SHA-256 is stored. The page is stored with the link (up to 1.5 MB) and deleted on revoke or expiry; ended links are forgotten after 90 days. Raising `RENDER_VERSION` in `share_links.py` retires every stored page at once.
- **Logs:** the server's access log shows `/share/…` instead of the token.
- **Off switch:** an admin can turn links off for the organization (`PUT /api/organization/sharing`); scheduling the organization's deletion also stops them.

### Secret store

Projects keep environments and encrypted secrets ([guide](../guides/secrets-and-environments.md), [`secret_store/`](../../src/perfagent/secret_store/)). Values are sealed with AES-GCM; the sealed value is tied to its organization, project, environment and name, so a copied row does not open elsewhere.

- **Keys:** `PERFAGENT_SECRET_KEYS` holds comma-separated base64 keys of 32 bytes (`python -c "import os,base64;print(base64.b64encode(os.urandom(32)).decode())"`). The first key seals new values; every key opens. To rotate, put a new key first, keep the old one until every secret has been replaced, then remove it. Each value records which key sealed it (first 8 hex characters of its SHA-256).
- **Local workspaces** without the setting use `<PERFAGENT_HOME or ~/.perfagent>/secret.key`, made on first use with owner-only permissions; PerfAgent refuses a key file or folder that other users can read or write.
- **Hosted workspaces** never use the key file. Without `PERFAGENT_SECRET_KEYS` the store is off: adding or replacing a secret answers 503 and runs that need a secret are refused; the rest of the app works. Hosted runs that use secrets are refused in this version anyway.
- **Backups:** the key is not in the database. Back it up separately; if it is lost, every secret must be set again.
- **Roles:** in hosted workspaces only admins and owners can change environments and secrets; everyone with project access sees names, never values. Changes are in the audit log by name only. The organization export leaves out sealed values.
- **Errors:** validation errors (422) on every route give only the field and the problem, never what was sent.

## API reference

Interactive docs are at **`/docs`** (and the raw OpenAPI file at `/openapi.json`). The page
loads Swagger UI from cdn.jsdelivr.net, so it needs internet access; its Content-Security-Policy
allows exactly those two files and the page's own inline script (by hash). Every
endpoint is documented — what it does, what it returns — and sorted into groups:

| Group | What is in it |
|---|---|
| Conversation | The multi-turn planning chat |
| Projects | Projects, the sample project (`GET /api/sample-project`, `POST /api/projects/{project_id}/describe/sample`) and Git push access |
| Planning | Draft a plan, import endpoints, saved plans, load shape, suggested checks |
| Request data | Data file upload, field sources, request preview |
| Scripts | Generate, upload, download, validate, pre-flight |
| Runs | Start, watch, stop, logs |
| Reports & history | Report, download, saved reports, trend |
| SLA profiles | Saved pass/fail rule sets |
| Git · Jenkins · Integrations | Save/import tests, run in Jenkins, remembered details |
| Observability | Audit log, AI usage, AI call traces |
| System | Health, supported tools |

Each endpoint also carries an **access level**, published in the OpenAPI file as `x-access`
(and `x-uses-ai` for calls that spend tokens):

| Level | Meaning |
|---|---|
| `read` | Only reads stored data. |
| `write` | Creates or changes stored data. |
| `run` | Sends real requests or load to the system under test. |
| `integrate` | Talks to Git or Jenkins with credentials supplied in the call or saved for the project. |

The agent does not enforce these itself — sign-in and permissions belong to the hub that
hosts it — but a gateway or a role system can read them to decide who may call what.
All of this lives in one file, `src/perfagent/api/docs.py`; a test fails if an endpoint is
added without documenting it there.

## Observability — logging, audit & tokens

- **Structured logging** (structlog) — readable on the console, JSON in `logs/perfagent.log`;
  records workflow steps and counts, never secrets or bodies.
- **Run logs** — k6's own output (threshold crossings, the checks summary, and your script's
  `console.*` messages) is streamed live during a run and **saved with the report** for later.
- **Audit trail** — a durable record of consequential actions (plan created/approved, script
  generated, **run started** with target + peak VUs, **run finished** with verdict, Git push,
  Git import), shown as an **Activity log** in the UI and at `GET /api/audit`.
- **Token usage** — every AI call's tokens + rough cost are captured, shown as a **session
  total chip** in the top bar and **per-action** in the activity log.
- **AI-call tracing** — each real LLM call recorded with step · model · tokens · **latency** ·
  status, shown in a **Traces** view (`GET /api/traces`) for debugging the AI steps.

## Safety notes

> [!WARNING]
> **Only run load against systems you own or have explicit written permission to test.**
> Generating load against systems you don't control can cause outages and may be illegal.

- The human approval gate sits **before** any load is fired — always review the plan first.
- Start with low user counts and short durations on any new target, then scale up.
- Sensitive data is redacted before it reaches the LLM; extend detectors in
  `guardrails/redaction.py` for your environment before pointing at production-adjacent data.
- **Skip TLS verification** is for test/dev hosts only — never enable it against production.
