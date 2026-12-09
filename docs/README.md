# PerfAgent documentation

[Back to PerfAgent](../README.md)

Pick the section that matches what you are doing. New to PerfAgent? Read [Local setup](getting-started/local-setup.md), add the sample project to see a finished test, then work through the [hands-on testing guide](getting-started/testing-guide.md). Want the picture first? See the [screenshot gallery](guides/screenshots.md) and the [architecture diagrams](reference/architecture.md#system-at-a-glance).

## Getting started

| Guide | Read it to |
| --- | --- |
| [Local setup](getting-started/local-setup.md) | Clone, install, configure `.env`, run the app and the sample target, run the tests, and fix common problems |
| [Your database](getting-started/database.md) | Know where your data lives, switch between SQLite and PostgreSQL, back up, reset, and keep test data separate |
| [Hands-on testing guide](getting-started/testing-guide.md) | Try every main feature in about 45 minutes against a safe local sample site |

## Using PerfAgent

| Guide | Read it to |
| --- | --- |
| [Workflow](guides/workflow.md) | Plan tests: traffic models, dynamic data, response checks, and reports |
| [UI field guide](guides/ui-field-guide.md) | Find every control, follow feature walkthroughs, and verify the UI |
| [Projects and Test Library](guides/project-workflow.md) | Organize tests by project, reuse workload profiles, and publish to Git |
| [Peak-season example](guides/peak-season-example.md) | Go from a business question ("can checkout take 2.5× last year's peak?") to a release decision |
| [Git, CI and runners](guides/integrations.md) | Export to Git, run in GitHub Actions, Azure Pipelines or Jenkins, and bring results back |
| [Monitoring](guides/observability.md) | Use Prometheus and Grafana, and compare service metrics in reports |
| [Practice shop API](guides/practice-api.md) | Try a realistic test (sign-in, nested orders, IDs carried between requests) on a safe local shop |
| [Script generators](guides/generators.md) | Understand k6 output and the experimental Locust, JMeter and Gatling exports |
| [Screenshots](guides/screenshots.md) | See every screen, step by step, on desktop and mobile |

## Reference

| Document | What it covers |
| --- | --- |
| [Architecture and AI roles](reference/architecture.md) | Diagrams of the system, one test end to end, organization isolation, Verify, Git push and the sample project; how AI is guarded; planner evaluation |
| [Operations and API](reference/operations.md) | Database details, the API and its access levels, logging, audit, and safety |
| [Repository map](reference/repository-map.md) | Where each part of the code lives |

## Developing PerfAgent

| Document | What it covers |
| --- | --- |
| [Branches and releases](development/branching.md) | Working on `develop`, feature branches, checks before merging, and releasing to `master` |
| [Frontend development](development/frontend-development.md) | React workspace structure, API types, building, and browser checks |
| [Release verification](development/release-verification.md) | CI jobs and the reproducible release checklist, including real k6 |

## Project status

| Document | What it covers |
| --- | --- |
| [Feature tracker](status/feature-tracker.md) | Every feature, its status, and how it was verified (the single status source) |
| [Roadmap](status/roadmap.md) | What comes next and what is waiting on others |
| [Redesign and organizations plan](status/plan-redesign-and-organizations.md) | The agreed redesign of every screen and how organizations are kept apart |
| [Real-world testing plan](status/plan-real-world-testing.md) | The guided flow for clients, complex endpoints, browser tests, charts, and the runner machine |
| [G1: practice shop API](status/g1-practice-api.md) | Why the practice API exists and what "done" means |
| [G2: agent exploration](status/g2-agent-exploration.md) | How PerfAgent tries an API by itself, its safety rules, and results |
| [G3: main transactions](status/g3-main-transactions.md) | How PerfAgent finds what customers do, in what proportions, at the busiest time |
| [G4: guided flow](status/g4-guided-flow.md) | The three-screen guided test for clients, and what testing it found |
| [Health check offer](business/health-check-offer.md) | What a client gives, gets and can expect from a performance health check, plus internal pricing notes |
| [Cleanup audit](status/cleanup-audit.md) | Repository cleanup: done, kept on purpose, and still open |
| [Team briefing](briefing/PerfAgent-Briefing.html) ([PDF](briefing/PerfAgent-Briefing.pdf)) | One document with every feature, screen and code area, for presenting PerfAgent |

Also here: the [handoff note](model-handoff.md) (internal running notes between the people and agents working on PerfAgent) and the [archive](archive/README.md) of finished design briefs and old roadmaps.
