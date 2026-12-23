"""API documentation — every endpoint described in one place.

The interactive docs (/docs) and the OpenAPI file (/openapi.json) are built from this
module. Each endpoint gets:

  - a GROUP (tag), so the docs read as a handful of areas instead of one long list;
  - a one-line summary and a plain-English description;
  - an ACCESS LEVEL — what kind of thing the call does. Project membership and account login are not provided by the agent;
    the admin overview separately requires a configured token.
    the levels are published in the OpenAPI file as `x-access`, so a gateway or a
    future role system can decide who may call what without re-reading the code;
  - whether it USES AI (spends tokens), published as `x-uses-ai`.

Routes pick their entry up with ``**doc("GET", "/api/...")`` in the route decorator.
tests/test_api_docs.py fails if an endpoint has no entry here, or an entry has no
endpoint — so the docs cannot drift from the code.
"""

from __future__ import annotations

from dataclasses import dataclass

API_TITLE = "AI Performance Testing Agent"

API_DESCRIPTION = """\
Plan, generate, run and report performance tests. **The AI drafts and explains; code
decides and measures; a person approves** before any load is sent.

**The flow**

1. *Conversation* or *Planning* — describe the test; the AI drafts a plan.
2. *Request data* — choose where each request value comes from (fixed, data file, generated).
3. *Scripts* — the approved plan becomes a script (deterministic: same plan, same script).
4. *Runs* — the script is run with k6 and measured live.
5. *Reports & history* — verdict, diagnosis and comparison with earlier runs.

**Access levels** (published per endpoint as `x-access`; not enforced by the agent itself)

| Level | Meaning |
|---|---|
| `read` | Only reads what is already stored. |
| `write` | Creates or changes stored data (plans, scripts, files, conversations). |
| `run` | Sends real requests or load to the system under test. |
| `integrate` | Talks to an outside system (Git, Jenkins) with credentials supplied in the call. |

Endpoints marked **Uses AI** spend tokens with the configured provider; what is sent is
redacted first (secrets, personal data, hosts).
"""

# Group name -> description. The order here is the order in the docs.
TAGS: list[dict] = [
    {
        "name": "Organizations",
        "description": "Who is signed in, the organizations they belong to, members and their "
        "roles (owner, admin, member, viewer), and invitations.",
    },
    {
        "name": "Conversation",
        "description": "The multi-turn planning chat. Builds a draft plan with the user; "
        "never generates a script or sends load.",
    },
    {
        "name": "Planning",
        "description": "Draft a plan from a form, import endpoints from a spec, reopen saved "
        "plans, and shape the load and the response checks.",
    },
    {
        "name": "Request data",
        "description": "Where each value in a request comes from: a fixed value, a column of "
        "an uploaded data file, or a value generated fresh per request — and a "
        "preview of the requests that will be sent.",
    },
    {
        "name": "Scripts",
        "description": "Turn an approved plan into a script, bring your own script, and check "
        "a script before running it.",
    },
    {"name": "Runs", "description": "Start, watch and stop a live k6 run."},
    {
        "name": "Reports & history",
        "description": "The verdict and report of a run, saved reports, trends across runs, "
        "role-scoped run history, metric trends and flow coverage.",
    },
    {"name": "SLA profiles", "description": "Reusable sets of pass/fail thresholds."},
    {
        "name": "Git",
        "description": "Save a test to a Git repository as a ready-to-run framework, and "
        "import tests back. Tokens are used for the one call and never stored.",
    },
    {
        "name": "Jenkins",
        "description": "Run a saved test in Jenkins and follow the build. Credentials are "
        "sent with each call and never stored.",
    },
    {"name": "Integrations", "description": "The non-secret Git and Jenkins details remembered per plan."},
    {"name": "Observability", "description": "Audit log, AI token usage, AI call traces and Prometheus metrics."},
    {"name": "System", "description": "Health of the app and its database, and what it can do."},
]

ACCESS_LEVELS = {
    "read": "only reads stored data",
    "write": "creates or changes stored data",
    "run": "sends real requests or load to the system under test",
    "integrate": "talks to an outside system (Git / Jenkins) with credentials from the call",
}


@dataclass(frozen=True)
class EndpointDoc:
    tag: str
    summary: str
    description: str
    access: str = "read"
    uses_ai: bool = False
    returns: str = "Successful response"


def _e(tag, summary, description, access="read", uses_ai=False, returns="Successful response"):
    return EndpointDoc(tag, summary, " ".join(description.split()), access, uses_ai, returns)


ENDPOINTS: dict[tuple[str, str], EndpointDoc] = {
    ("GET", "/api/timings"): _e(
        "Organizations",
        "Request times per route",
        "For each API route since this server started: requests, average and slowest time, and "
        "average and most database queries per request. Paths are route templates; no IDs are "
        "kept. Every API response also carries a `Server-Timing` header. Admins only.",
        "read",
        returns="`slow_request_ms`, `routes` (method, route, count, avg_ms, max_ms, avg_queries, max_queries, errors).",
    ),
    ("DELETE", "/api/ai-cache"): _e(
        "Organizations",
        "Clear the AI reply cache",
        "Forget this organization's stored AI replies, so the next explanation, report narrative or suggestion asks the model again. Admins only.",
        "write",
    ),
    ("GET", "/api/ai-settings"): _e(
        "Organizations",
        "AI settings",
        "The model and fallback for each AI job (planning, describe, reports, review), and every supported provider: whether it is used, whether what it needs is set, and the address it calls. Keys are never returned. Admins only.",
        "read",
    ),
    ("POST", "/api/ai-settings/test"): _e(
        "Organizations",
        "Test an AI model",
        "Send one short request to a model set for a job or as a fallback (`model`, as `provider:model`), through the same guardrails and AI budget as other calls. Answers whether it connected, how long it took, and on failure a plain reason without the provider's error text. Admins only.",
        "write",
        uses_ai=True,
    ),
    ("GET", "/api/ai-costs"): _e(
        "Reports & history",
        "AI spend",
        "What AI calls cost this organization in one month (`month=YYYY-MM`, default this month): the total, calls, tokens and calls whose model has no known price, the monthly AI budget if one is set, the five months before, and the spend per job, model, project and the ten most expensive runs. Costs come from the AI price table.",
        "read",
    ),
    ("GET", "/api/ai-prices"): _e(
        "Reports & history",
        "AI prices",
        "The price table used for AI costs, in US dollars per million input and output tokens: PerfAgent's list prices and this workspace's saved changes. A model with no entry has no price; its cost is shown as unknown.",
        "read",
    ),
    ("PUT", "/api/ai-prices"): _e(
        "Reports & history",
        "Save AI prices",
        "Replace this workspace's saved price entries (`prices`: model name or `provider:model` to `[input, output]` dollars per million tokens). List prices stay underneath. Local workspaces only; in hosted workspaces the operator edits `ai-prices.json`.",
        "write",
    ),
    ("GET", "/api/ai-quality"): _e(
        "Reports & history",
        "AI quality",
        "Scores of the plan, Describe and report evaluation sets without AI (computed now), saved evaluation runs with their failed checks (`python -m perfagent.evaluation.run --save`), and AI calls, tokens and estimated cost over the last 30 days, per AI step and per test created.",
        "read",
    ),
    ("GET", "/api/projects/{project_id}/release-timeline"): _e(
        "Reports & history",
        "Release timeline",
        "One entry per release label and environment, newest first: the release decision (ready, blocked or needs evidence) of the latest full run of each test for that release, its p95, error rate and throughput, and the change in p95 from the previous release of the same test.",
        "read",
    ),
    ("GET", "/api/projects/{project_id}/data-files"): _e(
        "Request data",
        "Test data files",
        "Every data file a test of this project uses: name, columns, rows and when it was uploaded; the tests that use it, how each hands out rows, whether its newest script has the current rows, and for 'each row once' tests the rows the latest full run needed and the rows left. Values are never returned.",
        "read",
    ),
    ("POST", "/api/projects/{project_id}/data-files/{data_file_id}"): _e(
        "Request data",
        "Replace a data file's rows",
        "Uploads new rows for a data file the project's tests use. The file keeps its name and id; the new file must parse in the same format and keep every column the tests use. Refused when tests in another project use the same file. Verified scripts keep the rows they were made with until the script is generated again.",
        "write",
        returns="`file`, `warnings`.",
    ),
    ("POST", "/api/plans/{plan_id}/plan-from-result"): _e(
        "Planning",
        "Draft a test from an imported result",
        "For a report-only test that holds an imported k6, JMeter, Gatling or Locust result: creates a new test in the same project whose requests are the result's request names that state a path (GET /api/cart, /login or a full URL), weighted by how often each ran, with the success statuses seen and a load at the measured throughput. Other names are returned in `unmatched` to add in Review. No AI and no traffic.",
        "write",
        returns="`plan_id`, `project_id`, `test_name`, `requests`, `unmatched`.",
    ),
    ("GET", "/api/plans/{plan_id}/capacity"): _e(
        "Reports & history",
        "Capacity from past runs",
        "Every load stage of this test's finished full runs (last 40) that was measured and judged against its whole-test p95 and error-rate rules: load, throughput, p95, error rate and whether it stayed within the rules. Also the highest load proven within the rules, the lowest load that broke them, and whether a lower load failed in another run. Nothing is extrapolated; no AI.",
        "read",
    ),
    ("POST", "/api/plans/{plan_id}/improvements"): _e(
        "Planning",
        "Suggest improvements to a plan",
        "Fixed rules, no AI: sign in once per user instead of every iteration, check the fields a "
        "step saves, send fresh values in create requests, save an id a journey creates instead of "
        "using a fixed one, and realistic pauses. Each suggestion has its `changes` and the "
        "`proposed` plan with only that change; one that would block approval is not offered. "
        "Send `load_model` to review unsaved edits. Nothing is saved.",
        "read",
        returns="`suggestions` (each `id`, `kind`, `title`, `why`, `changes`, `proposed`).",
    ),
    ("POST", "/api/plans/{plan_id}/improvements/ai"): _e(
        "Planning",
        "Ask AI for improvements to a plan",
        "Up to five further improvements to how the test is built, each with a title, a reason and "
        "an `instruction`. Preview an instruction with the refine endpoint before anything changes. "
        "Nothing is saved.",
        "read",
        True,
        "`suggestions` (each `id`, `title`, `why`, `instruction`), `guardrail`, `usage`.",
    ),
    ("POST", "/api/scripts/{script_id}/diagnose"): _e(
        "Planning",
        "Diagnose a failed Verify journey",
        "Send one `journey` as `/api/preflight` returned it. The AI says whether the test, its "
        "data, the environment or the site itself is at fault, quoting the evidence. When the test "
        "is wrong and the script was generated from the plan, `proposal` is the plan change (as "
        "from refine); for an edited or imported k6 script, `script_proposal` holds the edited "
        "script `content`. `weakens` lists any way the change makes the test less strict. Nothing "
        "is saved; approve the proposed plan through generate, or save the script through edit.",
        "read",
        True,
        "`diagnosis` (`kind`, `cause`, `evidence`, `confidence`, `fix_title`, `instruction`, `next_step`), "
        "`from_plan`, `proposal`, `script_proposal` (`content`, `summary`, `edits`), `weakens`, `note`, "
        "`guardrail`, `usage`.",
    ),
    ("POST", "/api/scripts/{script_id}/diagnose-run"): _e(
        "Planning",
        "Diagnose a failed smoke run",
        "Send the `result_id` of a smoke run of this test. Its saved report (counts, status codes "
        "and failed pass rules; runs keep no replies) is diagnosed like a Verify journey, with the "
        "same `proposal`, `script_proposal` and `weakens`. Nothing is saved.",
        "read",
        True,
        "The same fields as diagnose, plus `result_id`.",
    ),
    ("GET", "/api/plans/{plan_id}/rule-suggestions"): _e(
        "Planning",
        "Suggest pass rules from earlier runs",
        "p95, p99 and error-rate limits suggested from this test's last full runs (at least three; smoke, stopped and sample runs are left out), each with the range it is based on and the rule the test has now. Nothing is saved.",
        "read",
    ),
    ("POST", "/api/runs/{result_id}/ask"): _e(
        "Reports & history",
        "Ask about this run",
        "Answer a plain question about one saved run (pass rules, speed, errors, load, the previous run) from its report. With AI, an answer that quotes a number not in the run is replaced by the report's own answer. Nothing is saved.",
        "read",
    ),
    ("POST", "/api/runs/{result_id}/next-experiment"): _e(
        "Reports & history",
        "Create the suggested follow-up test",
        "Create the report's proposed follow-up experiment as a new draft test with changed load steps. Nothing runs until it is reviewed and approved.",
        "write",
    ),
    ("GET", "/api/organization/targets"): _e(
        "Organizations",
        "Sites you may test",
        "Sites the current organization may send hosted load to, verified or waiting for proof. Admins also see the token to publish.",
    ),
    ("POST", "/api/organization/targets"): _e(
        "Organizations",
        "Add a site to verify",
        "Add an HTTPS site and receive a one-time token to publish at /.well-known/perfagent-verification.txt. Admins and owners.",
        "write",
    ),
    ("POST", "/api/organization/targets/{target_id}/verify"): _e(
        "Organizations",
        "Verify a site",
        "Fetch the site's verification file once (HTTPS, no redirects, public addresses only) and mark it verified when the token is there. Admins and owners.",
        "integrate",
    ),
    ("DELETE", "/api/organization/targets/{target_id}"): _e(
        "Organizations", "Remove a site", "Stop allowing hosted load to a site. Admins and owners.", "write"
    ),
    ("GET", "/api/me"): _e(
        "Organizations",
        "Who am I",
        "The signed-in person, the organization this request acts in with their role, and every organization they belong to. Local mode reports the built-in local organization.",
    ),
    ("POST", "/api/organizations"): _e(
        "Organizations",
        "Create an organization",
        "Create an organization with a unique address name; the creator becomes its owner. Hosted workspaces only.",
        "write",
    ),
    ("GET", "/api/organization/members"): _e(
        "Organizations",
        "List members",
        "Members of the current organization with their roles. Admins and owners also see open invitations.",
    ),
    ("POST", "/api/organization/invitations"): _e(
        "Organizations",
        "Invite someone",
        "Invite an email address with a role. Returns a one-time token once; only its hash is stored. Admins and owners only.",
        "write",
    ),
    ("DELETE", "/api/organization/invitations/{invitation_id}"): _e(
        "Organizations",
        "Revoke an invitation",
        "Revoke an open invitation in the current organization. Admins and owners only.",
        "write",
    ),
    ("GET", "/api/organization/export"): _e(
        "Organizations",
        "Export organization data",
        "Download every record the current organization owns as JSON, with members. Tokens, secrets, passwords and credentials are removed. Owners only.",
    ),
    ("DELETE", "/api/organization"): _e(
        "Organizations",
        "Schedule the organization for deletion",
        "Schedule the current organization and all of its projects, tests, runs, reports and settings for permanent deletion after a seven-day waiting period. Owners only; confirm by typing the address name. The local organization cannot be deleted.",
        "write",
    ),
    ("POST", "/api/organization/deletion/cancel"): _e(
        "Organizations",
        "Cancel a scheduled deletion",
        "Cancel the scheduled deletion of the current organization before its date. Owners only.",
        "write",
    ),
    ("GET", "/api/organization/usage"): _e(
        "Organizations",
        "Usage and limits",
        "This month's runs, requests, AI tokens and cost, plus projects, tests, members, the organization's limits and any scheduled deletion.",
    ),
    ("PUT", "/api/organization/limits"): _e(
        "Organizations",
        "Set organization limits",
        "Set or clear caps on runs per month, virtual users, requests per second, run length and AI spend per month (whole US dollars). Runs that would exceed a limit are refused before they start, and AI requests are refused once the month's AI spend reaches its cap. Owners only.",
        "write",
    ),
    ("POST", "/api/invitations/accept"): _e(
        "Organizations",
        "Accept an invitation",
        "Join the organization an invitation is for. Each token works once and expires after seven days.",
        "write",
    ),
    ("PATCH", "/api/organization/members/{user_id}"): _e(
        "Organizations",
        "Change a member's role",
        "Change a member's role. Only owners grant or remove the owner role, and one owner always remains.",
        "write",
    ),
    ("DELETE", "/api/organization/members/{user_id}"): _e(
        "Organizations",
        "Remove a member",
        "Remove someone from the current organization. The last owner cannot be removed.",
        "write",
    ),
    ("GET", "/api/projects/{project_id}/schedules/{plan_id}"): _e(
        "Integrations",
        "Read a saved regression schedule",
        "Read the opt-in schedule and most recent dispatch status for a saved test.",
        "read",
    ),
    ("PUT", "/api/projects/{project_id}/schedules/{plan_id}"): _e(
        "Integrations",
        "Schedule a saved regression test",
        "Schedule a reviewed GitHub workload and pin the committed script and workflow configuration.",
        "write",
    ),
    ("DELETE", "/api/projects/{project_id}/schedules/{plan_id}"): _e(
        "Integrations",
        "Disable a regression schedule",
        "Disable future scheduled dispatches for this project test.",
        "write",
    ),
    ("POST", "/api/runs/{run_id}/server-metrics/refresh"): _e(
        "Runs",
        "Refresh server metrics",
        "Fetch the run's server metrics again from the project's monitoring and update the saved report's findings.",
        "write",
    ),
    ("GET", "/api/projects/{project_id}/report-branding"): _e(
        "Planning",
        "Inspect report branding",
        "Read the company name, client name, prepared-by line, footer, accent colour and logo shown on client reports.",
        "read",
    ),
    ("PUT", "/api/projects/{project_id}/report-branding"): _e(
        "Planning",
        "Save report branding",
        "Save the text and accent colour for client reports. The accent must be readable on white. The logo is kept.",
        "write",
    ),
    ("POST", "/api/projects/{project_id}/report-branding/logo"): _e(
        "Planning",
        "Upload report logo",
        "Upload a PNG or JPEG logo (at most 100 KB, 16 to 2000 pixels a side). Metadata such as EXIF is removed.",
        "write",
    ),
    ("DELETE", "/api/projects/{project_id}/report-branding/logo"): _e(
        "Planning",
        "Remove report logo",
        "Remove the logo from client reports. The text branding is kept.",
        "write",
    ),
    ("POST", "/api/projects/{project_id}/share-links"): _e(
        "Reports & history",
        "Share with a client",
        "Make a read-only link to a finished run's client report (`kind` run, with `run_id`) or to the release comparison of one environment (`kind` releases, with `environment`). The page is made now and kept with the link, so later changes do not show. The link expires after 1, 7, 30 or 90 days (default 30). It is returned once and cannot be shown again. Hosted workspaces only; at most 50 active links per project.",
        "write",
        returns="`id`, `kind`, `path` (the link, shown once), `expires_at`, `state`.",
    ),
    ("GET", "/api/projects/{project_id}/share-links"): _e(
        "Reports & history",
        "List client links",
        "This project's client links, newest first, optionally for one `run_id`: kind, prepared for, who made it, when it ends, whether it was revoked, how often it was opened and when last. Links themselves are never returned.",
        "read",
        returns="`links`, `hosted`, `enabled`, `expiry_days`, `default_expiry_days`.",
    ),
    ("DELETE", "/api/projects/{project_id}/share-links/{link_id}"): _e(
        "Reports & history",
        "Revoke a client link",
        "Turn a client link off at once and delete its page. The client then sees that the link was turned off.",
        "write",
    ),
    ("GET", "/api/projects/{project_id}/environments"): _e(
        "Planning",
        "Project environments",
        "The project's environments by name: target address, extra sign-in origins, data file, the most users "
        "and requests per second a test may use there, and whether it is production. Names match a test's "
        "environment ignoring case.",
        "read",
        returns="`environments` (id, name, target_base_url, extra_origins, data_file_id, max_users, max_rps, "
        "production, created_at, updated_at).",
    ),
    ("POST", "/api/projects/{project_id}/environments"): _e(
        "Planning",
        "Add an environment",
        "Add an environment (`name`, 1 to 40 characters, unique ignoring case; `target_base_url`; up to 5 "
        "`extra_origins` for sign-in and identity-provider sites; optional `data_file_id`, `max_users`, "
        "`max_rps`; `production`). Secrets of this environment are only ever sent to these origins. "
        "Admins and owners only in hosted workspaces.",
        "write",
        returns="The environment.",
    ),
    ("PUT", "/api/projects/{project_id}/environments/{environment_id}"): _e(
        "Planning",
        "Change an environment",
        "Replace an environment's settings, with the same fields as adding one. Its secrets stay with it. "
        "Admins and owners only in hosted workspaces.",
        "write",
        returns="The environment.",
    ),
    ("DELETE", "/api/projects/{project_id}/environments/{environment_id}"): _e(
        "Planning",
        "Delete an environment",
        "Delete an environment. Refused (409) while it has secrets, unless `with_secrets=true`, which deletes "
        "them too. Admins and owners only in hosted workspaces.",
        "write",
        returns="`deleted`, `secrets_deleted`.",
    ),
    ("POST", "/api/projects/{project_id}/environments/import"): _e(
        "Planning",
        "Import browser environments",
        "Copy the environment presets this browser saved (`presets`: name to `{target}`) into the project. "
        "Names the project already has, and presets with a bad address, are skipped with a reason. "
        "Admins and owners only in hosted workspaces.",
        "write",
        returns="`created` (names), `skipped` (name, reason).",
    ),
    ("GET", "/api/projects/{project_id}/secrets"): _e(
        "Planning",
        "Project secrets",
        'The project\'s stored secrets: name, environment (`""` for every environment), purpose, version and '
        "dates. Values are never returned, not even in part. `store.ready` says whether values can be stored "
        "here; a hosted workspace needs `PERFAGENT_SECRET_KEYS`.",
        "read",
        returns="`secrets` (id, name, environment_id, purpose, version, created_at, updated_at), `store` "
        "(ready, detail).",
    ),
    ("POST", "/api/projects/{project_id}/secrets"): _e(
        "Planning",
        "Store a secret",
        "Encrypt and store a value (`name`: capital letters, digits and _, at most 40; `value`: 1 to 8000 "
        'characters; `environment_id`, `""` for every environment). Tests use it as `${secret:NAME}`, the '
        "same value as `${env:PERF_FILL_NAME}`. The value is never returned and never repeated in an error. "
        "Admins and owners only in hosted workspaces; 503 when the store has no key.",
        "write",
        returns="The secret without its value.",
    ),
    ("PUT", "/api/projects/{project_id}/secrets/{secret_id}"): _e(
        "Planning",
        "Replace a secret",
        "Replace a secret's value (`value`); its version goes up by one. The value is never returned. "
        "Admins and owners only in hosted workspaces.",
        "write",
        returns="The secret without its value.",
    ),
    ("DELETE", "/api/projects/{project_id}/secrets/{secret_id}"): _e(
        "Planning",
        "Delete a secret",
        "Delete a stored secret. Tests that use it can no longer run until it is set again. Admins and owners "
        "only in hosted workspaces.",
        "write",
        returns="`deleted`.",
    ),
    ("POST", "/api/projects/{project_id}/secrets/adopt"): _e(
        "Planning",
        "Move a plan value to the secret store",
        "Move to secret store: the server reads the plain value a saved plan holds in `field` "
        "(`auth.client_secret`, `headers.<header name>` or `scenarios.<i>.steps.<j>.headers.<header name>`), "
        'stores it encrypted as `name` for `environment_id` (`""` for every environment), and saves the plan '
        "with `${secret:NAME}` in that field. The value never passes through the browser and is never "
        "returned. 404 for a plan of another project, 409 when the name is taken there, 422 when the field "
        "holds no plain value, 503 when the store has no key. Admins and owners only in hosted workspaces.",
        "write",
        returns="`plan_id`, `field`, `reference` (`${secret:NAME}`), `secret` (the secret without its value).",
    ),
    ("PUT", "/api/organization/sharing"): _e(
        "Organizations",
        "Turn client links on or off",
        "Turn read-only client links on or off for the whole organization. Off stops every existing link at once without deleting it. Admins only.",
        "write",
    ),
    ("GET", "/api/projects/{project_id}/apm"): _e(
        "Integrations",
        "Inspect server metrics settings",
        "Read the project's monitoring source and settings. Keys are never returned, only which ones are saved.",
        "read",
    ),
    ("PUT", "/api/projects/{project_id}/apm"): _e(
        "Integrations",
        "Connect server metrics",
        "Save the project's monitoring source. Keys are sealed; omitted keys keep their saved values. Local mode only.",
        "integrate",
    ),
    ("DELETE", "/api/projects/{project_id}/apm"): _e(
        "Integrations",
        "Disconnect server metrics",
        "Remove the project's monitoring source and its keys. Saved reports keep their server metrics.",
        "write",
    ),
    ("POST", "/api/projects/{project_id}/apm/test"): _e(
        "Integrations",
        "Test server metrics",
        "Query the last 15 minutes with the given or saved settings and report points per metric. Saves nothing.",
        "integrate",
    ),
    ("GET", "/api/projects/{project_id}/azure-pipelines"): _e(
        "Integrations",
        "Inspect Azure Pipelines connection",
        "Read the connected organization, project and selectable pipelines.",
        "read",
    ),
    ("PUT", "/api/projects/{project_id}/azure-pipelines"): _e(
        "Integrations",
        "Connect Azure Pipelines",
        "Verify the project credential and save encrypted access for pipeline dispatch.",
        "integrate",
    ),
    ("DELETE", "/api/projects/{project_id}/azure-pipelines"): _e(
        "Integrations",
        "Disconnect Azure Pipelines",
        "Remove the project credential while retaining saved reports.",
        "write",
    ),
    ("GET", "/api/projects/{project_id}/azure-pipelines/branches"): _e(
        "Integrations",
        "List Azure pipeline branches",
        "List up to 200 branches of the Azure Repos repository the selected pipeline builds.",
        "read",
    ),
    ("GET", "/api/projects/{project_id}/azure-pipelines/pools"): _e(
        "Integrations",
        "List Azure agent pools",
        "List agent pools available to the Azure project, or a hint when the credential cannot read them.",
        "read",
    ),
    ("POST", "/api/projects/{project_id}/azure-pipelines/{plan_id}/recheck"): _e(
        "Integrations",
        "Recheck Azure pipeline files",
        "Check the exported pipeline, saved script and environment on the selected Azure Repos branch.",
        "integrate",
    ),
    ("POST", "/api/projects/{project_id}/azure-pipelines/{plan_id}/dispatch"): _e(
        "Integrations",
        "Queue an Azure performance test",
        "Run the selected branch, agent pool and committed test on Azure Pipelines.",
        "run",
    ),
    ("POST", "/api/runs/{run_id}/ci-analysis"): _e(
        "Reports & history",
        "Explain an imported CI run",
        "Generate and save an explanation from the run’s recorded aggregate k6 measurements.",
        "write",
        True,
    ),
    ("GET", "/api/projects/{project_id}/github-connection"): _e(
        "Integrations",
        "Read GitHub App connection",
        "Show the GitHub App availability and repository linked to this project.",
    ),
    ("POST", "/api/projects/{project_id}/github-connection"): _e(
        "Integrations",
        "Start GitHub App authorization",
        "Start browser authorization for a selected GitHub repository.",
        "integrate",
    ),
    ("POST", "/api/projects/{project_id}/github-connection/token"): _e(
        "Integrations",
        "Verify or save a GitHub token connection",
        "Check repository and workflow access and optionally save the encrypted credential.",
        "integrate",
    ),
    ("GET", "/api/projects/{project_id}/github-connection/workflows"): _e(
        "Integrations",
        "List connected GitHub workflows",
        "List active workflows from the GitHub repository linked to this project.",
        "integrate",
    ),
    ("GET", "/api/github-app/callback"): _e(
        "Integrations",
        "Complete GitHub App authorization",
        "Validate the browser authorization and redirect to project Integrations.",
        "integrate",
    ),
    ("DELETE", "/api/projects/{project_id}/github-connection"): _e(
        "Integrations",
        "Disconnect GitHub App repository",
        "Remove the project repository connection and its saved workflow mappings.",
        "write",
    ),
    ("GET", "/api/projects/{project_id}/git-push"): _e(
        "Git",
        "Read saved Git push access",
        "Whether the project can push to its saved repository without a one-time token: through "
        "a saved token, this computer's own Git sign-in, or its GitHub token connection when that "
        "token can push. Never returns the token.",
        returns="`repo_url`, `saved`, `checked_at`, `via` (`saved`, `machine`, `github_connection` or null), "
        "`push_checked`, `method` (`token`, `machine` or null).",
    ),
    ("PUT", "/api/projects/{project_id}/git-push"): _e(
        "Git",
        "Save Git push access",
        'Checks that an access token (`{"token": ...}`) can push to the project\'s saved https '
        "repository, then stores it encrypted for later pushes from this project. github.com "
        "tokens need push permission; other hosts must be in GIT_ALLOWED_HOSTS. The token is "
        'never returned. `{"method": "machine"}` instead checks that this computer\'s own Git '
        "sign-in (credential helper or SSH key) can push to the repository, https or SSH, and "
        "remembers to use it; no credential is stored. Local mode only.",
        "integrate",
        returns="the same fields as reading saved Git push access.",
    ),
    ("DELETE", "/api/projects/{project_id}/git-push"): _e(
        "Git",
        "Remove saved Git push access",
        "Forgets the project's saved push access. Pushes then need a one-time token again.",
        "write",
        returns="the same fields as reading saved Git push access.",
    ),
    ("PUT", "/api/projects/{project_id}/github-workflows/{plan_id}"): _e(
        "Integrations",
        "Save GitHub execution mapping",
        "Verify workflow access and save a mapping to a project test.",
        "write",
    ),
    ("GET", "/api/plans/{plan_id}/github-actions"): _e(
        "Integrations",
        "Read GitHub execution option",
        "Show the approved GitHub repository, workflow and execution inputs for this test.",
    ),
    ("GET", "/api/plans/{plan_id}/github-actions/prelaunch"): _e(
        "Integrations",
        "Check committed workload",
        "Resolve the Git ref and check committed workflow, script, environment and saved script identity. "
        "`pins_commit` reports whether the workflow accepts a `commit` input, so dispatch can pin the reviewed commit.",
    ),
    ("POST", "/api/plans/{plan_id}/github-actions"): _e(
        "Integrations",
        "Dispatch GitHub workflow",
        "Explicitly start the configured workflow without running local k6.",
        "write",
    ),
    ("GET", "/api/plans/{plan_id}/github-actions/{run_id}"): _e(
        "Integrations", "Read GitHub run status", "Read the status of a dispatched workflow."
    ),
    ("POST", "/api/plans/{plan_id}/github-actions/{run_id}/import"): _e(
        "Integrations",
        "Import dispatched GitHub result",
        "Download the linked run's k6 artifact and save its report.",
        "write",
    ),
    ("GET", "/api/external-runs"): _e(
        "Integrations",
        "List tracked pipeline runs",
        "List recent durable external job records in the local workspace. Pass `project_id` to keep one project's runs.",
    ),
    ("GET", "/api/projects/{project_id}/external-runs"): _e(
        "Integrations",
        "List a project's pipeline runs",
        "List the project's tracked external jobs, newest first, with a provider-neutral `stage`.",
    ),
    ("GET", "/api/projects/{project_id}/external-runs/{job_id}"): _e(
        "Integrations",
        "Inspect a tracked pipeline run",
        "Read the saved runner state, release, result import and source pipeline.",
    ),
    ("POST", "/api/projects/{project_id}/external-runs/{job_id}/retry"): _e(
        "Integrations",
        "Retry pipeline reconciliation",
        "Retry tracking or result import for the existing job without starting new load.",
        "write",
    ),
    ("GET", "/api/projects"): _e(
        "Planning", "List performance projects", "List project names, non-secret repository settings and test counts."
    ),
    ("POST", "/api/projects"): _e(
        "Planning",
        "Create a performance project",
        "Create a named project with target, environment and optional Git framework settings.",
        "write",
    ),
    ("GET", "/api/sample-project"): _e(
        "Planning",
        "Whether the sample project was added",
        "Whether the current organization already has the sample project, so the app knows whether to offer it.",
        returns="`exists`; when it exists also `project_id`, `plan_id` and `latest_run_id`.",
    ),
    ("POST", "/api/sample-project"): _e(
        "Planning",
        "Add the sample project",
        "Add a finished example project: a checkout test of the practice shop with a smoke run and full runs for "
        "releases 1.3, 1.4 and 1.5 recorded from real runs, and 1.4 approved as the release baseline. Sends no "
        "traffic. Adds it once per organization; calling again returns the existing one. Its runs are not counted "
        "in usage. Delete it like any other project.",
        "write",
        returns="`project_id`, `plan_id`, `latest_run_id`, `created` (false when it already existed).",
    ),
    ("GET", "/api/sample-project/practice-shop"): _e(
        "Planning",
        "Whether the practice shop is running",
        "Checks only the fixed local address of the practice shop (port 8010) so the sample's test can be run "
        "again. In a hosted workspace it reports that the shop is not available.",
        returns="`running`, and `url` and `command` to start it; `hosted` in a hosted workspace.",
    ),
    ("PUT", "/api/projects/{project_id}"): _e(
        "Planning",
        "Update project settings",
        "Update project identity, default target and non-secret Git configuration.",
        "write",
    ),
    ("DELETE", "/api/projects/{project_id}"): _e(
        "Planning",
        "Delete a project",
        "Delete a project with its tests, scripts, runs and reports. Refused while one of its runs is in progress. The activity log keeps a record of the deletion.",
        "write",
        returns="`deleted` (project ID), `name`, `tests` (how many tests were removed).",
    ),
    ("GET", "/api/projects/{project_id}/drafts/{stage}"): _e(
        "Planning",
        "Read workspace draft",
        "Restore a saved Describe, Review or Quick start draft without changing its approved plan. "
        "A plain OAuth client secret comes back as `${kept:client_secret}`.",
    ),
    ("PUT", "/api/projects/{project_id}/drafts/{stage}"): _e(
        "Planning",
        "Save workspace draft",
        "Save local editor inputs without generating a script or starting a run. The saved plan's plain "
        "OAuth client secret is kept as `${kept:client_secret}`; a newly typed one is refused (422): put it "
        "in the secret store and use `${secret:NAME}`.",
        "write",
    ),
    ("POST", "/api/projects/{project_id}/ci-results"): _e(
        "Reports & history",
        "Import a k6 CI summary",
        "Attach aggregate k6 measurements and threshold results to a local project test.",
        "write",
    ),
    ("POST", "/api/projects/{project_id}/imported-results"): _e(
        "Reports & history",
        "Import a k6 result without a test",
        "Create a report-only test from a k6 JSON summary alone. No plan is reconstructed, no load is sent, "
        "and no planned targets or approved requirements are claimed. The same result imports once.",
        "write",
    ),
    ("GET", "/api/projects/{project_id}/ci-publishers"): _e(
        "Integrations", "List result publishers", "List project result publishers and last imported results."
    ),
    ("GET", "/api/projects/{project_id}/load-addresses"): _e(
        "Integrations",
        "Addresses to allow-list",
        "The load machines' public addresses for the client's bot protection allow-list. With `lookup=true` "
        "on a local install, makes one request to the named echo service to find this computer's address.",
        returns="`mode` (local or hosted), `addresses`, `looked_up`, `echo_service`, `message` and `ci_note`.",
    ),
    ("POST", "/api/projects/{project_id}/ci-publishers"): _e(
        "Integrations",
        "Create result publisher",
        "Issue a write-only credential for a mapped test and environment.",
        "write",
    ),
    ("DELETE", "/api/projects/{project_id}/ci-publishers/{publisher_id}"): _e(
        "Integrations",
        "Revoke result publisher",
        "Revoke the publisher credential and preserve its imported reports.",
        "write",
    ),
    ("POST", "/api/ci-publishers/{publisher_id}/telemetry"): _e(
        "Integrations",
        "Publish live CI measurements",
        "Updates the tracked GitHub run with one bounded k6 sample using its scoped publisher credential.",
        returns="Whether the sample was accepted.",
    ),
    ("POST", "/api/ci-publishers/{publisher_id}/results"): _e(
        "Integrations",
        "Publish external CI result",
        "Receive a k6 summary using the scoped publisher credential.",
        "write",
    ),
    ("GET", "/api/projects/{project_id}/dashboard"): _e(
        "Reports & history",
        "Project dashboard summary",
        "Aggregate test counts, runs, requests and pass rate within one project.",
    ),
    ("GET", "/api/admin/dashboard"): _e(
        "Reports & history",
        "Administrator overview of all projects",
        "Cross-project summaries. Requires X-Perfagent-Admin matching ADMIN_API_TOKEN on the server.",
    ),
    ("PUT", "/api/plans/{plan_id}/project"): _e(
        "Planning",
        "Assign a test to a project",
        "Attach an existing plan and its execution history to the selected project.",
        "write",
    ),
    ("GET", "/api/plans/{plan_id}/workloads"): _e(
        "Planning",
        "List saved workload profiles",
        "List named load shapes and threshold sets saved for this reusable test.",
    ),
    ("POST", "/api/plans/{plan_id}/workloads"): _e(
        "Planning",
        "Save a named workload profile",
        "Save or update a named load shape and threshold set without changing completed runs.",
        "write",
    ),
    # ------------------------------------------------------------ Conversation
    ("GET", "/api/chat/config"): _e(
        "Conversation",
        "Is conversation mode on, and its limits",
        "Tells the UI whether the Conversation tab should be shown, and the limits in "
        "force (messages per conversation, message size).",
        returns="`enabled`, `max_turns`, `max_message_chars`.",
    ),
    ("POST", "/api/chat/sessions"): _e(
        "Conversation",
        "Start a conversation",
        "Opens a new planning conversation with the user's first message (and, "
        "optionally, a pasted Postman / OpenAPI / HAR collection) and runs the first "
        "turn. Secrets in the message are masked before it is stored or sent to the AI.",
        "write",
        True,
        "The conversation view: messages, the draft so far, what is still missing.",
    ),
    ("GET", "/api/chat/sessions"): _e(
        "Conversation",
        "List recent conversations",
        "The most recent planning conversations, newest first, for the 'Recent conversations' menu.",
        returns="`sessions`: id, title, status, turns, linked plan.",
    ),
    ("GET", "/api/chat/sessions/{session_id}"): _e(
        "Conversation",
        "Open one conversation",
        "Returns a conversation as the UI shows it. Used to resume after a page refresh or an app restart.",
        returns="The conversation view.",
    ),
    ("POST", "/api/chat/sessions/{session_id}/messages"): _e(
        "Conversation",
        "Send the next message",
        "Adds a user message to a conversation and runs the turn: the AI updates the "
        "draft and replies. If the draft is complete and the message asks to go ahead, "
        "the plan is built in the same call.",
        "write",
        True,
        "The updated conversation view.",
    ),
    ("POST", "/api/chat/sessions/{session_id}/build"): _e(
        "Conversation",
        "Build the plan from the draft",
        "Hands the conversation's draft to the planner and saves the plan for review. "
        "Refused with 409 while the target or the endpoints are still missing. Nothing "
        "is generated or run.",
        "write",
        True,
        "The conversation view, including `plan` (ready for review).",
    ),
    ("DELETE", "/api/chat/sessions/{session_id}"): _e(
        "Conversation",
        "Delete a conversation",
        "Forgets a conversation and its saved state. Plans already built from it are kept.",
        "write",
        returns="`deleted`: the conversation id.",
    ),
    # ---------------------------------------------------------------- Planning
    ("POST", "/api/describe/import"): _e(
        "Planning",
        "Read a cURL command or OpenAPI specification",
        "Parses a request locally without sending target traffic.",
        "read",
        returns="A target and supported requests.",
    ),
    ("POST", "/api/projects/{project_id}/describe/read"): _e(
        "Planning",
        "Suggest a journey from notes and the site's API description",
        "Reads the tester's notes with an optional API file. Without a file it looks for an API description "
        "on the project's own site only (at most four read-only GETs to well-known paths). Picks, orders and wires "
        "the requests the notes describe. Sends no test traffic.",
        "read",
        returns="`target`, `source`, suggested `steps`, `left_out` operations with reasons, and `needs`.",
    ),
    ("POST", "/api/describe/try-request"): _e(
        "Planning",
        "Try one request",
        "Sends one request (`target`, `method` GET/POST/PUT/PATCH/HEAD/OPTIONS, `path`, `query`, "
        "`headers`, `body`, optional `data_row` for ${column} values) once, only with "
        "`confirmed: true`: no redirects, proxies or retries, 10 seconds at most. Returns the request "
        "as sent and the start of the reply (8 KB), with secret headers and fields, data-file values "
        "and personal data hidden, plus the reply's JSON `fields` for checks. DELETE is not sent. "
        "Local workspaces only. Nothing is saved.",
        "write",
        returns="`status`, `elapsed_ms`, `request` (`method`, `url`, `headers`, `body`), `response` "
        "(`content_type`, `body`, `truncated`, `redirect`), `fields`, `unresolved`.",
    ),
    ("POST", "/api/projects/{project_id}/describe/sample"): _e(
        "Planning",
        "Send one confirmed request",
        "Sends one request to the project's site address and reports HTTP status and JSON field names.",
        "run",
        returns="Status, elapsed milliseconds, masked request and response previews, and response field names.",
    ),
    ("POST", "/api/projects/{project_id}/guided-post"): _e(
        "Planning",
        "Draft a guided POST test",
        "Compiles explicit request fields and optional datasets into a local draft for approval. Sends no traffic.",
        "write",
        returns="`plan_id` and `evaluation`.",
    ),
    ("POST", "/api/guided-post/notes"): _e(
        "Planning",
        "Suggest settings from test notes",
        "Extracts possible response and workload settings from redacted notes for the tester to confirm.",
        "read",
        True,
        "Optional suggested settings and one clarification question.",
    ),
    ("POST", "/api/guided-post/columns"): _e(
        "Planning",
        "Inspect a guided dataset",
        "Validates a data file and returns only column names and a row count.",
        "write",
        returns="`fields` and `row_count`.",
    ),
    ("POST", "/api/plan"): _e(
        "Planning",
        "Draft a plan from the form",
        "The AI drafts a plan (journeys, weights, think times, thresholds) from the "
        "target, goal, load size and endpoints given. Code then forces the target, the "
        "load shape and sane thresholds. The plan is saved and returned for review. "
        "With `draft_id` (a saved test in the same project) the test is updated in place as a "
        "new revision and keeps its name; send `base_revision` to refuse (409) when it changed "
        "elsewhere. A re-draft is refused (409) while a run of the test is in progress, and "
        "returns 404 when the test is not in this project. Earlier scripts and runs keep the "
        "revision they used; the new revision needs approval before it runs.",
        "write",
        True,
        "`plan_id`, `load_model`, `revision` (the test's revision, or null for a first draft), "
        "`evaluation` (grounding checks), `guardrail` (what was "
        "redacted), `rationale` (how the plan applies load, from the plan itself), "
        "`assumptions` (list of `text`, `source` you/inferred/default, optional `field`), "
        "`findings`, `usage`.",
    ),
    ("POST", "/api/import-endpoints"): _e(
        "Planning",
        "Import endpoints from a spec",
        "Reads an uploaded OpenAPI/Swagger file, Postman collection, HAR capture, JMeter "
        "test plan (.jmx) or curl commands (pasted text sent as a .curl or .txt file) and "
        "returns the endpoints found, so they need not be typed. Nothing is stored and "
        "no AI is involved. Sign-in headers from curl and JMeter are returned in "
        "`secret_headers`, with `secret_headers_shown` masked for display. Supported "
        "OpenAPI JSON success responses include a structural check in `assertions`.",
        returns="`endpoints` (method, path, example body, and evidence: `expected_statuses`, "
        "`response_fields`, `call_count`, `correlations`; from curl and JMeter also "
        "`headers`, `secret_headers`, `query_params`, `body_format`, `raw_body`, "
        "`content_type`, `files`, `extract`, `assertions`), `source`, `base_url`, "
        "`warnings`; from JMeter also `suggested_load` and `data_files`.",
    ),
    ("GET", "/api/plans"): _e(
        "Planning",
        "List saved plans",
        "Saved plans, newest first, with target, goal, script count, and the latest stored report when available.",
        returns="`plans`.",
    ),
    ("GET", "/api/plans/{plan_id}"): _e(
        "Planning",
        "Open a saved plan",
        "One saved plan with its full contents and the scripts generated from it. A plain OAuth client "
        "secret is shown as `${kept:client_secret}`; approving the plan with that marker keeps the saved value.",
        returns="`plan_id`, `target`, `goal`, `load_model`, `scripts`.",
    ),
    ("POST", "/api/plan-review"): _e(
        "Planning",
        "Check a plan before approval",
        "Return review findings (errors block approval) for an edited plan. Stores nothing.",
    ),
    ("POST", "/api/plan-criteria/suggest"): _e(
        "Planning",
        "Suggest evidence for a requirement",
        "Match one business requirement to response checks, pass rules or the traffic target already in "
        "the plan. Deterministic; adds nothing and stores nothing.",
    ),
    ("POST", "/api/plan-diff"): _e(
        "Planning",
        "Compare two plans",
        "Lists every change between two plans in plain language (for example “Journey "
        "'Checkout' step 3 'Create order': check added”). Used for “Changes from the AI "
        "draft” and to show an AI proposal before it is accepted. No AI; stores nothing.",
        returns="`changes` (each `path`, `kind` added/removed/changed, `before`, `after`, `label`), `counts`.",
    ),
    ("POST", "/api/plan/{plan_id}/refine"): _e(
        "Planning",
        "Ask AI to change a plan",
        "The AI proposes a changed plan from a plain instruction. Code then restores the "
        "target, data file and hidden values, and reviews the result. Nothing is saved: the "
        "user accepts by approving the proposed plan. Instructions that point the test at a "
        "different host are refused. Returns 503 when no AI provider is configured.",
        uses_ai=True,
        returns="`proposed` (plan), `changes`, `counts`, `findings`, `errors`, `explanation`, `notes`, "
        "`guardrail`, `usage`.",
    ),
    ("POST", "/api/validation/explain"): _e(
        "Planning",
        "Explain validation errors",
        "Explains each validation error in plain language with a suggested fix. Known "
        "messages are explained by rules; when an AI provider is configured it explains the "
        "rest. Stores nothing.",
        uses_ai=True,
        returns="`items` (each `error`, `location`, `explanation`, `suggested_fix`, `source`), `ai_used`.",
    ),
    ("POST", "/api/load-profile"): _e(
        "Planning",
        "Build the load shape",
        "Turns a test type (ramp, spike, soak, stress), a peak number of users and a "
        "duration into the list of load stages. Pure calculation — the same inputs "
        "always give the same shape, and no AI is involved. Used when the size of a "
        "plan is changed during review.",
        returns="`load_profile` (stages), `max_users`, `peak_users`, `total_seconds`.",
    ),
    ("POST", "/api/suggest-checks"): _e(
        "Planning",
        "Suggest response checks",
        "The AI proposes checks (status, body contains, JSON field values) from a "
        "sample response pasted by the user. The sample is redacted before the AI sees "
        "it. Nothing is added to the plan until the user accepts.",
        uses_ai=True,
        returns="`checks`, `notes`, `guardrail` (what was redacted), `usage`.",
    ),
    # ------------------------------------------------------------ Request data
    ("POST", "/api/data"): _e(
        "Request data",
        "Upload a test-data file",
        "Uploads a CSV, TSV, TXT, JSON or JSONL file of real values (e.g. user names, "
        "branch codes), checks it and stores it. Only the column NAMES are ever shown "
        "to the AI; the values stay in the database for the run.",
        "write",
        returns="`data_file_id`, `filename`, `fields`, `row_count`, `source_format`, `warnings`, `sample_rows`.",
    ),
    ("GET", "/api/data/{data_file_id}"): _e(
        "Request data",
        "Describe an uploaded data file",
        "The columns, row count and first rows of a stored data file, so the UI can "
        "show what is available to map into requests.",
        returns="`data_file_id`, `filename`, `fields`, `row_count`, `source_format`, `sample_rows`.",
    ),
    ("POST", "/api/data/generate"): _e(
        "Request data",
        "Check generated rows",
        "Checks a row spec (rows, seed, start and up to 12 columns: pattern with {n}, {n:06} "
        "and {run}, pick, number, text, or env read from a PERF_FILL_* value) and returns "
        "the columns with three masked sample rows. Nothing is stored; rows are made again "
        "at the start of each run.",
        returns="`filename`, `fields`, `row_count`, `env_columns`, `sample_rows`.",
    ),
    ("POST", "/api/data/generate.csv"): _e(
        "Request data",
        "Download generated rows",
        "The rows of a spec as a CSV file. Env columns are never written to the file.",
        returns="A CSV file.",
    ),
    ("POST", "/api/data/rows-needed"): _e(
        "Request data",
        "Rows needed for a full run",
        "Whether a plan's data has enough rows: exact for fixed iterations, planned for "
        "arrival rates (+2%), estimated from the plan's latest full run for looping users "
        "(+10%); per-user rows need one per user; each extra machine adds 2%. Also warns "
        "when a column of an uploaded file repeats in a unique-rows test.",
        returns="`status` (ok, warn, short or none), `needed`, `available`, `users`, `basis`, `row_mode`, `detail`.",
    ),
    ("POST", "/api/dynamize"): _e(
        "Request data",
        "Suggest a source for each body field",
        "The AI looks at a request body and proposes, field by field, which values "
        "should come from the data file, which should be generated fresh per request "
        "and which should stay fixed. Returns the body with ${...} placeholders for the "
        "user to review; it does not change the plan.",
        uses_ai=True,
        returns="`body`, `changed_fields`, `notes`, `guardrail`, `usage`.",
    ),
    ("POST", "/api/request-preview"): _e(
        "Request data",
        "Preview the requests that will be sent",
        "Fills each step of a plan with real rows of the data file and sample "
        "generated values, and returns the first few requests exactly as they would be "
        "sent. Also lists any ${name} that has no source. Nothing is sent to the "
        "target and no AI is involved.",
        returns="`steps` — for each: `requests` (method, url, body), `fields` (source "
        "of each value), `run_time_values`, `undefined` — plus `row_mode`, "
        "`rows_available`.",
    ),
    # ----------------------------------------------------------------- Scripts
    ("POST", "/api/plan/{plan_id}/generate"): _e(
        "Scripts",
        "Approve a plan and generate its script",
        "Renders the (possibly edited) plan to a script for k6, Locust, JMeter or "
        "Gatling, attaching the data file and custom headers. Generation is "
        "deterministic — no AI. This is the human approval step: the edited plan is "
        "saved as the approved one.",
        "write",
        returns="`script_id`, `plan_id`, `tool`, `filename`, `content`, `reused`, "
        "`review_sources`, `experimental` and `known_gaps` (for Locust, JMeter "
        "and Gatling, which are experimental).",
    ),
    ("POST", "/api/scripts/upload"): _e(
        "Scripts",
        "Use your own script",
        "Stores a hand-written or existing k6 script so it can be validated and run, skipping planning.",
        "write",
        returns="`script_id`, `plan_id`, `tool`, `filename`, `content`.",
    ),
    ("POST", "/api/scripts/explain"): _e(
        "Scripts",
        "Explain a k6 script",
        "Reads a k6 script without running it: the requests it sends, its load and its pass "
        "rules, in plain language. When an AI provider is configured an AI summary is added; "
        "the script is redacted first.",
        uses_ai=True,
        returns="`summary`, `target`, `requests`, `load`, `thresholds`, `notes`, `ai_summary`, `ai_notes`.",
    ),
    ("POST", "/api/scripts/extract-plan"): _e(
        "Scripts",
        "Draft a plan from a k6 script",
        "Builds an editable plan from a pasted k6 script — requests, bodies, checks, captures, "
        "pauses, load and pass rules — so it can be reviewed, verified, smoke-tested and exported. "
        "A migration fidelity report lists, side by side, which checks, pacing, data, correlation, "
        "load and pass rules were preserved, changed or are unsupported. No AI; stores nothing.",
        returns="`load_model`, `findings`, `errors`, `warnings`, `fidelity` (rows of `area`, `item`, "
        "`status` preserved/changed/unsupported, `source`, `result`, `note`), `fidelity_summary` "
        "(counts per status, `total`, and per-area counts in `areas`).",
    ),
    ("POST", "/api/scripts/{script_id}/extract-plan"): _e(
        "Scripts",
        "Turn an uploaded script into a plan",
        "Drafts an editable plan from an uploaded k6 script. Nothing is saved: approving the "
        "proposed plan generates a PerfAgent script for the same test, and the uploaded script "
        "is kept as an earlier version. Includes the same migration fidelity report as the pasted-script "
        "endpoint.",
        returns="`plan_id`, `script_id`, `load_model`, `findings`, `errors`, `warnings`, `fidelity`, "
        "`fidelity_summary`, `changes`, `accept`.",
    ),
    ("GET", "/api/scripts/{script_id}/download"): _e(
        "Scripts", "Download a script", "The script as a file.", returns="The script text, as an attachment."
    ),
    ("POST", "/api/scripts/{script_id}/edit"): _e(
        "Scripts",
        "Save an edited script version",
        "Keeps the source plan, environment and frozen data with the edited content.",
        "write",
        returns="`script_id`, `plan_id`, and `script_edited` for a modified version.",
    ),
    ("POST", "/api/scripts/{script_id}/validate"): _e(
        "Scripts",
        "Check a script without running it",
        "Asks k6 to load the script and its options (`k6 inspect`). Catches syntax "
        "errors and bad options. No request is sent to the target.",
        returns="`ok`, `status`, `message`, `detail`.",
    ),
    ("POST", "/api/scripts/{script_id}/browser-try"): _e(
        "Scripts",
        "Try the browser journeys once",
        "Walks each browser journey once in Chrome with one user, at most 120 seconds, on this "
        "machine only. Data-file values and `PERF_FILL_*` values are hidden in the answer. "
        "Nothing is kept: a failed step's screenshot comes back in the answer only.",
        "run",
        returns="`all_ok`, `message`, and per journey `ok`, `ms`, `error`, `steps` (`step`, `kind`, "
        "`status` ok/failed/not_run, `ms`, `error`) and `screenshot` (PNG data URL of the failed step).",
    ),
    ("POST", "/api/transactions"): _e(
        "Scripts",
        "Find the main transactions and the traffic mix",
        "Reads an access log, JSON log lines, the aggregate CSV or a HAR file (as text), matches "
        "requests to the API's routes, ignores health checks, static files and helpers, groups "
        "routes into plain transactions (browse, search, buy, check an order, account), finds the "
        "busiest minute and hour, and gives each transaction's share. With an explored journey it "
        "builds one journey per transaction with only the steps it needs. Only method, route, "
        "status and time are read; nothing is stored.",
        "read",
        returns="`transactions`, `journeys`, `busiest_hour`, `busiest_minute`, `ignored`, "
        "`recommendation`, `questions`, `mix_source`.",
    ),
    ("POST", "/api/explore"): _e(
        "Scripts",
        "Explore an API and build a working journey",
        "Sends the imported endpoints one request at a time, reads each reply, fixes what it "
        "can (sign-in first, a missing header or query parameter, duplicates, requests that "
        "must wait for others) and keeps returned IDs. Reads are always allowed; other writes "
        "only on test or staging sites when allowed; deletes and resets are never sent; at "
        "most 60 requests. Passwords and tokens are masked in the record.",
        "run",
        returns="`records` (each request and reply, masked), `journey` (plan steps), "
        "`captured`, `failed`, `not_tried`, `requests_sent`.",
    ),
    ("POST", "/api/preflight"): _e(
        "Scripts",
        "Verify k6 journeys or check plan endpoints",
        "Exercises each journey of a saved k6 script once with a single virtual user. "
        "Using a plan directly checks endpoint reachability.",
        "run",
        returns="Journey requests and checks, or endpoint reachability results.",
    ),
    # -------------------------------------------------------------------- Runs
    ("GET", "/api/run/available"): _e(
        "Runs",
        "Is the load engine ready",
        "Whether k6 is present or can be fetched automatically on the first run.",
        returns="`k6` (true / false).",
    ),
    ("POST", "/api/scripts/{script_id}/run"): _e(
        "Runs",
        "Start a run",
        "Starts the script with k6 and returns at once. The run continues in the "
        "background; poll the run for live metrics. This sends real load to the target.",
        "run",
        returns="`run_id`, `status`, `message`.",
    ),
    ("GET", "/api/scripts/{script_id}/readiness"): _e(
        "Runs",
        "Execution readiness checklist",
        "Check frozen inputs, engine availability, planned load and the latest verification "
        "of this version without sending traffic.",
        returns="`checks`, `execution`, `target`, `smoke_supported`, `verification`.",
    ),
    ("GET", "/api/runs/{run_id}"): _e(
        "Runs",
        "Live status of a run",
        "The run's status and the metrics measured so far (requests, error rate, "
        "throughput, percentiles), all computed in code from k6's raw output, plus the "
        "recent log lines.",
        returns="`run_id`, `status`, `message`, `elapsed_s`, `planned_load`, `snapshot`, `logs`.",
    ),
    ("POST", "/api/projects/{project_id}/runs/recover"): _e(
        "Runs",
        "Recover interrupted project runs",
        "Save partial reports from expired local checkpoints. Recovery never starts or stops load.",
        access="write",
        returns="`recovered`, `failed`, `more`.",
    ),
    ("POST", "/api/runs/{run_id}/stop"): _e(
        "Runs",
        "Stop a run",
        "Stops a run in progress. The metrics measured up to that point are kept.",
        "run",
        returns="`run_id`, `status`.",
    ),
    ("GET", "/api/runs/{run_id}/logs/download"): _e(
        "Runs",
        "Download a run's logs",
        "k6's output for the run — threshold crossings, the checks summary and the "
        "script's own console messages — as a text file. Works for a live run and for "
        "a saved one.",
        returns="The log text, as an attachment.",
    ),
    # ------------------------------------------------------- Reports & history
    ("GET", "/api/runs/{run_id}/report"): _e(
        "Reports & history",
        "Report of a finished run",
        "The pass/fail verdict (decided in code against the plan's thresholds), the "
        "diagnosis, the comparison with the previous run of the same plan, and a short "
        "summary written by the AI from those numbers (checked so it cannot cite a "
        "figure that was not measured). The report is saved.",
        "write",
        True,
        "`run_id`, `target`, `verdict`, `narrative`, `evaluation`, `diagnostics`, `baseline`, `logs`.",
    ),
    ("GET", "/api/runs/{run_id}/summary"): _e(
        "Runs",
        "One-page summary for the client",
        "Answer first, in plain words: the headline and reasons, key numbers, how much load "
        "the site held, what we found and recommend, then a details page with the slowest "
        "requests, each requirement's outcome and how pass or fail was decided. Uses the "
        "project's report branding. Prints on two A4 pages (Save as PDF in any browser). "
        "Optional `client` names who it is prepared for; the branding's client name or the "
        "project name is used otherwise.",
        "read",
        returns="An HTML page.",
    ),
    ("GET", "/api/runs/{run_id}/summary.pdf"): _e(
        "Runs",
        "Client report as PDF",
        "The same two-page client report, printed to PDF by headless Chrome on this computer. "
        "Local mode only: a hosted workspace answers 403 and the browser's Print or save as PDF is "
        "used instead. 409 when Chrome or Edge is not installed, 429 while another PDF is being "
        "made, 502 when Chrome fails or takes longer than 60 seconds. Optional `client` as for the "
        "HTML report.",
        "read",
        returns="A PDF file.",
    ),
    ("GET", "/api/runs/{run_id}/guardrails"): _e(
        "Runs",
        "Guardrail report",
        "What the guardrails did on the AI calls for this run and the test it ran: how many "
        "values of each kind were hidden before the AI saw them, text in imported files or "
        "pages that tried to give the AI instructions (quoted as data and flagged), hosts "
        "removed from replies because you had not given them, and calls refused for size. "
        "Hidden values are never returned, only their counts.",
        "read",
        returns="`calls`, `hidden_total`, `hidden`, `flagged`, `blocked_hosts`, `refused`.",
    ),
    ("GET", "/api/runs/{run_id}/report/download"): _e(
        "Reports & history",
        "Download the report",
        "The full report as a self-contained HTML file.",
        returns="An HTML file, as an attachment.",
    ),
    ("GET", "/api/runs"): _e(
        "Reports & history",
        "List saved runs and optionally active runs",
        "Returns saved reports, newest first. In local mode, include_active adds run checkpoints in the same project scope.",
        returns="`runs` and optional `active_runs`.",
    ),
    ("GET", "/api/runs/trend"): _e(
        "Reports & history",
        "Trend across runs of a plan",
        "The key metrics of a plan's recent runs, oldest to newest, for the trend chart.",
        returns="`points`.",
    ),
    ("GET", "/api/runs/{result_id}/saved-report"): _e(
        "Reports & history",
        "Reopen a saved report",
        "A previously saved report, exactly as it was produced.",
        returns="The saved report.",
    ),
    ("PUT", "/api/runs/{run_id}/release-policy"): _e(
        "Reports & history",
        "Approve a release baseline",
        "Set the reference run and release budgets for its test environment.",
        access="write",
    ),
    ("GET", "/api/plans/{plan_id}/release-policies"): _e(
        "Reports & history",
        "List release baselines for a test",
        "Show the approved baseline run and release budgets for each environment of one test.",
    ),
    ("GET", "/api/reporting/runs"): _e(
        "Reports & history",
        "Run history for a stakeholder role",
        "Past runs, newest first, with each run's fields limited to what the given role "
        "may see (executive, qa_lead, engineer, viewer). Optionally filtered by target "
        "or verdict. The optional overview aggregates all matching runs independently "
        "of pagination and includes up to 120 recent trend points. Reads stored data only.",
        returns="`role`, `count`, `total`, `runs` and optional `overview`.",
    ),
    ("GET", "/api/reporting/trend"): _e(
        "Reports & history",
        "A metric's trend across runs",
        "The chosen metric (p95, p99, error rate, avg or RPS) across recent runs, "
        "oldest to newest, as points for a trend chart. Optionally filtered by target "
        "or plan. Reads stored data only; no AI.",
        returns="`metric`, `target`, `plan_id`, `points`.",
    ),
    # ------------------------------------------------------------ SLA profiles
    ("GET", "/api/sla"): _e(
        "SLA profiles", "List SLA profiles", "The saved sets of pass/fail thresholds.", returns="`profiles`."
    ),
    ("GET", "/api/sla/usage"): _e(
        "SLA profiles",
        "Where pass-rule sets are used",
        "For each saved set, the tests whose pass rules include it (all or part) and whether each "
        "test's latest finished full run meets the set, judged from the values the run measured. "
        "Reads stored data only; no AI.",
        returns="`profiles`: `id`, `tests`, `met`, `missed`, `not_run`.",
    ),
    ("POST", "/api/sla"): _e(
        "SLA profiles",
        "Save an SLA profile",
        "Saves a named set of thresholds so it can be applied to other plans.",
        "write",
        returns="`id`, `name`.",
    ),
    ("DELETE", "/api/sla/{sla_id}"): _e(
        "SLA profiles",
        "Delete an SLA profile",
        "Removes a saved SLA profile. Plans that already use its thresholds are not changed.",
        "write",
        returns="`deleted`.",
    ),
    # --------------------------------------------------------------------- Git
    ("GET", "/api/export/settings"): _e(
        "Git",
        "Git export options",
        "The Git hosts users may push to (if restricted) and the CI systems a pipeline file can be generated for.",
        returns="`allowed_hosts`, `ci_options`.",
    ),
    ("POST", "/api/scripts/{script_id}/export/git"): _e(
        "Git",
        "Save a test to Git",
        "Builds a ready-to-run performance framework around the approved k6 test (test, "
        "config, CI pipeline file, README) and commits and pushes it to the repository "
        "and branch given. A one-time `git_token` is used for this call only and never stored; "
        "without one, https pushes use the project's saved push access for its own repository. "
        "`commit_message` (optional, up to 2000 characters) replaces the default message.",
        "integrate",
        returns="`framework`, `test`, `repo_url`, `branch`, `commit`, "
        "`changed`, `files`, `required_secrets`, `warnings`.",
    ),
    ("POST", "/api/scripts/{script_id}/export/zip"): _e(
        "Git",
        "Download a test as a framework zip",
        "The same framework as 'Save a test to Git', as a .zip download instead of a push.",
        returns="A .zip file, as an attachment. Header `X-Required-Secrets` lists the CI secrets "
        "(comma-separated) and `X-Export-Warnings` holds the export notes as percent-encoded JSON.",
    ),
    ("POST", "/api/git/scan"): _e(
        "Git",
        "Browse a repository for tests",
        "Lists the PerfAgent tests and other load scripts found in a repository branch. "
        "Read-only; the token is used for this call only.",
        "integrate",
        returns="`repo_url`, `branch`, `commit`, `frameworks` (importable "
        "tests), `other_scripts` (viewable), `truncated`.",
    ),
    ("POST", "/api/git/import"): _e(
        "Git",
        "Import a test from Git",
        "Loads one PerfAgent test from a repository back as an editable plan (and its data file, if it was committed).",
        "integrate",
        returns="`plan_id`, `load_model`, `framework`, `test`, `commit`, "
        "`data_file_id`, `data_fields`, `missing_secrets`, `warnings`.",
    ),
    ("POST", "/api/git/script"): _e(
        "Git",
        "View another script from Git",
        "Returns the text of a script in the repository that was not made by PerfAgent, "
        "for reference or to run as your own script.",
        "integrate",
        returns="The script's path, tool and content.",
    ),
    # ----------------------------------------------------------------- Jenkins
    ("GET", "/api/jenkins/settings"): _e(
        "Jenkins", "Jenkins options", "The Jenkins hosts users may call, if restricted.", returns="`allowed_hosts`."
    ),
    ("POST", "/api/jenkins/trigger"): _e(
        "Jenkins",
        "Start a Jenkins build",
        "Starts the Jenkins job for a saved test with the test name and environment as "
        "parameters. This causes Jenkins to run the load test.",
        "integrate",
        returns="`queue_id` (to follow), `job`, `warnings`.",
    ),
    ("POST", "/api/jenkins/status"): _e(
        "Jenkins",
        "Follow a Jenkins build",
        "Whether the build is queued, running or finished, the next part of its console "
        "output, and the k6 results once it is done.",
        "integrate",
        returns="`state`, `build_number`, `build_url`, `log` (+ `log_next`, "
        "`log_more`), `result`, `results`, `verdict`.",
    ),
    ("POST", "/api/jenkins/stop"): _e(
        "Jenkins", "Stop a Jenkins build", "Aborts a running build.", "integrate", returns="`stopped`."
    ),
    ("POST", "/api/jenkins/setup-job"): _e(
        "Jenkins",
        "Create or update the Jenkins job",
        "Creates the Pipeline job for a framework in Jenkins, or updates it, so the saved tests can be run there.",
        "integrate",
        returns="`action` (created / updated), `job`, `warnings`.",
    ),
    # ------------------------------------------------------------ Integrations
    ("GET", "/api/integrations"): _e(
        "Integrations",
        "Saved Git and Jenkins details",
        "The non-secret details remembered for a plan (repository, branch, job) and the "
        "last-used defaults, so forms can be pre-filled. Tokens are never stored, so "
        "they are never returned.",
        returns="`plan_id`, `git`, `jenkins`, `saved`.",
    ),
    ("DELETE", "/api/integrations"): _e(
        "Integrations",
        "Forget saved details",
        "Forgets the saved Git details, Jenkins details, or both, for a plan.",
        "write",
        returns="What remains saved: `plan_id`, `git`, `jenkins`, `saved`.",
    ),
    # ----------------------------------------------------------- Observability
    ("GET", "/api/home/queue"): _e(
        "Observability",
        "List Home work items",
        "Read recent results, runs to fix, unapproved drafts, Git differences and push failures in readable projects.",
        "read",
        returns="Bounded lists for the Home queue, each filtered to readable projects.",
    ),
    ("GET", "/api/notifications"): _e(
        "Observability",
        "List notifications",
        "Read recent run and Git updates in readable projects.",
        "read",
        returns="The newest notification items and the hosted read time.",
    ),
    ("POST", "/api/notifications/seen"): _e(
        "Observability",
        "Mark notifications read",
        "Advance your read time in the active organization.",
        "write",
        returns="The updated read time in hosted mode.",
    ),
    ("GET", "/api/audit"): _e(
        "Observability",
        "Audit log",
        "Recent actions — plans created, scripts generated, runs started, pushes to "
        "Git — with when, on what, and the tokens spent.",
        returns="`events`.",
    ),
    ("GET", "/api/usage/total"): _e(
        "Observability",
        "AI usage so far",
        "Total tokens and a rough cost across all AI calls.",
        returns="`tokens`, `cost_usd`, `ai_calls`.",
    ),
    ("GET", "/api/traces"): _e(
        "Observability",
        "AI call traces",
        "One record per AI call: which step made it, the model, tokens, time taken, "
        "whether it succeeded and how many values were redacted. For debugging and "
        "cost review; prompts are stored redacted.",
        returns="`traces`.",
    ),
    ("GET", "/api/metrics"): _e(
        "Observability",
        "Prometheus metrics",
        "Live run metrics in Prometheus text format for a Prometheus server to scrape "
        "and Grafana to chart. Deterministic; no AI. Series are grouped by scenario, "
        "environment and load tool; per-run detail lives in the run history, not here.",
        returns="Prometheus exposition text (not JSON).",
    ),
    # ------------------------------------------------------------------ System
    ("GET", "/api/health"): _e(
        "System",
        "Health check",
        "Whether the app is up and can reach its database, which database is in use "
        "(SQLite or Postgres) and whether its tables are up to date. Returns 503 if the "
        "database cannot be reached. Suitable as a container health check.",
        returns="`status`, `database` (backend, host, name, schema state).",
    ),
    ("GET", "/api/workspace/session"): _e(
        "System",
        "Workspace session mode",
        "Reports whether the current workspace request was authenticated by the managed gateway.",
        returns="`managed`.",
    ),
    ("GET", "/api/tools"): _e(
        "System",
        "Supported load tools",
        "The load tools a script can be generated for, k6 first. `details` says, per tool, "
        "whether it is the primary tool, whether PerfAgent can run it, and whether its output "
        "is experimental, with a plain-language list of known gaps.",
        returns="`tools` (names), `details` (list of `tool`, `label`, `filename`, `primary`, "
        "`experimental`, `runs_in_perfagent`, `summary`, `known_gaps`).",
    ),
}


def doc(method: str, path: str) -> dict:
    """Decorator arguments for a route: ``@app.get(path, **doc("GET", path))``."""
    entry = ENDPOINTS[(method.upper(), path)]
    parts = [entry.description, f"**Access level:** `{entry.access}` — {ACCESS_LEVELS[entry.access]}."]
    if entry.uses_ai:
        parts.append("**Uses AI:** yes — spends tokens; inputs are redacted first.")
    return {
        "tags": [entry.tag],
        "summary": entry.summary,
        "description": "\n\n".join(parts),
        "response_description": entry.returns,
        "openapi_extra": {"x-access": entry.access, "x-uses-ai": entry.uses_ai},
    }


__all__ = ["API_TITLE", "API_DESCRIPTION", "TAGS", "ACCESS_LEVELS", "ENDPOINTS", "EndpointDoc", "doc"]
