# QA runbook: run the full test pass again

> **Internal.** How to repeat the seven-area QA run of 22 December 2026, so each run can be compared with the last. The checks are listed in the [test case catalogue](../status/qa-2026-12-22/test-cases.md); open bugs are in the [bug tracker](../status/qa-2026-12-22/bugs.md); the scripts are in [`tests/qa/`](../../tests/qa/README.md).

A full pass takes about 90 minutes with seven agents (or people) working in parallel, one per area.

## 0. Safety rules (read first)

- **Never use the `.env` database.** The scratch server always gets its own `DATABASE_URL` in `/tmp/perfagent-qa`. Every script that writes asserts its database path first.
- **Never touch ports 5173 or 8080** or any server the owner started. QA uses port **8091**. `tests/qa/pw.cjs` refuses 5173 and 8080.
- **Load goes only to the practice shop** on `http://127.0.0.1:8010`. At most 5 users and 45 s per run. One-user checks against public sites only with the owner's say-so.
- **No paid AI** unless the owner opts in for this run. AI keys are blank on the scratch server; AI cases are marked Not tested.
- **No outside services** (GitHub, Azure, Jenkins, APM vendors) unless the owner gives a sandbox.
- **No commits, pushes or merges** by test agents. Reports go into the run's status folder; the lead commits.
- Stop everything you started when you finish (section 8).

## 1. Prerequisites

| Need | Check |
| --- | --- |
| Google Chrome | `"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --version` |
| k6 | `k6 version` (PerfAgent also downloads its own copy on first run) |
| Node 20+ | `node --version` |
| Python venv | `.venv/bin/python --version` from the repo root |
| Practice shop on 8010, **current code** | Restart it from the commit under test: stop the old one, then `uv run python -m perfagent.practice_api`. Check `curl -s http://127.0.0.1:8010/practice/stats` and that `POST /practice/bot` and `/shop/login` exist (the 22 Dec run had an old build without them). Ask the owner before restarting if they started it. |
| Commit under test | `git log -1 --oneline` on `develop`; write it at the top of every report. |

## 2. Start a scratch PerfAgent

From the repo root, in its own terminal:

```bash
mkdir -p /tmp/perfagent-qa
DATABASE_URL=sqlite:////tmp/perfagent-qa/qa.db OPENAI_API_KEY= ANTHROPIC_API_KEY= ADMIN_API_TOKEN=qa-admin-token-123456 \
  .venv/bin/python -m uvicorn perfagent.api.app:app --host 127.0.0.1 --port 8091
```

Check it: `curl -s http://127.0.0.1:8091/api/health` and open `http://127.0.0.1:8091/workspace`. The status bar should read *Workspace: Local* and *Data: SQLite, saved*.

Known gap: the chat checkpoint file `perfagent_chat.db` does not follow `DATABASE_URL` (case SEC-18). Until that is fixed, do not use Conversation mode with AI on the scratch server.

## 3. Install the browser helper outside the repo

```bash
mkdir -p /tmp/perfagent-qa/node && cd /tmp/perfagent-qa/node && npm init -y >/dev/null && npm install playwright-core
export QA_NODE_MODULES=/tmp/perfagent-qa/node/node_modules
export QA_BASE=http://127.0.0.1:8091
export QA_OUT=/tmp/perfagent-qa/out
```

playwright-core drives the installed Chrome; it downloads no browser. Scripts use `tests/qa/pw.cjs`: `launch(name, {width, colorScheme})` returns `page`, `consoleErrors` and `close`. Screenshots and profiles go to `$QA_OUT`. See [`tests/qa/README.md`](../../tests/qa/README.md) for every script and the ids each one needs (`QA_PROJECT`, `QA_PLAN` and so on).

Smoke check: `node -e "require('./tests/qa/pw.cjs').launch('check').then(async r=>{await r.page.goto(r.BASE+'/workspace');console.log(await r.page.title());await r.close()})"`.

## 4. Seed the shared data

One person (the lead) does this before the area agents start:

1. Open Home and add the **Sample shop** (gives `QA_SAMPLE_PROJECT`, plan and run ids for areas D and F).
2. Each area creates its own project named `QA-<letter> …` (for example `QA-C Verify`), so agents do not trip over each other's data.

## 5. The seven areas

Run them in parallel. Each agent gets the brief below: the common part, then its area part.

### Common brief (give to every agent)

> You are QA agent **<letter>** for PerfAgent, testing commit `<hash>` on a scratch server.
>
> **Environment rules.** The app under test is `http://127.0.0.1:8091` (local mode, throw-away SQLite at `/tmp/perfagent-qa/qa.db`, AI keys blank). Load only to the practice shop at `http://127.0.0.1:8010`, at most 5 users and 45 s per run. Never touch ports 5173 or 8080, the `.env` database, or servers you did not start. Do not start other servers, contact outside services, use paid AI, install packages into the repo, or commit. Other agents share 8091 and 8010: name everything you create `QA-<letter> …` and never delete other agents' data. Use `tests/qa/pw.cjs` with `QA_NODE_MODULES`, `QA_BASE` and `QA_OUT` set (runbook section 3). Stop every Chrome you start (`pkill -f profile-<your name>`).
>
> **Read first.** `docs/status/qa-2026-12-22/test-cases.md` (your areas' cases and the last results), `docs/status/qa-2026-12-22/bugs.md` (open bugs to retest), `tests/qa/README.md`, `docs/guides/every-feature-explained.md` (your features), `docs/getting-started/testing-guide.md`, `docs/development/ui-rules.md`.
>
> **What to test.** Every case in your catalogue areas, in order, P1 first. Use the listed script where there is one, then look at the evidence yourself. Then explore around each feature for things the catalogue misses; add those as new cases at the end of the area (next free ID) in your report.
>
> **Report.** Write `docs/status/qa-<date>/<letter>-<area>.md` in the template of runbook section 6. Fill the **Next run** value for each of your cases in a results list (ID → Pass/Fail/Partial/Not tested + bug ID). Plain, short sentences. No secrets in the report.

### Area briefs

| Area | Catalogue areas | Focus | Main scripts |
| --- | --- | --- | --- |
| **A. Shell, Home, Projects** | PUB, SHL, HOM, PRJ, A11Y, RSP | Every page in light and dark at 1440/1024/768/390; keyboard-only sweep; contrast; project create/edit/delete; settings and branding. | `tests/qa/area-a/*` |
| **B. Describe and Review** | DSC, REV | Use Describe as a new user would: notes, Copy as cURL from DevTools, Postman, HAR, OpenAPI, Manual, Conversation. Every Review section. Note where a new user gets stuck. Secrets: names, never values. | `tests/qa/area-b/*` with `fixtures/` |
| **C. Verify, Run, Report** | VER, RUN, RPT, REL, CMP (CMP-06) | Build 5 tests from Quick start (products, failing search, login rows, bad target, browser journey); 10–15 small runs; cross-check counts with `/practice/stats`; every download; baseline → Ready → Blocked; bot-protection banner on the restarted shop. | `tests/qa/area-c/*` |
| **D. Dashboard and tool screens** | DSH, RNS, LIB, ACT, CMP, MET, INT, IMP (UI), ADM | Every screen, light and dark, with empty and full data; import k6/JMeter/Gatling/Locust results from `area-d/data/`; publisher tokens; admin token. No outside services. | `tests/qa/area-d/*` |
| **E. Security, API, hosted, share links** | SEC, ORG, SHR, PUB-07/08 | Headers, origin checks, XSS seeding, script injection, path tricks, SSRF, secret sentinels, fuzz of every route, roles and invitations, share links. Hosted mode only through the in-process harness. Run `fuzz.py` last (it resets org limits). | `tests/qa/area-e/*` |
| **F. Speed and reliability** | PRF, RUN-06/08/09 | Route timings (normal, CPU 4×, Slow 4G), bundle sizes, compression, API at 1 and 10 clients, query counts from `Server-Timing`, idle polling and memory, large data, double clicks, accuracy against k6's raw summary. | `tests/qa/area-f/*` |
| **G. Exports, imports, CI** | EXP, GIT, IMP | Build plans through the API; generate every tool; `k6 inspect` and short runs on 8010; framework zips (YAML, `py_compile -I`, `bash -n`, leak scan, `run-tests.sh` on the shop); Git push to a local bare repo; endpoint and result imports. | `tests/qa/area-g/*` (in order: `build.py`, `export.py`, `imports.py`, `results.py`, then the rest) |

## 6. Report template (every area uses it)

```markdown
# QA area <letter>: <name>

App: http://127.0.0.1:8091 at commit <hash>. Date. Data created: <projects, plans>. Load sent: <runs, users, seconds>.

## 1. Summary
- Checks run, passed, failed. Bugs by severity (Critical / High / Medium / Low / Info).
- Two or three lines on what works and what does not.

## 2. Results by case
| ID | Result | Bug | Notes |        <- one row per catalogue case in your areas, plus new cases
| --- | --- | --- | --- |

## 3. Bugs
### <letter>-<n> (Severity): <title>
- **Steps:** numbered, concrete, on the practice shop.
- **Expected:**
- **Actual:**
- **Evidence:** screenshot names in $QA_OUT, script name, response excerpt.
- **Suspected cause:** file:line, if found.
- **Retest case:** catalogue ID.

## 4. UX, visual and copy issues (not bugs)
U-1, U-2 … one line each, with a screenshot name.

## 5. Not tested, and why
```

Severity: **Critical** = data loss, a secret leaked to someone else, or a security hole; **High** = a main feature fails or a rule is broken for normal use; **Medium** = wrong result or real friction with a workaround; **Low** = cosmetic, wording or rare; **Info** = worth knowing, no harm found.

Bug IDs continue per run: use `<letter>-<n>` in a new folder, and when a bug is a repeat of an open one, use the old ID (for example `B-1 (still open)`).

## 7. Collect, compare and decide

1. Make `docs/status/qa-<date>/` and put the seven reports there, plus a short `README.md` (verdict, numbers, bug list, fix order), as in [the 22 December run](../status/qa-2026-12-22/README.md).
2. In [test-cases.md](../status/qa-2026-12-22/test-cases.md), fill the **Next run** column from the area reports. Then rename that column to the run's date and add a new empty **Next run** column, so results sit side by side. Recount the summary table at the top.
3. In [bugs.md](../status/qa-2026-12-22/bugs.md), set each bug's status (Open, Fixed, Reopened, Closed) and add new bugs at the end.
4. **Compare runs:** for each case, a Pass → Fail is a regression (raise it first); Fail → Pass closes the bug if its retest cases all pass; Not tested → anything shows coverage gained.
5. **Release gate for 0.6.0:** every P1 case Pass and no open High bug.

## 8. Clean up

```bash
# stop the scratch server (Ctrl+C in its terminal, or):
lsof -ti tcp:8091 | xargs -r kill
# stop headless Chrome started by the scripts (only QA profiles):
pkill -f '/tmp/perfagent-qa/out/profiles' || true
# turn the practice shop's bot mode off if a test turned it on:
curl -s -X POST http://127.0.0.1:8010/practice/bot -H 'Content-Type: application/json' -d '{"mode":"off"}'
# delete the scratch folder (DB, screenshots, profiles, node_modules):
rm -rf /tmp/perfagent-qa
```

Leave ports 5173, 8080 and 8010 running as the owner had them. Copy any screenshot you want to keep into the run's status folder before deleting `/tmp/perfagent-qa`.
