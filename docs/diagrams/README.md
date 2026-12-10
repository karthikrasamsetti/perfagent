# PerfAgent in diagrams

[Back to the docs](../README.md) · [Screenshots](../guides/screenshots.md) · [Architecture](../reference/architecture.md)

Pictures of how PerfAgent works, from the big picture down to the details. Each diagram has a two-line explanation. Screenshots of the screens themselves are in the [screenshot gallery](../guides/screenshots.md).

GitHub draws these diagrams on the page. In VS Code, install **Markdown Preview Mermaid Support** and press `Cmd+Shift+V`.

| # | Diagram | Read it to understand |
| --- | --- | --- |
| 1 | [The five steps of every test](#1-the-five-steps-of-every-test) | The workflow a tester follows |
| 2 | [AI proposes, code decides](#2-ai-proposes-code-decides) | Where AI helps and where it is never trusted |
| 3 | [System at a glance](#3-system-at-a-glance) | The parts of PerfAgent and what they talk to |
| 4 | [One test, end to end](#4-one-test-end-to-end) | Every call, from Describe to the report |
| 5 | [From plan to report](#5-from-plan-to-report) | How data moves through the backend |
| 6 | [Verify: the readiness checklist](#6-verify-the-readiness-checklist) | What is checked before any load is sent |
| 7 | [Running in your CI](#7-running-in-your-ci) | How Git and pipelines fit in |
| 8 | [Git push access](#8-git-push-access) | Which sign-in a push uses |
| 9 | [How organizations are kept apart](#9-how-organizations-are-kept-apart) | Why one customer never sees another's data |

## 1. The five steps of every test

You describe what to test, approve a plan, check it is ready, run it and read the answer. Nothing sends load until you start the run.

```mermaid
flowchart LR
  D["1 Describe<br/>what to test"] --> R["2 Review plan<br/>and approve"]
  R --> V["3 Verify<br/>readiness checklist"]
  V --> Run["4 Run<br/>live readings"]
  Run --> Rep["5 Report<br/>answer first"]
  Rep -.->|"what to test next"| R
```

## 2. AI proposes, code decides

AI drafts plans and explains results, but only after secrets are removed. Code fixes the plan, runs the test and computes pass or fail; you approve before anything runs.

```mermaid
flowchart LR
  IN["Your notes, requests<br/>and requirements"] --> RED["Guardrail<br/>removes secrets and URLs"]
  RED --> AI["AI drafts a plan"]
  AI --> CODE["Code takes over:<br/>fixes target and load shape,<br/>checks thresholds,<br/>restores your real request bodies"]
  CODE --> YOU{"You review<br/>and approve"}
  YOU -->|"approved"| SCRIPT["Script is rendered<br/>and frozen"]
  SCRIPT --> RUN["k6 runs it"]
  RUN --> VERDICT["Code computes the verdict<br/>(fails closed)"]
  VERDICT --> NARR["AI may explain the result<br/>(never decides it)"]
```

## 3. System at a glance

The browser talks to one FastAPI server. AI calls go through the guardrail; load comes from k6 (HTTP, WebSocket and gRPC steps, plus pages timed in Chrome); results are stored in SQLite or PostgreSQL.

```mermaid
flowchart TB
  subgraph Browser["Browser"]
    SPA["React workspace<br/>frontend/ built into web/spa"]
  end
  subgraph Server["PerfAgent server (FastAPI)"]
    MW["Access and organization middleware<br/>api/access.py, tenancy.py, project_access.py"]
    ROUTES["API routes<br/>api/*.py"]
    PLAN["Planner and Describe<br/>planner/, describe/, importers/"]
    GUARD["Guardrails<br/>guardrails/ (redact in, scrub out)"]
    GEN["Script renderer<br/>generator/k6_renderer.py (HTTP, WebSocket, gRPC, pages)<br/>Locust, JMeter, Gatling: HTTP only"]
    VER["Verify and preflight<br/>runner/validator.py, preflight.py"]
    RUN["Runner<br/>runner/k6_runner.py"]
    AGG["Aggregation and verdict<br/>stats/aggregator.py, analyzer/verdict.py, analyzer/report.py"]
    GIT["Git export and push<br/>gitexport/, api/git_push_access.py"]
  end
  subgraph Stores["Storage"]
    DB[("SQLite or PostgreSQL<br/>plans, scripts, runs, reports, audit")]
    CHAT[("Conversation checkpoints")]
  end
  subgraph Outside["Outside services"]
    AI["OpenAI or Anthropic"]
    K6["k6 process"]
    CHROME["Chrome<br/>page speed, local runs"]
    SITE["Your site or the practice shop<br/>HTTP and WebSocket on 8010, gRPC on 8011"]
    HOST["Git host and CI<br/>GitHub, Azure DevOps, GitLab, Jenkins"]
    PROM["Prometheus and Grafana"]
  end
  SPA -->|"JSON over HTTP"| MW --> ROUTES
  ROUTES --> PLAN --> GUARD --> AI
  ROUTES --> GEN --> RUN --> K6 -->|"load"| SITE
  GEN --> VER -->|"one pass per journey"| SITE
  K6 --> CHROME -->|"page visits"| SITE
  K6 -->|"metrics stream"| AGG --> DB
  ROUTES <--> DB
  PLAN <--> CHAT
  ROUTES --> GIT --> HOST
  HOST -->|"pipeline results"| ROUTES
  AGG -.->|"service metrics"| PROM
```

## 4. One test, end to end

The calls behind one test. Verify sends one request per journey with no load; only Start load test sends the planned load.

```mermaid
sequenceDiagram
  actor You
  participant UI as Workspace
  participant API as API
  participant AI as Guarded AI
  participant K6 as k6
  participant Site as Target site
  You->>UI: Describe (notes, URL, cURL or a file)
  UI->>API: Draft a plan
  API->>AI: Redacted prompt
  AI-->>API: Draft LoadModel
  API->>API: Code fixes target, load shape, thresholds, real bodies
  API-->>UI: Plan, grounding score, what was redacted
  You->>UI: Review, change, Approve
  UI->>API: Approve
  API->>API: Render script, freeze inputs (workload version)
  You->>UI: Verify: Check everything
  UI->>API: Readiness, syntax (k6 inspect), one request per journey
  API->>Site: One request per journey (no load)
  You->>UI: Start load test
  API->>K6: Run the frozen script
  K6->>Site: Planned load
  K6-->>API: Live metrics
  API->>API: Aggregate, verdict (fail-closed), compare with baseline
  API-->>UI: Report, answer first
  API->>AI: Optional narrative of computed results
```

## 5. From plan to report

`LoadModel` is the shared test specification. Approval freezes a script version, and the report is computed from the k6 stream and compared with the baseline.

```mermaid
flowchart LR
    UI["React workspace"] --> API["FastAPI JSON API"]
    API --> PLAN["Planning and imports"]
    PLAN --> MODEL["LoadModel"]
    MODEL --> APPROVE["Review and approve"]
    APPROVE --> GEN["Script renderer and frozen inputs"]
    GEN --> VERIFY["Verification"]
    GEN --> RUN["k6 runner"]
    RUN --> METRICS["Metrics aggregation and verdict"]
    METRICS --> REPORT["Saved report and HTML export"]
    API <--> DB[("SQLite or PostgreSQL")]
    REPORT --> DB
    DB --> DASH["Dashboard and history"]
    PLAN -.-> LLM["Guarded AI provider"]
    REPORT -.-> LLM
```

## 6. Verify: the readiness checklist

**Check everything** runs the checks that send no load. *Ready to load* appears only when every required row passes; results are remembered for that script version.

```mermaid
flowchart TB
  START["Open Verify"] --> READY["GET /api/scripts/{id}/readiness<br/>engine, target, data, version,<br/>journeys, latest smoke for this version"]
  READY --> LIST["Checklist rows:<br/>Load engine, Target, Test data,<br/>Script syntax, Each journey works,<br/>Smoke test (optional)"]
  ALL["Check everything"] --> R1["Readiness"] --> R2["Check syntax<br/>(k6 inspect)"] --> R3["Verify test<br/>(one request per journey)"]
  R3 --> LIST
  LIST -->|"every required row Ready"| GO["Ready to load<br/>Start load test enabled"]
```

## 7. Running in your CI

Save the test to Git as a ready-to-run k6 framework, run it in your pipeline, and the result comes back as the same report.

```mermaid
flowchart LR
  WS["PerfAgent workspace"] -->|"Save to Git"| REPO["Your repository<br/>(k6 framework)"]
  REPO --> PIPE["CI pipeline<br/>GitHub Actions, Azure Pipelines, Jenkins"]
  PIPE -->|"runs k6 against<br/>your environment"| SITE["Target site"]
  PIPE -->|"publishes the k6 result"| WS
  WS --> REP["Same report and<br/>dashboard as local runs"]
```

## 8. Git push access

A push uses a saved token or this computer's Git sign-in, checked first with a dry-run push. A hosted PerfAgent never uses the server's own sign-in.

```mermaid
flowchart TB
  SAVE["Save to Git"] --> Q{"Push access saved<br/>for this project?"}
  Q -->|"Saved token"| TOKEN["Use the encrypted token<br/>(only for that repository)"]
  Q -->|"This computer's sign-in<br/>(local mode only)"| MACHINE["git push with your<br/>credential helper or SSH key"]
  Q -->|"Neither"| ASK["Ask for a one-time token"]
  TOKEN --> PUSH["Push the framework"]
  MACHINE --> PUSH
  ASK --> PUSH
```

## 9. How organizations are kept apart

Every customer table carries `org_id`. Code filters every query, and PostgreSQL row-level security is a second wall; a generated test tries every route as another organization.

```mermaid
flowchart LR
  REQ["Request"] --> CTX["OrganizationContext<br/>sets the current org"]
  CTX --> ORM["Session hooks<br/>filter every select, update, delete<br/>stamp org_id on inserts"]
  ORM --> RLS["PostgreSQL row-level security<br/>(second wall)"]
  RLS --> ROWS[("Only this organization's rows")]
```
