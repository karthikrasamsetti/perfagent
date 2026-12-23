# PerfAgent documentation

[Back to PerfAgent](../README.md)

## Start here

| Read | In | What you get |
| --- | --- | --- |
| [PerfAgent at a glance](overview.md) | 5 min | What it is, who it is for, how a test works, what is inside |
| [PerfAgent in diagrams](diagrams/README.md) | 5 min | Nine pictures: the five steps, AI vs code, the system, one test end to end, CI, Git, organizations |
| [Screenshot gallery](guides/screenshots.md) | 5 min | Every screen in the order you meet it |
| [Every feature explained](guides/every-feature-explained.md) | 45 min | All 118 features in plain words: what each is, why it exists, where to find it, where the code lives, with diagrams |

Images and diagrams live in separate places: screenshots of the app in [`screenshots/`](screenshots), diagrams in [`diagrams/`](diagrams/README.md).

## Getting started

| Guide | Read it to |
| --- | --- |
| [Local setup](getting-started/local-setup.md) | Install, configure `.env`, start the app and the practice shop, and fix common problems |
| [Your database](getting-started/database.md) | Know where your data lives, choose SQLite or PostgreSQL, back up and reset |
| [Hands-on testing guide](getting-started/testing-guide.md) | Try the sample project, then every main feature against a safe local site |
| [Hands-on UI check](getting-started/ui-check-practice-shop.md) | A tick-box run through the new UI (toasts, bell, Home, Runs, report) and every way to create a test, on the practice shop |
| [Feature overview](status/feature-overview.md) | Internal: every feature on one page, what it does and where it stands |
| [Owner checklist](getting-started/owner-checklist.md) | Internal: what only the owner can do (push, real-app checks, live CI, AI key, accounts), one item at a time |
| [Real-app check](getting-started/real-world-check.md) | Test PerfAgent against real open-source apps in Docker (Juice Shop, Gitea, Keycloak, Saleor) and, with one user only, public practice sites |

## Using PerfAgent

| Guide | Read it to |
| --- | --- |
| [Workflow](guides/workflow.md) | Plan tests: Describe modes, traffic, dynamic data, checks and reports |
| [UI field guide](guides/ui-field-guide.md) | Find every control and follow feature walkthroughs |
| [Projects and Test Library](guides/project-workflow.md) | Organize tests by project, reuse settings, delete a project |
| [Bot protection and sign-in](guides/bot-protection-and-sign-in.md) | Get past a client's bot protection and single sign-on with no secret in the plan |
| [Secrets and environments](guides/secrets-and-environments.md) | Keep client keys and passwords in the encrypted secret store, per environment, and use them as `${secret:NAME}` |
| [Share a report with a client](guides/share-with-client.md) | Send a client a read-only link to a report or release comparison, and revoke it |
| [Peak-season example](guides/peak-season-example.md) | Go from a business question to a release decision |
| [Git, CI and runners](guides/integrations.md) | Save to Git, push access, GitHub Actions, Azure Pipelines, Jenkins, results back |
| [Monitoring](guides/observability.md) | Prometheus and Grafana, and service metrics in reports |
| [Practice shop API](guides/practice-api.md) | A realistic, safe target: sign-in, carts, orders |
| [Script generators](guides/generators.md) | k6 output and the experimental Locust, JMeter and Gatling exports |

## Reference

| Document | What it covers |
| --- | --- |
| [Architecture and AI roles](reference/architecture.md) | Technology, AI roles and guardrails, hosted mode, and where each module lives |
| [Operations and API](reference/operations.md) | Database, API and access levels, logging, audit and safety |
| [Repository map](reference/repository-map.md) | Where each part of the code lives |

## Developing PerfAgent

| Document | What it covers |
| --- | --- |
| [Branches and releases](development/branching.md) | `develop`, feature branches, checks before merging, releasing to `master` |
| [Frontend development](development/frontend-development.md) | React structure, API types, building, browser checks and screenshots |
| [Release verification](development/release-verification.md) | CI jobs and the release checklist, including real k6 |
| [UI rules](development/ui-rules.md) | The design rules every screen follows |
| [QA runbook](development/qa-runbook.md) | Internal: how to repeat the full seven-area QA run, safely, and compare it with the last one |

## Project status

| Document | What it covers |
| --- | --- |
| [Feature tracker](status/feature-tracker.md) | Every feature, its status and how it was verified (the single status source) |
| [Roadmap](status/roadmap.md) | What comes next and what is waiting on others |
| [Organizations plan](status/plan-redesign-and-organizations.md) | Hosted execution and sign-in still to do (the redesign part is done) |
| [Real-app acceptance plan](status/plan-real-world-acceptance.md) | What is proven and what is not, the real apps to test, and the bar for "confident" before 0.6.0 |
| [Real-world testing plan](status/plan-real-world-testing.md) | Guided flow, complex endpoints, browser tests and the runner machine |
| [Describe usability](status/describe-usability.md) | Making Describe work in real use: what is done, what is open |
| [Cleanup audit](status/cleanup-audit.md) | Repository cleanup: done, kept on purpose, still open |
| [QA run, 22 Dec 2026](status/qa-2026-12-22/README.md) | Internal: full test report, with the [test case catalogue](status/qa-2026-12-22/test-cases.md) and [bug tracker](status/qa-2026-12-22/bugs.md) for the next run |
| [Health check offer](business/health-check-offer.md) | What a client gives and gets from a performance health check |

Also: [CHANGELOG](../CHANGELOG.md) (what changed), the [handoff note](model-handoff.md) (internal running notes), and the [archive](archive/README.md) (finished plans, the November briefing and old roadmaps).
