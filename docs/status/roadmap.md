# PerfAgent roadmap

[Back to PerfAgent](../../README.md) · [Feature tracker](feature-tracker.md) · [Cleanup audit](cleanup-audit.md)

What comes next, in order. The [feature tracker](feature-tracker.md) is the single source for what exists today and how it was verified. Earlier roadmaps are in the [archive](../archive/README.md).

## Next

| Priority | Work | Done when |
| --- | --- | --- |
| Now | Organizations: hosted execution and sign-in | The redesign (D0 to D5), O1 to O3 and O4 admission are done. Remaining: O4 execution on the isolated Linux runner and staging, O5 SSO policy, and built-in OIDC sign-in without a gateway. See the [redesign and organizations plan](plan-redesign-and-organizations.md). |
| Now | Team hands-on testing | The team has worked through the [hands-on testing guide](../getting-started/testing-guide.md) and recorded feedback per section. |
| Now | Finish the repository cleanup | One item is left in the [cleanup audit](cleanup-audit.md): merging duplicate stylesheet rules, with before-and-after screenshots of every screen. Retiring the `/legacy` workspace is deliberately deferred. |
| P0 | Hosted acceptance | Live GitHub Actions and Azure Pipelines runs (pass, fail, cancel) import correctly, and staging verifies sign-in, MFA, session expiry, the managed k6 worker, enforced egress and PostgreSQL isolation. |
| Done | Describe, Review and Verify by real use | Quick start, Try them on my site, Review summary-first, one readiness checklist with Check everything, push with this computer's Git sign-in, and the sample project (9 December 2026). |
| Done | What to test next | Reports propose one follow-up experiment and create it as a draft test to review (2 December 2026). |
| Done | Demo refresh | `/demo` shows the answer-first report, requirements, the trace and the proposed next test (2 December 2026). |
| Done | Screens and AI work from the 9 December batch | Requirements library, test data manager, capacity planner, release timeline, AI quality, search, first-run checklist, Ask about this run, Verify request inspector, rules from history, Describe and report evaluation sets, results from JMeter/Gatling/Locust (9 December 2026). |
| Done | Close smaller gaps | Purpose picker in Conversation, HAR fidelity, per-step pacing, imported results into plans and tag-scoped pass rules (9 December 2026). |
| P1 | Secret store, project environments and signed requests (R2, SCR-1) | Designed in [secret-store-plan.md](../development/secret-store-plan.md); waiting on the owner's answers to its seven questions. |
| Done (v1) | Browser tests and page speed (R3) | Up to five pages per test opened in Chrome (k6 browser) beside the API load: largest and first paint, first byte, layout shift and failed visits, with page pass rules and a Page speed report section. Local runs only; other sites are blocked. Next: clicks and multi-step browser journeys, sign-in, INP (10 December 2026). |
| P1 | AI evaluations | Explicit checks, ambiguous rates, missing metrics and unsupported diagnoses have local regression coverage. A live OpenAI rerun scored 88.1% across 11 synthetic cases. Improve response capture when the source field is uncertain or the producer and consumer are split across journeys. |
| Done (v1) | WebSocket steps (ENG-3, part 1) | WebSocket sessions as journey steps with their own rules and report table (10 December 2026). Next: capturing values from messages and HAR WebSocket import. |
| Done (v1) | gRPC steps (ENG-3, part 2) | Unary gRPC calls as journey steps, found through server reflection or an uploaded .proto file, with their own rules, report table, Verify rows and values saved from replies; practice service on port 8011 (10 December 2026). Streams (server, client, two-way, with listening time) added the same day. |
| P2 | Broader coverage | Distributed runners, live JMeter and Gatling, external notifications and issue-tracker delivery. |

## Waiting on others

| Item | Needs |
| --- | --- |
| Hosted sign-in and invitations | The organization's access gateway and identity provider |
| Managed k6 execution | A Linux runner and a PostgreSQL staging environment |
| Optional agent hub | Agreed provider and permission requirements |
| Manual VoiceOver walkthrough | A macOS accessibility session covering the full workflow and tour |
