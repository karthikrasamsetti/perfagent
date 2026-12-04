# PerfAgent roadmap

[Back to PerfAgent](../../README.md) · [Feature tracker](feature-tracker.md) · [Cleanup audit](cleanup-audit.md)

What comes next, in order. The [feature tracker](feature-tracker.md) is the single source for what exists today and how it was verified. Earlier roadmaps are in the [archive](../archive/README.md).

## Next

| Priority | Work | Done when |
| --- | --- | --- |
| Now | Redesign and organizations | The redesign (D0 to D5) and O1 to O3 (organization data model, members and roles, database-level isolation) are done. Next, O4 and O5 of the [redesign and organizations plan](plan-redesign-and-organizations.md): organization-ready routes and `org_id` on every tenant table. |
| Now | Team hands-on testing | The team has worked through the [hands-on testing guide](../getting-started/testing-guide.md) and recorded feedback per section. |
| Now | Finish the repository cleanup | The open items in the [cleanup audit](cleanup-audit.md) are resolved. Retiring the `/legacy` workspace is deliberately deferred. |
| P0 | Hosted acceptance | Live GitHub Actions and Azure Pipelines runs (pass, fail, cancel) import correctly, and staging verifies sign-in, MFA, session expiry, the managed k6 worker, enforced egress and PostgreSQL isolation. |
| Done | What to test next | Reports propose one follow-up experiment and create it as a draft test to review (2 December 2026). |
| Done | Demo refresh | `/demo` shows the answer-first report, requirements, the trace and the proposed next test (2 December 2026). |
| P1 | Close smaller gaps | Purpose picker in conversation mode; convert imported results into plans; HAR migration fidelity; tag-scoped pass rules; per-step pacing. |
| P1 | AI evaluations | Explicit checks, ambiguous rates, missing metrics and unsupported diagnoses have local regression coverage. A live OpenAI rerun scored 88.1% across 11 synthetic cases. Improve response capture when the source field is uncertain or the producer and consumer are split across journeys. |
| P2 | Broader coverage | Browser and hybrid workloads, distributed runners, live JMeter and Gatling, gRPC and WebSocket evaluation, external notifications and issue-tracker delivery. |

## Waiting on others

| Item | Needs |
| --- | --- |
| Hosted sign-in and invitations | The organization's access gateway and identity provider |
| Managed k6 execution | A Linux runner and a PostgreSQL staging environment |
| Optional agent hub | Agreed provider and permission requirements |
| Manual VoiceOver walkthrough | A macOS accessibility session covering the full workflow and tour |
