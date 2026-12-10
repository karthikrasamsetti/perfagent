# Plan: redesign and organizations

[Back to PerfAgent](../../README.md) · [Roadmap](roadmap.md) · [Feature tracker](feature-tracker.md)

Status (9 December 2026): the redesign D0 to D5 is done, including the live trace during a run. Remaining: O4 execution on the isolated Linux runner and staging, O5 SSO policy, and built-in OIDC sign-in. History: D0 (design system), D1 (shell), D2 (Report and Live run) and D3 (landing and sign-in) are done, with a visual polish pass after owner review (navy frame, elevation). O1 (organization data model) is done: `org_id` on 19 tables, automatic filtering and stamping, local organization by default. Organization URLs move to O2 with sign-in. Still open in D2: the live trace during a run. D4 (remaining workflow screens) is done as a styling pass. O2 (members, roles, invitations, organization switcher, built on the existing sign-in gateway) is done; built-in OIDC sign-in without a gateway is still to come. O3 (PostgreSQL row-level security, a generated cross-organization test for every route, and PostgreSQL in CI) is done. D5 (tools and settings screens) is done. O4 admission is done (verified sites per organization and organization limits in hosted readiness). Usage, limits, export and deletion with a waiting period are done. Written 30 November 2026 from a review of every screen and the access, data and execution code at `develop`.

This plan covers two pieces of work that must be designed together:

1. **A redesign** that makes PerfAgent easier to use and unlike any other testing tool.
2. **Organizations**, so many companies can use one PerfAgent and no organization can ever see or touch another's data.

Organizations change navigation, URLs, sign-in, settings and empty states, so the redesign builds the organization structure into its screens from the start, even while only one organization exists locally.

**Contents:** [Principles](#principles) · [Who uses it](#who-uses-it-and-for-what) · [What makes it one of a kind](#what-makes-it-one-of-a-kind) · [Usability rules](#usability-rules) · [Navigation](#navigation-and-urls) · [Visual design](#visual-design) · [Screens](#screen-by-screen-plan) · [Organizations](#organizations) · [Speed](#keeping-the-app-fast) · [Delivery](#delivery-phases) · [Decisions](#decisions-made)

## Principles

- **The answer first.** Every screen opens with the one thing its reader needs, in a sentence. The evidence follows.
- **AI proposes, code decides, people approve.** This stays visible: AI suggestions are marked and reviewable, verdicts come from fixed rules, and load never starts without approval.
- **Isolation by default.** Every piece of data belongs to exactly one organization. Code that forgets to filter returns nothing rather than another organization's data.
- **Plain language.** Screens say "requests per second" and "slowest 5% of requests", with the technical term available on hover, not the other way round.
- **One bold element.** The measurement trace is the product's signature. Everything else is quiet.

## Who uses it and for what

| Person | What they need | Where they spend time |
| --- | --- | --- |
| QA or performance engineer | Build a realistic test quickly, trust that it measures the right thing, find where it breaks | Describe, Review, Verify, Run |
| Developer | Check their change did not slow anything down, see which endpoint regressed and why | Report, Compare, pipeline runs |
| Release manager | A yes or no for the release, with reasons they can repeat in a meeting, often on a phone | Home, Dashboard, Report |
| Organization admin | Invite people, connect SSO and CI, control which systems may be load-tested, watch usage | Organization settings |
| Platform operator (us) | Run the service, help customers without browsing their data | Platform console |

## What makes it one of a kind

Most load-testing tools start from a script and end with a wall of charts. PerfAgent starts from what must be true and ends with a decision. The redesign makes that visible:

1. **Requirements in, verdicts out.** Describe asks "what must be true?" in plain language. Every line becomes a tracked requirement, and the report answers each one: met, not met, or not enough evidence. No other tool traces a sentence from the planning screen to a verdict.
2. **The measurement trace.** One chart, always the same shape: load steps, the p95 line, the requirement line, and a marker where it broke. It appears on the landing page, at the top of every report, live during a run, and in every share preview, so people learn to read it at a glance.
3. **The question-and-answer report.** The report header is the question the test was asked ("Will we handle the planned peak?") and the answer in one sentence, before any numbers.
4. **"What to test next".** After a finding, PerfAgent proposes one follow-up experiment as a reviewable plan change, for example finer steps around the breaking point. You approve it like any other plan.
5. **Honest about evidence.** When a run cannot prove something, the report says "not enough evidence" and why, instead of passing it.
6. **Safe by construction.** Nothing is load-tested without approval, and in hosted organizations only verified targets can receive load.

## Usability rules

These apply to every screen and every phase.

- **One primary action per screen**, in brand violet, always in the same place: bottom right of the workflow, top right of lists.
- **The same name for an action everywhere.** The button "Approve plan" produces "Plan approved". A "test" is always a test, never a "script" in one place and a "workload" in another, unless it really is the script.
- **Empty states say what to do.** "No runs yet. Verify a test to start one." with that button, never a blank table.
- **Errors say what happened and how to fix it**, in the interface's voice, with the field highlighted. No apologies, no codes without words.
- **Progressive detail.** Show the answer and the essential controls; put advanced options behind "More options" that remembers being open.
- **Guidance where it is needed.** Each workflow step has a one-line "what this step does" and a link to the matching section of the testing guide. The guided tour stays available from Help.
- **Undo instead of confirm** for reversible actions (remove a step, delete a draft); confirm only for irreversible ones, naming the object ("Delete project Commerce and its 12 tests?").
- **Keyboard first.** Every action reachable by keyboard, visible focus, `Ctrl/⌘ K` to jump to any project, test or run, and `?` for shortcuts.
- **Accessible by default.** WCAG 2.2 AA contrast, text alternatives for every chart (a table toggle), status never shown by colour alone, reduced motion respected.
- **Phone-friendly reading.** Home, Report, Dashboard and Runs work fully on a phone. Building tests is desktop-first but must not break on a tablet.
- **Shareable everywhere.** Every report, run and comparison has a stable link that respects permissions.

## Navigation and URLs

### Workspace shell

```
┌───────────────┬──────────────────────────────────────────────────────┐
│ ▲ PerfAgent   │ Commerce / Checkout flow             Help ▾   KR ▾   │  header
│ Acme Retail ▾ ├──────────────────────────────────────────────────────┤
│ Commerce ▾    │ Checkout flow                                        │
│ + New test    │ Describe ─ Review ─ Verify ─ ● Run ─ Report          │  workflow track
│               │                                                      │
│ Home          │                                                      │
│ Tests         │                       page                           │
│ Runs          │                                                      │
│ Dashboard     │                                                      │
│               │                                                      │
│ Tools         │                                                      │
│  Integrations │                                                      │
│  Monitoring   │                                                      │
│  Activity     │                                                      │
│  Settings     ├──────────────────────────────────────────────────────┤
│               │ Acme Retail   k6 1.3.0   Runner ready   Data saved   │  status bar
└───────────────┴──────────────────────────────────────────────────────┘
```

- **Sidebar.** Organization switcher (shown only when the user belongs to more than one), project switcher, a **New test** button, four destinations, then Tools. No all-caps group labels. Collapses to icons; on phones it becomes a bottom sheet.
- **Header.** A breadcrumb of where you are (project / test / run), Help (guided tour, testing guide, docs, keyboard shortcuts) and the account menu (profile, organizations, sign out).
- **Status bar.** Organization, k6 version, runner state, and whether data is saved, from `/api/health` and the session. It turns amber with a one-line explanation when something needs attention, for example "Runner unavailable: managed runs are paused".
- **Renames.** "Project workspace" becomes **Tests**. "More" becomes **Tools**. The header's "Workspace" button becomes the account menu. "Administration" moves to Organization settings.

### URLs

Every workspace URL names the organization, so links are unambiguous and the server can check membership before loading anything:

```
/o/acme-retail                                  Home
/o/acme-retail/p/commerce/tests                 Tests
/o/acme-retail/p/commerce/tests/checkout-flow   a test (workflow)
/o/acme-retail/p/commerce/runs/<run-id>         a run or report
/o/acme-retail/settings/members                 organization settings
```

Local mode uses one built-in organization, `local`, so the same routes work without sign-in. Old URLs (`/workspace`, `?view=`) redirect.

## Visual design

### Tokens

| Name | Value | Role |
| --- | --- | --- |
| Ink | `#172330` | Text, dark surfaces, the trace axes |
| Paper | `#F5F7F9` | App background |
| Surface | `#FFFFFF` | Panels and tables |
| Rule | `#D8DFE6` | Dividers, table rules, chart grid |
| Trace | `#5B45E0` | Next action, the measured line, focus |
| Pass | `#17804B` | Met, ready, healthy |
| Breach | `#C2312F` | Not met, blocked, failed |
| Caution | `#A86312` | Not enough evidence, needs attention |
| Info | `#2F6FB5` | Running, neutral notices |

Each status colour has a light tint for backgrounds, checked at AA contrast for text on tint. Dark mode follows the same names.

### Type

| Use | Face | Setting |
| --- | --- | --- |
| Answers and page titles | IBM Plex Sans Condensed, 600 | 32/36 desktop, 26/30 phone |
| Section headings | IBM Plex Sans, 600 | 18/24 |
| Body and controls | IBM Plex Sans, 400 and 500 | 15/22, lines under 80 characters |
| Numbers | IBM Plex Sans with tabular figures | aligned in tables and readouts |
| Code, paths, URLs | IBM Plex Mono | 13/20, only for real code |

Fonts are self-hosted, subset to Latin, and preloaded (two files on first paint).

### Shape and structure

- Corner radius by level: 6 px controls, 10 px panels, 0 for tables and the trace.
- Sections are separated by space and a rule, not boxes. Panels exist only where content is a separate object (a requirement, a run).
- One shadow, used only for things that float: menus, dialogs, the sticky approval bar.
- No all-caps labels, no `·`-joined metadata lines (use labelled fields), no `→` on buttons.

### Motion

- The trace draws once when a report or the landing page loads, then stays still. Reduced motion shows it complete.
- Live runs extend the trace as data arrives; nothing else animates on its own.
- Opening, expanding and confirming animate briefly (150 ms) to show what changed.

### The trace component

One React component used everywhere, drawn in SVG from real data:

```
 p95 ms
  300 ┤- - - - - - - - - - - - - - - - - - -  requirement: p95 under 300 ms
      │                            ╭──● broke at 20 req/s
  150 ┤               ╭────────────╯
      │ ──────────────╯
      └┬────────┬────────┬────────┬────────
       5        10       15       20   req/s (stages)
```

It has a text summary for screen readers ("p95 stayed under 300 ms up to 15 requests per second and reached 340 ms at 20") and a table toggle.

## Screen-by-screen plan

Priority 1 sets the system; later priorities apply it.

### Priority 1: shell, report, live run, landing

| Screen | Today | Plan |
| --- | --- | --- |
| Sidebar, header, status bar | Crowded header, all-caps groups, unclear "Workspace" button, no footer | As in [Navigation](#navigation-and-urls) |
| Workflow track | Five separate boxes | One connected track with done, current and next; each step shows a one-word state ("Approved", "Verified") |
| Report | Two verdict blocks that seem to disagree, six equal number cards | Question and answer header that states every reason ("Peak held, but p95 is 20% above the baseline"), the trace with real data, one strip with requirements and baseline results and the decision, then evidence sections in a fixed order: requirements, capacity by stage, traffic delivery, failures, endpoints, service metrics, logs |
| Live run | Ten numbers of equal weight | Four readings that matter (progress, rate against target, p95 against budget, errors) and a quiet secondary row; the trace grows live; Stop is always visible |
| Landing | Glowing prism image, half-coloured headline, dark glow | Paper background. Headline "Know where it breaks before your users do." above the trace. Then the five steps, the seven test purposes as questions, a real report excerpt, how AI is used and controlled, and a footer with docs, demo, sign in, GitHub and security |

### Priority 2: the workflow and daily screens

| Screen | Plan |
| --- | --- |
| Home | "What needs you" first: runs in progress, blocked releases, drafts waiting for approval. Then recent results and quick actions. No marketing banner inside the app |
| New test (Describe) | One title. Step 1 asks "What do you need to prove?" as a compact two-column list of seven questions. Step 2 is the target and requests (or import). Step 3 is "What must be true?", one line per requirement, with live linking feedback ("linked to a p95 rule") as you type |
| Review plan | Two columns: the journeys and steps on the left; a sticky summary on the right with the load shape, the requirements and what each is linked to, open findings, and **Approve plan** |
| Verify | A three-item checklist (script valid, requests work, optional smoke) with inline results; run settings as one editable sentence ("Run locally against staging, 20 req/s for 5 minutes"); **Start load test** |
| Tests (project) | A table: test, purpose, last verdict, last run, one action. Git framework details move to project settings |
| Projects | A list with each project's last verdict and activity; create and import from Git at the top |
| Dashboard | Release readiness per test first, then trends; no repeated titles or duplicate verdict blocks |
| Runs | Same table, sentence-case headers, filters as tabs, verdict and evidence state per row |
| Compare runs | The trace for both runs overlaid, then per-endpoint changes sorted by impact |

### Priority 3: tools, settings and public pages

| Screen | Plan |
| --- | --- |
| Integrations | A grouped list (Run in your CI, Send results here, Source control, Monitoring) instead of twelve cards; each opens a focused setup panel with a test step |
| Monitoring | Linked dashboards list plus a status line for the local metrics stack |
| Activity | One timeline filtered by person, project and action, including AI calls and their cost |
| Pipeline run | Progress as the workflow track for CI (queued, running, importing, report ready) |
| Sign in, get access | Paper background, a short explanation, the organization's SSO button when known |
| Demo | Uses the same components, with a persistent "Sample data" note in the status bar |

### New screens for organizations

| Screen | Purpose |
| --- | --- |
| Sign up and create organization | Name the organization, choose a URL name, invite the first teammates |
| Organization switcher | In the sidebar and the account menu, only when you belong to more than one |
| Members and invitations | Invite by email, set roles, resend or revoke invitations, remove members |
| Roles and project access | Organization roles and optional per-project overrides |
| Single sign-on | Connect the organization's identity provider; require SSO and MFA |
| Approved targets | Domains the organization has proven it owns and may load-test, with limits |
| Usage and limits | Runs, virtual-user minutes, AI tokens and cost this month against plan limits |
| Audit log | Every consequential action in the organization, exportable |
| Data and deletion | Export all organization data; delete the organization with a waiting period |
| Platform console | For operators only: organizations, health and support access, without browsing data |

## Organizations

### Model

```
Organization ──< Membership >── User
     │
     ├──< Project ──< Test (plan) ──< Script version ──< Run ──< Report
     ├──< Invitation
     ├──< Approved target
     ├──< Integration (GitHub, Azure, Jenkins, publishers)
     ├──< Pass-rule profile
     └──< Audit event, AI usage record
```

- Every row that belongs to a customer carries a non-null `org_id`, even when it is reachable through a parent. This makes filtering cheap and isolation checkable.
- Users are global (one person can belong to several organizations); memberships carry the role.
- Project slugs are unique within an organization, not globally.

### Roles

| Can they… | Owner | Admin | Member | Viewer |
| --- | --- | --- | --- | --- |
| See projects, tests, reports | ✓ | ✓ | ✓ | ✓ |
| Create and edit tests, approve plans | ✓ | ✓ | ✓ | |
| Start load against approved targets | ✓ | ✓ | ✓ | |
| Connect integrations and CI | ✓ | ✓ | | |
| Invite and remove members, set roles | ✓ | ✓ | | |
| Manage approved targets and limits | ✓ | ✓ | | |
| SSO, billing, export, delete organization | ✓ | | | |

Per-project overrides can restrict a member to viewer on a project, or grant a viewer edit rights on one project. Roles are checked on the server for every request; the UI only hides what the server would refuse.

### Sign-in and identity

- **Built-in sign-in** with OpenID Connect providers (Microsoft Entra ID, Google, GitHub) and email invitations. Sessions are server-side, in secure, HTTP-only cookies.
- **Organization SSO**: an organization can connect its own OIDC provider (SAML later), require it for its members, and require MFA.
- **The existing gateway mode stays** for customers who put PerfAgent behind their own access proxy. The gateway asserts the user and organization; the grants move from `.env` into the database.
- **Local mode stays without sign-in**, as a single built-in organization, so developers and the hands-on guide are unaffected.

### How isolation is enforced

Four independent layers, so one mistake cannot expose data:

1. **The request knows its organization.** Middleware resolves the user's session and the `/o/<org>` part of the URL, checks membership, and puts `org_id` and the role on the request. The organization never comes from the request body.
2. **Queries are filtered automatically.** A SQLAlchemy session hook adds `org_id = :current_org` to every query on a tenant table (`with_loader_criteria`) and sets `org_id` on every insert. Code without an organization context gets an error, not unfiltered data.
3. **The database refuses cross-organization access.** On PostgreSQL, row-level security policies on every tenant table compare `org_id` with a per-transaction setting (`SET LOCAL app.org_id`). The application's database role cannot bypass them. Hosted organizations always use PostgreSQL; SQLite is for local mode only.
4. **Tests prove it.** A generated test suite takes every route from the API registry in `api/docs.py`, creates data in organization A, and calls the route as a member of organization B. Every call must return 404 (not 403, so existence is not revealed) and must not change A's data. A new route without this coverage fails the suite, the same way an undocumented route does today.

Additional rules:
- IDs stay random and unguessable; slugs are never used as proof of access.
- Responses for another organization's resource are always 404.
- Caches, rate limits and in-memory run state are keyed by organization.
- Platform support access requires a time-limited, audited grant from the organization owner.

### Everything that must be scoped

From the review of `develop`:

| Data or surface | Today | Change |
| --- | --- | --- |
| `projects` | Global | Add `org_id`; slug unique per organization |
| `plans`, `chat_sessions` | `project_id` optional | `project_id` and `org_id` required |
| `scripts`, `script_snapshots`, `script_verifications`, `data_files`, `run_results`, `run_checkpoints`, `release_policies`, `test_workloads`, `workspace_drafts`, `external_runs`, `ci_publishers` | Reach a project through a parent, or carry `project_id` | Add `org_id` to every row |
| `integration_settings` | Per plan, plus a shared `__last__` row that any project can read | Remove the shared row; store defaults per organization |
| `sla_profiles` | Global | Per organization |
| `audit`, `traces` (AI calls) | Global, actor is `local` | Per organization, with the real user |
| `run_records` (reporting) | Global | Per organization |
| Conversation checkpoints (LangGraph) | Keyed by session id | Thread ids prefixed with the organization and checked on load |
| Run files (`perfagent_run_*` temp folders) | Shared temp directory | Per-organization folder, removed after the run |
| Background loop (pipeline tracking, schedules) | Processes every project together | Processes per organization with that organization's context and credentials |
| Publisher tokens | Hashed per project | Also bound to the organization; a token can only write into its own organization |
| Saved secrets (CI tokens, credentials) | Encrypted | Encrypted with a per-organization data key |
| Browser storage (monitoring links, tour state) | Per browser | Keyed by organization and user |
| Prometheus metrics | Global labels | Organization label only on internal metrics; never exposed to customers |
| Logs | Global | Include `org_id`; never include request bodies or secrets (already true) |
| AI provider calls | One provider key | Usage recorded per organization; optional customer-supplied key per organization |

### Running load safely for many organizations

- **No load from the API server in hosted mode.** Runs go to the isolated managed worker (already built: no network except the brokered target, pinned k6 image), one container per run, labelled with the organization.
- **Approved targets.** An organization can only send load to domains it has verified, by a DNS TXT record or a file at a well-known path. Unverified targets are limited to Verify (one request per step).
- **Limits per organization**: concurrent runs, virtual users, requests per second, run length and monthly virtual-user minutes. Admission checks them before a run starts.
- **Egress broker** enforces the approved target list per run, not per server.

### Moving existing data

- A migration creates an organization named after the workspace (local: `local`) and assigns every existing row to it.
- The `.env` settings `PERFAGENT_WORKSPACE_MEMBERS` and `PERFAGENT_PROJECT_GRANTS` are imported once into memberships and project roles, then retired.
- The migration runs on SQLite and PostgreSQL and is tested on a copy of real data before release.

## Keeping the app fast

PerfAgent is a performance tool; it must feel fast itself.

| Measure | Budget |
| --- | --- |
| First load of the workspace (median laptop, cold cache) | Largest content under 1.5 s, interaction under 100 ms |
| JavaScript on first load | Under 250 KB compressed; each page loaded on demand |
| Fonts | Two preloaded files, Latin subset |
| Report with 50 endpoints | Renders in under 300 ms; long tables are virtualised |
| Live run updates | At most one redraw per second, no layout shift |
| API reads (Home, Tests, Runs) | Under 150 ms at the 95th percentile with 10,000 runs in an organization, using indexes on `(org_id, …)` |

These budgets are checked in the browser smoke test and a backend benchmark in CI. The 5,300-line `controller.js` is replaced screen by screen as each is redesigned, which removes most of the legacy JavaScript.

## Delivery phases

Each phase is a branch off `develop`, merged when its checks pass. Design and organization work interleave so the shell is built once.

| Phase | Work | Done when |
| --- | --- | --- |
| D0 | Design tokens, IBM Plex fonts, base components (buttons, fields, tables, status pills, panels), the trace component | Storybook-style component page renders in light and dark; contrast checks pass |
| D1 | New shell: sidebar with organization and project switchers, header, status bar, workflow track; `/o/<org>` routes with the local organization | Every existing screen works inside the new shell; all browser checks pass; old URLs redirect |
| O1 | Organization data model: `org_id` on every tenant table, migration to a default organization, automatic query filtering | All tests pass on SQLite and PostgreSQL; a query without an organization context fails |
| D2 | Report and Live run redesign | Report answers in one header; the trace shows real data; HTML export matches |
| D3 | Landing, sign-in and sign-up pages | Landing loads under 1.5 s; works on a phone; reduced motion respected |
| O2 | Users, sessions, OIDC sign-in, invitations, roles, organization switcher and members screens | Two organizations on one server; a member of one sees nothing of the other in UI or API |
| O3 | PostgreSQL row-level security and the generated cross-organization test suite | Every route covered; a deliberately unfiltered query is still refused by the database |
| D4 | Describe, Review, Verify, Home, Tests, Projects, Dashboard, Runs, Compare | All workflow screens on the new system; `controller.js` reduced to what remains |
| O4 | Hosted execution: managed workers per run, approved targets, per-organization limits | Load only reaches verified targets; limits enforced at admission |
| D5 | Integrations, Monitoring, Activity, Pipeline run, organization settings screens, demo | All screens on the new system; old stylesheets deleted |
| O5 | Organization SSO and MFA policy, usage and limits screen, audit export, data export and deletion, platform console with audited support access | An organization can be created, used, exported and deleted end to end |

Phases D0 to D3 and O1 can be built and verified locally. O2 needs an OIDC test provider (a local one is enough for development). O3 needs PostgreSQL in CI. O4 needs the Linux runner and staging environment already listed in the roadmap.

### Checks in every phase

- Before-and-after screenshots of every affected screen at desktop and phone width.
- All backend tests, frontend tests and browser checks pass; new screens get browser checks.
- Organization phases add cross-organization tests for every new route.
- Docs updated: testing guide, UI field guide, screenshots and the feature tracker.

## Decisions made

| Decision | Choice |
| --- | --- |
| Fonts | IBM Plex Sans, Sans Condensed and Mono, replacing Geist |
| Sidebar | Light (paper), with ink text |
| Landing headline | "Know where it breaks before your users do." |
| Brand colour | Keep the violet as the trace and next-action colour |
| Tenancy | Shared database with `org_id` on every row, automatic filtering, PostgreSQL row-level security; not one database per organization |
| Identity | Built-in OIDC with invitations; the gateway mode stays as an option; local mode needs no sign-in |
| Hosted execution | Managed workers only, verified targets only |
| Order | D0, D1 and O1 first, so the shell and the data model are built for organizations from the start |

## Open questions

- Pricing and plan limits per organization (affects usage screens, not isolation).
- Whether any customer needs a dedicated database or region; the shared model allows moving one organization to its own database later because every row carries `org_id`.
- Which OIDC providers to support first; Microsoft Entra ID and Google are assumed.
