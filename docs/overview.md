# PerfAgent at a glance

[Back to the docs](README.md) · [Diagrams](diagrams/README.md) · [Screenshots](guides/screenshots.md)

A five-minute read. It explains what PerfAgent is, how it works and where to go next.

## What it is

PerfAgent is a performance-testing workspace. You say what must be true for a release, for example "checkout p95 under 800 ms at 50 requests per second". PerfAgent builds the test, runs it with k6, and answers requirement by requirement: **met**, **not met**, or **not enough evidence**.

[![A PerfAgent report: the answer first, then the evidence](screenshots/sample-report.png)](screenshots/sample-report.png)

## Who it is for

| You are | PerfAgent gives you |
| --- | --- |
| A tester | A test built from plain notes, a URL, cURL or an API file, checked before any load is sent |
| A developer | A ready-to-run k6 framework in Git, the same result locally and in CI, and the endpoint that slowed down |
| A release or product owner | One answer per requirement, compared with the last approved release |

## How a test works

Every test follows five steps. Nothing sends load until you start the run.

| Step | You | PerfAgent |
| --- | --- | --- |
| 1. Describe | Paste notes, a URL, cURL or a file, and say what must pass | Finds the requests and tries them once on your site |
| 2. Review plan | Read the plan as one sentence, fix what it flags, approve | Flags gaps, such as a value with no source or a test too short to hold its rate |
| 3. Verify | Click **Check everything** | Checks the engine, target, data, script and each journey, with no load |
| 4. Run | Start the load test | Shows live throughput, latency and errors |
| 5. Report | Read the answer, set a baseline, share it | Judges each requirement and compares the run with the baseline |

Picture: [the five steps](diagrams/README.md#1-the-five-steps-of-every-test). Screens: [screenshot gallery](guides/screenshots.md).

## Four ideas behind it

- **Requirement-led.** Every requirement is tied to something measurable, and the report judges each one.
- **AI proposes, code decides.** AI drafts plans and explains results, after secrets are removed. Code computes pass or fail. [Diagram](diagrams/README.md#2-ai-proposes-code-decides)
- **You approve first.** Plans are reviewed and approved before a script is frozen and run.
- **One answer everywhere.** The same report on screen, in HTML and JSON, from local runs and from CI.

## What is inside

| Part | What it does |
| --- | --- |
| Workspace (React) | Every screen: Home, Projects, Describe, Review, Verify, Run, Report, Dashboard |
| API (FastAPI) | One server for the screens, CI pipelines and scripts |
| Planner and guardrails | AI drafts with secrets removed; code fixes the target, load shape and checks |
| Script renderer | Turns the approved plan into a k6 script (also Locust, JMeter, Gatling exports) |
| Runner and analyzer | Runs k6, aggregates measurements, computes the verdict and compares with the baseline |
| Storage | SQLite on a laptop, PostgreSQL for a team; each organization's data kept apart |
| Integrations | Git, GitHub Actions, Azure Pipelines, Jenkins, Prometheus and Grafana |

Picture: [system at a glance](diagrams/README.md#3-system-at-a-glance). Details: [Architecture](reference/architecture.md).

## Where tests run

- **On your machine:** the full workflow, with k6 downloaded automatically.
- **In your CI:** save the test to Git and run it in GitHub Actions, Azure Pipelines or Jenkins; results come back as the same report. [Diagram](diagrams/README.md#7-running-in-your-ci)
- **Hosted for a team:** organizations, members and roles work today. Load from the hosted service waits for an isolated Linux runner; see the [roadmap](status/roadmap.md).

## Safety

- Load-test only systems you own or may test. The **practice shop** (port 8010) is a safe target for learning.
- Secrets are removed before anything reaches an AI provider.
- Verify sends one request per journey, never load. Load starts only when you click **Start load test**.

## Try it

1. Set it up: [Local setup](getting-started/local-setup.md).
2. Add the **sample project** (Projects → *Add the sample project*) to see a finished test with recorded runs and a release decision.
3. Build your own: [hands-on testing guide](getting-started/testing-guide.md).

## Where to go next

| If you want to | Read |
| --- | --- |
| Use PerfAgent day to day | [Workflow](guides/workflow.md) · [UI field guide](guides/ui-field-guide.md) |
| Connect Git, CI or monitoring | [Git, CI and runners](guides/integrations.md) · [Monitoring](guides/observability.md) |
| Understand the system | [Diagrams](diagrams/README.md) · [Architecture](reference/architecture.md) · [Operations and API](reference/operations.md) |
| Work on the code | [CONTRIBUTING](../CONTRIBUTING.md) · [Branches and releases](development/branching.md) |
| See what is done and what is next | [Feature tracker](status/feature-tracker.md) · [Roadmap](status/roadmap.md) |
