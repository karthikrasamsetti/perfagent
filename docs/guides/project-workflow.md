# Project-based performance testing

[Back to PerfAgent](../../README.md) · [Feature tracker](../status/feature-tracker.md)

The landing page is at `/` and the workspace is at `/workspace`. In the workspace, open **Projects** to create a project or import a Git framework, then keep its tests and execution history together.

**Open project** takes you to that project's workspace. Search its saved tests on the left. The Git framework panel shows the configured repository, branch, and expected export folders. Use **Project settings** to change those defaults and **Import / sync Git** to browse or import the repository contents.

## Project setup

Set a project name, description, default target/environment, framework folder, and optional repository, branch and CI templates. How Save to Git signs in is a project setting: **Project settings → Git push access** (this computer's Git sign-in, or a saved access token). See [Git, CI and runners](integrations.md#save-tests-to-git-and-import-them-back).

To see a finished example first, choose **Add the sample project** on Projects (or Home, on an empty workspace). See [Try the sample project](../getting-started/testing-guide.md#try-the-sample-project-2-minutes). Project cards show the latest run: verdict and when, the target host, tests and environment.

To remove a project, open its **Project settings** and use **Delete project**. You confirm by typing its name, it is refused during a run, and it is recorded in Activity.

Existing plans and planning conversations are assigned to **Imported workspace** during the automatic database migration. They keep their script versions and reports. A new database starts with an empty project catalog.

Conversation sessions retain the selected project and test name on the server, including when resuming or building a plan later. The conversation history list is filtered by project.

## Create and reuse tests

1. Open a project and choose **Create test**.
2. Enter the test name and purpose, then choose a Describe tab: Quick start (Recommended), Manual form or Conversation (Beta). See [Describe modes](workflow.md#describe-modes).
3. Review journeys, authentication, data, assertions and thresholds.
4. Save named workload profiles such as Average, Stress and Soak. Selecting a profile applies its load shape and thresholds to the editor; approve/generate to create a new execution version.
5. In Verify, select **Check everything** (and optionally run the smoke test), then **Start load test**. See the [Verify row](ui-field-guide.md#feature-map).
6. Open the project dashboard or test library to review results and select a compatible baseline.

Each test opens with its latest script in Verify. Repeat approval reuses that version when the generated code and frozen inputs match. **View history** lists older versions for inspection or download and groups smoke artifacts separately.

**Import script** and **Git framework** are separate actions within the open project. Existing scripts retain their own name/content. Generated scripts remain the supported path for framework publishing.

Git import can import/synchronize every valid test in a discovered framework. Reimporting a framework/test into the same project updates the existing logical test while retained script snapshots and completed reports stay intact. Tests requiring missing secrets or data still need review before generation. Tests removed from Git are not automatically deleted from PerfAgent.

## Project and admin dashboards

- The project dashboard scopes its summaries, run list, filters and comparison choices to the selected project. Its summary counts cover the project; charts and table statistics cover the current filtered page.
- The admin overview aggregates every project. Set `ADMIN_API_TOKEN` to a long random value in the server environment and restart. Enter that value in **Admin overview**. The browser keeps it in the current page only and sends it as `X-Perfagent-Admin`.
- Empty `ADMIN_API_TOKEN` disables the admin endpoint. The presentation-role dropdown does not grant administrator access.

In local mode (`PERFAGENT_ACCESS_MODE=local`, the default) there is no user login, and projects organize data rather than enforce access. Managed mode relies on an access gateway and `PERFAGENT_PROJECT_GRANTS` to give invited members `viewer` or `editor` roles per project; see [Architecture](../reference/architecture.md). Hosted sign-in still needs verification against the organization's gateway.

## Git publication

Repository, branch, framework folder and CI selections are inherited from the project. Each test has a distinct folder below `<framework>/tests/<test>/`. Export uses the selected script's frozen model and dataset instead of a newer edited plan. An explicitly supplied export option can override its project default.

Generated framework files continue to use the existing secret extraction and export checks. Git sign-in follows the project's Git push access setting, or a one-time token is entered for that push. Project Git settings do not change this source repository's Git branch.

## Legacy workspace

The React workspace serves this whole workflow against the FastAPI JSON APIs; see [frontend/README.md](../../frontend/README.md) for development and build commands. The previous single-file workspace is still available at `/legacy` as a fallback. The [SPA migration notes](../archive/SPA_MIGRATION.md) are archived.
