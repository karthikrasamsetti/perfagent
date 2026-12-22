# Every PerfAgent feature, explained simply

[Back to the docs](../README.md) · [Diagrams](../diagrams/README.md) · [Screenshots](screenshots.md) · [Feature tracker](../status/feature-tracker.md)

This guide explains **every feature** in PerfAgent in plain words, as if you have never tested a website before. For each feature you get four answers:

- **What it is**: the feature in one or two simple sentences.
- **Why we have it**: the problem it solves.
- **How to find it**: where it is on the screen.
- **Where it lives in the code**: the main files, so a developer can open them.

Nothing is left out: features that are only planned are here too, and each says honestly how far it has got.

Last checked against the code on 10 December 2026 (118 features).

The workspace uses **Describe**, **Review**, **Verify**, **Run**, and **Report** for the test stages. In Runs, a completed pipeline shows the load-test verdict beside report readiness.

Runs shows p95 latency, error rate, and duration when the saved result provides them. Verify links to the latest smoke report and names any pass rules that failed.

**Needs attention** on Home links to recent failed or inconclusive results, unapproved plans, and recorded Git or pipeline issues. From a report, use **Compare with previous run** when a previous result is available. **Run again** from a run notification opens Verify.

Open the bell to set which run and Git notifications each project shows in this browser. Press **?** to see workspace shortcuts, or save the current view under **Saved filters** in Runs. Hosted report links work for signed-in members who already have access to the project.

On phones, use **More** in the workspace header for Search, Help and the theme switch. In Review, swipe across the shortcuts to reach the full row. After **Try one request**, check suggestions use the HTTP status actually returned by the sample, such as 201.

---

## Contents

1. [PerfAgent in one story](#1-perfagent-in-one-story)
2. [Words you will meet](#2-words-you-will-meet)
3. [The big picture in pictures](#3-the-big-picture-in-pictures)
4. [How to read the status labels](#4-how-to-read-the-status-labels)
5. [Projects and access](#5-projects-and-access) (features 1-8)
6. [Building a test](#6-building-a-test) (features 9-25, 112, 113, 117, 118)
7. [The planner](#7-the-planner) (features 26-33)
8. [Review: checking and editing the plan](#8-review-checking-and-editing-the-plan) (features 34-43, 115)
9. [Verify and Run](#9-verify-and-run) (features 44-53)
10. [The report](#10-the-report) (features 54-62, 116)
11. [Everyday screens](#11-everyday-screens) (features 63-73)
12. [Clients and first visits](#12-clients-and-first-visits) (features 74-80)
13. [Newer tools and planned work](#13-newer-tools-and-planned-work) (features 81-111, 114)
14. [Where the code lives: a map](#14-where-the-code-lives-a-map)
15. [Tracker corrections found while writing this guide](#15-tracker-corrections-found-while-writing-this-guide)

---

## 1. PerfAgent in one story

Imagine you run a **lemonade stand**. One person buying lemonade is easy. But what happens when **a whole school** arrives at once? Do you run out of cups? Does the line get so slow that people leave?

A website is the same. It may work for one person and break when a thousand people use it together. **Performance testing** means pretending to be many people at once, on purpose, *before* the real crowd comes, so you can see what breaks.

**PerfAgent** is the helper that does this for you:

1. You **describe** what people do on your site ("they look at products, then buy one").
2. PerfAgent writes a **plan**: which pages to visit, how many pretend people, for how long, and what counts as "good enough".
3. You **check** the plan, then PerfAgent tries it once, gently, to make sure it works.
4. PerfAgent **runs** the test with many pretend people, using a tool called **k6**.
5. You get a **report** that answers the real question first: *"Yes, the site held up"* or *"No, it got slow at 300 people"*.

PerfAgent uses AI to help write plans and explain results, but **code, not AI, makes every final decision** (pass or fail, what gets sent). AI suggests; rules decide.

## 2. Words you will meet

| Word | Simple meaning |
| --- | --- |
| **Target** or **site** | The website or API you are testing, for example `http://localhost:8010` (our safe practice shop). |
| **Request** | One message to the site, like "give me the product list". |
| **Step** | One request (or one WebSocket session or gRPC call) inside a journey. |
| **Journey** | A list of steps one pretend person does in order, like "list products, open one, buy it". |
| **Virtual user (VU)** | One pretend person. 100 VUs = 100 pretend people at once. |
| **Load** | How much pretend traffic you send: how many users, or how many requests per second. |
| **Stage** | A piece of the test's timeline, like "ramp up to 50 users over 1 minute". |
| **Plan** | Everything about a test: target, journeys, load, pass rules. In code it is called the **LoadModel**. |
| **Script** | The k6 program PerfAgent writes from the plan. k6 runs it. |
| **k6** | The free load-testing engine that sends the pretend traffic. |
| **Response time** / **latency** | How long the site takes to answer, in milliseconds (ms). 1000 ms = 1 second. |
| **p95** | "95 out of 100 answers were at least this fast." It shows what slow users feel. |
| **Error rate** | The share of answers that failed. 1% = 1 in every 100. |
| **Throughput** / **req/s** | Requests answered per second. |
| **Check** | A test on one answer, like "status is 200" or "the reply contains an order ID". |
| **Pass rule** (threshold) | A limit for the whole test, like "p95 under 500 ms". If it is broken, the test fails. |
| **Requirement** | A plain sentence of what must be true ("checkout stays under 1 second"), linked to checks and rules. |
| **Verify** | Send each journey once with one user, to catch mistakes before the big test. |
| **Smoke test** | A tiny 10-second run, as a last safety check. |
| **Baseline** | A good earlier run you compare new runs against. |
| **WebSocket** | A connection that stays open so the site can push live updates (prices, chat). |
| **gRPC** | A fast way for programs to call each other, used by many internal services. |
| **Organization** | A company or team space. One organization never sees another's data. |

## 3. The big picture in pictures

### The five steps of every test

```mermaid
flowchart LR
  D["1. Describe<br/>Tell PerfAgent what people do"] --> R["2. Review plan<br/>Check and edit the plan"]
  R --> V["3. Verify<br/>Try it once, gently"]
  V --> U["4. Run<br/>Many pretend users"]
  U --> P["5. Report<br/>Did it hold up?"]
  P -.->|"try a bigger or different test"| D
```

These five steps are the numbered tabs at the top of the test screen.

### AI suggests, code decides

```mermaid
flowchart TB
  You["You: notes, links, files"] --> Guard["Privacy guard<br/>hides passwords and tokens"]
  Guard --> AI["AI (optional)<br/>suggests a plan or an explanation"]
  AI --> Rules["PerfAgent's rules (code)<br/>check every suggestion"]
  You --> Rules
  Rules --> Plan["The plan you review and approve"]
  Plan --> K6["k6 sends the load"]
  K6 --> Verdict["Code judges pass or fail<br/>from real numbers"]
```

If no AI is set up, PerfAgent still works: the **rules planner** writes plans without AI.

### What happens inside when you run a test

```mermaid
sequenceDiagram
  participant You as You (browser)
  participant API as PerfAgent server
  participant K6 as k6
  participant Site as Your site
  You->>API: Approve plan
  API->>API: Write the k6 script
  You->>API: Verify test
  API->>K6: Run each journey once
  K6->>Site: One pass per journey
  You->>API: Start load test
  API->>K6: Run the full script
  K6->>Site: Many pretend users
  K6-->>API: Numbers, every second
  API-->>You: Live charts
  API->>API: Judge pass rules, build the report
  API-->>You: Report: the answer first
```

### The parts of PerfAgent

```mermaid
flowchart TB
  subgraph Browser["What you see (frontend/)"]
    UI["Screens: Home, Projects, Tests, Describe,<br/>Review, Verify, Run, Report, Dashboard..."]
  end
  subgraph Server["The PerfAgent server (src/perfagent/)"]
    API["api/: the doors the screens knock on"]
    Plan["planner/, describe/, importers/: build plans"]
    Guard["guardrails/: privacy guard"]
    Gen["generator/: writes k6 scripts"]
    Run["runner/: starts and stops k6"]
    Stats["stats/, analyzer/: numbers, pass or fail, reports"]
    DB[("Database: projects, plans,<br/>scripts, runs, reports")]
  end
  subgraph Outside["Outside"]
    K6["k6"]
    Chrome["Chrome (page speed)"]
    Site["Your site or the practice shop<br/>8010 (HTTP, WebSocket), 8011 (gRPC)"]
    AIP["OpenAI or Anthropic (optional)"]
    CI["GitHub, Azure, Jenkins"]
  end
  UI --> API
  API --> Plan --> Guard --> AIP
  API --> Gen --> Run --> K6 --> Site
  K6 --> Chrome --> Site
  K6 --> Stats --> DB
  API --> DB
  API --> CI
```

## 4. How to read the status labels

Each feature has a label:

| Label | Meaning |
| --- | --- |
| **Works** | Built, and a person has tried it in the real app. |
| **Works (tested by computer)** | Built and covered by automatic tests, but not yet tried by hand in a real session. |
| **Partly** | Some of it works; the note says what is missing. |
| **Designed** | Written down as a plan; no code yet (or only small pieces). |
| **Not built** | Not started. |

The numbers (1 to 118) match the **Features** sheet of the project tracker spreadsheet.

---

## 5. Projects and access

A **project** is a folder for one product or site. An **organization** is the team that owns projects. These features decide who can see what.

```mermaid
flowchart LR
  Org["Organization<br/>(your company)"] --> P1["Project: Shop"]
  Org --> P2["Project: Mobile API"]
  P1 --> T1["Test: Checkout"]
  P1 --> T2["Test: Search"]
  T1 --> R1["Runs and reports"]
```

### 1. Projects · Works
- **What it is:** A folder that keeps all the tests, runs and settings for one site or product together.
- **Why we have it:** So tests for different products don't get mixed up, and you can find them later.
- **How to find it:** Sidebar → **Projects** → **Create project** (or **Import from Git**).
- **Where it lives in the code:** `src/perfagent/api/projects.py`, `src/perfagent/api/project_access.py`; screen `frontend/src/pages/ProjectsPage.tsx`.

### 2. Delete project · Works (tested by computer)
- **What it is:** Removes a project and everything in it, after you type its name to be sure.
- **Why we have it:** To clean up old work safely. It refuses while a test is running, and the deletion is written to Activity.
- **How to find it:** Project settings → **Delete project** card.
- **Where it lives in the code:** `DELETE /api/projects/{id}` in `src/perfagent/api/projects.py`; `frontend/src/components/ProjectDelete.tsx`.

### 3. Organizations and members · Works (tested by computer)
- **What it is:** A team space. You can invite people and give them roles.
- **Why we have it:** So a company can share tests inside the team.
- **How to find it:** Organization switcher at the top of the sidebar → **Organization settings** → **Invite someone**.
- **Where it lives in the code:** `src/perfagent/api/organizations.py`; `frontend/src/components/organization/MembersDialog.tsx`, `OrganizationSwitcher.tsx`.

### 4. Data separation between organizations · Works
- **What it is:** A wall between companies: one organization can never read another's projects, plans or runs.
- **Why we have it:** Privacy and trust. Customers must never see each other's data.
- **How to find it:** No screen; it protects every request automatically.
- **Where it lives in the code:** `src/perfagent/tenancy.py`; database rule in `src/perfagent/db/migrations/versions/0017_row_level_security.py`; proven by `tests/test_cross_organization_routes.py`.

### 5. Verified sites and usage limits · Works (tested by computer)
- **What it is:** Before you can send load to a site, you prove you own it (by putting a small file on it). There are also limits on users, length and runs per month.
- **Why we have it:** So nobody can use PerfAgent to flood a site that isn't theirs.
- **How to find it:** Organization settings → site list → **Verify**; **Usage and limits**.
- **Where it lives in the code:** `src/perfagent/api/targets.py`, `src/perfagent/api/org_limits.py`.

### 6. Sign-in · Partly
- **What it is:** Pages to sign in and ask for access. On your own computer ("local mode") no login is needed; in hosted mode a gateway in front of PerfAgent signs people in.
- **Why we have it:** To know who you are and which organization you belong to.
- **How to find it:** `/sign-in` and `/sign-up` pages.
- **Where it lives in the code:** `src/perfagent/api/access.py`; `frontend/src/pages/LandingPage.tsx`.
- **What's missing:** Microsoft and Google sign-in (feature 85).

### 7. Sample project · Works
- **What it is:** One click adds a finished example project with real-looking runs and reports.
- **Why we have it:** So a new person can see what a good result looks like before building anything.
- **How to find it:** Home → **See a finished test first** → **Add the sample project** (also on Projects).
- **Where it lives in the code:** `src/perfagent/api/sample_routes.py`, `src/perfagent/sample_project/`; `frontend/src/components/HomeSampleOffer.tsx`.

### 8. Git push access · Works
- **What it is:** Tells PerfAgent how to save tests to your Git repository: with this computer's Git sign-in, or with a saved token.
- **Why we have it:** Teams keep their test scripts in Git, next to their code.
- **How to find it:** Project settings → **Git push access**.
- **Where it lives in the code:** `src/perfagent/api/git_push_access.py`, `src/perfagent/gitexport/publisher.py`; `frontend/src/components/ProjectPushAccess.tsx`.

---

## 6. Building a test

This is step 1, **Describe**. You tell PerfAgent what people do on your site, in whatever form you have. There are several ways in:

```mermaid
flowchart TB
  Have["What you have"] --> Q["Quick start box<br/>(Recommended)"]
  Have --> M["Manual form<br/>(fill in fields)"]
  Have --> C["Conversation<br/>(chat, Beta)"]
  Have --> I["Import script /<br/>Import from Git"]
  Q --> In1["A link, cURL, notes,<br/>OpenAPI, Postman, HAR, JMeter file"]
  Q --> Plan["A plan to review"]
  M --> Plan
  C --> Plan
  I --> Plan
```

### 9. Quick start box · Works
- **What it is:** One big box. Paste a link, cURL commands or plain notes, or drop a file, and PerfAgent builds a first test from it.
- **Why we have it:** Starting is the hardest part. This lets you begin with whatever you already have.
- **How to find it:** New test → **Quick start** tab (marked Recommended) → type or drop → **Read input** → **Review test plan**.
- **Where it lives in the code:** `src/perfagent/describe/discover.py`, `src/perfagent/describe/compose.py`, route `POST /api/projects/{id}/describe/read` in `src/perfagent/api/app.py`; `frontend/src/components/describe/DescribeStart.tsx`, `describeRead.ts`.

### 10. Imports: OpenAPI, Postman, HAR, JMeter, cURL · Works
- **What it is:** PerfAgent can read files that already describe your API: an OpenAPI spec, a Postman collection, a HAR recording from the browser, a JMeter test or cURL commands.
- **Why we have it:** So you don't have to type every request by hand.
- **How to find it:** Quick start → **Choose a file** or drop it in the box.
- **Where it lives in the code:** `src/perfagent/importers/endpoints.py`, `curl.py`, `jmeter.py`; route `POST /api/describe/import`.

### 11. Reading notes · Partly
- **What it is:** You can write plain sentences ("100 users for 10 minutes, checkout under 1 second") and PerfAgent picks out the numbers and rules.
- **Why we have it:** Many people think in sentences, not settings.
- **How to find it:** Quick start box (notes), and the guided form.
- **Where it lives in the code:** in the browser `frontend/src/components/describe/describeRules.ts` (no AI); with AI `src/perfagent/planner/guided_post.py`.
- **What's missing:** It understands common phrases, not every way of writing.

### 12. Seven test purposes · Works
- **What it is:** You pick *why* you are testing: release check, planned peak, breaking point, sudden spike, endurance, rate limit or smoke. Each sets a sensible load shape.
- **Why we have it:** Different questions need different tests. "Will Black Friday work?" is not the same as "Where does it break?"
- **How to find it:** Quick start purpose choice; "What must this test prove?" in Conversation.
- **Where it lives in the code:** `frontend/src/workspace/testIntents.ts`; `src/perfagent/planner/intents.py`; `POST /api/load-profile`.

### 13. Templates · Partly
- **What it is:** Ready-made examples (Login API, E-commerce checkout, Public page smoke) to start from.
- **Why we have it:** A quick way to see a complete test and change it.
- **How to find it:** Quick start → **Or start from an example**.
- **Where it lives in the code:** `TEMPLATES` in `frontend/src/components/describe/DescribeStart.tsx` (no server part).
- **What's missing:** Only three templates.

### 14. Where each value comes from · Works
- **What it is:** For every value a request sends (an email, an ID), PerfAgent shows where it comes from: kept as is, a column in your data file, generated fresh, or taken from an earlier reply. A **Why this?** link explains the choice.
- **Why we have it:** Wrong values are the top reason load tests give false results.
- **How to find it:** Quick start → the requests table; in Review → **Saved values**.
- **Where it lives in the code:** `frontend/src/components/describe/RequestPanel.tsx`, `requestSources.ts`; `src/perfagent/planner/guided_post.py`, `src/perfagent/request_data.py`.

### 15. Unique-value warning · Works
- **What it is:** A warning when a value that must be different every time (like a new user's email) would be sent the same each time, with a **Generate it instead** button.
- **Why we have it:** Sending the same "new" email 1000 times makes 999 requests fail with "already exists".
- **How to find it:** Quick start → requests table → warning row.
- **Where it lives in the code:** `frontend/src/components/describe/RequestPanel.tsx`; `src/perfagent/generator/k6_data.py`.

### 16. Try one request · Works
- **What it is:** Sends **one** real request to your site, after asking you first, and shows **what was sent and what came back**.
  - The request is shown with its address, headers and body.
  - The start of the reply (8 KB) is shown with its real values.
  - Secret headers and fields, data-file values and personal data are hidden. Nothing is saved.
- **Why we have it:** To see what the site really answers before building checks on it.
- **How to find it:**
  - **Quick start:** open a request, then **Try one request**. The panel switches to *Checks* and shows both sides.
  - **Manual form:** **Try this request** on any request row opens the same view in a dialog.
  - GET, POST, PUT, PATCH, HEAD and OPTIONS can be tried. DELETE is sent only in the test.
- **Where it lives in the code:** `POST /api/describe/try-request` (`src/perfagent/try_request.py`); `frontend/src/components/describe/TryExchange.tsx`, `ManualTry.tsx`, `tryModel.ts`. The *One request with a data file* form keeps `POST /api/projects/{id}/describe/sample`.

### 17. Checks from the reply · Works
- **What it is:** Turn the reply into checks: the HTTP status, or a field that must be in the reply (one click each).
  - **Suggest checks with AI** reads the masked reply and proposes more, each with a reason. For example: a field's value (`status is confirmed`), a number above zero, or error text that must never appear.
  - You pick which to add. In the Manual form, the checks you pick appear on the request row and go into the plan.
- **Why we have it:** A site can answer "200 OK" and still be wrong. Checks catch wrong answers.
- **How to find it:** After **Try one request**, under **Add checks from this reply**.
- **Where it lives in the code:** `src/perfagent/check_suggest.py`, `POST /api/suggest-checks`; `frontend/src/components/describe/tryModel.ts` (`suggestionsFrom` keeps only checks the test can run).

### 18. Test data (CSV) · Works
- **What it is:** Attach a spreadsheet file (CSV) of values (usernames, product IDs), and each pretend user takes rows from it.
- **Why we have it:** Real users don't all log in as the same person.
- **How to find it:** Review → **Test data** → **Attach test data**.
- **Where it lives in the code:** `src/perfagent/api/test_data.py`, `src/perfagent/generator/k6_data.py`; `frontend/src/components/ProjectTestData.tsx`.

### 18a. Make rows · Works
- **What it is:** Instead of a file, describe the rows: how many (up to 100,000) and what each column holds, such as `user{n:05}+{run}@example.test`, one of a list, a number range, random letters, or a secret from `.env`. PerfAgent makes the rows again at the start of every run, so each run gets new values.
- **Why we have it:** Sign-up and checkout tests need thousands of unique users, and nobody wants to build that spreadsheet, or reuse yesterday's emails.
- **How to find it:** Review → **Test data** → **Make rows**. **Before you run** then shows **Enough rows**.
- **Where it lives in the code:** `src/perfagent/data/generate.py`, `data/run_data.py`, `data/rows_needed.py`, `api/data_generate.py`; `frontend/src/workspace/generatedRows.ts`.

### 19. Readiness footer · Works
- **What it is:** A short list of what is still missing from your test ("no pass rules yet"), each with a link to fix it.
- **Why we have it:** So you never approve a test that can't give a clear answer.
- **How to find it:** "Your test so far" in Quick start; "Before you approve" in Review.
- **Where it lives in the code:** `frontend/src/workspace/readinessChecklist.ts`.

### 20. Manual form · Works
- **What it is:** A plain form with fields: target and requests, traffic, and what must pass.
- **Why we have it:** For people who prefer to fill in fields themselves, or to fix what Quick start got wrong.
- **How to find it:** New test → **Manual form** tab.
- **Where it lives in the code:** `frontend/src/components/describe/ManualDescribe.tsx`; `POST /api/plan`.

### 21. Conversation mode · Works (tested by computer)
- **What it is:** Chat with PerfAgent; it asks questions until it knows enough, then builds the plan.
- **Why we have it:** For people who'd rather talk it through. Needs an AI provider. Marked Beta.
- **How to find it:** New test → **Conversation** tab.
- **Where it lives in the code:** `src/perfagent/chat/` (`service.py`, `graph.py`, `planning.py`), `src/perfagent/api/chat_routes.py`.

### 22. Try them on my site (exploration) · Works
- **What it is:** Sends each request once to your site and sorts them into "worked", "didn't work" and "not tried", fixing simple things like sign-in and order.
- **Why we have it:** To find broken requests before the real test, not during it.
- **How to find it:** Quick start → **Try them on my site**.
- **Where it lives in the code:** `src/perfagent/explorer.py`, `POST /api/explore`; `frontend/src/components/describe/ExplorePanel.tsx`.

### 23. Main transactions from traffic · Works
- **What it is:** Give PerfAgent a log of real traffic and it finds the main journeys and how often each happens, plus the busiest minute.
- **Why we have it:** So the test copies what real users really do, in the right amounts.
- **How to find it:** Quick start → **Find the main transactions**.
- **Where it lives in the code:** `src/perfagent/transactions.py`, `POST /api/transactions`; `frontend/src/components/describe/TransactionsPanel.tsx`.

### 24. Import script / Import from Git · Works (tested by computer)
- **What it is:** Bring in a k6 script you already have, or scan a Git repository for scripts.
- **Why we have it:** Teams that already have tests shouldn't start over.
- **How to find it:** New test → **Import script** or **Import from Git** tabs.
- **Where it lives in the code:** `src/perfagent/importers/k6_script.py`, `src/perfagent/api/git_import_routes.py`.

### 25. Reopen a saved test · Works
- **What it is:** Your work is saved as you go. Opening a test later puts everything back where you left it.
- **Why we have it:** So closing the browser never loses work.
- **How to find it:** Sidebar → **Tests** → open a test.
- **Where it lives in the code:** drafts in `src/perfagent/api/projects.py` (`/drafts/{stage}`); `frontend/src/workspace/planStore.ts`.

### 112. Purpose in Conversation · Works (tested by computer)
- **What it is:** The same seven purposes (feature 12), chosen inside Conversation.
- **Why we have it:** So a chat-built test also gets the right load shape.
- **How to find it:** Conversation → **What must this test prove?**
- **Where it lives in the code:** `src/perfagent/chat/planning.py` (`PURPOSE_PROFILES`).

### 113. HAR import fidelity · Works (tested by computer)
- **What it is:** When reading a browser recording (HAR), PerfAgent keeps the useful parts (query strings, real headers), drops images and browser noise, and links values taken from earlier replies.
- **Why we have it:** A raw recording is messy; this makes it a clean, working test.
- **How to find it:** Drop a `.har` file in Quick start.
- **Where it lives in the code:** `parse_har` in `src/perfagent/importers/endpoints.py`; `src/perfagent/importers/evidence.py`.

### 117. WebSocket steps · Works
- **What it is:** A step can be a **WebSocket session**: connect, send messages, wait for a reply, stay connected, then close. It has its own pass rules: connect time, reply time and failed sessions.
- **Why we have it:** Live features (prices, chat, notifications) use WebSockets, and they break under load too.
- **How to find it:** Review → a step → **Kind of step: WebSocket**. Practice with `/ws/prices` on the practice shop.
- **Where it lives in the code:** `WebSocketStep` in `src/perfagent/contracts/load_model.py`; `websocket_step_js` in `src/perfagent/generator/k6_renderer.py`; `frontend/src/components/review/StepWebSocket.tsx`.
- **Good to know:** It can **save a value** from the reply it waits for (a JSON field or a text pattern) and pass it to a later step as `${name}`, just like a web request.

```mermaid
sequenceDiagram
  participant U as Pretend user
  participant S as Site
  U->>S: Open connection
  U->>S: {"type":"subscribe","symbol":"AAA"}
  S-->>U: {"type":"subscribed"} (reply time measured)
  S-->>U: price ticks...
  U->>S: Close after "stay connected" time
```

### 118. gRPC steps · Works
- **What it is:** A step can be a **gRPC call**: one call to a method like `/shop.v1.Prices/GetPrice` with a JSON message. You choose the expected status and a reply field to check. Pass rules: call p95, call p99, failed calls.
- **Why we have it:** Many internal services and mobile back ends talk gRPC, not plain HTTP.
- **How to find it:** Review → a step → **Kind of step: gRPC**. Practice service on port 8011 (`uv sync --group grpc`, then start the practice shop with `--grpc-port 8011`).
- **Where it lives in the code:** `GrpcStep` in `src/perfagent/contracts/load_model.py`; `grpc_step_js` in `src/perfagent/generator/k6_renderer.py`; `src/perfagent/practice_api/grpc_prices.py`; `frontend/src/components/review/StepGrpc.tsx`.
- **Good to know:** k6 finds the method through **server reflection** (the service describes itself). If reflection is off, add the service's **`.proto` file** to the step (Review → the step → **Add .proto file**). One file, up to 256 KB; it may import Google's standard types. To practise, start the practice shop with `--grpc-port 8011 --grpc-no-reflection` and download `http://localhost:8010/practice/prices.proto`.
- **Saving values:** It can **save a value** from its reply (for example `symbol`) and use it in a later step as `${symbol}`.
- **Streams:** **Call type** can also be a **server stream** (many replies, like a live price feed), a **client stream** (send a list of messages, get one reply) or a **two-way stream**. For a feed that never ends, set **Stop listening after**; you can also ask for **at least N replies**. Practise with `StreamPrices`, `RecordPrices`, `WatchPrices` and `TickPrices` on the practice service.

---

## 7. The planner

The **planner** turns what you described into a full plan. It can use AI, or work with rules only.

```mermaid
flowchart LR
  In["What you described"] --> G["Privacy guard<br/>(hide secrets)"]
  G --> P{"AI set up?"}
  P -->|yes| AI["AI planner drafts"]
  P -->|no, or AI failed| RP["Rules planner drafts"]
  AI --> Fix["Rules check and fix<br/>(captures, limits, sanity)"]
  RP --> Fix
  Fix --> F["Review findings:<br/>Must fix / Check / Suggestion"]
  F --> You["You review the plan"]
```

### 26. AI planner · Works
- **What it is:** AI reads your description and drafts the journeys, load and pass rules.
- **Why we have it:** It saves a lot of typing and suggests things you might forget.
- **How to find it:** Happens when you click **Review test plan**, if an AI provider is set in `.env`.
- **Where it lives in the code:** `draft_plan` in `src/perfagent/planner/planner.py`, `src/perfagent/planner/prompts.py`; `POST /api/plan`.

### 27. Rules planner (no AI) · Works
- **What it is:** The same job done by fixed rules, with no AI call.
- **Why we have it:** PerfAgent must work without AI (no key, or AI is down) and give the same safe result every time.
- **How to find it:** No button; it runs automatically when no AI is set up or the AI draft fails.
- **Where it lives in the code:** `draft_plan_without_ai` in `src/perfagent/planner/planner.py`.

### 28. Where values come from (captures) · Works
- **What it is:** If step 2 needs an ID that step 1's reply gave, PerfAgent saves ("captures") it from step 1 and uses it in step 2.
- **Why we have it:** Real journeys pass values along (log in → get a token → use it). Without captures, later steps fail.
- **How to find it:** Review → steps show **Saves** and **uses** chips; step editor → **Saved values**.
- **Where it lives in the code:** `src/perfagent/planner/evidence.py`; `captureChip` in `frontend/src/workspace/reviewModel.ts`.

### 29. Privacy guard · Works
- **What it is:** Before anything goes to the AI, passwords, tokens and keys are swapped for placeholders, then put back afterwards. Secret header values show as "saved value hidden".
- **Why we have it:** Your secrets must never be sent to an AI company.
- **How to find it:** No button; it is always on.
- **Where it lives in the code:** `src/perfagent/guardrails/redaction.py`, `src/perfagent/guardrails/output.py`.

### 30. Plan review findings · Works
- **What it is:** PerfAgent checks the plan and lists problems as **Must fix** (would send wrong requests), **Check** (probably wrong) or **Suggestion** (could be better).
- **Why we have it:** To catch mistakes before any traffic is sent.
- **How to find it:** Review → **Before you approve**; each step's coloured dot.
- **Where it lives in the code:** `review_plan` in `src/perfagent/planner/review.py`; `POST /api/plan-review`.

### 31. Ask PerfAgent to change it · Works
- **What it is:** Type a change in plain words ("run 100 requests per second for 10 minutes") and PerfAgent shows exactly what would change before you accept.
- **Why we have it:** Quicker than finding the right fields, and you always see the change first.
- **How to find it:** Review → **Ask PerfAgent to change it** → **Preview changes**.
- **Where it lives in the code:** `src/perfagent/planner/refine.py`, `src/perfagent/planner/diff.py`, `src/perfagent/api/assist_routes.py`; `frontend/src/components/review/PlanAssistant.tsx`.

### 32. Requirements linking · Works
- **What it is:** Each requirement sentence ("p95 under 800 ms") is linked to the check, pass rule or traffic target that proves it, and shows **Measured** or **Link missing**.
- **Why we have it:** So every promise you make has real proof in the report.
- **How to find it:** Review → **What must be true?**
- **Where it lives in the code:** `src/perfagent/planner/criteria.py`, `src/perfagent/analyzer/requirements.py`; `frontend/src/components/review/ApprovalSummary.tsx`.

### 33. Short-test warning · Works (tested by computer)
- **What it is:** Warns when the steady part of a test is too short for the journeys to finish, and suggests a better length.
- **Why we have it:** A test that ends too soon gives numbers you can't trust.
- **How to find it:** Review → **Before you approve** (appears only when needed).
- **Where it lives in the code:** `_short_hold_findings` in `src/perfagent/planner/review.py`.

---

## 8. Review: checking and editing the plan

Step 2, **Review plan**. Nothing is sent to your site here.

### 34. Summary first, then full editor · Works
- **What it is:** Review opens with a short summary (one sentence, the findings, the pass rules). The full editor is one click away.
- **Why we have it:** Most people only need to check, not edit everything.
- **How to find it:** Review → **Summary** / **Full plan** switch.
- **Where it lives in the code:** `frontend/src/components/review/PlanSummary.tsx`.

### 35. Step editor · Works
- **What it is:** Pick a step on the left; edit everything it sends, checks and saves on the right.
- **Why we have it:** The place to fix any single request.
- **How to find it:** Review → journey outline → click a step.
- **Where it lives in the code:** `frontend/src/components/review/StepEditor.tsx`, `ReviewJourneys.tsx`; `Step` in `src/perfagent/contracts/load_model.py`.

### 36. Body types · Works
- **What it is:** Choose how a request body is sent: JSON, form, file upload (multipart) or raw text (for example XML).
- **Why we have it:** Different APIs expect different formats.
- **How to find it:** Step editor → **How the body is sent**.
- **Where it lives in the code:** `frontend/src/components/review/BodyType.tsx`; `body_format` in `load_model.py`.

### 37. Advanced steps · Works
- **What it is:** Send a step several times in a row, repeat it until a result appears (polling), or run it once per user / once for the whole test.
- **Why we have it:** Real flows have "wait until the order is ready" and "log in once" parts.
- **How to find it:** Step editor → **Repeat or wait**, **How often this request runs**.
- **Where it lives in the code:** `frontend/src/components/review/StepRepeat.tsx`; `WaitUntil` in `load_model.py`.

### 38. Sign-in helper · Works (tested by computer)
- **What it is:** Fetches a sign-in token (OAuth client credentials) for each pretend user and renews it before it runs out.
- **Why we have it:** Many APIs need a fresh token; doing it by hand is error-prone.
- **How to find it:** Review → **Sign-in helper**.
- **Where it lives in the code:** `frontend/src/components/review/SignInHelper.tsx`; OAuth helper in `k6_renderer.py`.

### 39. Journeys and weights · Works
- **What it is:** Several journeys in one test, each with a share of the traffic ("70% browse, 30% buy").
- **Why we have it:** Real sites have a mix of visitors.
- **How to find it:** Review → journey list → **Traffic share**.
- **Where it lives in the code:** `Scenario.weight` in `load_model.py`; `frontend/src/workspace/journeyWeights.ts`.

### 40. Load shapes · Works
- **What it is:** How traffic is scheduled: a number of users with stages, requests per second, or journey starts per second. Presets: Smoke, Average, Stress, Spike, Soak.
- **Why we have it:** Each question needs a different shape (a sudden spike vs a long steady soak).
- **How to find it:** Describe → **How should traffic be scheduled?**; Review → **Load & pass rules**.
- **Where it lives in the code:** `LoadProfile`, `Stage`, `ExecutorOptions` in `load_model.py`; `frontend/src/components/review/PlannedRateChart.tsx`.

```text
Users
  ^        ____________
  |       /            \        Ramp up, steady state, ramp down
  |      /              \       (a typical "release check" shape)
  |_____/                \____> time
```

### 41. Follow the test data · Works
- **What it is:** Shows, step by step, where each changing value comes from (data file, generated, earlier reply).
- **Why we have it:** To spot a value with no source before the test sends nonsense.
- **How to find it:** Review → **Follow the test data**.
- **Where it lives in the code:** `frontend/src/components/review/ReviewJourneys.tsx`; `src/perfagent/planner/evidence.py`.

### 42. Preview two iterations · Works
- **What it is:** Shows the exact requests the first two pretend users would send, with real data filled in, **without sending anything**.
- **Why we have it:** To see the real values before going live.
- **How to find it:** Review → **Preview two iterations**.
- **Where it lives in the code:** `POST /api/request-preview` in `src/perfagent/api/app.py`.

### 43. Unsaved-edit and other-tab protection · Works (tested by computer)
- **What it is:** Warns before you leave with unsaved edits, and stops you approving if the test changed in another tab or by someone else.
- **Why we have it:** So nobody overwrites anybody's work by accident.
- **How to find it:** Appears when needed.
- **Where it lives in the code:** `frontend/src/workspace/controller.js` (`reviewHasUnsavedEdits`), `frontend/src/workspace/updates.ts`.

### 115. Tag pass rules · Works (tested by computer)
- **What it is:** Give steps a tag (like `writes`) and set one pass rule for every step with that tag.
- **Why we have it:** One rule for a whole flow ("all checkout requests under 1 s") instead of one per request.
- **How to find it:** Step editor → **Tags for pass rules**.
- **Where it lives in the code:** `tag_key` in `load_model.py`; `_tag_value` in `src/perfagent/analyzer/verdict.py`.

---

## 9. Verify and Run

Step 3, **Verify**, makes sure the test works. Step 4, **Run**, sends the real load.

```mermaid
flowchart LR
  E["Load engine ready?"] --> T["Target ready?"] --> D["Test data ready?"] --> S["Script syntax OK?"] --> J["Each journey works?<br/>(Verify test)"]
  J --> Sm["Smoke test<br/>(optional, 10 s)"]
  Sm --> Go["Start load test"]
```

### 44. Readiness checklist (Check everything) · Works
- **What it is:** A checklist: load engine, target, test data, script syntax, each journey works, smoke test. **Check everything** runs them all.
- **Why we have it:** One place to see "is this safe and ready to run?"
- **How to find it:** Verify → **Check everything**.
- **Where it lives in the code:** `GET /api/scripts/{id}/readiness`, `src/perfagent/preflight.py`; `frontend/src/workspace/readinessChecklist.ts`.

### 45. Verify test · Works
- **What it is:** Sends each journey **once** with **one** pretend user and shows every request, WebSocket session and gRPC call as a row, with its checks underneath.
- **Why we have it:** To find broken requests and wrong checks before the big run.
- **How to find it:** Verify → **Verify test**.
- **Where it lives in the code:** `src/perfagent/runner/validator.py`, `src/perfagent/preflight.py`, `POST /api/preflight`.
- **When a journey fails:**
  - Each failed request shows the start of the site's reply (first 2 KB). Data-file values, secrets and personal data are hidden, and the reply is not saved.
  - **Ask AI why it failed** says whether the test, its data, the environment or the site itself is at fault, and quotes the evidence.
  - When the test is wrong, the AI previews the plan change that fixes it. **Apply fix and verify again** approves that change, regenerates the script, checks the journey again, and shows the script lines that changed. **Undo fix** puts the earlier plan back.
  - A change that removes a step or check, loosens pass rules or turns off certificate checks is marked "makes the test less strict" and asks again before it is applied.
  - A broken site gets no test change, only what to do next.
  - **Edited or imported scripts** cannot be changed from the plan, so the AI proposes exact edits to the script instead, shown as the lines that change. **Save change and verify again** keeps the result as a new script version and checks again; **Undo fix** saves the earlier script back. Each edit must match the script exactly once or it is refused, and an edit that removes a request or check, changes thresholds, accepts an error status or turns off certificate checks is marked "makes the test less strict".
  - Code: `src/perfagent/verify_reply.py`, `src/perfagent/planner/verify_diagnosis.py`, `src/perfagent/planner/script_fix.py`, `POST /api/scripts/{script_id}/diagnose`, `frontend/src/workspace/verifyFix.ts`.

**Start load test** is the primary action. **Check everything** checks readiness without starting load. The live page names the test and highlights **Stop run**.

### 46. Smoke test · Works
- **What it is:** A tiny 10-second run with one user per journey.
- **Why we have it:** A last cheap check that the full script runs end to end.
- **How to find it:** Verify → **Run smoke test**.
- **When it does not pass:** a smoke run keeps no replies, so:
  - When requests failed, **Verify and ask AI why** verifies each journey once (one user, replies kept) and asks the AI about the failed journey, with the same plan fix as a failed Verify.
  - When every request succeeded and only a pass rule (for example speed) failed, **Ask AI why it did not pass** reads the run's numbers and failed rules. That is treated as the site, not the test.
  - Smoke tests run only generated scripts, so their fixes are always plan changes.
- **Where it lives in the code:** smoke option of `POST /api/scripts/{id}/run`; `src/perfagent/runner/k6_runner.py`; `POST /api/scripts/{script_id}/diagnose-run` and `journey_from_run` in `src/perfagent/planner/verify_diagnosis.py`.

### 47. Local load run (k6) · Works
- **What it is:** Runs the full test on your computer with k6.
- **Why we have it:** This is the real test.
- **How to find it:** Verify → **Start load test**.
- **Where it lives in the code:** `start_run` in `src/perfagent/runner/k6_runner.py`, `src/perfagent/runner/k6_binary.py`, `src/perfagent/stats/aggregator.py`.

### 48. Live charts · Works
- **What it is:** Charts that update every second during the run: requests per second, errors, p95, users.
- **Why we have it:** To watch problems happen and stop early if needed.
- **How to find it:** The **Run** step while a test runs.
- **Where it lives in the code:** `src/perfagent/stats/timeline.py`; `frontend/src/workspace/runCharts.tsx`.

While a run is active, the workspace status bar links to it. Local runs show elapsed time, the test name and the virtual user count when available. At phone widths the link reads **Running** with the elapsed time. Pipeline runs show the provider name.

### 49. Stop run · Works
- **What it is:** A red button that stops k6 (and Chrome, for page speed) at once.
- **Why we have it:** Safety: if the site is struggling, stop.
- **How to find it:** Run → **Stop run**.
- **Where it lives in the code:** `stop_run` and `_kill` in `src/perfagent/runner/k6_runner.py`.

### 50. Run in CI (GitHub Actions, Azure Pipelines) · Partly
- **What it is:** Run the test from your build pipeline instead of your computer, and send the results back to PerfAgent.
- **Why we have it:** So every release is tested automatically.
- **How to find it:** Integrations; Verify → **Run in Jenkins** (and GitHub / Azure options).
- **Where it lives in the code:** `src/perfagent/api/github_actions.py`, `azure_pipelines.py`, `jenkins_routes.py`, `external_runs.py`.
- **What's missing:** Live checks with real Azure and Jenkins accounts.

### 51. Hosted runner · Not built (code exists, switched off)
- **What it is:** Running tests on PerfAgent's own machines instead of yours.
- **Why we have it:** For teams that can't run k6 themselves.
- **How to find it:** Not available yet.
- **Where it lives in the code:** worker code in `src/perfagent/runner/docker_worker.py`, `worker_bridge.py`, `worker_http.py`; kept off until a staging check is done.

### 52. Bigger tests · Works (GitHub Actions and Azure Pipelines)
- **What it is:** One test split across several CI machines, and optionally sent from up to 5 regions at once.
- **Why we have it:** One computer can only make so much traffic, and users far from the site see it differently.
- **How to find it:**
  - **Machines** in the **Where should k6 run?** dialog.
  - **Project settings → Git and CI options → Load regions.** Each region has its own GitHub runner labels or Azure agent pool, a weight and a number of machines.
  - The report then has a **By region** table.
- **Where it lives in the code:** `src/perfagent/gitexport/regions.py`, `collect_k6.py`, `merge_k6.py`, `templates.py` (`github_regions`, `azure_regions`); `analyzer/diagnostics.region_findings`.
- **What's missing:**
  - A live run on real runners in two regions.
  - Jenkins and GitLab, and local runs, use one machine.

### 53. Save to Git · Works
- **What it is:** Saves the test as a k6 project in your Git repository, with a commit message you can edit.
- **Why we have it:** So the test lives with your code and can run in CI.
- **How to find it:** Verify → **Save to Git** (also on each test in the Test Library).
- **Where it lives in the code:** `src/perfagent/api/export_routes.py`, `src/perfagent/gitexport/`.

Save to Git shows the branch and the committed script path in a message under the header. GitHub commits include **View commit**. If the files are already up to date, the message says so. If sign-in fails, it tells you how to restore push access.

Other actions use the same messages. Approving a plan, saving a draft, saving push access, connecting a runner and starting a run all confirm in place. **Watch** opens a run. Success clears after five seconds and information after six. Hover or focus pauses the timer. Errors stay until dismissed.

In Verify, **Recheck files** checks the files on the selected GitHub ref or Azure Repos branch. It confirms a match or names a missing or different file. Azure Pipelines needs Code read access on its token and a pipeline created from the exported YAML.

The bell in the workspace header keeps the 30 latest results that you can access. Filter by **Runs** or **Git** and open a result to follow its link. **Mark all read** clears the unread count. The browser remembers read state in local mode. Hosted workspaces remember it for each member in each organization.

A run that you started can show an **Open report** message when it finishes while you are elsewhere in the workspace. Turn on desktop alerts in the bell panel to receive a run result when the tab is hidden. Your browser asks for permission when you enable the switch.

---

## 10. The report

Step 5, **Report**, answers the big question: *did the site cope?* The answer comes from fixed rules, not from AI. AI may write the friendly sentence, but a checker makes sure every number it writes matches the real result.

```mermaid
flowchart TD
  R["Run results"] --> V{"Every pass rule met?"}
  V -->|yes| P["Passed"]
  V -->|no| F["Failed, with the reasons"]
  P --> B{"Release budget set?"}
  F --> B
  B -->|"no"| Done["Report"]
  B -->|"yes"| C{"Comparable to the approved baseline?"}
  C -->|no| NE["Needs evidence"]
  C -->|yes, within budget| Ready["Ready"]
  C -->|yes, over budget| Blocked["Blocked"]
```

### 54. Answer first · Works
- **What it is:** The report opens with the release decision and its reason when available. The pass-rule result sits below it, followed by the release decision card.
- **Why we have it:** Busy people read the first line only, so that line has to carry the answer.
- **How to find it:** Report → the answer line at the very top.
- **Where it lives in the code:** `src/perfagent/analyzer/verdict.py` (the judge), `src/perfagent/analyzer/narrator.py` (the sentence), `src/perfagent/analyzer/report_evidence.py`; `frontend/src/workspace/controller.js`.

### 55. Requirements scorecard · Works
- **What it is:** Each requirement you wrote shows **Met**, **Not met** or **Not measured**, with its proof, plus a badge such as "3 of 4 met".
- **Why we have it:** It closes the loop with feature 32: each promise gets an answer.
- **How to find it:** Report → requirements cards.
- **Where it lives in the code:** `src/perfagent/analyzer/requirements.py`; `frontend/src/workspace/controller.js`.

### 56. Capacity by stage · Works
- **What it is:** One row per load stage (planned load, real requests per second, p95, errors, users), with a sentence such as "held 200 users; broke at 300".
- **Why we have it:** It shows where the site started to slow down, which tells you how much traffic it can take.
- **How to find it:** Report → **Capacity by stage**.
- **Where it lives in the code:** `src/perfagent/analyzer/capacity.py`; `frontend/src/workspace/capacityReport.ts`.

```text
p95 (ms)
  ^                         *   <- first rule broken here
  |                    *
  |   *    *    *             <- flat: site is coping
  |_______________________> users
     50  100  150  200  300
```

### 57. Run charts · Works
- **What it is:** Charts of the whole run: p50/p95/p99 response time with the user count, throughput, errors by status, latency spread, checks and data sent.
- **Why we have it:** A picture shows *when* things went wrong.
- **How to find it:** Report → **Run charts**.
- **Where it lives in the code:** `src/perfagent/analyzer/run_charts.py`, `src/perfagent/stats/timeline.py`; `frontend/src/workspace/runCharts.tsx`.

### 58. What to test next · Works
- **What it is:** Suggests one next experiment (for example "try 20% more load") and can create it as a new test.
- **Why we have it:** Testing is a series of questions; this suggests the next good one.
- **How to find it:** Report → **What to test next** → **Open as a new test**.
- **Where it lives in the code:** `src/perfagent/analyzer/next_experiment.py`; `POST /api/runs/{id}/next-experiment`.

### 59. Release comparison and budget · Works
- **What it is:** Compares this run with an approved earlier run (the "baseline") and says **Ready**, **Blocked** or **Needs evidence** against the budget you set (for example "p95 may grow by at most 10%").
- **Why we have it:** "Is this release slower than the last one?" is the question most teams really care about.
- **How to find it:** Report → release decision block → **Set release budgets and approve this run as the baseline**.
- **Good to know:**
  - **One baseline per test and environment.** A project with ten tests has ten baselines in staging, and ten more in production. A run is compared only with a baseline that has the same target, tool, mode and script version; after you edit the test, approve a new baseline.
  - **Budgets per request.** Besides limits for the whole test, you can say "each request's p95 may grow at most 15%", and give named requests their own limit (for example Checkout 5%, Search 20%).
- **Where it lives in the code:** `src/perfagent/analyzer/release.py`, `src/perfagent/analyzer/baseline.py`, `src/perfagent/api/release_policies.py`; `frontend/src/components/ReleaseContext.tsx`.

### 60. Downloads (HTML, JSON) · Works
- **What it is:** Download the full report as one HTML file (opens in any browser) or as JSON (for programs).
- **Why we have it:** To keep, email or archive results outside PerfAgent.
- **How to find it:** Report → **Download** → **Download HTML** / **Download JSON**.
- **Where it lives in the code:** `render_report_html` in `src/perfagent/analyzer/report.py`; `GET /api/runs/{id}/report/download`.
- **Good to know:** Run logs are cleaned of secrets. Nobody has yet checked that the full HTML and JSON files contain no secrets.

### 61. Client report · Works (tested by computer)
- **What it is:** A two-page report written for the client. Page 1 is the executive summary: the question, the answer, the release decision, five numbers with the rule each was judged by, up to three findings, what was tested and what we recommend. Page 2 has the details: slowest requests, each requirement, results by region and how pass or fail was decided.
- **Why we have it:** Clients and managers want the answer in a minute, not twenty charts.
- **How to find it:** Report → **Download** → **Client report (HTML)**, then the page's **Print or save as PDF**; or **Client report (PDF)** to download the file directly (local mode, needs Chrome or Edge on this computer).
- **Where it lives in the code:** `src/perfagent/analyzer/client_summary.py`, `src/perfagent/analyzer/pdf.py`; `GET /api/runs/{id}/summary` and `/summary.pdf`.
- **Good to know:** It uses the project's report branding (see 61a). Only the site's host name is shown: no paths, query strings, headers or logs. A hosted workspace prints from the browser instead of making the PDF on the server.

### 61a. Report branding · Works (tested by computer)
- **What it is:** Your company name, logo, accent colour, client name, "prepared by" and a footer line, set once per project.
- **Why we have it:** So the report you hand a client carries your name and looks like your own work.
- **How to find it:** **Project settings → Client report branding**. A preview shows how page 1 starts.
- **Where it lives in the code:** `src/perfagent/analyzer/branding.py`, `src/perfagent/api/report_branding.py`, `frontend/src/components/ProjectReportBranding.tsx`.
- **Good to know:** The logo must be a PNG or JPEG up to 100 KB; hidden data in the file is removed. Colours too light to read on white are refused. The full HTML report gets the same header, colour and footer. Projects without branding look exactly as before.

### 62. CI release gate · Works (tested by computer)
- **What it is:** A small command that reads a saved report and ends with "OK" or "fail", so a build pipeline can stop a bad release.
- **Why we have it:** So a slow release is stopped automatically and doesn't depend on someone remembering to check.
- **How to find it:** In the GitHub workflow PerfAgent saves to Git: the last step, **PerfAgent release gate**, turned on with the variable `PERFAGENT_RESULTS_URL` and the secret `PERFAGENT_RESULTS_TOKEN` (see the Integrations guide). From any other pipeline: send results to a result publisher and read `release.exit_code` from the answer, or run `python -m perfagent.ci.release_gate report.json`.
- **Where it lives in the code:** `RELEASE_GATE_SCRIPT` in `src/perfagent/gitexport/templates.py`; `_release_gate` in `src/perfagent/api/projects.py`; `src/perfagent/ci/release_gate.py`.
- **Good to know:** Built into the GitHub, Azure, Jenkins and GitLab files PerfAgent saves to Git. Jenkins runs it on Linux and macOS agents only (Windows agents skip it with a note). Any other CI can run `scripts/release_gate.py` from the saved folder.

```mermaid
flowchart LR
  Push["Code pushed"] --> CI["Pipeline runs k6 test"] --> Rep["Report JSON"] --> Gate{"release_gate"}
  Gate -->|exit 0| Ship["Release continues"]
  Gate -->|exit 1| Stop["Release stopped"]
```

### 116. Page speed (browser) · Works
- **What it is:** While the load runs, a real Chrome opens up to five of your pages and times them:
  - **Largest paint (LCP):** when the main content appears.
  - **First paint (FCP):** when anything appears.
  - **First byte (TTFB):** when the server starts answering.
  - **Layout shift (CLS):** how much things jump around.
  - **Failed visits.**
- **Why we have it:** API numbers tell you about the server. Page speed tells you what a person actually *sees* while the site is busy.
- **How to find it:** Review → **Page speed** (add pages and their pass rules); Report → **Page speed** table.
- **Where it lives in the code:**
  - `BrowserPage` and `BrowserPlan` in `src/perfagent/contracts/load_model.py`;
  - `perfagentAwaitPaint` in `src/perfagent/generator/k6_renderer.py`;
  - `src/perfagent/runner/browser_binary.py` (finds Chrome).
- **Good to know:** Chrome must be installed. Page speed doesn't run in smoke tests or in Verify.

### 119. Browser journeys · Works
- **What it is:** Up to three journeys a real Chrome walks step by step while the load runs, such as sign in, search and check out. Each step is one action:
  - **Open page:** a path on the site, such as `/shop/login`.
  - **Click:** an element, found by a CSS selector such as `button[type=submit]`. Tick **Opens the next page** when the click loads a new page.
  - **Type:** text into a field. The value is plain text, a data file column, or a **hidden value**.
  - **Press key:** Enter, Tab, Escape or an arrow key.
  - **Wait for:** until an element shows.
  - **Check text:** the element must contain some text, such as "Order placed".
- **Why we have it:** Page speed times single pages. A journey shows how long a whole task takes a person while the site is busy, and which step is slow.
- **How to find it:**
  - Review → **Browser journeys**: add journeys, their steps and pass rules (journey time p95 and failed journeys).
  - Verify → **Browser journeys work (optional)** → **Try in browser**: walks each journey once and shows every step's time or error, with a picture of the page where a step failed.
  - Report → **Browser journeys**: runs, failures, p75 and p95 per journey and per step.
- **Passwords:** never go in the plan. Type them from a data file column, or from a hidden value: a name starting with `PERF_FILL_` (for example `PERF_FILL_SHOP_PASSWORD`) that you set in `.env` where PerfAgent runs. **Before you run** says when one is missing.
- **Practise on:** the practice shop has a journey to try: `/shop/login` (`user001@practice.test`, password `Practice-123`), search, add to cart, check out.
- **Where it lives in the code:**
  - `BrowserStep` and `BrowserJourney` in `src/perfagent/contracts/load_model.py`;
  - `browser_journey_js` in `src/perfagent/generator/k6_renderer.py`;
  - `src/perfagent/runner/browser_try.py` (Try in browser);
  - `renderJourneys` in `frontend/src/workspace/controller.js`.
- **Good to know:**
  - Local runs only, with at most 10 browsers at once (pages included).
  - Journeys stay on the site under test; other sites are blocked.
  - A pipeline export leaves browser checks out.
  - A selector must match one element. When several match, narrow it, for example `li:first-child .add-to-cart`.

---

## 11. Everyday screens

Use the navy sidebar to move between workspace screens. Select the **PerfAgent** logo to return to workspace Home, even when the sidebar is collapsed.

```text
+-----------------+--------------------------------------------+
| PerfAgent       |  Header: Search (Cmd+K) · Theme · Account  |
|-----------------|--------------------------------------------|
| Home            |                                            |
| Projects        |        The screen you picked               |
| Tests           |                                            |
| Runs            |                                            |
| Dashboard       |                                            |
| Integrations    |                                            |
| Monitoring      |                                            |
| Activity        |                                            |
+-----------------+--------------------------------------------+
```

### 63. Home · Works
- **What it is:** Your starting screen. Create a test, open a project, or pick up recent work. In the local workspace, **Your work** shows items that need attention, runs in progress, and recent results.
- **Why we have it:** So you can pick up where you left off in one click.
- **How to find it:** Select **Home** or the **PerfAgent** logo in the sidebar.
- **Where it lives in the code:** `frontend/src/pages/HomePage.tsx`, `frontend/src/components/HomeQueue.tsx`.

### 64. Test library · Works
- **What it is:** Every test in a project: search, last result, script history, import a result, Git sync, test data.
- **Why we have it:** Your tests need one place where they all live.
- **How to find it:** Sidebar → **Tests**.
- **Where it lives in the code:** `frontend/src/pages/TestLibraryPage.tsx`; `GET /api/plans`.

### 65. Runs · Works
- **What it is:** A project’s local and CI run history. Use the status tabs or **Saved filters** to filter by verdict and date. Saved filters stay in the current browser.
- **Why we have it:** To find any past result fast.
- **How to find it:** Sidebar → **Runs**.
- **Where it lives in the code:** `frontend/src/pages/RunsPage.tsx`; `GET /api/runs`, `src/perfagent/api/external_runs.py`.

### 66. Dashboard · Works
- **What it is:** Results across all tests: filters, date range, an executive or engineering view, the release timeline and the capacity planner.
- **Why we have it:** To see trends over time, not just one run.
- **How to find it:** Sidebar → **Dashboard**.
- **Where it lives in the code:** `frontend/src/pages/DashboardPage.tsx`; `src/perfagent/api/projects.py`, `src/perfagent/api/reporting_routes.py`.

### 67. Compare runs · Works
- **What it is:** Two runs side by side, a baseline and a candidate, showing what got faster or slower for each request. You can share the comparison as a link.
- **Why we have it:** "What changed between Monday and today?"
- **How to find it:** Dashboard → **Compare runs**.
- **Where it lives in the code:** `comparison_evidence` in `src/perfagent/api/release_policies.py`; `openRunComparison` in `controller.js`.

### 68. Integrations · Partly
- **What it is:** Connect GitHub, Azure Pipelines, Jenkins or a custom CI, and set up where results are published.
- **Why we have it:** So tests run where your code is built.
- **How to find it:** Sidebar → **Integrations**.
- **Where it lives in the code:** `frontend/src/pages/IntegrationsPage.tsx`; `src/perfagent/api/integration_routes.py`, `github_actions.py`, `azure_pipelines.py`, `jenkins_routes.py`.
- **What's missing:**
  - live checks with real Azure and Jenkins;
  - the "Azure Boards and Jira" card is only a placeholder (see 100).

### 69. Monitoring · Partly
- **What it is:** Saves links to your Grafana or Datadog dashboards and checks a Prometheus target, so server graphs sit next to test results. Each project can also read its server's metrics from Prometheus, Datadog, New Relic, Dynatrace or Azure Monitor (**Integrations → Server metrics**), so the report says whether the server was the bottleneck. See [the monitoring guide](observability.md).
- **Why we have it:** Load numbers show *that* the site is slow. Server graphs show *why*.
- **How to find it:** Sidebar → **Monitoring**.
- **Where it lives in the code:** `frontend/src/pages/MonitoringPage.tsx`, `ExternalTelemetry.tsx`; `src/perfagent/observability/`.

### 70. Activity · Works
- **What it is:** A diary of who did what (the audit log), every AI call with its cost, and the **AI quality** tab.
- **Why we have it:** Trust and cost control: you can always see what happened and what it cost.
- **How to find it:** Sidebar → **Activity**.
- **Where it lives in the code:** `frontend/src/pages/ActivityPage.tsx`; `src/perfagent/audit.py`, `src/perfagent/usage.py`; `GET /api/audit`, `GET /api/traces`.

### 71. Project settings and presets · Works (tested by computer)
- **What it is:** Saved workloads, pass-rule sets, environment presets, release budgets and **Delete project**.
- **Why we have it:** Set things up once and reuse them in every test.
- **How to find it:** Sidebar → **Project settings**.
- **Where it lives in the code:** `frontend/src/components/ProjectPresets.tsx`, `ProjectDelete.tsx`; `src/perfagent/api/projects.py`.

### 72. Usage and limits · Works
- **What it is:** How much AI you used this month and the limits.
- **Why we have it:** So nobody gets a surprise bill.
- **How to find it:** Account menu (top right) → **Usage and limits**.
- **Where it lives in the code:** `src/perfagent/api/org_limits.py`, `src/perfagent/usage.py`; `frontend/src/components/WorkspaceAccount.tsx`.

### 73. Dark theme · Works (tested by computer)
- **What it is:** Choose **System**, **Light** or **Dark**. Charts follow the theme.
- **Why we have it:** Comfort, and many people work in dark mode.
- **How to find it:** Header → theme button, or Account menu.
- **Where it lives in the code:** `frontend/src/workspace/theme.ts`, `frontend/src/design/design.css`.

---

## 12. Clients and first visits

### 74. Guided three-step test (/guided) · Partly
- **What it is:** A simpler three-step path for people who aren't testers:
  1. **Connect your site.**
  2. PerfAgent explores it and proposes a test.
  3. You answer "what do you want to know?" in plain words.
- **Why we have it:** Small teams with no performance tester can still get a health check.
- **How to find it:** Go to `/guided`, or use **Start a guided health check** on the landing page.
- **Where it lives in the code:** `frontend/src/pages/GuidedPage.tsx`; `POST /api/explore`.

### 75. Landing page and health-check offer · Works
- **What it is:** The public front page that explains PerfAgent, with a "Start with a health check" section.
- **Why we have it:** It's the first thing a new visitor sees.
- **How to find it:** Open `/` when you are not signed in.
- **Where it lives in the code:** `frontend/src/pages/LandingPage.tsx`, `landing.css`.
- **Good to know:** There are no prices in the code; that part is left to the owner.

### 76. Demo · Partly
- **What it is:** A sample workspace that runs entirely in your browser with made-up data, with no account or server.
- **Why we have it:** People can try PerfAgent before installing anything.
- **How to find it:** Landing page → **Try the demo**, or `/demo`.
- **Where it lives in the code:** `frontend/src/demo/backend.ts`, `frontend/src/demo/fixtures.ts`.

### 77. First-visit tour · Partly
- **What it is:** A short tour with eight stops (Home, Projects, Describe, Review, Verify, Run, Report, Dashboard).
- **Why we have it:** It shows a new person around.
- **How to find it:** Header → tour (help) button.
- **Where it lives in the code:** `frontend/src/components/GuidedTour.tsx`.
- **Good to know:** The text was updated on 10 December 2026. The Describe stop now names Quick start, Manual form and the imports, and the Report stop says the first line gives the answer.

### 78. Design system page · Works
- **What it is:** A page showing PerfAgent's colours, type and building blocks in light and dark.
- **Why we have it:** So every screen looks like one product.
- **How to find it:** Go to `/design-system` (it has no menu link).
- **Where it lives in the code:** `frontend/src/design/DesignSystemPage.tsx`, `tokens.ts`, `design.css`.

### 79. Phone layout · Works
- **What it is:** The reading screens (reports, lists) fit a phone, and the sidebar folds away.
- **Why we have it:** Managers often check results on their phone.
- **How to find it:** Open PerfAgent on a phone or a narrow window.
- **Where it lives in the code:** `frontend/src/styles/shell.css`, `screens.css`, `redesign.css`.

### 80. Documentation · Works
- **What it is:** This guide, an overview, diagrams, a screenshot gallery, guides for every screen, and the API reference at `/docs`.
- **Why we have it:** Help is there when you need it.
- **How to find it:** The `docs/` folder (start with `docs/README.md`); `/docs` on the backend for the API.
- **Where it lives in the code:** `docs/`; `src/perfagent/api/docs.py`.

---

## 13. Newer tools and planned work

These started on the "planned" list. Many have been built since, so the label shows what is **true in the code today** (see section 15 for the tracker rows that are out of date).

```mermaid
flowchart LR
  subgraph Built["Built"]
    a["Page speed (81)"]
    b["Import other tools' results (82)"]
    c["WebSocket + gRPC (87)"]
    d["AI quality screen (91, 92, 94)"]
    e["Ask about this run (95)"]
    f["Fix it in Verify (97)"]
    g["Rules from history (98)"]
    h["Test data, rule sets,<br/>timeline, capacity (105-108)"]
    i["Search, first-run checklist (110, 111)"]
  end
  subgraph Half["Partly or designed"]
    j["Secret store (83)"]
    k["Signed requests (84)"]
    l["Scheduled tests (101)"]
    m["Environments screen (104)"]
  end
  subgraph Not["Not built yet"]
    n["Microsoft/Google sign-in (85)"]
    o["Run JMeter live (86)"]
    p["Kafka, distributed runs (87, 88)"]
    q["Notifications, Jira (99, 100)"]
    r["Shared links (103)"]
  end
```

### 81. Browser tests and page speed (k6 browser) · Partly
- **What it is:** Real browsers visiting key pages next to the API load.
- **Why we have it:** To measure what users see, not only server replies.
- **How to find it:** Review → **Page speed**.
- **Where it lives in the code:** See feature 116.
- **What's missing:** Page speed and browser journeys (feature 119) are built. INP (how fast a page answers a click) is not measured yet.

### 82. Read JMeter, Gatling and Locust results · Works (tested by computer)
- **What it is:** Import a result file from another tool (k6 JSON, JMeter .jtl/CSV/XML, Gatling simulation.log, Locust stats CSV) and see it as a run.
- **Why we have it:** Teams already have results from other tools, and those should sit alongside the k6 ones.
- **How to find it:** Tests → **Import a result**.
- **Where it lives in the code:** `src/perfagent/importers/results.py`, `jmeter.py`.

### 114. Imported results into plans · Works (tested by computer)
- **What it is:** From an imported result, click **Make a plan** to get a draft k6 test built from its request names.
- **Why we have it:** It's an easy way to move an old JMeter or Gatling test over to PerfAgent.
- **How to find it:** Tests → an imported result → **Make a plan**.
- **Where it lives in the code:** `src/perfagent/importers/result_plan.py`; `POST /api/plans/{id}/plan-from-result`.

### 83. Secret store and environments · Designed
- **What it is:** A safe vault for passwords and keys, with different values per environment (dev, staging, production), so secrets never sit inside plans.
- **Why we have it:** Plans are shared and saved in Git, so secrets mustn't be inside them.
- **How to find it:** Not in the app yet.
- **Where it lives in the code:** Design in `docs/development/secret-store-plan.md`. Today only the OAuth client secret is passed safely (`src/perfagent/runner/process_environment.py`).
- **What's missing:** The owner still has to answer seven questions in the design before building starts.

### 84. Signed requests · Designed
- **What it is:** Some APIs need each request "signed" with a secret key (HMAC).
- **Why we have it:** Without signing, those APIs reject every request.
- **How to find it:** Not in the app yet.
- **Where it lives in the code:** Nothing yet (it depends on the secret store, 83).

### 85. Microsoft and Google sign-in · Not built
- **What it is:** Log in to PerfAgent with a Microsoft or Google account.
- **Why we have it:** Most companies already use one of these.
- **How to find it:** Not in the app. Today, sign-in comes from the company gateway (`src/perfagent/tenancy.py`, `src/perfagent/api/access.py`).
- **Where it lives in the code:** Nothing yet.

### 86. Run JMeter live, then Gatling and Locust · Not built
- **What it is:** Start JMeter, Gatling or Locust from PerfAgent, the way k6 starts today.
- **Why we have it:** Some teams must use those tools.
- **How to find it:** Today you can only **export** scripts for them.
- **Where it lives in the code:** Script writers `src/perfagent/generator/jmeter_renderer.py`, `gatling_renderer.py`, `locust_renderer.py`; there is no live runner.

### 87. More protocols (WebSocket, gRPC, Kafka) · Partly
- **What it is:** Test things that aren't plain web requests.
- **Why we have it:** Chats and live prices use WebSocket, services talk to each other with gRPC, and queues use Kafka.
- **How to find it:** Review → step editor → **Step type**.
- **Where it lives in the code:** See features 117 and 118.
- **What's missing:**
  - **Kafka** isn't built.
  - WebSocket and gRPC are version 1: k6 only, gRPC needs server reflection or a `.proto` file, and handles single calls and all three kinds of stream. Both can save values from their replies.

### 88. Distributed runs · Works in CI (see feature 52)
- **What it is:** One test spread over several machines or regions.
- **Why we have it:** To make more traffic than one computer can.
- **How to find it:** **Machines** in the run dialog, and **Load regions** in Project settings (GitHub Actions and Azure Pipelines).
- **Where it lives in the code:** `src/perfagent/gitexport/` (see feature 52).
- **What's missing:** Splitting local runs over your own machines without CI (S5).

### 89. AI evaluation set (50+ real cases) · Partly
- **What it is:** A set of test cases with known right answers, used to score the AI.
- **Why we have it:** To check whether the AI got better or worse after a change.
- **How to find it:** Activity → **AI quality**.
- **Where it lives in the code:** `src/perfagent/evaluation/` (cases in `cases/`, `describe_cases/`, `report_cases/`).
- **What's missing:** There are 28 hand-written cases today. The goal is 50+ real ones (real OpenAPI files, notes and HAR captures).

### 90. AI checks in CI · Not built
- **What it is:** Every prompt or model change gets scored automatically, and the build fails if quality drops.
- **Why we have it:** So nobody makes the AI worse by accident.
- **How to find it:** Not in the app; the scorer has a `--min-score` option ready.
- **Where it lives in the code:** `src/perfagent/evaluation/run.py`.

### 91. Describe accuracy score · Works (tested by computer)
- **What it is:** Measures whether Describe found the right requests, in the right order, with the right IDs.
- **Why we have it:** Describe is the most important screen, so it needs a score.
- **How to find it:** Activity → **AI quality** → **Describe accuracy**.
- **Where it lives in the code:** `src/perfagent/evaluation/describe_set.py`.

### 92. Report narrative check · Works (tested by computer)
- **What it is:** Checks that every number the AI writes in the report matches the computed result.
- **Why we have it:** AI can make numbers up; this catches it.
- **How to find it:** Activity → **AI quality** → **Report narratives**; it also runs on every report.
- **Where it lives in the code:** `src/perfagent/evaluation/report_eval.py`, `src/perfagent/analyzer/narrator.py`.

### 92a. Verify diagnosis check · Works (tested by computer)
- **What it is:** Fifteen fixed failures, from a missing body field or a refused connection to harder ones found in real use: an id from the data file that no longer exists, a 200 reply that says the password is wrong, an HTML sign-in page instead of JSON, a value saved from the wrong field that breaks the next step, a check expecting 200 when the site correctly answers 201, and a fix that needs a value the test does not have. Each AI answer is scored on the right kind of problem, evidence taken from the failure (the quoted text, numbers and names must appear in it), a fix that names the right field, path or status, and a fix that never removes or loosens a check.
- **Why we have it:** "Ask AI why it failed" changes tests; this shows how often it is right before anyone trusts it.
- **How to find it:** Activity → **AI quality** → **Verify diagnoses**; `python -m perfagent.evaluation.run --set verify --planner ai`.
- **Where it lives in the code:** `src/perfagent/evaluation/verify_set.py`, `src/perfagent/evaluation/verify_cases/`.

### 93. AI provider comparison · Not built
- **What it is:** Compare OpenAI and Anthropic models on quality, cost and speed for each job.
- **Why we have it:** To pick the best value model for each job.
- **How to find it:** Not in the app. Today one provider is set in `.env`.
- **Where it lives in the code:** `src/perfagent/providers/`.

### 94. AI quality screen · Works (tested by computer)
- **What it is:** Scores over time, cost per test, and failed cases, with and without AI.
- **Why we have it:** So you can see in one place whether the AI is helping and what it costs.
- **How to find it:** Activity → **AI quality**.
- **Where it lives in the code:** `src/perfagent/api/ai_quality.py`; `frontend/src/components/AiQuality.tsx`.

### 95. Ask about this run · Works (tested by computer)
- **What it is:** Ask plain questions about a result ("why did p95 jump at stage 3?") and get answers taken from the run's evidence.
- **Why we have it:** Not everybody knows how to read charts.
- **How to find it:** Report → **Ask about this run**.
- **Where it lives in the code:** `src/perfagent/analyzer/ask.py`; `frontend/src/components/AskAboutRun.tsx`.

### 96. Find the bottleneck · Not built
- **What it is:** Combine results with server metrics and traces to point at the slow service or database query.
- **Why we have it:** "It's slow" is only useful when you also know *where*.
- **How to find it:** Not built. The closest today is the **Service metrics** table in the report (when Prometheus is set up) and failures grouped by request.
- **Where it lives in the code:** Pieces in `src/perfagent/analyzer/diagnostics.py`, `src/perfagent/observability/correlation.py`.

### 97. Fix it in Verify · Works (tested by computer)
- **What it is:** When a request fails in Verify, a **Fix it:** note tells you the likely cause and where to change it.
- **Why we have it:** Error codes alone don't help beginners.
- **How to find it:** Verify → a failed row → **Fix it:**.
- **Where it lives in the code:** `suggest_fixes` in `src/perfagent/verify_help.py`.

### 98. Pass rules from history · Works (tested by computer)
- **What it is:** Suggests pass-rule numbers based on earlier runs.
- **Why we have it:** Guessing "p95 under how many ms?" is hard; history gives a fair number.
- **How to find it:** Review → Pass rules → **Suggest from earlier runs**.
- **Where it lives in the code:** `src/perfagent/analyzer/rule_history.py`.

### 99. Notifications · Partly
- **What it is:** Messages when a run ends or a release is blocked.
- **Why we have it:** So nobody has to sit watching the screen.
- **How to find it:** In-app alerts appear in **Activity**.
- **Where it lives in the code:** `notify_regression` in `src/perfagent/api/schedules.py`.
- **What's missing:** Slack, Teams and email.

### 100. Jira and Azure Boards · Not built
- **What it is:** Open a ticket from a failed requirement with the evidence attached.
- **Why we have it:** Problems get fixed when they're in the team's ticket list.
- **How to find it:** Integrations shows a "Planned" card.
- **Where it lives in the code:** Nothing yet.

### 101. Scheduled tests · Partly
- **What it is:** Run a test every N hours automatically.
- **Why we have it:** It catches slowdowns between releases.
- **How to find it:** Verify → **Where should k6 run?** → **Scheduled regression tests**.
- **Where it lives in the code:** `src/perfagent/api/schedules.py`; `frontend/src/components/PipelineAutomation.tsx`.
- **What's missing:** It works for tests saved to GitHub. Nightly or pre-release runs started by PerfAgent itself, without GitHub, aren't built.

### 102. PDF executive summary · Works (tested by computer)
- **What it is:** The client report as a PDF file, two A4 pages.
- **Why we have it:** Managers want one document per release.
- **How to find it:** Report → **Download** → **Client report (PDF)** (see 61).
- **Where it lives in the code:** `src/perfagent/analyzer/pdf.py`; `GET /api/runs/{id}/summary.pdf`.
- **What's missing:** In a hosted workspace the browser makes the PDF (Print or save as PDF). The full technical report has no PDF button.

### 103. Shared report links · Works (tested by computer)
- **What it is:** A read-only link to a run's client report, or to a release comparison for one environment, that a client opens without an account. It expires after 1 to 90 days and can be revoked.
- **Why we have it:** It's easier than emailing files, and you can take it back.
- **How to find it:** Report header → **Share with client**; Dashboard → Release timeline → **Share with client**; Project settings → **Client links**. Hosted workspaces only. See [the guide](share-with-client.md).
- **Where it lives in the code:** `src/perfagent/api/share_links.py` (routes and the public `/share/{token}` page), `src/perfagent/analyzer/release_comparison.py`; `frontend/src/components/ShareLinkDialog.tsx`, `ProjectShareLinks.tsx`.
- **What's missing:** No password or email-restricted links, and a link cannot be shown again after it is made. A local workspace sends the report as a file instead.

### 104. Environments screen · Designed
- **What it is:** Dev, staging and production per project, each with its own target, data and limits.
- **Why we have it:** The same test usually runs against several environments.
- **How to find it:** Today only **Environment presets** exist (Project settings), saved in your browser.
- **Where it lives in the code:** `frontend/src/components/ProjectPresets.tsx`; design in `docs/development/secret-store-plan.md`.

### 105. Test data manager · Works (tested by computer)
- **What it is:** All uploaded data files, which tests use them, and how many rows are left.
- **Why we have it:** Tests fail when data runs out, so you need to see it.
- **How to find it:** Tests → **Test data**.
- **Where it lives in the code:** `src/perfagent/api/test_data.py`; `frontend/src/components/ProjectTestData.tsx`.

### 106. Requirements library · Works (tested by computer)
- **What it is:** Reusable sets of pass rules ("checkout p95 < 800 ms") that you can add to any test.
- **Why we have it:** So the same promise is written once and used everywhere.
- **How to find it:** Project settings → **Pass-rule sets**; Review → add a set.
- **Where it lives in the code:** `src/perfagent/analyzer/rule_library.py`; `frontend/src/components/ruleLibraryModel.ts`.

### 107. Release timeline · Works (tested by computer)
- **What it is:** Every release's decision (Ready, Blocked or Needs evidence) and its trend, in one view. The decision covers the whole project: the worst result of its tests wins, and a test with a baseline that was not run for the release holds it at Needs evidence (shown as *Not run for this release*).
- **Why we have it:** It shows whether you are getting faster or slower over time.
- **How to find it:** Dashboard → **Release timeline**.
- **Where it lives in the code:** `src/perfagent/analyzer/release_timeline.py`; `frontend/src/components/ReleaseTimeline.tsx`.

### 108. Capacity planner · Works (tested by computer)
- **What it is:** "How many users can we take?", answered from past runs, plus a what-if calculator.
- **Why we have it:** To plan for big days (sales, launches).
- **How to find it:** Dashboard → **Capacity planner**.
- **Where it lives in the code:** `src/perfagent/analyzer/capacity_planner.py`; `frontend/src/components/CapacityPlanner.tsx`, `capacityModel.ts`.

### 109. Notifications and API keys screen · Not built
- **What it is:** One settings screen for notifications and CI tokens.
- **Why we have it:** So you can manage keys without editing files.
- **How to find it:** Not built. Admin asks for the admin token, and Integrations covers CI.
- **Where it lives in the code:** Nothing yet.

### 110. Search (Cmd+K) · Works (tested by computer)
- **What it is:** Press Cmd+K (Ctrl+K on Windows) to jump to any screen, project, test or run.
- **Why we have it:** It's faster than clicking through menus.
- **How to find it:** Header → **Search**, or the keyboard shortcut.
- **Where it lives in the code:** `frontend/src/components/CommandPalette.tsx`.

### 111. First-run checklist on Home · Works (tested by computer)
- **What it is:** A **Get to your first report** checklist (look at the sample, create a project, describe a test, verify and run) with progress.
- **Why we have it:** It guides a brand-new user to their first result.
- **How to find it:** Home (it hides once you are done, and in the demo).
- **Where it lives in the code:** `frontend/src/components/HomeFirstRun.tsx`, `homeFirstRunModel.ts`.

---

## 14. Where the code lives: a map

```mermaid
flowchart TB
  subgraph FE["frontend/src (what you see)"]
    pages["pages/ - one file per screen"]
    comps["components/ - parts of screens<br/>(review/ = the Review editor)"]
    ws["workspace/ - the test workspace logic<br/>(controller.js, reviewModel.ts)"]
    design["design/, styles/ - colours and layout"]
    demo["demo/ - the browser-only demo"]
  end
  subgraph BE["src/perfagent (the engine)"]
    api["api/ - every web address the screens call"]
    contracts["contracts/ - the shape of a plan (load_model.py)"]
    describe["describe/, explorer.py, importers/ - reading your inputs"]
    planner["planner/ - drafting and reviewing plans"]
    guard["guardrails/ - hiding secrets"]
    gen["generator/ - writing k6 (and other) scripts"]
    runner["runner/, preflight.py - Verify and Run"]
    stats["stats/ - counting results live"]
    analyzer["analyzer/ - judging and the report"]
    db["db/ - saving everything"]
    evalx["evaluation/ - scoring the AI"]
    practice["practice_api/ - the practice shop (8010) and gRPC (8011)"]
  end
  pages --> api
  ws --> api
  api --> planner --> gen --> runner --> stats --> analyzer
  api --> db
```

| If you want to change… | Look in… |
| --- | --- |
| A screen | `frontend/src/pages/` |
| The Review editor | `frontend/src/components/review/` |
| What a plan can hold | `src/perfagent/contracts/load_model.py` |
| How the AI drafts | `src/perfagent/planner/planner.py`, `prompts.py` |
| The k6 script that gets written | `src/perfagent/generator/k6_renderer.py` and `templates/` |
| Verify | `src/perfagent/runner/validator.py`, `src/perfagent/preflight.py`, `src/perfagent/verify_help.py` |
| Pass or fail | `src/perfagent/analyzer/verdict.py` |
| The report | `src/perfagent/analyzer/report.py` and `frontend/src/workspace/controller.js` |
| Tests | `tests/` (Python) and `frontend/src/**/*.test.ts` |
| Built screens shipped by the backend | `src/perfagent/web/spa` (rebuild with `npm --prefix frontend run build`) |

---

## 15. Tracker corrections found while writing this guide

While checking each feature against the code, these tracker rows turned out to be out of date. The labels in this guide follow the code. The Excel tracker (Features sheet) was corrected on 10 December 2026.

| # | Feature | Tracker says | Code shows |
| --- | --- | --- | --- |
| 81 | Browser tests and page speed | Not built | Page speed built (see 116); browser journeys still planned → **Partly** |
| 82 | Read JMeter, Gatling and Locust results | in the Planned group | Built, automated tests → **Works (tested by computer)** |
| 87 | More protocols | Partly | WebSocket and gRPC built; Kafka not → still **Partly**, note updated |
| 89 | AI evaluation set (50+) | Not built | 28 hand-written cases exist → **Partly** |
| 91, 92, 94, 95, 97, 98 | AI quality, Ask, Fix it, rules from history | automated only | Also visible in the app; still waiting for a hand check |
| 99 | Notifications | Not built | In-app Activity alerts exist → **Partly** |
| 101 | Scheduled tests | Not built | Scheduling for GitHub-saved tests exists → **Partly** |
| 102 | PDF executive summary | Not built | One-page summary exists (save as PDF) → **Partly** |
| 77 | First-visit tour | "text updated 9 Dec 2026" | Describe stop still had the old text; fixed on 10 Dec 2026 |
| 68 | Integrations | Partly | Correct; note that the "Azure Boards and Jira" card is only a placeholder |
| 62 | CI release gate | Works (automated) | Now a step in the generated GitHub workflow (10 Dec 2026) |

---

*Last checked against the code on 10 December 2026 (develop at `ac83463`).*
