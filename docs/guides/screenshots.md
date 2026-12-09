# PerfAgent screenshot gallery

[Back to the docs](../README.md) · [UI field guide](ui-field-guide.md) · [Frontend development](../development/frontend-development.md)

Every screen, in the order you meet it. Most images come from the browser checks (fixture data, light theme, 1440 px wide). The two sample-project images further down come from a real run on the practice shop. Click any image to open it full size.

To refresh them, run the browser checks with `PERFAGENT_SCREENSHOT_DIR=docs/screenshots` (see [Frontend development](../development/frontend-development.md)).

## The test workflow

Every test follows the same five steps. Nothing sends load until you start the run.

```mermaid
flowchart LR
  D[Describe<br/>what to test] --> R[Review plan<br/>and approve]
  R --> V[Verify<br/>readiness checklist]
  V --> Run[Run<br/>live readings]
  Run --> Rep[Report<br/>answer first]
  Rep -. what to test next .-> R
```

## 1. Start: Home and Projects

| Home | Projects |
| --- | --- |
| [![Home with work in progress and latest results](../screenshots/home.png)](../screenshots/home.png) | [![Project cards with latest run, tests and environment](../screenshots/projects-redesign.png)](../screenshots/projects-redesign.png) |

### Sample project

A new workspace offers a finished sample: a checkout test on the practice shop with recorded runs, a report, a trend and a release decision. Nothing is added until you click.

| Offered on an empty Home | Offered on empty Projects | With existing projects |
| --- | --- | --- |
| [![See a finished test first, on Home](../screenshots/home-sample-offer.png)](../screenshots/home-sample-offer.png) | [![No projects yet, with Add the sample project](../screenshots/projects-sample-offer.png)](../screenshots/projects-sample-offer.png) | [![A quiet line under the project cards](../screenshots/projects-sample-line.png)](../screenshots/projects-sample-line.png) |

| Sample report (real run) | Sample dashboard (real runs) |
| --- | --- |
| [![Sample run note, All 2 requirements met, latency by stage](../screenshots/sample-report.png)](../screenshots/sample-report.png) | [![Release decision Ready against the 1.4 baseline](../screenshots/sample-dashboard.png)](../screenshots/sample-dashboard.png) |

More: [Test library](../screenshots/test-library-redesign.png) · [Project settings and reusable settings](../screenshots/project-settings-presets.png) · [Usage and limits](../screenshots/usage-and-limits.png) · [mobile Home](../screenshots/home-mobile.png) · [demo Home](../screenshots/demo-home.png)

## 2. Describe

| Quick start | The test as cards |
| --- | --- |
| [![Paste a URL, cURL or notes, or drop a file](../screenshots/describe-start.png)](../screenshots/describe-start.png) | [![Requests, test data, traffic and must-pass cards](../screenshots/describe-cards.png)](../screenshots/describe-cards.png) |

| Try them on my site | One request's panel |
| --- | --- |
| [![Sends each request once with the test account and keeps what works](../screenshots/describe-try-on-site.png)](../screenshots/describe-try-on-site.png) | [![Where values come from, checks and headers](../screenshots/describe-request-panel.png)](../screenshots/describe-request-panel.png) |

More: [Manual form](../screenshots/describe-redesign.png) · [cURL import](../screenshots/describe-curl-import.png) · [send one request: confirmation](../screenshots/describe-send-confirm.png) · [AI-suggested checks from a reply](../screenshots/describe-sample-ai-checks.png) · [main transactions](../screenshots/describe-transactions.png) · [PerfAgent tries the API](../screenshots/describe-explore.png) · [traffic from sampled data](../screenshots/traffic-planning.png)

## 3. Review plan

| Summary first | Full plan |
| --- | --- |
| [![The plan as one sentence, Before you approve, Ask PerfAgent to change it](../screenshots/review-summary-first.png)](../screenshots/review-summary-first.png) | [![Every section of the plan with its editor](../screenshots/review-plan-redesign.png)](../screenshots/review-plan-redesign.png) |

More: [Must pass table](../screenshots/review-requirements.png) · [step editor](../screenshots/review-step-editor.png) · [a value PerfAgent guessed](../screenshots/review-guessed-capture.png) · [journey weighting](../screenshots/journey-weighting.png) · [mobile Review](../screenshots/review-plan-redesign-mobile.png) · [mobile Must pass](../screenshots/review-requirements-mobile.png) · [mobile step editor](../screenshots/review-step-editor-mobile.png)

## 4. Verify

One readiness checklist. **Check everything** runs the checks that send no load; *Ready to load* shows only when every required row passed.

| Readiness checklist | Save to Git |
| --- | --- |
| [![Six rows with their states, Check everything, Ready to load](../screenshots/verify-checklist.png)](../screenshots/verify-checklist.png) | [![Destination, commit message, and a token field only when needed](../screenshots/verify-save-to-git.png)](../screenshots/verify-save-to-git.png) |

More: [Verify with release context](../screenshots/verify-release-context.png) · [Verify, full page](../screenshots/verify-redesign.png) · [where the run happens](../screenshots/launch-destination.png)

## 5. Run and Report

| Live run | Report |
| --- | --- |
| [![Live readings and the trace as stages run](../screenshots/live-run-redesign.png)](../screenshots/live-run-redesign.png) | [![Answer first: headline, reasons, capacity under load](../screenshots/release-report.png)](../screenshots/release-report.png) |

| Capacity by stage | What to test next |
| --- | --- |
| [![Planned load, measured rate, p95 and errors per stage](../screenshots/report-capacity.png)](../screenshots/report-capacity.png) | [![One proposed follow-up test from the evidence](../screenshots/report-next-experiment.png)](../screenshots/report-next-experiment.png) |

More: [run charts in the report](../screenshots/report-run-charts.png) · [live run charts](../screenshots/live-run-charts.png) · [Runs list](../screenshots/runs-list.png) · [pipeline run page](../screenshots/external-run.png) · [mobile Report](../screenshots/release-report-mobile.png) · [demo report](../screenshots/demo-report.png)

## 6. Dashboard and releases

| Dashboard | Compare runs |
| --- | --- |
| [![Release decision first, measurements strip, trend](../screenshots/release-dashboard.png)](../screenshots/release-dashboard.png) | [![Two runs side by side](../screenshots/compare-runs.png)](../screenshots/compare-runs.png) |

More: [baseline comparison](../screenshots/release-comparison.png) · [release budgets](../screenshots/release-budget-setup.png) · [mobile Dashboard](../screenshots/release-dashboard-mobile.png) · [mobile Compare runs](../screenshots/compare-runs-mobile.png)

## 7. Git, CI and operations

| Git push access | Monitoring |
| --- | --- |
| [![This computer's Git sign-in or a saved token](../screenshots/project-push-access.png)](../screenshots/project-push-access.png) | [![Saved dashboard links with preview](../screenshots/monitoring-redesign.png)](../screenshots/monitoring-redesign.png) |

More: [GitHub Actions setup](../screenshots/integration-setup.png) · [Activity log](../screenshots/activity-redesign.png) · [AI call traces](../screenshots/activity-ai-traces.png)

## Landing, sign-in and the guided test

| Landing page | Guided tour |
| --- | --- |
| [![Know where it breaks before your users do](../screenshots/landing.png)](../screenshots/landing.png) | [![Tour card beside the journey and response checks](../screenshots/guided-tour-review.png)](../screenshots/guided-tour-review.png) |

More: [mobile landing](../screenshots/landing-mobile.png) · [interactive release budget](../screenshots/landing-release-budget.png) · [Sign in](../screenshots/sign-in.png) · [Get access](../screenshots/sign-up.png) · [guided test: connect your site](../screenshots/guided-connect.png) · [guided test: proposal](../screenshots/guided-proposal.png) · [tour on Home](../screenshots/guided-tour-home.png) · [tour on mobile Dashboard](../screenshots/guided-tour-dashboard-mobile.png)
