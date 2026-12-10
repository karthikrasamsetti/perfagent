# PerfAgent

**Performance testing that starts from your requirements and ends with a clear answer.** Describe what must be true for a release, review the test PerfAgent proposes, run it with k6, and get a report that says, requirement by requirement, whether you are ready.

[![A PerfAgent report: the question, the answer, and a card per requirement](docs/screenshots/release-report.png)](docs/screenshots/release-report.png)

## Why PerfAgent

- **Requirement-led.** Write requirements in plain language, such as "p95 under 300 ms for search" or "every order returns an orderId". Each one is linked to a check, a pass rule or a traffic target, and the report judges each one: met, not met, or not enough evidence.
- **AI proposes, code decides, you approve.** AI drafts the plan and explains the results. Fixed rules decide pass or fail, and no load is sent until you approve the plan.
- **Honest reports.** Capacity by load stage, where throttling began, whether the target rate was really held, and grouped failure evidence. The same answer appears on screen, in HTML and JSON, and from local or CI runs.
- **Brings what you have.** Import OpenAPI, Postman, HAR, existing k6 scripts or k6 results. Export a ready-to-run k6 framework to Git, then run it in GitHub Actions, Azure Pipelines or Jenkins.

## How it works

| Step | What you do | What PerfAgent does |
| --- | --- | --- |
| 1 · Describe | Paste a URL, cURL or plain notes, or drop an OpenAPI, Postman, HAR or JMeter file, and say what must be true | Finds the requests, tries them on your site with a test account, proposes a workload and links each requirement to something measurable |
| 2 · Review plan | Read the plan as one sentence, fix what it flags, ask for changes in plain words, then approve | Flags gaps, such as values with no source, requirements it cannot measure, or a test too short to hold its rate |
| 3 · Verify | Click **Check everything** | One checklist: load engine, target, test data, script syntax and one request per journey, with no load sent. *Ready to load* only when all pass |
| 4 · Run | Start the approved load | Streams live throughput, latency, errors and logs |
| 5 · Report | Read the answer, set a baseline, share HTML | Judges every requirement and compares the run with your baseline |

```mermaid
flowchart LR
  D[Describe] --> R[Review plan] --> V[Verify] --> Run[Run] --> Rep[Report]
  AI([Guarded AI drafts and explains]) -.-> D
  AI -.-> Rep
  CODE([Code decides pass or fail]) --> Rep
```

| Review: the plan as one sentence | Verify: one readiness checklist |
| --- | --- |
| [![Review summary with Before you approve and Ask PerfAgent to change it](docs/screenshots/review-summary-first.png)](docs/screenshots/review-summary-first.png) | [![Six checks, Check everything, Ready to load](docs/screenshots/verify-checklist.png)](docs/screenshots/verify-checklist.png) |

More screens in the [screenshot gallery](docs/guides/screenshots.md). How the parts fit together: [PerfAgent in diagrams](docs/diagrams/README.md). The short version of everything: [PerfAgent at a glance](docs/overview.md).

## What you can test

| Purpose | The question it answers |
| --- | --- |
| Release check | Is this release ready at normal traffic? |
| Planned peak | Will we handle a planned peak or seasonal event? |
| Breaking point | How much load can we take before requirements break? |
| Sudden spike | Do we survive and recover from a sudden burst? |
| Endurance | Does performance hold over hours? |
| Rate limit | Does throttling start where we expect? |
| Smoke | Does the journey work at all? |

## Quick start

You need **Git**, **Python 3.11+** and **[uv](https://docs.astral.sh/uv/getting-started/installation/)**. k6 is downloaded and checksum-verified automatically on the first run. An OpenAI or Anthropic key is optional: without one, plans are drafted by rules and reports use a template summary.

**1. Clone and switch to `develop`**, the branch all work happens on:

```bash
git clone https://github.com/karthikrasamsetti/perfagent.git
cd perfagent
git switch develop
```

**2. Install and configure:**

```bash
uv sync
cp .env.example .env        # PowerShell: Copy-Item .env.example .env
```

Add your AI provider key to `.env` if you have one. Every other setting has a working default.

**3. Start PerfAgent and the sample target** in two terminals, both from the repository root:

```bash
uv run uvicorn perfagent.api.app:app --reload --reload-dir src --host 127.0.0.1 --port 8080   # PerfAgent
uv run python -m perfagent.sample_target.app                                 # safe local target on port 8000
```

For a realistic target with sign-in, validated nested orders and IDs that carry between requests, run the [practice shop API](docs/guides/practice-api.md) instead: `uv run python -m perfagent.practice_api` (port 8010).

**4. Open <http://127.0.0.1:8080/workspace>**. To see a finished test first, click **Add the sample project** (on Home or Projects): it adds a checkout test on the practice shop with recorded runs, a report, a trend and a release decision, and sends no traffic. Then create your own project and follow the [hands-on testing guide](docs/getting-started/testing-guide.md).

Prefer pip? See [Local setup](docs/getting-started/local-setup.md#setup).

## Your database

You don't have to set anything up. By default, PerfAgent stores everything in a SQLite file, `perfagent.db`, in the folder you start it from, so always start it from the repository root. For a shared team instance, set `DATABASE_URL` in `.env` to a PostgreSQL database.

- **Check it:** <http://127.0.0.1:8080/api/health> shows which database is in use and whether its schema is current.
- **After `git pull`:** restart the app. Schema migrations run automatically and keep your data.
- **Tests never touch it:** each test uses its own temporary database.

Backup, reset, PostgreSQL setup, and keeping one database per branch: [Your database](docs/getting-started/database.md).

## Try the demo, no setup needed

The demo is a full sample workspace in your browser. It sends no traffic and needs no credentials. With the app running, choose **Try the demo** on the landing page or open `/demo`. To run the demo on its own (Node 22.12+):

```bash
npm --prefix frontend ci
npm --prefix frontend run demo        # http://127.0.0.1:4174
```

Use **Help → Guided tour** for a walkthrough of each screen.

## Documentation

The [documentation index](docs/README.md) lists every guide. The main ones:

| If you want to | Read |
| --- | --- |
| Set up and run PerfAgent | [Local setup](docs/getting-started/local-setup.md) · [Your database](docs/getting-started/database.md) |
| Learn by doing | [Hands-on testing guide](docs/getting-started/testing-guide.md) |
| Plan and read tests | [Workflow](docs/guides/workflow.md) · [UI field guide](docs/guides/ui-field-guide.md) · [Peak-season example](docs/guides/peak-season-example.md) |
| Connect Git, CI and monitoring | [Git, CI and runners](docs/guides/integrations.md) · [Monitoring](docs/guides/observability.md) |
| Understand the system | [At a glance](docs/overview.md) · [Diagrams](docs/diagrams/README.md) · [Architecture](docs/reference/architecture.md) · [Operations and API](docs/reference/operations.md) · [Repository map](docs/reference/repository-map.md) |
| See where the project stands | [Feature tracker](docs/status/feature-tracker.md) · [Roadmap](docs/status/roadmap.md) · [Changelog](CHANGELOG.md) |

## Contributing

Work on `develop` or a short-lived branch off it, such as `feat/<topic>`. Run the checks, then merge into `develop`. `master` only receives tested merges from `develop`.

```bash
uv run pytest -q -m "not k6"     # quick backend run
uv run pytest -q                 # full run with real k6
npm --prefix frontend test       # frontend unit tests
npm --prefix frontend run lint   # frontend lint
```

The full process, including frontend builds and browser checks, is in [Branches and releases](docs/development/branching.md). See [CONTRIBUTING.md](CONTRIBUTING.md) for setup and the rules we keep, [SECURITY.md](SECURITY.md) for reporting a security problem, and [CHANGELOG.md](CHANGELOG.md) for what changed.

## Built with

Python, FastAPI, Pydantic, SQLAlchemy and Alembic on the backend. React, TypeScript and Vite on the frontend. k6 runs the load. OpenAI or Anthropic models, behind a guardrail that redacts secrets, draft plans and explain results, and LangGraph manages the Conversation mode (Beta).

> [!WARNING]
> Only load-test systems you own or have written permission to test. Start with small, short runs on any new target.
