# Git, CI, and runner integrations

[Back to PerfAgent](../../README.md)

## Try a pipeline connection locally

Open **Tools → Integrations → select a project → Try the pipeline connection demo**. Select Azure DevOps, GitHub Actions, GitLab CI, Jenkins, or Custom CI. Enter sample pipeline, runner, and environment values, then choose **Test demo connection → Simulate pipeline run → View sample k6 result**. The demo runs in the browser with sample results.

## Publish a k6 result automatically

1. Open **Tools → Integrations** or use **Integrations** from Project settings. Select your test project, then choose **Run externally and receive results → Set up result publishing**. For a standalone VM, choose **Use a VM or self-hosted runner** and keep **Custom CI** as the provider.
2. Map the provider, saved test, actual target, and environment. Create the publisher and copy its one-time token into your CI secret store as `PERFAGENT_PUBLISH_TOKEN`.
3. Add the displayed shell step after k6. Configure your CI to execute the step after threshold failures too, while preserving k6's exit status. Supply the generated `PERFAGENT_PUBLISH_URL` at an address the runner can reach, `K6_SUMMARY` pointing at the summary file, and `CI_RELEASE` with the release or commit. Set `CI_RUN_URL` to a stable pipeline run link when available.
4. Refresh publisher status in Integrations. **Open latest report** links to the imported result. Revoke a publisher to stop future uploads while preserving previously imported reports.

The publisher uses the same summary format as manual import. Its token only submits results for the selected test, target, and environment. This setup is available in local mode. For remote CI, keep the local workspace private and expose only the publishing endpoint through an HTTPS route reachable by the runner. Provider account login, pipeline discovery, and direct triggering require a separate connection.

## Run a saved test on GitHub Actions

When creating a project, choose an external runner or select **Set up later · run locally**. Local remains available regardless of the connection. **Runs on** in Verify’s launch card sets where this project’s runs go by default in the current browser session. **Start load test** opens a confirmation dialog preselected with that choice; changing it there applies to that run only. Verify offers GitHub Actions for every test in a project with a saved GitHub connection. A results publisher receives reports from externally started jobs and does not add a launch option.

### Connect with a repository URL and token

In **Integrations → GitHub Actions**, enter your `https://github.com/owner/repo` URL and a token scoped to that repository. Select **Test connection**, then **Save connection**. The check reads repository and workflow metadata without starting a job. Use **Actions: Read and write** for launching. GitHub checks write permission when you start a workflow.

The local backend saves the credential encrypted, with a private key in `~/.perfagent/github-credential.key` on the machine running PerfAgent. The credential never appears in the saved project response. Replace or disconnect it from the same screen. In **Verify → Start load test → GitHub Actions**, choose the workflow and committed folder for this test, then select **Check access and save**.

### Sign in with GitHub instead

1. In **Integrations → GitHub Actions**, select **Install GitHub App**. On GitHub, grant the app access to the repository that contains the workflow.
2. Back in PerfAgent, enter the repository and choose **Connect GitHub**. A repository administrator authorizes the connection on GitHub. PerfAgent uses a short-lived installation credential for the selected repository.
3. In the saved test, open **Verify → Start load test → GitHub Actions** and choose an active workflow. Enter the Git ref and test folder expected by the exported workflow. Confirm the environment and target. Under **Advanced workflow details**, verify the expected runner and describe the committed workload. Select **Check access and save**.
4. Review the saved settings and select **Start on GitHub Actions**.

### One-time GitHub App registration

The PerfAgent deployment administrator registers a GitHub App with repository **Actions: Read and write** and sets the callback to the PerfAgent origin followed by `/api/github-app/callback`. For local Vite development, use `http://localhost:5173/api/github-app/callback` and open PerfAgent at the same origin. Register the callback in GitHub as well. The flow starts authorization separately from app installation.

Set these values on the backend, then restart once. Individual users authorize from Integrations.

```dotenv
PERFAGENT_GITHUB_APP_ID=12345
PERFAGENT_GITHUB_APP_SLUG=your-perfagent-app
PERFAGENT_GITHUB_APP_CLIENT_ID=your-client-id
PERFAGENT_GITHUB_APP_CLIENT_SECRET=your-client-secret
PERFAGENT_GITHUB_APP_PRIVATE_KEY="-----BEGIN RSA PRIVATE KEY-----\n...\n-----END RSA PRIVATE KEY-----"
PERFAGENT_GITHUB_APP_CALLBACK=http://localhost:5173/api/github-app/callback
```

Keep the client secret and private key in deployment secrets. For deployed HTTPS origins, configure access logs to omit callback query parameters. This connection flow is currently available in the local workspace. Disconnecting unlinks the repository and its test mappings in PerfAgent. Remove the installation in GitHub to revoke the app there.

For server-managed local configuration, the backend also accepts a JSON map keyed by test ID.

```dotenv
PERFAGENT_GITHUB_WORKFLOWS='{"YOUR_TEST_ID":{"repository":"example/performance","workflow":"perf-checkout.yml","ref":"main","test":"checkout","environment":"qa","target":"http://127.0.0.1:8000","runner":"GitHub-hosted Ubuntu","workload":"One iteration against a fixture started by the workflow"}}'
```

The workflow runs its committed workload and picks its own runner. PerfAgent displays the configured target and workload description for review. PerfAgent tracks identified jobs and imports the artifact in the background while its backend runs. The exported workflow uses the artifact name `perf-results-<framework>` and a root-level `<test>-summary.json` file. Re-export and push the latest workflow to also record the Git commit and workload fingerprint. Approve a passing run from that workflow as the baseline for a percentage regression budget. Older summaries can use absolute latency, error-rate, and throughput limits. For a custom workflow, set the `artifact` field in the test configuration to match its artifact name. If the run ID or artifact is unavailable, use manual summary import. [GitHub workflow dispatch API](https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event)

## Azure DevOps with an existing runner

Export the framework with the Azure template enabled. In Azure DevOps, create a pipeline pointing to the exported `ci/azure-pipelines.yml`. During a manual run, choose the test and environment, then enter your approved self-hosted Linux pool in **Self-hosted Linux agent pool, or Microsoft-hosted**. The default uses Microsoft's hosted Ubuntu runner. Keep test secrets in Azure DevOps secret variables and use a runner with network access to the approved target. The pipeline publishes k6 results as artifacts. [Azure Pipelines parameters](https://learn.microsoft.com/en-us/azure/devops/pipelines/process/runtime-parameters?view=azure-devops) · [Self-hosted Linux agents](https://learn.microsoft.com/en-us/azure/devops/pipelines/agents/linux-agent?view=azure-devops)

## Bring back an external k6 result

1. Download the exported pipeline artifact's `<test>-summary.json` file. For a test you run yourself, use `k6 run --summary-export ci-summary.json loadtest.js`.
2. Open **Tests → Import k6 CI result** and choose an existing test.
3. Upload the JSON and enter the actual target, environment, and release. Add a pipeline run URL if available, such as an Azure DevOps results link with a `buildId` query parameter.
4. Choose **Import and open report**. The result appears in Dashboard and saved run history with the **external** run mode.

The importer accepts aggregate HTTP summaries up to 2 MB. It preserves the available measurements and threshold outcomes. Use the pipeline run link to reach the original artifacts. PerfAgent uses the pipeline URL to deduplicate inside the selected test, or the summary metrics if the link is blank. Summary imports don't supply a verified workload fingerprint for release decisions.

## Save tests to Git and import them back

### Save to Git (in Verify)

After generating a k6 script, **Save to Git** in Verify's header exports it into a named
framework and pushes it to the project's repository on GitHub, Azure DevOps, GitLab,
Bitbucket or any other Git server.

How the push signs in is set once under **Project settings → Git push access**:

- **Use this computer's Git sign-in** (local mode only). PerfAgent pushes the way `git push`
  does in your terminal: your credential helper or Git Credential Manager for https://
  addresses, your SSH key for SSH addresses. Nothing is stored in PerfAgent. **Check and use**
  proves it with a dry-run push, which changes nothing. Git never prompts: if the sign-in is
  missing or expired, the check or the push fails with a plain message.
- **Save an access token** for https:// addresses. It is checked, encrypted and used only for
  that repository. Create the narrowest token that can push: a GitHub fine-grained token with
  Contents read and write; an Azure DevOps token with Code read & write (tokens for all
  organizations stop working in January 2027); a GitLab project access token with
  `write_repository`; a Bitbucket repository access token or API token with write (app
  passwords no longer work).
- With neither, Save to Git asks for a one-time token, used for that push only.

**Save to Git** is in Verify's header and on each row of the Test Library. It opens a dialog with the project's destination, an editable commit message, and a one-time token field only when one is needed. Project settings also has a short "Why does pushing need a sign-in?".

This is separate from the GitHub Actions connection below, which uses its own repository URL and token to run workflows.

[![Project settings: Git push access](../screenshots/project-push-access.png)](../screenshots/project-push-access.png) [![Save to Git dialog](../screenshots/verify-save-to-git.png)](../screenshots/verify-save-to-git.png)

A hosted PerfAgent never uses the server's own Git sign-in or SSH key: it needs a token. The exported script is built by the
**same deterministic generator** used in the app, so it carries your assertions, correlation,
dynamic data, GraphQL and TLS settings — with secret header values swapped for CI-provided
environment variables.

```
<framework>/
  tests/<test>/loadtest.js · plan.json · test.json
  lib/config.js                 applies config/<env>.json and the tier to every test
  lib/http.js · data.js         helpers for tests written by hand
  config/dev.json               budgets and smoke/load tiers per environment (yours to edit)
  environments/dev.env          BASE_URL (copy for uat.env, staging.env, …)
  scripts/run-tests.sh · .ps1   run one test or all, in a tier
  scripts/validate-tests.sh     k6 inspect every test, no traffic
  ci/Jenkinsfile · azure-pipelines.yml · gitlab-ci.yml
  README.md · perfagent.json
.github/workflows/perf-<framework>.yml
```

* **Tiers:** `sh scripts/run-tests.sh <test|all> <env> smoke` runs 1 virtual user per
  journey for 30 seconds and checks only error budgets; `load` (the default) runs the
  approved plan. The tier comes from the third argument, else `PERF_TIER`. Every CI
  file has a tier input (GitHub `tier`, Azure `tier`, Jenkins and GitLab `PERF_TIER`);
  PerfAgent's own dispatches leave it at `load`.
* **Per-environment config:** `config/<env>.json` (selected by `PERF_ENV`, which the run
  script sets from the environment argument) can replace budgets by metric, change or add
  tiers (`vus` + `duration`, or `scale`), and override either for one test. It is created
  once and never overwritten. The target stays in `environments/<env>.env`.
* **Validation:** GitHub Actions, Azure Pipelines, Jenkins and GitLab run
  `scripts/validate-tests.sh` (`k6 inspect`) before the run, so a broken script, missing
  secret, bad config or unknown tier fails fast without sending traffic.
* The generated `loadtest.js` imports only `lib/config.js`; the single-file script used for
  downloads and local runs is unchanged. Repositories exported before this layout still
  match their saved script in the GitHub pre-launch check; export again to get `lib/`,
  `config/` and the tiers. `README.md` is regenerated while it keeps its
  "Managed by PerfAgent" first line.

* Pushing into an existing repository only **adds** files; nothing else is touched.
  PerfAgent refuses to write into a folder it didn't create, so pick a new framework name.
* Secret header values are never committed: the script reads `PERF_HEADER_<NAME>` from the
  environment and stops if one is missing. Add them as CI secrets.
* Test data is only committed if you tick the box. A final scan aborts the push if any secret
  value ended up in a file.
* Thresholds are enforced by k6, so a breach exits with code 99 and fails the pipeline.
* Exporting again with the same names updates the test in a new commit.
* **Download framework (.zip)** gives the same files without Git.
* Uploaded scripts (the "My k6 script" tab) can't be saved to Git yet.

### Import from Git (a tab in Describe)

**Import an existing test from Git** lists what's on a branch:

* **Tests PerfAgent saved** — *Import* loads one back as an editable plan (Review), asking
  again for its secrets; committed test data comes along. Tests whose `loadtest.js` was
  edited by hand are flagged, because PerfAgent rebuilds scripts from the plan.
* **Other load-test scripts** (k6, Locust, JMeter) — *View* shows them; a k6 script can be
  loaded with *Use this script*, exactly like the "My k6 script" tab.

Locust, JMeter and Gatling scripts generated by PerfAgent are experimental and are not
exported to Git; see [generators.md](generators.md) for what each one supports.

Every push and import is recorded in the activity log. The server needs `git` 2.31+.
Admins can set `GIT_ALLOWED_HOSTS`, `GIT_AUTHOR_NAME` and `GIT_AUTHOR_EMAIL` in `.env`.

API: `POST /api/scripts/{id}/export/git`, `POST /api/scripts/{id}/export/zip`,
`GET /api/export/settings`, `POST /api/git/scan`, `POST /api/git/import`, `POST /api/git/script`.

## Run in Jenkins (from Verify)

The **Run in Jenkins** card triggers the Jenkins pipeline for a test you saved to Git and
follows it in PerfAgent: queued → running → finished, with the console log streaming in, a
link to the build, and — when it finishes — the k6 results the Jenkinsfile archived
(requests, req/sec, error rate, avg / p95 / max, each threshold, and a PASS / FAIL verdict).
**Stop** aborts the build.

Enter the Jenkins URL, your Jenkins user name, an **API token** (Jenkins → your name →
Security → API Token), the job name (`folder/job` for folders), the test (or `all`) and the
environment. The token is sent with each call and never stored.

**Set up Jenkins job** creates the Pipeline job — or updates it if it exists — pointing at
`<framework>/ci/Jenkinsfile` in your repository, with the `TEST` and `PERF_ENV` parameters
declared, so no manual first build is needed (needs the *Job/Create* permission; give a Git
credentials ID for private repositories). If you create the job by hand instead, run it once
in Jenkins so it learns its parameters.

Jenkins side: Pipeline + Git plugins; a Linux/macOS agent with `curl`, `sha256sum` and `tar`, or a
Windows agent with PowerShell (the Jenkinsfile picks the right one and downloads k6 once per
workspace, verifying its checksum); and a
*Secret text* credential for each secret the test needs (e.g. `PERF_HEADER_AUTHORIZATION`).
PerfAgent must be able to reach Jenkins, and Jenkins must reach Git and the application.
Admins can restrict which Jenkins servers may be called with `JENKINS_ALLOWED_HOSTS`.

API: `POST /api/jenkins/trigger`, `/api/jenkins/status`, `/api/jenkins/stop`, `/api/jenkins/setup-job`.

### Saved Git and Jenkins details

PerfAgent remembers the **non-secret** details you used, per plan, so you don't retype them:
the Git repository, branch, framework, test and pipelines; the Jenkins URL, user name, job,
test and environment, and the job set-up details (repository, branch, framework, Git
credentials ID). They are saved only after something **succeeds** — a push, an import, a
Jenkins run or job set-up — and filled in when you open the plan again from *Saved plans*.
A brand-new plan starts with the last-used repository, branch, Jenkins URL, user name,
Git credentials ID and environment.

**Never saved here:** Jenkins API tokens and test secrets, which you enter each time. Git push access is saved only if you choose it under **Project settings → Git push access** (see Save to Git above).
URLs that contain credentials are refused. *Forget saved details* on each card removes them
(for that plan and from the last-used defaults). They live in the `integration_settings`
table, which is added automatically to existing databases.

API: `GET /api/integrations?plan_id=…`, `DELETE /api/integrations?plan_id=…&section=git|jenkins|all`.

## Follow a run after closing Verify

Starting a connected pipeline opens its Run page. Bookmark the page or reopen it from **Runs** under Results. The local backend persists the dispatch and polls independently of browser tabs. It resumes eligible jobs after restart. A retry imports the same pipeline URL into the same report. If GitHub accepts a dispatch without returning a run ID, use the pipeline link to identify it before starting another workload.

Each run reports a provider-neutral stage: dispatching, queued, running, collecting, ready or attention. When GitHub or Azure is unreachable, rate limited or returns a server error, tracking retries with growing waits of up to one minute for about ten minutes. Rejected credentials and missing runs or artifacts stop after three attempts. The run detail names the cause; fix it and choose **Retry** to resume tracking without starting new load.

Before GitHub dispatch, Verify resolves the ref to a commit and checks the workflow, script and configured environment file. Custom workflows can specify repository-relative paths. Commit the approved script and review any differences before launch. Workflows exported by current PerfAgent versions accept a `commit` input and check out that exact commit. When Verify finds this input, dispatch sends the reviewed commit, so a later push to the branch does not change the tested workload. Re-export older frameworks to get pinning. Without it, a provider can advance a branch between checking and dispatch; the run is flagged for attention if the tested commit differs.

## Azure Pipelines walkthrough

1. In **Tools → Integrations → Azure Pipelines**, enter the Azure DevOps project URL. Enter a project-scoped PAT with Build read and execute access, then choose **Verify and save**. PerfAgent stores the credential encrypted and lists visible pipelines.
2. Export the framework with Azure DevOps selected. In Azure, create a YAML pipeline using the committed `<framework>/ci/azure-pipelines.yml`. The template accepts `test`, `environment` and `agentPool` parameters. Refresh the connection after creating the pipeline.
3. In Integrations, create an Azure result publisher for the saved test, actual environment and target. Set `PERFAGENT_PUBLISH_URL` and the secret `PERFAGENT_PUBLISH_TOKEN` in Azure pipeline variables. The URL must be HTTPS and reachable by the selected runner. A Microsoft-hosted runner cannot reach a developer laptop’s localhost. A self-hosted runner with a private route is an alternative.
4. In **Verify → Start load test → Azure Pipelines**, select the pipeline, branch, committed test folder, agent pool and publisher. PerfAgent lists branches of the pipeline's Azure Repos repository and the agent pools available to the project. Listing pools needs the Agent Pools (Read) PAT scope; without it, type the pool name. Pipelines that build a GitHub repository also need the branch typed. Confirm that the committed environment file points to the intended target. Run follows the Azure job, then links the published report, including on a threshold failure.

## Split the load over several machines

One runner can only drive so many users. In the **Where should k6 run?** dialog, GitHub Actions and Azure Pipelines have a **Machines** field (1 to 20). Each machine runs an even share of every journey's users and requests, using k6's execution segments.

**How it works:**
- A results job merges the machines' results into the usual `perf-results-<framework>` artifact, so PerfAgent imports it like any other run.
- Counts, error rates and checks add up exactly.
- Response-time percentiles come from merged histograms, within 0.5%.
- Pass rules are judged again on the merged numbers.
- Test-data rows used **once per user** (a sign-in) differ across machines: user numbers count across the whole test. Frameworks exported before 21 December 2026 gave user 1 on every machine the same row; export again to fix that.
- **Unique** and **sequential** rows also differ across machines, because k6 numbers iterations across the whole test. Sequential rows start again at the top when they run out; unique rows stop the test instead.
- If a machine sends no result, the merge fails and names that machine.
- Only machine 1 sends live telemetry, so the live view shows one machine's share until the run finishes.

**Limits:**
- Workflows exported before this change run on one machine. Export the framework again to split.
- Jenkins and GitLab still run on one machine.
- The merge script is `scripts/merge_k6.py` in the exported framework (standard library only). You can also run it yourself: `python3 scripts/merge_k6.py <folder of part folders> results`.

## Load from several regions

Users far from the site see it differently. A project can send its load from up to 5 regions at the same time, each on a runner you already have there. PerfAgent does not start machines.

**Set it up:**
1. Put a self-hosted runner (GitHub) or agent (Azure) in each region. Give GitHub runners a label per region, such as `eu-west`. Put Azure agents in one pool per region.
2. Open **Project settings → Git and CI options → Load regions** and add each region:
   - its name, for example `eu-west`;
   - its GitHub runner labels, for example `self-hosted, eu-west`;
   - its Azure agent pool;
   - a **weight**, which sets its share of the load;
   - its number of **machines**.

   The form shows each region's share before you save.
3. Save the test to Git again, so the workflow gets one job per region.
4. Start the run as usual. The run dialog shows **Load from** instead of **Machines**.

**What you get:**
- Each region runs its share, all starting at the same time (3 minutes after the run starts, so every runner is ready).
- The results job merges everything into one report.
- The report adds a **By region** table: requests, share, error rate and p50, p95 and p99 per region.
- It flags a region that was clearly slower or failed more. That can be the network or the runner in that region, not the site.
- It also warns when the regions started more than 30 seconds apart.

**Good to know:**
- k6 rounds users to whole numbers. With 4 users at a 2:1 weight the regions get 3 and 1, so the report shows the share each region really sent.
- Runners need `python3`, `curl`, `tar`, `sha256sum` and `sudo` to install k6.
- Each region's runner addresses must be allowed by the site's firewall or bot protection.
- Pass rules apply to the whole test, not to each region.
- Jenkins, GitLab and local runs ignore regions.

## Runner evidence and optional live metrics

Re-export your framework to include the standard-library Python collector. The GitHub and Azure templates run it alongside k6, preserve k6 failure status, and include bounded timeline, endpoint timing and response-check evidence in the summary. Older artifacts remain aggregate-only. The collector retains a bounded latency sample for percentile estimates; full-summary threshold outcomes come from k6.

For live metrics, create a result publisher scoped to this provider, test, target and environment. Use the publisher URL with its final `/results` replaced by `/telemetry`. For GitHub set the Actions variable `PERFAGENT_TELEMETRY_URL` and secret `PERFAGENT_TELEMETRY_TOKEN`. Azure uses the pipeline variable `PERFAGENT_TELEMETRY_URL` and its publisher token. Keep the URL HTTPS and reachable from the runner. The Run page shows the latest measurement and its age. Without delivery, the page shows CI status only.

## Stop a release in the pipeline (release gate)

The GitHub workflow PerfAgent writes has a last step, **PerfAgent release gate**. It is off until you set it up, and it runs only for a single test (not `all`) on the load tier.

1. In PerfAgent, approve a baseline and set release budgets for the test and environment (Report → *Set release budgets and approve this run as the baseline*).
2. In **Integrations**, create a result publisher for the same test, target and environment. Copy its URL (ending in `/results`) and its token.
3. In the GitHub repository (Settings → Secrets and variables → Actions), set the variable `PERFAGENT_RESULTS_URL` to the publisher URL and the secret `PERFAGENT_RESULTS_TOKEN` to the token. Optionally set the variable `PERFAGENT_GATE_STRICT` to `true`.
4. Save the test to Git again so the workflow has the step, then run the workflow with a release label.

The step sends the k6 summary and the workload identity to PerfAgent, prints the release decision and each budget in the log and the job summary, and fails the job when the release is **Blocked**. **Needs evidence** (for example, no baseline yet, or a different workload) passes unless `PERFAGENT_GATE_STRICT` is `true`. A wrong token fails the job; PerfAgent being unreachable fails it only in strict mode. The run also appears in PerfAgent like any published result. The publisher answers any pipeline with its decision (`release.status`, `release.reason`, `release.rules`, `release.exit_code`: 0 Ready, 1 Blocked, 2 Needs evidence), and Jenkins and GitLab have it built in too:

- **Jenkins:** set the job environment variable `PERFAGENT_RESULTS_URL` and add a *Secret text* credential with the ID `PERFAGENT_RESULTS_TOKEN`. After archiving the results, the Jenkinsfile runs `scripts/workload_identity.py` and `scripts/release_gate.py` on Linux and macOS agents (they need `python3`); Windows agents skip the gate with a note.
- **GitLab:** set the CI/CD variables `PERFAGENT_RESULTS_URL` and `PERFAGENT_RESULTS_TOKEN` (masked). A second job, `perf-<framework>-release-gate`, runs after the k6 job in a `python:3.12-slim` image with the k6 job's results, because the k6 image has no Python.

Both scripts are written to the framework's `scripts/` folder on every export, so any other CI can run them the same way.

**Azure Pipelines** has the same gate built in: its *Publish result to PerfAgent and apply the release gate* step uses the variable `PERFAGENT_PUBLISH_URL` and the secret variable `PERFAGENT_PUBLISH_TOKEN` you already set for publishing, plus the optional `PERFAGENT_GATE_STRICT`. A *Record workload identity* step before it lets the run be compared with the baseline. Smoke runs are still published but never gate the pipeline.

## Recurring GitHub regression tests

In the GitHub launch dialog, open **Scheduled regression tests** after Verify matches the committed script. Choose the interval in hours and save. The first execution is due after one interval. Scheduling uses the local backend clock; keep the backend running. After downtime, one due occurrence can run. The scheduler pins the commit and mapping, pauses on a failed check, and avoids replaying ambiguous dispatches. Review and save again after changing the committed workload. Approve release budgets for the environment to get a deduplicated **release.budget_breached** notification in Activity for a blocked scheduled report.
