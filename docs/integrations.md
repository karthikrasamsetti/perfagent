# Git, CI, and runner integrations

[Back to PerfAgent](../README.md)

## Try a pipeline connection locally

Open **Tools → Integrations → select a project → Try the pipeline connection demo**. Select Azure DevOps, GitHub Actions, GitLab CI, Jenkins, or Custom CI. Enter sample pipeline, runner, and environment values, then choose **Test demo connection → Simulate pipeline run → View sample k6 result**. The demo runs in the browser with sample results.

## Publish a k6 result automatically

1. Open **Tools → Integrations** or use **Integrations** from Project settings. Select your test project, then choose **Run externally and receive results → Set up result publishing**. For a standalone VM, choose **Use a VM or self-hosted runner** and keep **Custom CI** as the provider.
2. Map the provider, saved test, actual target, and environment. Create the publisher and copy its one-time token into your CI secret store as `PERFAGENT_PUBLISH_TOKEN`.
3. Add the displayed shell step after k6. Configure your CI to execute the step after threshold failures too, while preserving k6's exit status. Supply the generated `PERFAGENT_PUBLISH_URL` at an address the runner can reach, `K6_SUMMARY` pointing at the summary file, and `CI_RELEASE` with the release or commit. Set `CI_RUN_URL` to a stable pipeline run link when available.
4. Refresh publisher status in Integrations. **Open latest report** links to the imported result. Revoke a publisher to stop future uploads while preserving previously imported reports.

The publisher uses the same summary format as manual import. Its token only submits results for the selected test, target, and environment. This setup is available in local mode. For remote CI, keep the local workspace private and expose only the publishing endpoint through an HTTPS route reachable by the runner. Provider account login, pipeline discovery, and direct triggering require a separate connection.

## Run a saved test on GitHub Actions

When creating a project, choose an external runner or select **Set up later · run locally**. Local remains available regardless of the connection. The top-bar **Run on** selection applies to the next run in the current browser session. **Start load test** in Verify opens a confirmation dialog with that selection. Verify and the top bar offer GitHub Actions for every test in a project with a saved GitHub connection. A results publisher receives reports from externally started jobs and does not add a launch option.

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

The workflow runs its committed workload and picks its own runner. PerfAgent displays the configured target and workload description for review. Keep Verify open to let PerfAgent fetch the artifact and save the report when GitHub finishes. The exported workflow uses the artifact name `perf-results-<framework>` and a root-level `<test>-summary.json` file. Re-export and push the latest workflow to also record the Git commit and workload fingerprint. Approve a passing run from that workflow as the baseline for a percentage regression budget. Older summaries can use absolute latency, error-rate, and throughput limits. For a custom workflow, set the `artifact` field in the test configuration to match its artifact name. If the run ID or artifact is unavailable, use manual summary import. [GitHub workflow dispatch API](https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event)

## Azure DevOps with an existing runner

Export the framework with the Azure template enabled. In Azure DevOps, create a pipeline pointing to the exported `ci/azure-pipelines.yml`. During a manual run, choose the test and environment, then enter your approved self-hosted Linux pool in **Self-hosted Linux agent pool, or Microsoft-hosted**. The default uses Microsoft's hosted Ubuntu runner. Keep test secrets in Azure DevOps secret variables and use a runner with network access to the approved target. The pipeline publishes k6 results as artifacts. [Azure Pipelines parameters](https://learn.microsoft.com/en-us/azure/devops/pipelines/process/runtime-parameters?view=azure-devops) · [Self-hosted Linux agents](https://learn.microsoft.com/en-us/azure/devops/pipelines/agents/linux-agent?view=azure-devops)

## Bring back an external k6 result

1. Download the exported pipeline artifact's `<test>-summary.json` file. For a test you run yourself, use `k6 run --summary-export ci-summary.json loadtest.js`.
2. Open **Project workspace → Import k6 CI result** and choose an existing test.
3. Upload the JSON and enter the actual target, environment, and release. Add a pipeline run URL if available, such as an Azure DevOps results link with a `buildId` query parameter.
4. Choose **Import and open report**. The result appears in Dashboard and saved run history with the **external** run mode.

The importer accepts aggregate HTTP summaries up to 2 MB. It preserves the available measurements and threshold outcomes. Use the pipeline run link to reach the original artifacts. PerfAgent uses the pipeline URL to deduplicate inside the selected test, or the summary metrics if the link is blank. Summary imports don't supply a verified workload fingerprint for release decisions.

## Save tests to Git and import them back

### Save to Git (Step 3)

After generating a k6 script, the **Save to Git for CI/CD** card exports it into a named
framework and pushes it. Enter a framework name, a test name, the repository URL, branch
and an access token with push rights (not needed for SSH URLs). The token is used for that
push only and is never stored; no user name is needed. The exported script is built by the
**same deterministic generator** used in the app, so it carries your assertions, correlation,
dynamic data, GraphQL and TLS settings — with secret header values swapped for CI-provided
environment variables.

```
<framework>/
  tests/<test>/loadtest.js · plan.json · test.json
  environments/dev.env          BASE_URL (copy for uat.env, staging.env, …)
  scripts/run-tests.sh · .ps1   run one test or all
  ci/Jenkinsfile · azure-pipelines.yml · gitlab-ci.yml
  README.md · perfagent.json
.github/workflows/perf-<framework>.yml
```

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

### Import from Git (a tab on Step 1)

**Import an existing test from Git** lists what's on a branch:

* **Tests PerfAgent saved** — *Import* loads one back as an editable plan (Step 2), asking
  again for its secrets; committed test data comes along. Tests whose `loadtest.js` was
  edited by hand are flagged, because PerfAgent rebuilds scripts from the plan.
* **Other load-test scripts** (k6, Locust, JMeter) — *View* shows them; a k6 script can be
  loaded with *Use this script*, exactly like the "My k6 script" tab.

Every push and import is recorded in the activity log. The server needs `git` 2.31+.
Admins can set `GIT_ALLOWED_HOSTS`, `GIT_AUTHOR_NAME` and `GIT_AUTHOR_EMAIL` in `.env`.

API: `POST /api/scripts/{id}/export/git`, `POST /api/scripts/{id}/export/zip`,
`GET /api/export/settings`, `POST /api/git/scan`, `POST /api/git/import`, `POST /api/git/script`.

## Run in Jenkins (Step 3)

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

**Never saved:** Git tokens, Jenkins API tokens and test secrets — you enter those each time.
URLs that contain credentials are refused. *Forget saved details* on each card removes them
(for that plan and from the last-used defaults). They live in the `integration_settings`
table, which is added automatically to existing databases.

API: `GET /api/integrations?plan_id=…`, `DELETE /api/integrations?plan_id=…&section=git|jenkins|all`.
