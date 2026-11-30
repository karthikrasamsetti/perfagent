# PerfAgent

Plan, verify, run, and explain HTTP performance tests in one workspace. Start with a URL or API spec, review a proposed workload, and run it with k6. Use the dashboard to track historical results and the report to explain threshold outcomes and release regressions.

[![PerfAgent release report with baseline comparison](docs/screenshots/release-report.png)](docs/screenshots/release-report.png)

## Try the demo

Open the public landing page at `/` and select **Try the demo** to enter the sample workspace at `/demo`. The sample resets on reload. To run the demo on its own, start it from the repository root, with Node 22.12 or later:

```bash
npm --prefix frontend ci
npm --prefix frontend run demo
```

Open <http://127.0.0.1:4174>. Choose **Start tour** or replay it from **Help → Guided tour**. The tour opens each page and points to its controls using a sample checkout project. Choose **Try the checkout test** to verify and run a sample, or **Open sample report** to go straight to the release comparison. The demo runs in the browser with sample data.

## Run locally

With Python 3.11+ and uv installed, run:

```bash
uv sync
cp .env.example .env
uv run uvicorn perfagent.api.app:app --reload --host 127.0.0.1 --port 8080
```

Open <http://127.0.0.1:8080> for the landing page or <http://127.0.0.1:8080/workspace> for your projects. Hosted teams enter through `/sign-in` using the configured MFA gateway. Configure a server-side provider key in `.env` for AI drafting and narration. Follow the [local checkout walkthrough](docs/local-setup.md#first-ui-test) to start the sample target and verify your first test.

Review previews requests. Verify sends requests to the target. Start load applies the workload you approved. Use a target you’re authorized to test.

## What you can do

- **Describe and review** an HTTP journey, ramp or steady traffic, response checks, datasets, and captured values.
- **Verify and run** a k6 script, then inspect live throughput, latency, errors, and dropped iterations.
- **Report and compare** saved results, approve a baseline, set release budgets, and export an HTML report.

## Technology

React, TypeScript, and Vite on the frontend. Python, FastAPI, Pydantic, SQLAlchemy, and Alembic on the backend. k6 runs workloads. OpenAI or Anthropic powers AI suggestions through a guarded server-side provider, and LangGraph manages conversation state.

## Documentation

**New here?** Start with the [hands-on testing guide](docs/testing-guide.md): ten short exercises against a safe local sample site, from a first smoke test to a breaking-point report. The [team briefing](docs/briefing/PerfAgent-Briefing.html) ([PDF](docs/briefing/PerfAgent-Briefing.pdf)) lists every feature, screen and code area.

| Guide | What it covers |
| --- | --- |
| [Hands-on testing guide](docs/testing-guide.md) | Step-by-step exercises for every main feature against the local sample target |
| [UI field guide](docs/ui-field-guide.md) | First test, screenshots, feature walkthroughs, and a UI verification checklist |
| [Workflow](docs/workflow.md) | Planning, traffic models, dynamic data, response checks, and reports |
| [Projects and Test Library](docs/project-workflow.md) | Projects, reusable tests, workload profiles, dashboards, and Git publication |
| [Local setup](docs/local-setup.md) | Installation, checkout walkthrough, tests, and troubleshooting |
| [Branches and releases](docs/branching.md) | Working on `develop`, feature branches, and releasing to `master` |
| [Frontend](frontend/README.md) | Vite development, demo, build, and browser checks |
| [Screenshots](docs/screenshots.md) | Current desktop and mobile workspace views |
| [Architecture and AI roles](docs/architecture.md) | Components, guarded AI, execution boundaries, and managed worker status |
| [Operations](docs/operations.md) | Database, API, observability, and safety |
| [Monitoring](docs/observability.md) | Local Prometheus and Grafana, linked dashboards, and service metrics in reports |
| [Script generators](docs/generators.md) | k6 (live) and the experimental Locust, JMeter, and Gatling exports |
| [Release verification](docs/release-verification.md) | Reproducible release checks, including real k6 and accessibility |
| [Git and Jenkins](docs/integrations.md) | Saving, importing, and running tests through integrations |
| [Feature tracker](docs/feature-tracker.md) | Feature status, verification, and guides |
| [Repository map](docs/repository-map.md) | Source layout, deployment, and the archive |
| [Roadmap](docs/roadmap.md) | What comes next |
| [Cleanup audit](docs/cleanup-audit.md) | Repository cleanup: what was done and what is still open |
