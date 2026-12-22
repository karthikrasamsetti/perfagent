# QA scripts

Hand-run scripts from the 22 December 2026 QA run, kept so the next full test pass can repeat the same checks. They are **not** part of pytest or CI (`conftest.py` stops collection; ruff skips this folder). Each script prints evidence (page text, API replies, console errors, timings) and saves screenshots; the tester still decides Pass or Fail against the [test case catalogue](../../docs/status/qa-2026-12-22/test-cases.md). Full procedure: [QA runbook](../../docs/development/qa-runbook.md).

## Setup

```bash
# scratch PerfAgent on 8091 with a throw-away DB: see the runbook, section 2
mkdir -p /tmp/perfagent-qa/node && (cd /tmp/perfagent-qa/node && npm init -y >/dev/null && npm install playwright-core)
export QA_NODE_MODULES=/tmp/perfagent-qa/node/node_modules
export QA_BASE=http://127.0.0.1:8091      # default; 5173 and 8080 are refused
export QA_OUT=/tmp/perfagent-qa/out       # screenshots, profiles, generated files
export QA_CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"   # default
```

Run browser scripts from the repo root: `node tests/qa/area-a/public.cjs`. Run Python scripts with the repo venv: `.venv/bin/python tests/qa/area-g/build.py`.

### Ids from your run

Many scripts need ids from the data you created. They stop with "Set QA_… first" when one is missing.

| Variable | What |
| --- | --- |
| `QA_PROJECT` | The area's own project (for example `QA-A Shop`, `QA-B Shop`, `QA-D Results`, `QA-G Exports`) |
| `QA_PLAN` | A test (plan) id in that project: B, the Quick start plan that went through Try; D and F, an approved test |
| `QA_PLAN_MANUAL` | B: the approved Manual-form plan |
| `QA_PLAN_NOTRY` | B: a Quick start plan made without Try (for the preview check) |
| `QA_BIG_PLAN` | F: a 50-request plan |
| `QA_SAMPLE_PROJECT`, `QA_SAMPLE_PLAN`, `QA_SAMPLE_RUN` | The Sample shop project, its test and one run |

Area C scripts take ids as arguments instead: `node tests/qa/area-c/s10.cjs <project> <test>`.

Two scripts in area D still have run ids from 22 December in their compare URLs (`cmp.cjs`, `cmp2.cjs`): replace them with two of your runs before use.

## Shared files

| File | What |
| --- | --- |
| `pw.cjs` | Launches headless Chrome with playwright-core; `launch(name, {width, height, colorScheme})` returns `page`, `consoleErrors`, `close`. Exports `BASE`, `OUT`, `need(name)`. |
| `conftest.py` | Keeps pytest out of this folder. |

## Area A: shell, public pages, Home, projects, accessibility, responsive

| Script | Checks | Cases |
| --- | --- | --- |
| `lib.cjs` | Helpers: a11y probe (labels, names, alt, duplicate ids, horizontal scroll), failed-request tracker | |
| `public.cjs` | `/`, `/sign-in`, `/sign-up`, `/demo`, 404 pages at 1440 and 390, light and dark | PUB-01, 03, 05, 06, RSP-05 |
| `tour.cjs` | Demo tour steps 1–8 | PUB-04 |
| `shell1.cjs` | Sidebar links, active state, collapse, tools toggle | SHL-01–03 |
| `header.cjs` | Search, bell, status bar, a11y probe | SHL-06, 10, 17, HOM-07, A11Y-06 |
| `esc.cjs` | Esc and focus return on every dialog | SHL-07–09, A11Y-04 |
| `acct.cjs` | Account menu, appearance, usage and limits | SHL-14–16, A11Y-05 |
| `picker.cjs` | Project picker and the stray dot | SHL-04, 05 |
| `kbd.cjs` | Skip link, Tab order, focus rings, logo upload focus (`QA_PROJECT`) | A11Y-01–03 |
| `contrast.cjs` | Text-contrast sweep, light and dark (`QA_PROJECT`) | PUB-02, A11Y-07, 08 |
| `resp.cjs` | 1440/1024/768/390 overflow and clipping (`QA_PROJECT`) | RSP-01, 03, 04 |
| `drawer.cjs` | Mobile drawer at 390 | A11Y-09 |
| `proj1.cjs`, `proj2.cjs` | Create validation, create, edit | PRJ-01–04, A11Y-10 |
| `del.cjs` | Delete project confirm, cancel, delete | PRJ-05 |
| `settings1.cjs`, `settings2.cjs` | Bot bypass, push access, client links, regions (`QA_PROJECT`) | PRJ-06–08, 14 |
| `brand.cjs` | Logo and accent checks, preview, save, remove; uses `files/` (`QA_PROJECT`) | PRJ-11–13 |
| `sample.cjs` | Sample offer and Add the sample project | HOM-03–05 |

## Area B: Describe and Review

All use `lib.cjs` (`QA_PROJECT`, and `QA_PLAN` / `QA_PLAN_MANUAL` for Review scripts) and `fixtures/` (shop OpenAPI, Postman, HAR, cURL samples, CSVs).

| Script | Checks | Cases |
| --- | --- | --- |
| `s03.cjs` | Creates the `QA-B Shop` project | setup |
| `s05.cjs` | Quick start reads the sale notes | DSC-01–03 |
| `s06.cjs` | Account card, masking in `/api/data`, reload | DSC-04, 05 |
| `s07.cjs`, `s08.cjs` | Try them on my site | DSC-06 |
| `s09.cjs`, `s10.cjs` | Site-kind radios and duplicate ids | DSC-07, A11Y-11 |
| `s12.cjs` | Review full plan, bypass header, hidden names, allow-list | REV-01, 22, 23, 27 |
| `s13.cjs` | Must fix, TOTP account rules, Approve | REV-05, 25, 39 |
| `s14.cjs`, `s15.cjs` | Client credentials secret in the draft API; save/restore draft | REV-24, 36, 40 |
| `s16.cjs <fixture>` | Drop a file: `shop.har`, `shop.postman.json`, `shop-openapi.json` | DSC-11–13, 25 |
| `s17.cjs` | cURL with query, cURL with JSON password, plain URL | DSC-15–17 |
| `s18.cjs` | cURL with Authorization (browser Copy as cURL) | DSC-14 |
| `s19.cjs` | Conversation with AI off | DSC-22 |
| `s20.cjs` | Manual form to Approve; HTML in names | DSC-20, 21 |
| `s21.cjs` | Step editing, Must fix, think time | REV-02, 04 |
| `s22.cjs` | Make rows, sample, download, row modes | REV-19, 20 |
| `s23.cjs` | Load shapes, pass rules | REV-09, 14 |
| `s24.cjs` | Invalid load values | REV-10 |
| `s25.cjs` | Leaving Review without saving | REV-38 |
| `s28.cjs`, `s30.cjs` | Browser journeys; browser sign-in steps | REV-05, 26, 29 |
| `s29.cjs` | Save draft with an invalid field | REV-37 |
| `s31.cjs` | AI helpers with AI off, requirements | REV-15, 32–34 |
| `s32.cjs` | Empty, garbage, unicode, long, HTML input | DSC-18–20 |
| `s33.cjs` | Left out → Add; HTML in test name | DSC-09, 20 |
| `s34.cjs` | CSV upload masking and the request preview (`QA_PLAN_NOTRY`) | REV-18, 21 |
| `s35.cjs` | Plan from sampled traffic | DSC-28 |
| `s36.cjs` | Try one request | DSC-08 |

## Area C: Verify, Run, Report (ids as arguments)

| Script | Checks | Cases |
| --- | --- | --- |
| `lib.cjs`, `startrun.cjs` | Runner with console/network capture; start a run with retries when slots are busy | |
| `s3.cjs` | Creates `QA-C Verify` | setup |
| `s4.cjs <p>`, `s5.cjs <p> <name> <input>`, `s18.cjs <p>` | Builds tests from Quick start (products, any input, login rows with `data/users8.csv`) | setup |
| `s6.cjs <p> <t> <users> <secs>` | Sets load in Review and approves | setup |
| `s7.cjs <p> <t>` | Check everything | VER-01–03 |
| `s8.cjs <p> <t>` | Smoke run from Verify | VER-13 |
| `s9.cjs <p> <t>` | Opens Verify 12 times (rate limit) | VER-05 |
| `s10.cjs`, `s12.cjs <p> <t> [label]` | Full run and the live view, reload, leave and return | RUN-01–05, 11, 13 |
| `s13.cjs <p> <run>` | Baseline with budgets | REL-01–04 |
| `s14.cjs <p> <run>` | Run again | RUN-14 |
| `s15.cjs <p> <t>` | Verify test, Ask AI with AI off | VER-07–09 |
| `s16.cjs <p> <t1> <t2> <run>` | Two runs at once, a third start | RUN-10 |
| `s17.cjs <p> <run> <tag>` | Every download, clipboard link, share dialog | RPT-09–16 |
| `s21.cjs <p> <t>` | Stop a run | RUN-07 |
| `s22.cjs <p> <t>` | Verify on a failing test | VER-08 |
| `s23.cjs <p> <t>` | Bot-protection banner (turns shop bot mode on, then off) | VER-14 |
| `s26.cjs <p> <t>` | Try in browser | VER-11 |
| `s28.cjs <p> <run> <tag>` | Full report text with every section open | RPT-01–08, 18 |
| `s29.cjs <p> <ready> <fail>` | Compare with previous run | CMP-06 |
| `s30.cjs` | Bell items | SHL-12 |
| `s31.cjs <p> <t>`, `s32.cjs <p> <t>` | Readiness rows shown and hidden | VER-04, 06 |

## Area D: dashboard and tool screens (`QA_PROJECT`, sample needs `QA_SAMPLE_PROJECT`)

| Script | Checks | Cases |
| --- | --- | --- |
| `library.cjs` | Test Library list, search, open | LIB-01–03 |
| `verify.cjs` | Opening a test logs a download event (`QA_PLAN`) | LIB-04, ACT-03 |
| `runs.cjs` | Runs list, filters, saved filters | RNS-01–06 |
| `cmp.cjs`, `cmp2.cjs` | Compare, swap, link (edit the run ids) | CMP-01–05 |
| `dash.cjs`, `dash2.cjs` | Dashboard cards, trend, timeline, filters, tabs | DSH-01–08, REL-05 |
| `live.cjs` | Runs in progress while a run is live | DSH-09 |
| `bell.cjs` | Bell count, filters, read state | SHL-11, 13 |
| `act.cjs` | Activity rows and AI tabs | ACT-01, 02 |
| `admin.cjs` | Admin token gate, overview, AI settings | ADM-01, 02, 04, 05 |
| `integ.cjs` | Integrations tiles, server-metrics validation, Azure error | INT-01–04, 12, MET-01–04 |
| `pub.cjs` | Publisher create, publish, revoke, audit | INT-05–08, ACT-04 |
| `mon.cjs` | Monitoring dashboard links | MET-06, 07 |
| `forms.cjs` | Pipeline demo | INT-09, 10 |
| `imp.cjs`, `big.cjs` | Import script; over-size script | IMP-01, 02, 08 |
| `shots.cjs name=path …` | Screenshots of any routes, light and dark | SHL-19, RSP-02, DSH-10, 11 |
| `data/` | k6, JMeter, Gatling, Locust result files and a k6 script to import | IMP |

## Area E: security, hosted mode, share links

Python scripts write their output and throw-away hosted DBs to `$QA_OUT/area-e`. Hosted scripts run in-process (FastAPI TestClient); they start no server.

| Script | Checks | Cases |
| --- | --- | --- |
| `harness.py` | Hosted-mode harness: throw-away DB, gateway headers, `new_org`, `join`, `seed_run` | |
| `roles.py` | Gateway, roles matrix, cross-org ids, invitations, export, deletion, AI routes for viewers | ORG-01–09, 12 |
| `f7.py` | Share links: create, list, expiry, public page, uniform 404, path tricks, sharing switch | SHR-01–08, 11, 12 |
| `rl.py` | Rate limits (invitations, AI, share opens) and token in logs | ORG-11, SHR-09, 10, SEC-16 |
| `secrets_h.py` | Sentinel secrets across every GET route | SEC-13 |
| `ssrf_h.py` | SSRF address variants in hosted mode | SEC-12 |
| `admin_local.py` | Admin header compare (non-ASCII) | ADM-03 |
| `fuzz.py` | Every route in `openapi.json` with bad input against `QA_BASE`; **run last** (it resets org limits) | SEC-14 |
| `inj.py` | Script injection into k6, JMeter, Gatling, Locust | EXP-16, 19 |
| `paths.py` | Data and script file names | SEC-09, 10 |
| `seed_xss.py`, `seed_xss2.py`, `xss_browser.cjs` | Seed XSS names through the API, then visit every page | SEC-07, 08, PRJ-16 |
| `docs_browser.cjs` | `/docs` and `/legacy` under the CSP | PUB-07, 08 |

## Area F: speed and reliability

| Script | Checks | Cases |
| --- | --- | --- |
| `routes.cjs [normal\|cpu4\|slow4g] [reps]` | Ready time, TTFB, LCP, long tasks, API calls per route (`QA_SAMPLE_PROJECT`, `QA_SAMPLE_PLAN`, `QA_SAMPLE_RUN`); writes `$QA_OUT/routes-<mode>.json` | PRF-02–04, 07 |
| `summarize.py <mode>` | Medians from `routes-<mode>.log` (save the routes output to that file first) | PRF-03 |
| `idle.cjs [path] [seconds]` | Idle polling, heap, DOM nodes, listeners | PRF-08, 15 |
| `api.js` | k6 script for the API at 1 and 10 clients: `k6 run -e QA_SAMPLE_PROJECT=… -e QA_SAMPLE_PLAN=… -e QA_SAMPLE_RUN=… tests/qa/area-f/api.js` | PRF-09, 12 |
| `upload_probe.py <csv>` | Upload timing and blocking of other requests | PRF-10, 13 |
| `accrun.py` | Runs a plan and compares report, k6 summary and `/practice/stats` | PRF-16–18 |
| `rel.cjs` | Double clicks, refresh mid-run, back/forward, big plan (`QA_PROJECT`, `QA_PLAN`, `QA_BIG_PLAN`) | RUN-06, 08, 09, PRF-14 |

## Area G: exports, imports, CI (`QA_PROJECT`)

Run in this order; later scripts read earlier outputs from `$QA_OUT/area-g`.

| Script | Checks | Cases |
| --- | --- | --- |
| `qa.py` | Shared API helper and output folders | |
| `build.py` | Builds 14 plans, generates every tool, writes scripts | EXP-01–15, 17 |
| `export.py` | Framework zips: tree, YAML, compile, leak scan | GIT-01, 02, 06–09, 14, 17 |
| `imports.py` | Endpoint imports, good and malformed | IMP-10, 11 |
| `results.py` | Result imports, ci-results, plan from result | IMP-05–07, 09, 13 |
| `k6imp.py` | Upload, validate, extract plan, export of a hand-written k6 script | IMP-01, 03, 04, GIT-10 |
| `envcol.py` | Made-rows env column in CI | GIT-04 |
| `signin2.py` | Sign-in export with a non-integer rate (workaround check for G-1) | GIT-03 |
| `regions.py` | Regions and machines export | GIT-18 |
| `gitpub.py <db copy> <bare repo>` | Git push, re-push, scan and import against a local bare repo (`git init --bare /tmp/perfagent-qa/bare.git`), through the publisher code. Pass a **copy** of `/tmp/perfagent-qa/qa.db`, never the `.env` DB. Needs `PYTHONPATH=src`. | GIT-11, 13, 15, 16 |
| `diffsig.py <db copy> <script id>` | Diff of the generated script against a re-render from the frozen snapshot (shows G-1). Same rules. | GIT-03 |
