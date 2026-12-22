# PerfAgent test case catalogue

> **Internal.** The fixed list of checks for every full QA run. First filled from the [22 December 2026 run](README.md). How to run it again: [QA runbook](../../development/qa-runbook.md). Bugs: [bug tracker](bugs.md). Scripts: [`tests/qa/`](../../../tests/qa/README.md).

## Summary

**385 cases** in 27 areas: **128 P1**, 147 P2, 110 P3.

22 December result: **212 Pass**, 100 Fail, 26 Partial, 47 Not tested. **26 P1 cases are not Pass** (DSC-12, DSC-13, DSC-14, DSC-27, REV-06, REV-10, REV-21, REV-24, REV-38, REV-40, VER-01, VER-04, VER-05, RPT-02, RPT-03, DSH-06, RNS-03, INT-04, EXP-12, EXP-15, GIT-03, GIT-04, GIT-05, GIT-10, ORG-06, PRF-01).

> **Release gate.** 0.6.0 needs **every P1 case Pass** and **no open High bug** in [bugs.md](bugs.md). A P1 case marked Not tested counts as not passed.

| Area | Code | P1 | P2 | P3 | Cases | Pass | Fail | Partial | Not tested |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1. [Public pages](#1-public-pages) | PUB | 0 | 5 | 4 | **9** | 4 | 4 | 0 | 1 |
| 2. [Shell](#2-shell) | SHL | 3 | 7 | 9 | **19** | 14 | 4 | 1 | 0 |
| 3. [Home](#3-home) | HOM | 0 | 5 | 3 | **8** | 3 | 1 | 1 | 3 |
| 4. [Projects and settings](#4-projects-and-settings) | PRJ | 3 | 9 | 4 | **16** | 12 | 1 | 2 | 1 |
| 5. [Describe](#5-describe) | DSC | 12 | 11 | 7 | **30** | 15 | 6 | 5 | 4 |
| 6. [Review sections](#6-review-sections) | REV | 17 | 11 | 13 | **41** | 14 | 10 | 6 | 11 |
| 7. [Verify](#7-verify) | VER | 6 | 5 | 4 | **15** | 5 | 5 | 2 | 3 |
| 8. [Run](#8-run) | RUN | 8 | 6 | 4 | **18** | 12 | 2 | 2 | 2 |
| 9. [Report and downloads](#9-report-and-downloads) | RPT | 8 | 5 | 8 | **21** | 10 | 7 | 1 | 3 |
| 10. [Release decision](#10-release-decision) | REL | 5 | 0 | 1 | **6** | 5 | 1 | 0 | 0 |
| 11. [Compare](#11-compare) | CMP | 1 | 3 | 2 | **6** | 5 | 1 | 0 | 0 |
| 12. [Dashboard](#12-dashboard) | DSH | 3 | 4 | 5 | **12** | 8 | 3 | 1 | 0 |
| 13. [Runs](#13-runs) | RNS | 3 | 3 | 0 | **6** | 5 | 1 | 0 | 0 |
| 14. [Test Library](#14-test-library) | LIB | 2 | 2 | 1 | **5** | 3 | 1 | 0 | 1 |
| 15. [Activity](#15-activity) | ACT | 0 | 3 | 3 | **6** | 2 | 3 | 0 | 1 |
| 16. [Server metrics and monitoring](#16-server-metrics-and-monitoring) | MET | 1 | 3 | 3 | **7** | 4 | 2 | 0 | 1 |
| 17. [Integrations and CI publishers](#17-integrations-and-ci-publishers) | INT | 3 | 6 | 4 | **13** | 8 | 3 | 1 | 1 |
| 18. [Import](#18-import) | IMP | 3 | 6 | 5 | **14** | 7 | 6 | 0 | 1 |
| 19. [Exports per tool](#19-exports-per-tool) | EXP | 8 | 8 | 3 | **19** | 11 | 6 | 0 | 2 |
| 20. [Git/CI framework](#20-gitci-framework) | GIT | 9 | 7 | 4 | **20** | 10 | 8 | 1 | 1 |
| 21. [Administration](#21-administration) | ADM | 2 | 1 | 3 | **6** | 4 | 2 | 0 | 0 |
| 22. [Organizations/hosted](#22-organizationshosted) | ORG | 5 | 7 | 1 | **13** | 8 | 3 | 0 | 2 |
| 23. [Share links](#23-share-links) | SHR | 6 | 5 | 2 | **13** | 10 | 2 | 0 | 1 |
| 24. [Security](#24-security) | SEC | 11 | 6 | 1 | **18** | 15 | 2 | 1 | 0 |
| 25. [Performance](#25-performance) | PRF | 4 | 8 | 8 | **20** | 9 | 9 | 0 | 2 |
| 26. [Accessibility](#26-accessibility) | A11Y | 3 | 9 | 4 | **16** | 7 | 5 | 0 | 4 |
| 27. [Responsive/themes](#27-responsivethemes) | RSP | 2 | 2 | 4 | **8** | 2 | 2 | 2 | 2 |
| **Total** | | **128** | **147** | **110** | **385** | **212** | **100** | **26** | **47** |

## How to read and use this file

- **Priority.** P1 must pass for a release. P2 should pass; a P2 failure needs a bug and an owner decision. P3 is polish.
- **Type.** functional, UI, accessibility, security, performance, accuracy or reliability.
- **IDs are stable.** Never renumber. Add new cases at the end of an area with the next number. Retire a case by striking its title and writing "Retired" in Notes.
- **Each area has two tables.** The case table says what to do. The results table records each run: fill **Next run** with Pass, Fail, Partial or Not tested, and the bug ID for anything that is not Pass. Before the run after that, rename "Next run" to that run's date and add a new empty "Next run" column, so the history stays side by side.
- **Automate.** A script under [`tests/qa/`](../../../tests/qa/README.md) that checks the case, or "Manual". Scripts print evidence; the tester still judges Pass or Fail.

### Preconditions used below

| Code | Meaning |
| --- | --- |
| **S** | Scratch PerfAgent on `http://127.0.0.1:8091` with a throw-away SQLite DB and blank AI keys ([runbook](../../development/qa-runbook.md#2-start-a-scratch-perfagent)). Practice shop on `http://127.0.0.1:8010`, restarted with the current code. |
| **P** | S, plus a project **QA Shop** with target `http://127.0.0.1:8010` (PRJ-01). |
| **T** | P, plus an approved test **QA products**: `GET /products`, `GET /products/3`, 2 users for 20 s, rules "No errors" and "p95 < 800 ms". |
| **R** | T, plus one finished full run of QA products. |
| **B** | R, plus that run approved as baseline with a budget "p95 may rise up to 10%". |
| **H** | Hosted mode through the in-process harness `tests/qa/area-e/harness.py` (throw-away DB in `$QA_OUT`). |
| **AI** | The owner has opted in to paid AI for this run. Otherwise mark Not tested. |
| **X** | Needs an outside service (GitHub, Azure, Jenkins, an APM vendor, a public site). Mark Not tested unless the owner gives a sandbox. |
| `REV-01` etc. | Do that case first. |

Load goes only to the practice shop. Keep runs to 5 users or fewer and 45 s or less.

## Contents

1. [Public pages](#1-public-pages) (PUB, 9)
2. [Shell](#2-shell) (SHL, 19)
3. [Home](#3-home) (HOM, 8)
4. [Projects and settings](#4-projects-and-settings) (PRJ, 16)
5. [Describe](#5-describe) (DSC, 30)
6. [Review sections](#6-review-sections) (REV, 41)
7. [Verify](#7-verify) (VER, 15)
8. [Run](#8-run) (RUN, 18)
9. [Report and downloads](#9-report-and-downloads) (RPT, 21)
10. [Release decision](#10-release-decision) (REL, 6)
11. [Compare](#11-compare) (CMP, 6)
12. [Dashboard](#12-dashboard) (DSH, 12)
13. [Runs](#13-runs) (RNS, 6)
14. [Test Library](#14-test-library) (LIB, 5)
15. [Activity](#15-activity) (ACT, 6)
16. [Server metrics and monitoring](#16-server-metrics-and-monitoring) (MET, 7)
17. [Integrations and CI publishers](#17-integrations-and-ci-publishers) (INT, 13)
18. [Import](#18-import) (IMP, 14)
19. [Exports per tool](#19-exports-per-tool) (EXP, 19)
20. [Git/CI framework](#20-gitci-framework) (GIT, 20)
21. [Administration](#21-administration) (ADM, 6)
22. [Organizations/hosted](#22-organizationshosted) (ORG, 13)
23. [Share links](#23-share-links) (SHR, 13)
24. [Security](#24-security) (SEC, 18)
25. [Performance](#25-performance) (PRF, 20)
26. [Accessibility](#26-accessibility) (A11Y, 16)
27. [Responsive/themes](#27-responsivethemes) (RSP, 8)

## 1. Public pages

Landing, sign-in, sign-up, demo, not-found and the API docs page.

| ID | Title | Pri | Type | Pre | Steps | Expected | Automate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| PUB-01 | Landing page renders | P2 | UI | S | 1) Open `/` at 1440 and 390 px, light and dark. | Headings show, no console errors, no horizontal scroll. | `tests/qa/area-a/public.cjs` |
| PUB-02 | Landing main button contrast | P2 | accessibility | S | 1) Open `/` and `/sign-in`. 2) Measure **Try the demo** / **Continue to workspace** text contrast. | White text on the button is at least 4.5:1 and uses `--pa-action`. | `tests/qa/area-a/contrast.cjs` |
| PUB-03 | Sign-in and sign-up render | P2 | UI | S | 1) Open `/sign-in` and `/sign-up` at both widths. | Fields labelled, no console errors. | `tests/qa/area-a/public.cjs` |
| PUB-04 | Guided demo tour | P2 | functional | S | 1) Open `/demo`. 2) Step through the tour 1 to 8. 3) Done. | Every step shows; Done returns to `/demo`; no errors. | `tests/qa/area-a/tour.cjs` |
| PUB-05 | Not-found page content | P2 | functional | S | 1) Open `/nope-404` and `/projects/doesnotexist`. | "Page unavailable" with **Go to projects**. | `tests/qa/area-a/public.cjs` |
| PUB-06 | Not-found tab title | P3 | UI | S | 1) Open `/nope-404`. 2) Read the browser tab title. | Title names the error, not "Projects". | `tests/qa/area-a/public.cjs` |
| PUB-07 | API docs page `/docs` | P3 | functional | S | 1) Open `/docs` in Chrome. | Swagger UI loads (no CSP blocks), or the route is off. | `tests/qa/area-e/docs_browser.cjs` |
| PUB-08 | Legacy page fonts | P3 | UI | S | 1) Open `/legacy`. 2) Check the console for CSP errors. | No blocked font or script. | `tests/qa/area-e/docs_browser.cjs` |
| PUB-09 | Guided three-step test `/guided` | P3 | functional | S | 1) Open `/guided`. 2) Enter `http://127.0.0.1:8010` and follow the three steps. | A plan and a smoke result with no errors. | Manual |

**Results: Public pages**

| ID | Title | Priority | 22 Dec result | Bug | Next run | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| PUB-01 | Landing page renders | P2 | Pass |  |  |  |
| PUB-02 | Landing main button contrast | P2 | **Fail** | A-2 |  |  |
| PUB-03 | Sign-in and sign-up render | P2 | Pass |  |  | Copy says local mode needs an invitation and MFA (U-1) |
| PUB-04 | Guided demo tour | P2 | Pass |  |  |  |
| PUB-05 | Not-found page content | P2 | Pass |  |  | Shell hidden; second button goes to `/legacy` (U-8) |
| PUB-06 | Not-found tab title | P3 | **Fail** | A-7 |  |  |
| PUB-07 | API docs page `/docs` | P3 | **Fail** | E-5 |  |  |
| PUB-08 | Legacy page fonts | P3 | **Fail** | E-5 |  |  |
| PUB-09 | Guided three-step test `/guided` | P3 | Not tested |  |  |  |

## 2. Shell

Sidebar, header, search, shortcuts, bell, account menu and status bar.

| ID | Title | Pri | Type | Pre | Steps | Expected | Automate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SHL-01 | Sidebar links and active state | P1 | functional | P | 1) Click each of the 11 sidebar items. | Each opens its route and is marked active. | `tests/qa/area-a/shell1.cjs` |
| SHL-02 | Sidebar collapse | P2 | UI | S | 1) Collapse the sidebar. 2) Reload. | 68 px, label becomes "Expand sidebar", kept after reload. | `tests/qa/area-a/shell1.cjs` |
| SHL-03 | Tools group toggle | P3 | accessibility | S | 1) Toggle the Tools group twice. | `aria-expanded` and `hidden` stay in step. | `tests/qa/area-a/shell1.cjs` |
| SHL-04 | Project picker | P1 | functional | P | 1) Open the picker. 2) Choose QA Shop. | Projects listed with escaped names; choosing one opens its Tests. | `tests/qa/area-a/picker.cjs` |
| SHL-05 | No stray dot under the picker | P3 | UI | S | 1) Open any page with no project chosen. | No lone bullet under the picker. | `tests/qa/area-a/picker.cjs` |
| SHL-06 | Search (Cmd+K) | P2 | functional | P | 1) Cmd+K. 2) Type `qa`, then `zzz`. 3) Enter on a result. | Projects, screens and tests found; a no-results message; Enter navigates. | `tests/qa/area-a/header.cjs` |
| SHL-07 | Esc closes search after typing | P3 | functional | S | 1) Cmd+K. 2) Type `proj`. 3) Press Esc once. | The dialog closes and focus returns to Search. | `tests/qa/area-a/esc.cjs` |
| SHL-08 | Shortcuts sheet `?` | P3 | functional | S | 1) Press `?`. 2) Esc. | Sheet opens, closes, focus returns to the h1. | `tests/qa/area-a/esc.cjs` |
| SHL-09 | Help and tour intro | P3 | functional | S | 1) Open Help. 2) Esc. | Opens, closes, focus returns to Help. | `tests/qa/area-a/esc.cjs` |
| SHL-10 | Bell opens and closes | P2 | accessibility | S | 1) Click the bell. 2) Esc. | `aria-expanded` toggles; focus returns. | `tests/qa/area-a/header.cjs` |
| SHL-11 | Bell count, filters, mark read | P2 | functional | R | 1) Open the bell. 2) Use the filters. 3) Open one item. 4) Mark all read. | Count drops by one, then to zero. | `tests/qa/area-d/bell.cjs` |
| SHL-12 | Bell number format | P3 | UI | Run against `http://127.0.0.1:9` (all requests fail) | 1) Open the bell after the run. | "100% errors", never "1e+02%". | `tests/qa/area-c/s30.cjs` |
| SHL-13 | Bell agrees with a Blocked release | P2 | functional | B, candidate run breaches the budget | 1) Open the bell after the candidate run. | A release warning, not a green "passed". | `tests/qa/area-d/bell.cjs` |
| SHL-14 | Theme toggle kept | P2 | UI | S | 1) Switch to dark. 2) Reload. | Dark kept (`perfagent:theme`). | `tests/qa/area-a/acct.cjs` |
| SHL-15 | Account menu Appearance | P3 | functional | S | 1) Account chip. 2) Choose System, Light, Dark. 3) Esc. | Each applies; System clears the stored choice; focus returns. | `tests/qa/area-a/acct.cjs` |
| SHL-16 | Usage and limits dialog | P3 | functional | S | 1) Account chip. 2) Usage and limits. | Usage and limits shown. | `tests/qa/area-a/acct.cjs` |
| SHL-17 | Status bar | P2 | functional | S | 1) Read the status bar on Home. | Workspace: Local, Load engine: k6 ready, Data: SQLite, saved. | `tests/qa/area-a/header.cjs` |
| SHL-18 | Status bar with two runs | P3 | UI | T, two tests running | 1) Start two runs. 2) Read the status bar. | Both runs hinted; user count matches the live view. | Manual |
| SHL-19 | No console errors on any page | P1 | reliability | R | 1) Visit every sidebar page in both themes. | No console errors; only intended 4xx. | `tests/qa/area-d/shots.cjs` |

**Results: Shell**

| ID | Title | Priority | 22 Dec result | Bug | Next run | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| SHL-01 | Sidebar links and active state | P1 | Pass |  |  | Import script opens a page titled Create test (U-9) |
| SHL-02 | Sidebar collapse | P2 | Pass |  |  | No tooltips when collapsed (U-6) |
| SHL-03 | Tools group toggle | P3 | Pass |  |  |  |
| SHL-04 | Project picker | P1 | Pass |  |  |  |
| SHL-05 | No stray dot under the picker | P3 | **Fail** | A-4 |  |  |
| SHL-06 | Search (Cmd+K) | P2 | Pass |  |  | No Project settings entry (U-5) |
| SHL-07 | Esc closes search after typing | P3 | **Fail** | A-3 |  |  |
| SHL-08 | Shortcuts sheet `?` | P3 | Pass |  |  |  |
| SHL-09 | Help and tour intro | P3 | Pass |  |  | Heading focus ring looks like a field (U-12) |
| SHL-10 | Bell opens and closes | P2 | Pass |  |  |  |
| SHL-11 | Bell count, filters, mark read | P2 | Pass |  |  |  |
| SHL-12 | Bell number format | P3 | **Fail** | C-6 |  |  |
| SHL-13 | Bell agrees with a Blocked release | P2 | **Fail** | D-6 |  |  |
| SHL-14 | Theme toggle kept | P2 | Pass |  |  |  |
| SHL-15 | Account menu Appearance | P3 | Pass |  |  |  |
| SHL-16 | Usage and limits dialog | P3 | Pass |  |  |  |
| SHL-17 | Status bar | P2 | Pass |  |  | Wraps at 1024 (U-10) |
| SHL-18 | Status bar with two runs | P3 | **Partial** |  |  | Only the newest run; showed 0 users while live showed 3 (C UX-7) |
| SHL-19 | No console errors on any page | P1 | Pass |  |  |  |

## 3. Home

First-run checklist, sample project offer and the work queue.

| ID | Title | Pri | Type | Pre | Steps | Expected | Automate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| HOM-01 | First-run checklist | P2 | functional | S (fresh DB) | 1) Open Home on a fresh DB. | Progress shows (for example 3 of 4) with links. | Manual |
| HOM-02 | Hide the checklist | P3 | functional | S (fresh DB) | 1) Select Hide. 2) Reload. | Checklist stays hidden. | Manual |
| HOM-03 | Sample offer on an empty workspace | P2 | functional | S (fresh DB) | 1) Open Home with no projects. | "Add the sample project" offered. | `tests/qa/area-a/sample.cjs` |
| HOM-04 | Add sample opens its report | P2 | functional | S (fresh DB) | 1) Add the sample project. | The sample's latest report is on screen, matching the address. | `tests/qa/area-a/sample.cjs` |
| HOM-05 | Sample added once | P2 | reliability | S | 1) Add the sample twice (Home, then Projects). | One Sample shop project. | `tests/qa/area-a/sample.cjs` |
| HOM-06 | Sample: Run it yourself | P3 | functional | Sample added | 1) Open the sample report. 2) Run it yourself. | Opens Verify when 8010 runs; otherwise shows the start command. | Manual |
| HOM-07 | Work queue lists | P2 | functional | R | 1) Open Home. | Needs attention, In progress and Latest results lists fill correctly. | `tests/qa/area-a/header.cjs` |
| HOM-08 | Delete the sample | P3 | functional | Sample added | 1) Sample → Project settings → Delete project. | Everything the sample added is gone. | Manual |

**Results: Home**

| ID | Title | Priority | 22 Dec result | Bug | Next run | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| HOM-01 | First-run checklist | P2 | **Partial** |  |  | Only seen with 3 of 4 done |
| HOM-02 | Hide the checklist | P3 | Not tested |  |  | Shared DB had all steps done |
| HOM-03 | Sample offer on an empty workspace | P2 | Pass |  |  | Simulated by mocking `/api/projects` |
| HOM-04 | Add sample opens its report | P2 | **Fail** | A-1 |  |  |
| HOM-05 | Sample added once | P2 | Pass |  |  |  |
| HOM-06 | Sample: Run it yourself | P3 | Not tested |  |  |  |
| HOM-07 | Work queue lists | P2 | Pass |  |  |  |
| HOM-08 | Delete the sample | P3 | Not tested |  |  |  |

## 4. Projects and settings

Create, edit, delete, bot bypass, regions, presets, branding and client links.

| ID | Title | Pri | Type | Pre | Steps | Expected | Automate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| PRJ-01 | Create a project | P1 | functional | S | 1) Projects → New project. 2) Name `QA Shop`, target `http://127.0.0.1:8010`. 3) Save. | Toast; the project's Tests page opens. | `tests/qa/area-a/proj1.cjs` |
| PRJ-02 | Create validation | P2 | functional | S | 1) Save with an empty name, spaces only, `not a url`, `ftp://x`. | Each refused with a clear message next to the field. | `tests/qa/area-a/proj1.cjs` |
| PRJ-03 | Duplicate name refused | P2 | functional | P | 1) Create another project named `QA Shop`. | 409 with a readable message. | `tests/qa/area-a/proj1.cjs` |
| PRJ-04 | Edit project | P2 | functional | P | 1) Project settings. 2) Change name and description. 3) Save. 4) Reload. | Saved, kept, and a confirmation shown. | `tests/qa/area-a/proj2.cjs` |
| PRJ-05 | Delete project | P1 | functional | A spare project | 1) Delete project. 2) Cancel. 3) Delete again, OK. | Confirm names the project and test count; Cancel keeps it; OK deletes and returns to Projects. | `tests/qa/area-a/del.cjs` |
| PRJ-06 | Bot bypass header settings | P2 | functional | P | 1) Settings → Bot protection. 2) Enter env name `bad name`, then `perf_fill_bot`. | Bad name refused; lowercase upper-cased; saved. | `tests/qa/area-a/settings1.cjs` |
| PRJ-07 | Load regions | P2 | functional | P | 1) Add regions up to 5. 2) Try an empty name. | Empty name refused; Add disabled at 5. | `tests/qa/area-a/settings2.cjs` |
| PRJ-08 | Push access needs a repository | P3 | functional | P | 1) Settings → Push access. | Explains a repository is needed first. | `tests/qa/area-a/settings1.cjs` |
| PRJ-09 | Push access with a real repository | P3 | functional | X | 1) Save a repository and token. 2) Push. | Push succeeds; token never shown again. | Manual |
| PRJ-10 | Presets, rule sets, saved workloads | P2 | functional | P | 1) Save one of each. 2) Use it in a new test. | Saved and applied. | Manual |
| PRJ-11 | Branding logo checks | P2 | security | P | 1) Upload `files/logo.png`, `logo.svg`, `big.png` (145 KB), `fake.png`. | PNG accepted; SVG, oversize and fake PNG refused (415 from the API). | `tests/qa/area-a/brand.cjs` |
| PRJ-12 | Branding accent check | P2 | functional | P | 1) Accent `#ffff00`, then `blue`. | "Too light (1.1:1)" and Save disabled; format hint; API 422. | `tests/qa/area-a/brand.cjs` |
| PRJ-13 | Branding preview, save, remove | P2 | functional | P | 1) Fill company, client, footer (with `<b>x</b>`). 2) Save, reload. 3) Remove logo. | Live preview; values kept; HTML shown as text; logo removed. | `tests/qa/area-a/brand.cjs` |
| PRJ-14 | Client links (local mode) | P3 | functional | P | 1) Settings → Client links. | Says links are hosted-only; send the Client report file. | `tests/qa/area-a/settings1.cjs` |
| PRJ-15 | Set up later saves no CI | P3 | functional | S | 1) New project, choose "Set up later · run locally". 2) `GET /api/projects`. | `ci` is empty. | Manual |
| PRJ-16 | HTML in project names escaped | P1 | security | S | 1) Create a project named `<img src=x onerror=alert(1)>`. 2) View cards and picker. | Shown as text; nothing runs. | `tests/qa/area-e/seed_xss.py` |

**Results: Projects and settings**

| ID | Title | Priority | 22 Dec result | Bug | Next run | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| PRJ-01 | Create a project | P1 | Pass |  |  | Toast covers header buttons (U-4) |
| PRJ-02 | Create validation | P2 | Pass |  |  | Errors far from field, no aria-invalid (U-3) |
| PRJ-03 | Duplicate name refused | P2 | Pass |  |  |  |
| PRJ-04 | Edit project | P2 | **Partial** |  |  | Saved, but no confirmation (U-2) |
| PRJ-05 | Delete project | P1 | Pass |  |  | Native confirm dialog (U-7) |
| PRJ-06 | Bot bypass header settings | P2 | Pass |  |  |  |
| PRJ-07 | Load regions | P2 | Pass |  |  | Message wording (U-11) |
| PRJ-08 | Push access needs a repository | P3 | Pass |  |  |  |
| PRJ-09 | Push access with a real repository | P3 | Not tested |  |  | Needs Git credentials |
| PRJ-10 | Presets, rule sets, saved workloads | P2 | **Partial** |  |  | Only rendering checked |
| PRJ-11 | Branding logo checks | P2 | Pass |  |  |  |
| PRJ-12 | Branding accent check | P2 | Pass |  |  |  |
| PRJ-13 | Branding preview, save, remove | P2 | Pass |  |  |  |
| PRJ-14 | Client links (local mode) | P3 | Pass |  |  |  |
| PRJ-15 | Set up later saves no CI | P3 | **Fail** |  |  | Saved `ci: ["jenkins"]` (B U-9) |
| PRJ-16 | HTML in project names escaped | P1 | Pass |  |  |  |

## 5. Describe

Quick start, imports, Manual form and Conversation. The owner's top priority.

| ID | Title | Pri | Type | Pre | Steps | Expected | Automate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DSC-01 | New test opens Describe | P1 | functional | P | 1) QA Shop → Tests → Create test. | Describe opens on Quick start. | `tests/qa/area-b/s05.cjs` |
| DSC-02 | Quick start reads notes | P1 | functional | P | 1) Paste: "Check the shop holds up during a sale: people browse products, add to cart and order." 2) Read input. | Operations found from the shop's API, about 5 requests chosen, the rest under Left out with reasons, an account card. | `tests/qa/area-b/s05.cjs` |
| DSC-03 | Notes without AI | P2 | functional | P, AI keys blank | 1) As DSC-02. | A plain AI-unavailable line; the rules path still works. | `tests/qa/area-b/s05.cjs` |
| DSC-04 | Account card | P1 | security | DSC-02 | 1) Email `user001@practice.test`, password `Practice-123`. 2) Use this account. | To-do clears; `test-account.csv` stored; password masked (`•••`) in `/api/data`. | `tests/qa/area-b/s06.cjs` |
| DSC-05 | Draft survives reload | P1 | reliability | DSC-04 | 1) Reload the page. | "Opened as you left it." with notes, result and account. | `tests/qa/area-b/s06.cjs` |
| DSC-06 | Try them on my site | P1 | functional | DSC-04 | 1) Try them on my site. 2) Choose Test copy. 3) Run. 4) Keep these steps. | Each request worked and is marked Confirmed. | `tests/qa/area-b/s07.cjs` |
| DSC-07 | Site kind radios checked | P2 | UI | DSC-02 | 1) Try them on my site. 2) Click Test, Staging, Production. | The chosen radio shows checked; ids unique. | `tests/qa/area-b/s09.cjs, s10.cjs` |
| DSC-08 | Try one request | P2 | functional | DSC-02 | 1) Select GET /products. 2) Try one request. 3) Confirm. | Reply shown and check chips offered. | `tests/qa/area-b/s36.cjs` |
| DSC-09 | Left out → Add | P2 | functional | DSC-02 | 1) Open Left out. 2) Add `GET /me`. | Request moves into the journey. | `tests/qa/area-b/s33.cjs` |
| DSC-10 | Change the question | P2 | functional | DSC-02 | 1) Change the question to Breaking point. | Traffic changes to the stress shape (for example 20 users). | Manual |
| DSC-11 | Import HAR | P1 | functional | P | 1) Drop `area-b/fixtures/shop.har`. | Requests with query kept, static files dropped, Authorization/Cookie not shown. | `tests/qa/area-b/s16.cjs shop.har` |
| DSC-12 | Import Postman with variables | P1 | functional | P | 1) Drop `area-b/fixtures/shop.postman.json` (uses `{{base}}`). | Paths `/carts`, `/auth/login`; query `page=2` and `Accept` kept. | `tests/qa/area-b/s16.cjs shop.postman.json` |
| DSC-13 | OpenAPI file on its own | P1 | functional | P | 1) Drop the shop's `http://127.0.0.1:8010/openapi.json` with no notes. | A suggested journey, or a clear "pick the operations" step. | `tests/qa/area-b/s16.cjs shop-openapi.json` |
| DSC-14 | Browser "Copy as cURL" | P1 | functional | P | 1) Paste `curl 'http://127.0.0.1:8010/search?q=mug&limit=5' -H 'Authorization: Bearer X'` (or a DevTools copy with Cookie). | Imported; the credential dropped with a note naming it. | `tests/qa/area-b/s18.cjs` |
| DSC-15 | cURL with a query string | P2 | functional | P | 1) Paste `curl 'http://127.0.0.1:8010/search?q=mug&limit=5' -H 'Accept: application/json'`. | One request, query kept. | `tests/qa/area-b/s17.cjs` |
| DSC-16 | cURL with a JSON password | P2 | functional | P | 1) Paste `curl -X POST http://127.0.0.1:8010/auth/login --data-raw '{"email":"user001@practice.test","password":"Practice-123"}'`. | `${email}`/`${password}` and an account card; no REDACTED to-do. | `tests/qa/area-b/s17.cjs` |
| DSC-17 | Plain URL | P2 | functional | P | 1) Paste `http://127.0.0.1:8010/products?page=2`. | A one-request smoke test, query kept. | `tests/qa/area-b/s17.cjs` |
| DSC-18 | Empty input | P3 | functional | P | 1) Read input with empty and spaces-only text. | "Paste a URL, cURL commands or notes, or drop a file first." | `tests/qa/area-b/s32.cjs` |
| DSC-19 | Odd input | P3 | reliability | P | 1) Garbage, German/Japanese notes, 10,000 characters. | No crash; a reason when nothing is found; long text cut with a note. | `tests/qa/area-b/s32.cjs` |
| DSC-20 | HTML in inputs escaped | P1 | security | P | 1) Put `<svg onload=alert(3)>` in notes, test, step and journey names, CSV cells, requirements. | Shown as text everywhere; no dialog; no injected element. | `tests/qa/area-b/s20.cjs, s32.cjs, s33.cjs` |
| DSC-21 | Manual form | P1 | functional | P | 1) Manual form. 2) Journey with GET /products and GET /products/3. 3) Review test plan. 4) Approve. | Plan drafted by rules and approved. | `tests/qa/area-b/s20.cjs` |
| DSC-22 | Conversation without AI | P2 | functional | P, AI off | 1) Conversation (Beta). 2) Send a message. | Plain message that AI is not set up, shown before sending. | `tests/qa/area-b/s19.cjs` |
| DSC-23 | Conversation with AI | P2 | functional | AI | 1) Describe the sale journey in chat. | A plan with the right requests. | Manual |
| DSC-24 | Import JMeter plan in Describe | P2 | functional | P | 1) Import `tests/fixtures/practice_shop.jmx`. | Requests and schedule shown for review. | Manual |
| DSC-25 | Dropped credentials are explained | P3 | UI | P | 1) Import the Postman collection with Authorization, and the HAR with Cookie. | A note says sign-in now needs a test account. | `tests/qa/area-b/s16.cjs` |
| DSC-26 | No OpenAPI placeholder text in bodies | P3 | accuracy | DSC-02 | 1) Look at the POST /orders body. | No `"string"` placeholder values. | Manual |
| DSC-27 | Sign-in token field without Try | P1 | accuracy | DSC-04, Try skipped | 1) Review the login step's saved value. | Saves `access_token` (what the shop returns), or flags it as Must fix. | Manual |
| DSC-28 | Main transactions from traffic | P3 | functional | P | 1) Manual form → Plan from sampled traffic. 2) Upload `traffic-ok.csv`, then `traffic-bad.csv`. | Top transactions found; bad file refused clearly. | `tests/qa/area-b/s35.cjs` |
| DSC-29 | Value sources agree | P3 | UI | DSC-04 | 1) Look at the `email` field's source and the first-three-users preview. | Source says data file; preview shows real rows. | Manual |
| DSC-30 | Find this computer's address | P3 | functional | X | 1) Press Find this computer's address. | Address shown. | Manual |

**Results: Describe**

| ID | Title | Priority | 22 Dec result | Bug | Next run | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| DSC-01 | New test opens Describe | P1 | Pass |  |  |  |
| DSC-02 | Quick start reads notes | P1 | Pass |  |  |  |
| DSC-03 | Notes without AI | P2 | Pass |  |  | Nested parentheses in the message |
| DSC-04 | Account card | P1 | Pass |  |  |  |
| DSC-05 | Draft survives reload | P1 | Pass |  |  |  |
| DSC-06 | Try them on my site | P1 | Pass |  |  |  |
| DSC-07 | Site kind radios checked | P2 | **Fail** | B-5 |  |  |
| DSC-08 | Try one request | P2 | Pass |  |  |  |
| DSC-09 | Left out → Add | P2 | Pass |  |  |  |
| DSC-10 | Change the question | P2 | Pass |  |  | Card text clipped (RSP-08) |
| DSC-11 | Import HAR | P1 | Pass |  |  |  |
| DSC-12 | Import Postman with variables | P1 | **Fail** | B-2 |  |  |
| DSC-13 | OpenAPI file on its own | P1 | **Partial** | B-7 |  |  |
| DSC-14 | Browser "Copy as cURL" | P1 | **Fail** | B-1 |  |  |
| DSC-15 | cURL with a query string | P2 | Pass |  |  |  |
| DSC-16 | cURL with a JSON password | P2 | **Partial** | B-8 |  |  |
| DSC-17 | Plain URL | P2 | Pass |  |  |  |
| DSC-18 | Empty input | P3 | Pass |  |  |  |
| DSC-19 | Odd input | P3 | **Partial** |  |  | Text cut silently; unicode gives 0 requests without AI |
| DSC-20 | HTML in inputs escaped | P1 | Pass |  |  |  |
| DSC-21 | Manual form | P1 | Pass |  |  | Defaults differ from Quick start (50 users, 5%) |
| DSC-22 | Conversation without AI | P2 | **Partial** | B-15 |  |  |
| DSC-23 | Conversation with AI | P2 | Not tested |  |  | Paid AI off |
| DSC-24 | Import JMeter plan in Describe | P2 | Not tested |  |  |  |
| DSC-25 | Dropped credentials are explained | P3 | **Fail** | B-14 |  |  |
| DSC-26 | No OpenAPI placeholder text in bodies | P3 | **Fail** | B-17 |  |  |
| DSC-27 | Sign-in token field without Try | P1 | **Fail** |  |  | Saves `token`; only a Check. Batch 1 item with no bug ID |
| DSC-28 | Main transactions from traffic | P3 | Not tested |  |  | Script ran; no result recorded |
| DSC-29 | Value sources agree | P3 | **Partial** |  |  | Says Keep example; preview shows literal `${email}` |
| DSC-30 | Find this computer's address | P3 | Not tested |  |  | Contacts an outside site |

## 6. Review sections

One block per Review section: requests, load, rules and requirements, test data, sign-in and access, journeys, AI helpers, drafts and approve.

| ID | Title | Pri | Type | Pre | Steps | Expected | Automate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| REV-01 | Summary first, then Full plan | P1 | functional | T (unapproved copy) | 1) Open Review. 2) Full plan. | Summary, then every section in the full editor. | `tests/qa/area-b/s12.cjs` |
| REV-02 | Requests: add step, method, path | P1 | functional | REV-01 | 1) Add a step. 2) Path `products` (no slash), then `/x/${nope}`. | Both flagged Must fix. | `tests/qa/area-b/s21.cjs` |
| REV-03 | Requests: reorder steps | P2 | functional | REV-01 | 1) Move step 2 above step 1. | Up/Down controls exist and the order saves. | Manual |
| REV-04 | Requests: think time range | P3 | functional | REV-01 | 1) Think time 5 to 1. | Refused or flagged; never saved as 5 to 5. | `tests/qa/area-b/s21.cjs` |
| REV-05 | Requests: validation messages | P3 | UI | REV-01 | 1) Make a field invalid. 2) Read Must fix. | One message, plain words, names the step. | `tests/qa/area-b/s13.cjs, s28.cjs` |
| REV-06 | Requests: capture order | P1 | functional | Two-step login journey | 1) POST /auth/login captures `access_token` as `token`; GET /me uses it. 2) Move GET /me first. | Must fix blocks approval; moving back clears it. | Manual |
| REV-07 | Requests: body types | P2 | functional | REV-01 | 1) Set a POST body to JSON, form, multipart, raw XML. | Each saves and previews. | Manual |
| REV-08 | Requests: advanced steps | P3 | functional | REV-01 | 1) Fixed repeats, wait condition, random item capture. | Each saves and previews. | Manual |
| REV-09 | Load: shapes | P1 | functional | REV-01 | 1) Edit load and pass rules. 2) ramp, spike, soak, stress. | The shape chart changes for each. | `tests/qa/area-b/s23.cjs` |
| REV-10 | Load: invalid values | P1 | functional | REV-01 | 1) Peak users 0, −5, 100000000; duration 0. 2) Approve. | Inline error; Approve blocked. | `tests/qa/area-b/s24.cjs` |
| REV-11 | Load: grammar | P3 | UI | REV-01 | 1) Set 1 user; attach a 1-row file. | "1 user", "1 row". | Manual |
| REV-12 | Load: short-test warning | P3 | functional | REV-01 | 1) A rate test of 20 s. | Warns and suggests a length. | Manual |
| REV-13 | Load: seasonal calculator | P2 | functional | REV-01 | 1) Planned peak. 2) Last peak 4 req/s × 2.5. | Target 10 req/s and "Sustains 10 req/s". | Manual |
| REV-14 | Rules: pass rules | P1 | functional | REV-01 | 1) + Add rule: p95 < 800 ms. | Rule row added and shown in the summary. | `tests/qa/area-b/s23.cjs` |
| REV-15 | Requirements: add and link | P2 | functional | REV-01 | 1) Add requirement `orders return status 201`. 2) Link it by hand. | Linked; HTML escaped. | `tests/qa/area-b/s31.cjs` |
| REV-16 | Requirements: vague text | P2 | accuracy | REV-01 | 1) Add `Customers love the new checkout`. | Amber "Not measured yet" with a Check finding. | Manual |
| REV-17 | Rules: tag pass rules | P3 | functional | REV-01 | 1) Add a rule scoped to a tag. | Saved and shown with its scope. | Manual |
| REV-18 | Test data: upload CSV | P1 | security | REV-01 | 1) Attach `area-b/fixtures/users.csv` (has a password column and an HTML cell). | Password masked; HTML shown as text. | `tests/qa/area-b/s34.cjs` |
| REV-19 | Test data: Make rows | P1 | functional | REV-01 | 1) Make rows: `{n:05}+{run}`, list, number, random letters, env secret. 2) Show sample. 3) Download CSV. 4) Use these rows. | Sample correct; CSV leaves the env column out; rows attached. | `tests/qa/area-b/s22.cjs` |
| REV-20 | Test data: row modes | P2 | functional | REV-18 | 1) Choose each row mode and save. | Mode saved; made rows default to unique. | `tests/qa/area-b/s22.cjs` |
| REV-21 | Test data: request preview masks secrets | P1 | security | REV-18 | 1) Journey tools → Preview two iterations. | Password-type columns masked, as in the data card. | `tests/qa/area-b/s34.cjs` |
| REV-22 | Sign-in: bypass header | P1 | functional | REV-01 | 1) Sign-in and access → Add a bypass header `X-QA-Load`, env name `PERF_FILL_BOT_BYPASS`. | Accepted; only the name stored. | `tests/qa/area-b/s12.cjs` |
| REV-23 | Sign-in: value pasted as name | P2 | security | REV-01 | 1) Type `super secret value 123` in Hidden value name. | Refused or warned; never stored. | `tests/qa/area-b/s12.cjs` |
| REV-24 | Sign-in: client credentials secret | P1 | security | REV-01 | 1) Client ID and secret. 2) Type a secret. 3) Save draft. 4) `GET /api/projects/{id}/drafts/review?plan_id=…`. | Only a `${env:PERF_FILL_*}` name is stored. | `tests/qa/area-b/s14.cjs, s15.cjs` |
| REV-25 | Sign-in: TOTP test accounts | P2 | security | REV-01 | 1) Add an account with a plain password, then a raw seed. | Both refused with the reason next to the field. | `tests/qa/area-b/s13.cjs` |
| REV-26 | Sign-in: browser sign-in steps | P1 | security | REV-01 | 1) Steps with `${env:SHOP_PW}`, `${totp:SEED}`. 2) Sign-in site `javascript:x`. 3) Save draft. | `javascript:` refused; draft holds names only. | `tests/qa/area-b/s30.cjs` |
| REV-27 | Sign-in: allow-list addresses | P3 | functional | REV-01 | 1) Open Addresses to allow-list. | Explains which addresses to allow. | `tests/qa/area-b/s12.cjs` |
| REV-28 | Sign-in: easy to find | P3 | UI | REV-01 | 1) Find Sign-in and access from the Review summary. | Reachable as its own section, as the guide says. | Manual |
| REV-29 | Journeys: browser journey | P1 | security | REV-01 | 1) Add a browser journey on `/shop`. 2) Steps, Up/Down, Type from a hidden value. 3) Type a plain password into `#password`. | Saved; the plain password refused. | `tests/qa/area-b/s28.cjs` |
| REV-30 | Journeys: weights | P2 | functional | REV-01 | 1) Two API journeys with weights 70/30. | Weights saved and shown in the summary. | Manual |
| REV-31 | Journeys: WebSocket and gRPC steps | P3 | functional | REV-01 | 1) Add a WebSocket step and a gRPC step. | Saved and previewed. | Manual |
| REV-32 | AI helper: change the plan (no AI) | P2 | functional | REV-01, AI off | 1) Ask PerfAgent to change it: "10 requests per second". | A rules-based proposal. | `tests/qa/area-b/s31.cjs` |
| REV-33 | AI helper: suggest checks (no AI) | P3 | UI | REV-01, AI off | 1) Suggest checks. | Plain message that AI is not set up. | `tests/qa/area-b/s31.cjs` |
| REV-34 | AI helper: check for improvements | P3 | functional | REV-01 | 1) Check for improvements. | "No improvements found by the fixed rules." or findings. | `tests/qa/area-b/s31.cjs` |
| REV-35 | AI helper: plan diff | P3 | functional | AI | 1) Ask AI for a draft. 2) Changes from the AI draft. | Differences listed. | Manual |
| REV-36 | Drafts: save and restore | P1 | reliability | REV-01 | 1) Edit a step name. 2) Save draft. 3) Reload. 4) Restore draft. | The edit comes back. | `tests/qa/area-b/s15.cjs` |
| REV-37 | Drafts: save with an invalid field | P2 | functional | REV-01 | 1) Add a browser step with no selector. 2) Save draft. | Saved as work in progress, or the field named. | `tests/qa/area-b/s29.cjs` |
| REV-38 | Drafts: leave without saving | P1 | reliability | REV-01 | 1) Edit a step name. 2) Click Tests in the sidebar. 3) Reopen. | A warning, or the edit kept. | `tests/qa/area-b/s25.cjs` |
| REV-39 | Approve | P1 | functional | REV-01 | 1) Approve with a Must fix. 2) Fix it. 3) Approve. | Blocked, then moves to Verify. | `tests/qa/area-b/s13.cjs` |
| REV-40 | No secrets in plans or page HTML | P1 | security | REV-18, REV-24 | 1) `GET /api/plans/{id}`. 2) Search the page HTML for the password and seed. | Not found. | `tests/qa/area-b/s14.cjs` |
| REV-41 | Other-tab protection | P3 | reliability | REV-01 | 1) Open the same Review in two tabs. 2) Save in one. | The other tab warns. | Manual |

**Results: Review sections**

| ID | Title | Priority | 22 Dec result | Bug | Next run | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| REV-01 | Summary first, then Full plan | P1 | Pass |  |  |  |
| REV-02 | Requests: add step, method, path | P1 | Pass |  |  |  |
| REV-03 | Requests: reorder steps | P2 | **Fail** |  |  | No control in Review (U-3); no bug ID |
| REV-04 | Requests: think time range | P3 | **Fail** | B-13 |  |  |
| REV-05 | Requests: validation messages | P3 | **Fail** | B-12 |  |  |
| REV-06 | Requests: capture order | P1 | Not tested |  |  |  |
| REV-07 | Requests: body types | P2 | Not tested |  |  |  |
| REV-08 | Requests: advanced steps | P3 | Not tested |  |  |  |
| REV-09 | Load: shapes | P1 | Pass |  |  |  |
| REV-10 | Load: invalid values | P1 | **Fail** | B-6 |  |  |
| REV-11 | Load: grammar | P3 | **Fail** | B-16 |  |  |
| REV-12 | Load: short-test warning | P3 | Not tested |  |  |  |
| REV-13 | Load: seasonal calculator | P2 | Not tested |  |  |  |
| REV-14 | Rules: pass rules | P1 | Pass |  |  |  |
| REV-15 | Requirements: add and link | P2 | **Partial** |  |  | Does not auto-link without AI |
| REV-16 | Requirements: vague text | P2 | Not tested |  |  |  |
| REV-17 | Rules: tag pass rules | P3 | Not tested |  |  |  |
| REV-18 | Test data: upload CSV | P1 | Pass |  |  |  |
| REV-19 | Test data: Make rows | P1 | Pass |  |  |  |
| REV-20 | Test data: row modes | P2 | **Partial** |  |  | Mode not set in Review by script |
| REV-21 | Test data: request preview masks secrets | P1 | **Fail** | B-3 |  |  |
| REV-22 | Sign-in: bypass header | P1 | Pass |  |  |  |
| REV-23 | Sign-in: value pasted as name | P2 | **Fail** | B-10 |  |  |
| REV-24 | Sign-in: client credentials secret | P1 | **Fail** | B-4 |  | Fixed by F8 (secret store) |
| REV-25 | Sign-in: TOTP test accounts | P2 | Pass |  |  | Reason only in Before you approve |
| REV-26 | Sign-in: browser sign-in steps | P1 | Pass |  |  |  |
| REV-27 | Sign-in: allow-list addresses | P3 | **Partial** |  |  | Lookup not pressed (outside site) |
| REV-28 | Sign-in: easy to find | P3 | **Partial** |  |  | Inside collapsed Journey tools |
| REV-29 | Journeys: browser journey | P1 | Pass |  |  |  |
| REV-30 | Journeys: weights | P2 | Not tested |  |  |  |
| REV-31 | Journeys: WebSocket and gRPC steps | P3 | Not tested |  |  |  |
| REV-32 | AI helper: change the plan (no AI) | P2 | Pass |  |  |  |
| REV-33 | AI helper: suggest checks (no AI) | P3 | **Partial** | B-15 |  |  |
| REV-34 | AI helper: check for improvements | P3 | Pass |  |  |  |
| REV-35 | AI helper: plan diff | P3 | Not tested |  |  | Needs AI |
| REV-36 | Drafts: save and restore | P1 | Pass |  |  |  |
| REV-37 | Drafts: save with an invalid field | P2 | **Fail** | B-9 |  |  |
| REV-38 | Drafts: leave without saving | P1 | **Fail** | B-11 |  |  |
| REV-39 | Approve | P1 | Pass |  |  |  |
| REV-40 | No secrets in plans or page HTML | P1 | **Partial** | B-4 |  |  |
| REV-41 | Other-tab protection | P3 | Not tested |  |  |  |

## 7. Verify

Readiness checklist, Verify test, Try in browser and smoke runs.

| ID | Title | Pri | Type | Pre | Steps | Expected | Automate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| VER-01 | Check everything | P1 | functional | T | 1) Verify → Check everything. | Load engine, Target, Test data rows filled; Ready to load. | `tests/qa/area-c/s7.cjs` |
| VER-02 | Target row checks reachability | P2 | functional | Test on `http://127.0.0.1:9` | 1) Check everything. | Target not Ready. | `tests/qa/area-c/s7.cjs` |
| VER-03 | Enough rows | P2 | functional | 8-row CSV, each row once, 3 users 30 s | 1) Check everything. 2) Run. 3) Check again. | Warning before; uses the run's evidence after. | `tests/qa/area-c/s18.cjs` |
| VER-04 | This machine and Browser rows | P1 | functional | Test with a browser journey | 1) Check everything. | "This machine" and "Browser for journeys" rows shown with status. | `tests/qa/area-c/s31.cjs` |
| VER-05 | Opening Verify and the run limit | P1 | reliability | T | 1) Open Verify 12 times in a minute. | No 429; a limit, if any, is not shown as a syntax failure. | `tests/qa/area-c/s9.cjs` |
| VER-06 | Empty Sign-in row hidden | P3 | UI | T with no sign-in | 1) Open Verify. | No empty Sign-in and access row. | `tests/qa/area-c/s32.cjs` |
| VER-07 | Verify test, passing | P1 | functional | T | 1) Verify test. | Each step: status, time, checks, redacted reply. | `tests/qa/area-c/s15.cjs` |
| VER-08 | Verify test, failing | P1 | functional | Test with GET /search (401) and one on 127.0.0.1:9 | 1) Verify test on each. | Failed step named, with a fix hint. | `tests/qa/area-c/s15.cjs` |
| VER-09 | Ask AI why it failed (AI off) | P2 | functional | VER-08, AI off | 1) Ask AI why it failed. | "AI is not set up…"; the rule hints remain. | `tests/qa/area-c/s15.cjs` |
| VER-10 | Ask AI why it failed (AI on) | P3 | functional | AI | 1) As VER-09 with AI. | A diagnosis naming the failing step. | Manual |
| VER-11 | Try in browser | P2 | functional | Test with a browser journey on `/shop` | 1) Bad selector → Try in browser. 2) Fix it → Try again. | Screenshot and error, then "Passed in … ms". | `tests/qa/area-c/s26.cjs` |
| VER-12 | Browser row with no journeys | P3 | UI | T | 1) Open Verify. | No "0 journeys" row and no Try in browser. | Manual |
| VER-13 | Smoke run from Verify | P1 | functional | T | 1) Run smoke test. | "Passed: N requests, 0% errors" with a link to the smoke report. | `tests/qa/area-c/s8.cjs` |
| VER-14 | Bot-protection banner | P2 | functional | Shop on 8010 restarted with current code | 1) `POST http://127.0.0.1:8010/practice/bot` with `{"mode":"cloudflare"}`. 2) Verify test. 3) Turn it off. | Banner explains the challenge and the bypass header. | `tests/qa/area-c/s23.cjs` |
| VER-15 | Fix it in Verify | P3 | functional | VER-08 | 1) Apply the suggested fix. | The plan changes and Verify passes. | Manual |

**Results: Verify**

| ID | Title | Priority | 22 Dec result | Bug | Next run | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| VER-01 | Check everything | P1 | **Partial** |  |  | Target is Ready for an unreachable URL (VER-02) |
| VER-02 | Target row checks reachability | P2 | **Fail** |  |  | Only checks a URL is set (C UX-3); no bug ID |
| VER-03 | Enough rows | P2 | **Partial** |  |  | Still "known after the first full run" (C UX-4) |
| VER-04 | This machine and Browser rows | P1 | **Fail** | C-1 |  |  |
| VER-05 | Opening Verify and the run limit | P1 | **Fail** | C-2 |  |  |
| VER-06 | Empty Sign-in row hidden | P3 | **Fail** | C-7 |  |  |
| VER-07 | Verify test, passing | P1 | Pass |  |  |  |
| VER-08 | Verify test, failing | P1 | Pass |  |  |  |
| VER-09 | Ask AI why it failed (AI off) | P2 | Pass |  |  |  |
| VER-10 | Ask AI why it failed (AI on) | P3 | Not tested |  |  | Paid AI off |
| VER-11 | Try in browser | P2 | Pass |  |  | Raw Playwright text (C UX-6) |
| VER-12 | Browser row with no journeys | P3 | **Fail** |  |  | C UX-5; no bug ID |
| VER-13 | Smoke run from Verify | P1 | Pass |  |  |  |
| VER-14 | Bot-protection banner | P2 | Not tested |  |  | Old shop build on 22 Dec |
| VER-15 | Fix it in Verify | P3 | Not tested |  |  |  |

## 8. Run

Local runs, the live view, stop, reliability and limits.

| ID | Title | Pri | Type | Pre | Steps | Expected | Automate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| RUN-01 | Start a full run | P1 | functional | T | 1) Start load test. 2) Confirm Start locally. | Confirm dialog, then the live view. | `tests/qa/area-c/s10.cjs` |
| RUN-02 | Live view | P1 | functional | RUN-01 | 1) Watch the run. | Users, req/s, p95, p99, elapsed, stage and time charts, load-machine CPU. | `tests/qa/area-c/s12.cjs` |
| RUN-03 | Live users with a browser journey | P3 | UI | Test with 2 API users and 1 browser user | 1) Start the run. | Virtual users / peak agree (3 / 3). | `tests/qa/area-c/s12.cjs` |
| RUN-04 | Reload during a run | P1 | reliability | RUN-01 | 1) Reload mid-run. | Same run resumes; counters continue. | `tests/qa/area-c/s12.cjs` |
| RUN-05 | Leave and come back | P1 | reliability | RUN-01 | 1) Go Home mid-run. 2) Back. | Live view resumes; report opens at the end. | `tests/qa/area-c/s12.cjs` |
| RUN-06 | Back and forward | P2 | reliability | RUN-01 | 1) Browser Back, then Forward. | Run unaffected. | `tests/qa/area-f/rel.cjs` |
| RUN-07 | Stop a run | P1 | functional | RUN-01 | 1) Stop run after about 10 s. | Stops in about 1 s; saved as stopped with partial results. | `tests/qa/area-c/s21.cjs` |
| RUN-08 | Double-click Start | P1 | reliability | T | 1) Double-click Start locally. | One run. | `tests/qa/area-f/rel.cjs` |
| RUN-09 | Double-click Approve | P2 | reliability | REV-01 | 1) Double-click Approve. | One generate request. | `tests/qa/area-f/rel.cjs` |
| RUN-10 | Two runs at once | P1 | reliability | Two approved tests | 1) Start both in two tabs. 2) Start a third. | Both run; the third gets "All k6 run slots are busy". | `tests/qa/area-c/s16.cjs` |
| RUN-11 | Bad target guidance | P2 | functional | Test on `http://127.0.0.1:9` | 1) Run 1 user 10 s. | "No HTTP response × N" with guidance. | `tests/qa/area-c/s12.cjs` |
| RUN-12 | Data rows used once | P1 | accuracy | 8-row CSV, each row once | 1) Run 3 users 30 s. 2) Compare `/practice/stats` before and after. | Stops when rows run out with a banner; exactly 8 logins counted. | `tests/qa/area-c/s18.cjs` |
| RUN-13 | Browser journey run | P2 | functional | Test with a browser journey | 1) Run 2 API users + 1 browser user. | Browser journeys table filled and easy to find. | `tests/qa/area-c/s12.cjs` |
| RUN-14 | Run again | P2 | functional | R | 1) Report → Run again. 2) Bell → Run again. | Opens Verify with the saved script. | `tests/qa/area-c/s14.cjs` |
| RUN-15 | Run-start limit message | P3 | UI | T | 1) Start 11 runs within a minute. | A message with the wait time. | Manual |
| RUN-16 | Failed start leaves a clean page | P3 | reliability | Both run slots busy | 1) Start a run. 2) Reload. | No blank Run panel at `?step=4`. | Manual |
| RUN-17 | Run in CI (GitHub, Azure) | P2 | functional | X | 1) Run the exported test in a sandbox pipeline. | Result returns to PerfAgent. | Manual |
| RUN-18 | Scheduled test | P3 | functional | T | 1) Schedule a run in 2 minutes. | Runs on time; bell entry. | Manual |

**Results: Run**

| ID | Title | Priority | 22 Dec result | Bug | Next run | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| RUN-01 | Start a full run | P1 | Pass |  |  |  |
| RUN-02 | Live view | P1 | Pass |  |  |  |
| RUN-03 | Live users with a browser journey | P3 | **Fail** | C-8 |  |  |
| RUN-04 | Reload during a run | P1 | Pass |  |  |  |
| RUN-05 | Leave and come back | P1 | Pass |  |  |  |
| RUN-06 | Back and forward | P2 | Pass |  |  |  |
| RUN-07 | Stop a run | P1 | Pass |  |  | No confirmation (C UX-8) |
| RUN-08 | Double-click Start | P1 | Pass |  |  |  |
| RUN-09 | Double-click Approve | P2 | Pass |  |  |  |
| RUN-10 | Two runs at once | P1 | Pass |  |  |  |
| RUN-11 | Bad target guidance | P2 | Pass |  |  |  |
| RUN-12 | Data rows used once | P1 | Pass |  |  |  |
| RUN-13 | Browser journey run | P2 | **Partial** | C-9 |  | Table inside a closed section |
| RUN-14 | Run again | P2 | Pass |  |  |  |
| RUN-15 | Run-start limit message | P3 | **Partial** |  |  | 429 shared by all tabs in local mode (F note) |
| RUN-16 | Failed start leaves a clean page | P3 | **Fail** |  |  | C UX-10; no bug ID |
| RUN-17 | Run in CI (GitHub, Azure) | P2 | Not tested |  |  | No outside services |
| RUN-18 | Scheduled test | P3 | Not tested |  |  |  |

## 9. Report and downloads

The report page, its verdicts, downloads and client report.

| ID | Title | Pri | Type | Pre | Steps | Expected | Automate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| RPT-01 | Report agrees with itself | P1 | accuracy | R | 1) Open the report. 2) Compare hero, pass rules, KPIs, charts, endpoint table. | All agree with the rule results. | `tests/qa/area-c/s28.cjs` |
| RPT-02 | Header pill for stopped runs | P1 | accuracy | A stopped run (RUN-07) | 1) Open its report. | The pill says rules not judged, matching "Insufficient evidence". | `tests/qa/area-c/s28.cjs` |
| RPT-03 | Latency rule with no responses | P1 | accuracy | Run on `http://127.0.0.1:9`, rules "No errors" and "p95 < 2000 ms" | 1) Open the report. | Latency: Insufficient evidence; p95 Unavailable. | `tests/qa/area-c/s28.cjs` |
| RPT-04 | Failure evidence | P1 | functional | Run of the GET /search (401) test | 1) Investigate failures. | Failing endpoint, HTTP 401 count and share. | `tests/qa/area-c/s28.cjs` |
| RPT-05 | Ask about this run (rules) | P3 | functional | R, AI off | 1) Ask about this run: "why did it fail?". | A plain-words answer. | `tests/qa/area-c/s28.cjs` |
| RPT-06 | Numbers formatted the same | P3 | UI | R | 1) Read What happened, KPIs and stage table. | Same rounding everywhere (for example 19.48 ms). | Manual |
| RPT-07 | Journey rule scope and units | P3 | UI | Browser journey run | 1) Approved requirements. | Scope names the journey; error rate as 5%. | `tests/qa/area-c/s28.cjs` |
| RPT-08 | Next experiment | P3 | functional | Run of the GET /search (401) test | 1) Next experiment. | Says the failure is not load-related. | `tests/qa/area-c/s28.cjs` |
| RPT-09 | Download HTML | P1 | functional | R | 1) Download → HTML. | Valid HTML, no scripts, numbers match the page. | `tests/qa/area-c/s17.cjs` |
| RPT-10 | Download JSON | P2 | functional | R | 1) Download → JSON. | Valid JSON; numbers match. | `tests/qa/area-c/s17.cjs` |
| RPT-11 | Client report HTML and PDF | P1 | functional | B, a Blocked run | 1) Download Client report HTML and PDF. | Valid files; 2-page PDF. | `tests/qa/area-c/s17.cjs` |
| RPT-12 | Client report wording | P2 | UI | RPT-11 | 1) Read the release sentence and footer. | "p95 latency" wording; no ✓ above Blocked; no trailing separator. | `tests/qa/area-c/s17.cjs` |
| RPT-13 | Client report HTML downloads | P3 | UI | R | 1) Download → Client report (HTML). | A file downloads (no new tab). | Manual |
| RPT-14 | No secrets in downloads | P1 | security | Runs with a password data file | 1) Search every download for the password, emails, bearer tokens. | None found. | `tests/qa/area-c/s17.cjs` |
| RPT-15 | Copy report link | P3 | functional | R | 1) Copy report link. | `/projects/<pid>/runs/<rid>` on the clipboard. | `tests/qa/area-c/s17.cjs` |
| RPT-16 | Share dialog (local) | P3 | functional | R | 1) Share with client. | Explains links are hosted-only; suggests the Client report file. | `tests/qa/area-c/s17.cjs` |
| RPT-17 | Branding in the client report | P2 | functional | PRJ-13, R | 1) Download the Client report. | Logo, accent and footer applied. | Manual |
| RPT-18 | Report survives reload | P1 | reliability | R | 1) Reload the report. | Same content. | `tests/qa/area-c/s28.cjs` |
| RPT-19 | Breaking point trace | P2 | accuracy | Breaking-point test on GET /search | 1) Run 3 stages. 2) Read the trace and Capacity by stage. | Highest passing stage and first breach agree in trace, table and answer. | Manual |
| RPT-20 | Rate-limit 429s counted apart | P2 | accuracy | Rate-limit test | 1) Run. 2) Read HTTP outcomes. | 429s listed apart from other failures. | Manual |
| RPT-21 | Old report without narrative | P3 | reliability | H | 1) Download a report whose JSON has no `narrative`. | 200, not 500. | `tests/qa/area-e/f7.py` |

**Results: Report and downloads**

| ID | Title | Priority | 22 Dec result | Bug | Next run | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| RPT-01 | Report agrees with itself | P1 | Pass |  |  |  |
| RPT-02 | Header pill for stopped runs | P1 | **Fail** | C-4 |  |  |
| RPT-03 | Latency rule with no responses | P1 | **Fail** | C-3 |  |  |
| RPT-04 | Failure evidence | P1 | Pass |  |  |  |
| RPT-05 | Ask about this run (rules) | P3 | Pass |  |  | Machine text such as `error_rate < 0.01` (C UX-2) |
| RPT-06 | Numbers formatted the same | P3 | **Fail** |  |  | 19.48175 ms next to 19.48 ms (C UX-1, D UX-17); no bug ID |
| RPT-07 | Journey rule scope and units | P3 | **Fail** | C-9 |  |  |
| RPT-08 | Next experiment | P3 | **Fail** | C-10 |  |  |
| RPT-09 | Download HTML | P1 | Pass |  |  |  |
| RPT-10 | Download JSON | P2 | Pass |  |  |  |
| RPT-11 | Client report HTML and PDF | P1 | Pass |  |  |  |
| RPT-12 | Client report wording | P2 | **Fail** | C-5 |  |  |
| RPT-13 | Client report HTML downloads | P3 | **Fail** |  |  | C UX-11; no bug ID |
| RPT-14 | No secrets in downloads | P1 | Pass |  |  |  |
| RPT-15 | Copy report link | P3 | Pass |  |  |  |
| RPT-16 | Share dialog (local) | P3 | Pass |  |  |  |
| RPT-17 | Branding in the client report | P2 | Not tested |  |  |  |
| RPT-18 | Report survives reload | P1 | Pass |  |  |  |
| RPT-19 | Breaking point trace | P2 | Not tested |  |  |  |
| RPT-20 | Rate-limit 429s counted apart | P2 | Not tested |  |  |  |
| RPT-21 | Old report without narrative | P3 | **Partial** |  |  | KeyError on a synthetic seed (E §4); no bug ID |

## 10. Release decision

Baselines, budgets and Ready / Blocked / Needs evidence.

| ID | Title | Pri | Type | Pre | Steps | Expected | Automate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| REL-01 | Make a baseline | P1 | functional | R | 1) Make this run the baseline. 2) p95 may rise up to 10%, errors ≤ 1%. | Saved; shown on the Dashboard. | `tests/qa/area-c/s13.cjs` |
| REL-02 | Ready | P1 | accuracy | REL-01 | 1) Run again with release `1.1`. | Ready, all budgets met. | `tests/qa/area-c/s13.cjs` |
| REL-03 | Blocked | P1 | accuracy | REL-01 | 1) Set p95 ≤ 5 ms. 2) Run release `1.2`. | Blocked, naming the breached budget. | `tests/qa/area-c/s13.cjs` |
| REL-04 | Bad baselines refused | P1 | functional | Smoke, stopped and failed runs | 1) Try each as baseline. | Refused with the reason. | `tests/qa/area-c/s13.cjs` |
| REL-05 | Budget maths | P1 | accuracy | REL-03 | 1) Recompute the p95 change by hand. | Matches the card (for example 4.1%). | `tests/qa/area-d/dash.cjs` |
| REL-06 | Baseline release chip | P3 | UI | REL-01 | 1) Release timeline. | The baseline is not marked Needs evidence. | Manual |

**Results: Release decision**

| ID | Title | Priority | 22 Dec result | Bug | Next run | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| REL-01 | Make a baseline | P1 | Pass |  |  |  |
| REL-02 | Ready | P1 | Pass |  |  |  |
| REL-03 | Blocked | P1 | Pass |  |  |  |
| REL-04 | Bad baselines refused | P1 | Pass |  |  |  |
| REL-05 | Budget maths | P1 | Pass |  |  |  |
| REL-06 | Baseline release chip | P3 | **Fail** |  |  | D UX-3; no bug ID |

## 11. Compare

Compare two runs.

| ID | Title | Pri | Type | Pre | Steps | Expected | Automate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| CMP-01 | Auto-picked pair | P2 | functional | Two runs of one test | 1) Open Compare. | A pair is chosen. | `tests/qa/area-d/cmp.cjs` |
| CMP-02 | Differences are right | P1 | accuracy | CMP-01 | 1) Check requests, errors, p95, throughput by hand. | All deltas correct. | `tests/qa/area-d/cmp.cjs` |
| CMP-03 | Different tests warning | P2 | functional | Runs of two tests | 1) Compare them. | Mismatch warning. | `tests/qa/area-d/cmp.cjs` |
| CMP-04 | Same run and unknown id | P3 | reliability | R | 1) `?baseline=A&candidate=A`. 2) `?baseline=doesnotexist`. | Clear messages, no crash. | `tests/qa/area-d/cmp.cjs` |
| CMP-05 | Swap kept in the address | P3 | functional | CMP-01 | 1) Swap runs. 2) Reload. | Address is `baseline=B&candidate=A`; swap kept. | `tests/qa/area-d/cmp2.cjs` |
| CMP-06 | Compare with previous run | P2 | functional | Two runs | 1) Report → Compare with previous run. | Previous and current with per-endpoint deltas. | `tests/qa/area-c/s29.cjs` |

**Results: Compare**

| ID | Title | Priority | 22 Dec result | Bug | Next run | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| CMP-01 | Auto-picked pair | P2 | Pass |  |  |  |
| CMP-02 | Differences are right | P1 | Pass |  |  |  |
| CMP-03 | Different tests warning | P2 | Pass |  |  |  |
| CMP-04 | Same run and unknown id | P3 | Pass |  |  |  |
| CMP-05 | Swap kept in the address | P3 | **Fail** | D-11 |  |  |
| CMP-06 | Compare with previous run | P2 | Pass |  |  |  |

## 12. Dashboard

Release decision card, KPIs, trend, timeline, filters and tabs.

| ID | Title | Pri | Type | Pre | Steps | Expected | Automate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DSH-01 | Release decision card | P1 | functional | B | 1) Open the Dashboard. | Ready or Blocked with budget rows. | `tests/qa/area-d/dash.cjs` |
| DSH-02 | KPI strip | P1 | accuracy | Several runs | 1) Compare tiles with the runs list. | Matching runs, pass rate, requests and worst p95 correct. | `tests/qa/area-d/dash.cjs` |
| DSH-03 | Decision by test | P2 | functional | Several tests | 1) Release decision by test. | Every test with Not run / No baseline / Blocked and the next step. | `tests/qa/area-d/dash.cjs` |
| DSH-04 | Trend with requirement line | P2 | functional | Sample project | 1) Trend. 2) Change metric. 3) Show as table. | Dashed requirement line; table matches. | `tests/qa/area-d/dash.cjs` |
| DSH-05 | Comparable runs | P3 | functional | Sample project | 1) Move the slider. 2) Open selected run. | Charts update; the run opens. | `tests/qa/area-d/dash.cjs` |
| DSH-06 | Timeline includes CI and imports | P1 | functional | Imported results r1–r3 and a CI result ci-1 | 1) Release timeline. | A row per release, including imported and CI. | `tests/qa/area-d/dash.cjs` |
| DSH-07 | Filters | P2 | functional | Several runs | 1) Verdict, release, target, dates. 2) From after through. | Filters apply; bad range refused. | `tests/qa/area-d/dash2.cjs` |
| DSH-08 | Audience tabs | P3 | accessibility | Several runs | 1) Arrow keys across the 4 tabs. | Tabs move; content changes per audience. | `tests/qa/area-d/dash2.cjs` |
| DSH-09 | Runs in progress | P2 | functional | A running run | 1) Open the Dashboard. | Listed under Runs in progress. | `tests/qa/area-d/live.cjs` |
| DSH-10 | Empty dashboard | P3 | UI | New empty project | 1) Open the Dashboard. | A light empty state. | `tests/qa/area-d/shots.cjs` |
| DSH-11 | Recent runs table readable | P3 | UI | Sample project | 1) View at 1440 px. | No words broken mid-word. | `tests/qa/area-d/shots.cjs` |
| DSH-12 | Capacity planner default | P3 | functional | A test with no runs listed first | 1) Open the capacity planner. | Defaults to a test with runs. | Manual |

**Results: Dashboard**

| ID | Title | Priority | 22 Dec result | Bug | Next run | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| DSH-01 | Release decision card | P1 | Pass |  |  |  |
| DSH-02 | KPI strip | P1 | Pass |  |  | "k6 pass rate" counts imports (D UX-5) |
| DSH-03 | Decision by test | P2 | Pass |  |  |  |
| DSH-04 | Trend with requirement line | P2 | Pass |  |  |  |
| DSH-05 | Comparable runs | P3 | Pass |  |  |  |
| DSH-06 | Timeline includes CI and imports | P1 | **Fail** | D-4 |  |  |
| DSH-07 | Filters | P2 | Pass |  |  | Tiles keep old numbers on a bad range (D UX-8) |
| DSH-08 | Audience tabs | P3 | **Partial** |  |  | Little changes between tabs (D UX-7) |
| DSH-09 | Runs in progress | P2 | Pass |  |  |  |
| DSH-10 | Empty dashboard | P3 | Pass |  |  | Heavy: empty charts drawn (D UX-6) |
| DSH-11 | Recent runs table readable | P3 | **Fail** |  |  | D UX-1; no bug ID |
| DSH-12 | Capacity planner default | P3 | **Fail** |  |  | D UX-9; no bug ID |

## 13. Runs

The runs list, its filters and saved filters.

| ID | Title | Pri | Type | Pre | Steps | Expected | Automate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| RNS-01 | Runs list | P1 | functional | Local and imported runs | 1) Open Runs. | Durations, release, target; imported shows "—". | `tests/qa/area-d/runs.cjs` |
| RNS-02 | In progress | P2 | functional | A running run | 1) In progress tab. | "In progress (1)" and Running. | `tests/qa/area-d/runs.cjs` |
| RNS-03 | Needs attention counts failed runs | P1 | functional | One failed local and one failed imported run | 1) Needs attention. | Count 2; both listed. | `tests/qa/area-d/runs.cjs` |
| RNS-04 | Verdict filters | P2 | functional | Mixed runs | 1) Failed. 2) Inconclusive. | Only matching runs. | `tests/qa/area-d/runs.cjs` |
| RNS-05 | Saved filters | P2 | functional | Mixed runs | 1) Save a filter. 2) Reload. 3) Apply, remove, clear. | All work and survive reload. | `tests/qa/area-d/runs.cjs` |
| RNS-06 | Open a run | P1 | functional | R | 1) Click a row. | The saved report opens. | `tests/qa/area-d/runs.cjs` |

**Results: Runs**

| ID | Title | Priority | 22 Dec result | Bug | Next run | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| RNS-01 | Runs list | P1 | Pass |  |  |  |
| RNS-02 | In progress | P2 | Pass |  |  |  |
| RNS-03 | Needs attention counts failed runs | P1 | **Fail** | D-1 |  |  |
| RNS-04 | Verdict filters | P2 | Pass |  |  |  |
| RNS-05 | Saved filters | P2 | Pass |  |  | Empty card is a big box (D UX-16) |
| RNS-06 | Open a run | P1 | Pass |  |  |  |

## 14. Test Library

The project's tests.

| ID | Title | Pri | Type | Pre | Steps | Expected | Automate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| LIB-01 | List with verdict chips | P1 | functional | Several tests | 1) Open Tests. | Every test with its last verdict. | `tests/qa/area-d/library.cjs` |
| LIB-02 | Search | P2 | functional | LIB-01 | 1) Search `jmeter`, `LOCAL`, `8010`, `zzz-none`, `<b>x`. | Name, target and case-insensitive matches; empty message; HTML as text. | `tests/qa/area-d/library.cjs` |
| LIB-03 | Open a test | P1 | functional | LIB-01 | 1) Open a test. | Opens at the right step (Verify for approved). | `tests/qa/area-d/library.cjs` |
| LIB-04 | Opening logs no download | P2 | accuracy | LIB-01 | 1) Open a test. 2) Activity. | No "Script downloaded" event. | `tests/qa/area-d/verify.cjs` |
| LIB-05 | Delete a test | P3 | functional | LIB-01 | 1) Delete a test. | Removed. | Manual |

**Results: Test Library**

| ID | Title | Priority | 22 Dec result | Bug | Next run | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| LIB-01 | List with verdict chips | P1 | Pass |  |  |  |
| LIB-02 | Search | P2 | Pass |  |  |  |
| LIB-03 | Open a test | P1 | Pass |  |  |  |
| LIB-04 | Opening logs no download | P2 | **Fail** | D-2 |  |  |
| LIB-05 | Delete a test | P3 | Not tested |  |  | Feature does not exist |

## 15. Activity

Audit events and AI usage tabs.

| ID | Title | Pri | Type | Pre | Steps | Expected | Automate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ACT-01 | Rows link correctly | P2 | functional | R | 1) Open Activity. 2) Click rows. | Each opens the right report or test. | `tests/qa/area-d/act.cjs` |
| ACT-02 | AI tabs | P3 | functional | S | 1) AI call traces, AI spend, AI quality. | Load with no errors; no keys shown. | `tests/qa/area-d/act.cjs` |
| ACT-03 | No false events | P2 | accuracy | LIB-04 | 1) Count Script downloaded rows after opening tests. | Only real downloads logged. | `tests/qa/area-d/verify.cjs` |
| ACT-04 | Imports and publisher tokens audited | P2 | security | Import a result; create, use, revoke a publisher | 1) Open Activity. | Rows for the import, CI result, token create and revoke. | `tests/qa/area-d/pub.cjs` |
| ACT-05 | Filters | P3 | functional | S | 1) Filter by type and date. | Filtered list. | Manual |
| ACT-06 | Readable summaries | P3 | UI | R | 1) Read run rows. | Plain words (not "Run FAIL"); Target filled. | Manual |

**Results: Activity**

| ID | Title | Priority | 22 Dec result | Bug | Next run | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| ACT-01 | Rows link correctly | P2 | Pass |  |  |  |
| ACT-02 | AI tabs | P3 | Pass |  |  |  |
| ACT-03 | No false events | P2 | **Fail** | D-2 |  |  |
| ACT-04 | Imports and publisher tokens audited | P2 | **Fail** | D-5 |  |  |
| ACT-05 | Filters | P3 | Not tested |  |  | Feature does not exist; list capped at 100 |
| ACT-06 | Readable summaries | P3 | **Fail** |  |  | D UX-10; no bug ID |

## 16. Server metrics and monitoring

APM vendors and linked dashboards.

| ID | Title | Pri | Type | Pre | Steps | Expected | Automate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| MET-01 | Prometheus validation and test | P2 | functional | P | 1) Integrations → Server metrics → Prometheus. 2) Test an unreachable, an unresolvable and a non-Prometheus address. | Safe messages for each. | `tests/qa/area-d/integ.cjs` |
| MET-02 | Prometheus token sealed | P1 | security | MET-01 | 1) Save with a token. 2) Read DB, API and audit. | Token never stored in clear or returned. | `tests/qa/area-d/integ.cjs` |
| MET-03 | Other vendors validation | P2 | functional | P | 1) Datadog, New Relic, Dynatrace, Azure Monitor: missing keys, bad site, non-integer account, bad tenant. | Each refused clearly. | `tests/qa/area-d/integ.cjs` |
| MET-04 | Plain validation messages | P3 | UI | MET-03 | 1) Read the messages. | No raw pydantic text. | `tests/qa/area-d/integ.cjs` |
| MET-05 | Live vendor connection | P3 | functional | X | 1) Connect a sandbox account. | Metrics appear in the report. | Manual |
| MET-06 | Monitoring links refused | P2 | security | P | 1) Link `javascript:alert(1)` and `https://u:p@grafana.example.com`. | Both refused. | `tests/qa/area-d/mon.cjs` |
| MET-07 | Monitoring links with tokens | P3 | security | P | 1) Link `https://grafana.example.com/d/x?auth_token=SECRET123`. | Refused. | `tests/qa/area-d/mon.cjs` |

**Results: Server metrics and monitoring**

| ID | Title | Priority | 22 Dec result | Bug | Next run | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| MET-01 | Prometheus validation and test | P2 | Pass |  |  |  |
| MET-02 | Prometheus token sealed | P1 | Pass |  |  |  |
| MET-03 | Other vendors validation | P2 | Pass |  |  |  |
| MET-04 | Plain validation messages | P3 | **Fail** |  |  | D UX-14; no bug ID |
| MET-05 | Live vendor connection | P3 | Not tested |  |  | No outside services |
| MET-06 | Monitoring links refused | P2 | Pass |  |  |  |
| MET-07 | Monitoring links with tokens | P3 | **Fail** | D-9 |  |  |

## 17. Integrations and CI publishers

GitHub, Azure, Jenkins, GitLab, custom publishers and the pipeline demo.

| ID | Title | Pri | Type | Pre | Steps | Expected | Automate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| INT-01 | Integrations page | P2 | UI | P | 1) Open each tile, light and dark. | All render with no errors. | `tests/qa/area-d/integ.cjs` |
| INT-02 | GitHub Actions form | P2 | functional | P | 1) Submit empty and bad values. 2) App sign-in. | Validation; "awaiting setup" (503). | `tests/qa/area-d/integ.cjs` |
| INT-03 | Azure Pipelines validation | P2 | functional | P | 1) Bad URL, short token, missing URL. | Clear messages. | `tests/qa/area-d/integ.cjs` |
| INT-04 | Azure error never echoes the token | P1 | security | P | 1) `PUT /api/projects/{id}/azure-pipelines` with `{"url":"https://evil.example.com/o/p","token":"QADFAKETOKEN12345"}`. | 422 body has no token. | `tests/qa/area-d/integ.cjs` |
| INT-05 | Publisher token shown once | P1 | security | P | 1) Create a Jenkins publisher. 2) Reload. | Token shown once, `Cache-Control: no-store`, never listed again. | `tests/qa/area-d/pub.cjs` |
| INT-06 | Publish results | P1 | functional | INT-05 | 1) Publish `data/k6-pass.json` with good, bad, missing token. 2) Garbage file. | 200; 401; 401; clear 422. | `tests/qa/area-d/pub.cjs` |
| INT-07 | Revoke a publisher | P2 | security | INT-05 | 1) Revoke with confirm. 2) Revoke from another project. | Revoked; 404. | `tests/qa/area-d/pub.cjs` |
| INT-08 | CI release gate answer | P2 | functional | INT-06 with a release label | 1) Read the publish reply. | A release decision (for example `needs_evidence`). | `tests/qa/area-d/pub.cjs` |
| INT-09 | Pipeline demo | P3 | functional | P | 1) Try the pipeline connection demo: check, simulate, sample result. | Each works. | `tests/qa/area-d/forms.cjs` |
| INT-10 | Pipeline demo blank fields | P3 | UI | P | 1) Organization/repository = three spaces. 2) Test demo connection. | A message naming the field. | `tests/qa/area-d/forms.cjs` |
| INT-11 | Pipeline run page, unknown id | P3 | UI | S | 1) Open a pipeline run with an unknown id. | "Page unavailable" with a way back. | Manual |
| INT-12 | Git push access token check | P2 | security | P | 1) PUT push access with a bad token. | 422 with no token echoed. | `tests/qa/area-d/integ.cjs` |
| INT-13 | Live GitHub, Azure, Jenkins | P3 | functional | X | 1) Connect sandboxes and trigger. | Runs start and report back. | Manual |

**Results: Integrations and CI publishers**

| ID | Title | Priority | 22 Dec result | Bug | Next run | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| INT-01 | Integrations page | P2 | Pass |  |  |  |
| INT-02 | GitHub Actions form | P2 | **Partial** |  |  | No live test |
| INT-03 | Azure Pipelines validation | P2 | Pass |  |  | Button inline with hint (D UX-13) |
| INT-04 | Azure error never echoes the token | P1 | **Fail** | D-3 |  |  |
| INT-05 | Publisher token shown once | P1 | Pass |  |  |  |
| INT-06 | Publish results | P1 | Pass |  |  |  |
| INT-07 | Revoke a publisher | P2 | Pass |  |  |  |
| INT-08 | CI release gate answer | P2 | Pass |  |  |  |
| INT-09 | Pipeline demo | P3 | Pass |  |  |  |
| INT-10 | Pipeline demo blank fields | P3 | **Fail** | D-10 |  |  |
| INT-11 | Pipeline run page, unknown id | P3 | **Fail** |  |  | D UX-11; no bug ID |
| INT-12 | Git push access token check | P2 | Pass |  |  |  |
| INT-13 | Live GitHub, Azure, Jenkins | P3 | Not tested |  |  | No outside services |

## 18. Import

Import script, result imports and endpoint imports.

| ID | Title | Pri | Type | Pre | Steps | Expected | Automate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| IMP-01 | Import a k6 script | P1 | functional | P | 1) Import script → paste `area-d/data/script.js`. 2) Use this script. 3) Extract editable draft. | Requests, captures, headers, checks, thresholds and a fidelity table. | `tests/qa/area-d/imp.cjs; tests/qa/area-g/k6imp.py` |
| IMP-02 | Oversize script message | P3 | UI | P | 1) Paste a script over 4 MB. 2) Use this script. | Readable size message (no `[object Object]`). | `tests/qa/area-d/big.cjs` |
| IMP-03 | Script upload target check | P3 | security | P | 1) `POST /api/scripts/upload` with `target_base_url` `javascript:alert(1)`. | 422. | `tests/qa/area-g/k6imp.py` |
| IMP-04 | Re-import PerfAgent's own k6 script | P2 | accuracy | EXP-01 | 1) Extract a plan from a generated script with `${randomInt(1,16)}`. | Path kept, or marked changed in fidelity. | `tests/qa/area-g/k6imp.py` |
| IMP-05 | Result imports match | P1 | accuracy | P | 1) Import k6 summary, merged k6, JMeter CSV and XML, Gatling log, Locust CSV. | Report numbers equal the input files. | `tests/qa/area-g/results.py` |
| IMP-06 | Bad result files | P2 | functional | P | 1) Malformed, NaN, DTD, binary, empty. | Clear 422 each. | `tests/qa/area-g/results.py` |
| IMP-07 | One machine's part of a split run | P3 | functional | GIT-07 | 1) Import `perf-results-…-part-1/plain-summary.json`. | Imported as partial, or told to send the merged file. | `tests/qa/area-g/results.py` |
| IMP-08 | Re-import reuses | P3 | functional | IMP-05 | 1) Import the same file again. | No duplicate test. | `tests/qa/area-d/imp.cjs` |
| IMP-09 | Plan from a result | P2 | functional | IMP-05 | 1) Plan from JMeter and Locust results. 2) k6 without paths. 3) A test that has a plan. | New plans; clear 422; 409. | `tests/qa/area-g/results.py` |
| IMP-10 | Endpoint imports | P1 | functional | P | 1) `POST /api/import-endpoints` with OpenAPI (6,000 operations, YAML, Swagger 2, recursive `$ref`), Postman, HAR, cURL, JMX. | 200 with endpoints; cURL secrets masked. | `tests/qa/area-g/imports.py` |
| IMP-11 | Malformed HAR and OpenAPI | P2 | reliability | P | 1) `{"log":[1]}`, an entry with `"request":"x"`, `"url":5`, `"response":"x"`, OpenAPI `"responses":[1]`. | 400 with a message; never 500. | `tests/qa/area-g/imports.py` |
| IMP-12 | Bad result file labels | P3 | UI | P | 1) Import a non-XML `.txt` result. 2) Import with an empty environment. | Messages fit the file; friendly "Enter the environment". | Manual |
| IMP-13 | CI results onto a plan | P2 | functional | T | 1) `POST /api/projects/{id}/ci-results` with merged k6 and JMeter CSV. 2) Unknown plan. | Attached; 404. | `tests/qa/area-g/results.py` |
| IMP-14 | Import from Git in the UI | P2 | functional | A repository with an exported test | 1) Describe → Import from Git. 2) Scan. 3) Import. | Test imported with missing secrets listed. | Manual |

**Results: Import**

| ID | Title | Priority | 22 Dec result | Bug | Next run | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| IMP-01 | Import a k6 script | P1 | Pass |  |  |  |
| IMP-02 | Oversize script message | P3 | **Fail** | D-7 |  |  |
| IMP-03 | Script upload target check | P3 | **Fail** | D-8 |  |  |
| IMP-04 | Re-import PerfAgent's own k6 script | P2 | **Fail** | G-11 |  |  |
| IMP-05 | Result imports match | P1 | Pass |  |  |  |
| IMP-06 | Bad result files | P2 | Pass |  |  |  |
| IMP-07 | One machine's part of a split run | P3 | **Fail** | G-12 |  |  |
| IMP-08 | Re-import reuses | P3 | Pass |  |  |  |
| IMP-09 | Plan from a result | P2 | Pass |  |  |  |
| IMP-10 | Endpoint imports | P1 | Pass |  |  |  |
| IMP-11 | Malformed HAR and OpenAPI | P2 | **Fail** | G-5 |  |  |
| IMP-12 | Bad result file labels | P3 | **Fail** |  |  | D UX-14, UX-15; no bug ID |
| IMP-13 | CI results onto a plan | P2 | Pass |  |  |  |
| IMP-14 | Import from Git in the UI | P2 | Not tested |  |  | Only the library path tested (GIT-15) |

## 19. Exports per tool

k6, JMeter, Gatling and Locust scripts.

| ID | Title | Pri | Type | Pre | Steps | Expected | Automate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| EXP-01 | k6 basic script | P1 | functional | P | 1) Plan with GET/POST, captures, checks, tags, thresholds. 2) Generate. 3) `k6 inspect`. 4) Run 12 s on 8010. | Inspect passes; checks 100%. | `tests/qa/area-g/build.py` |
| EXP-02 | k6 data file each row once | P1 | functional | users.csv | 1) Generate with unique rows. 2) Run. | Login capture and Bearer header work; stops when rows run out. | `tests/qa/area-g/build.py` |
| EXP-03 | k6 made rows | P2 | functional | Made-rows spec | 1) Generate. 2) run-tests.sh. | Rows made on the runner; pass. | `tests/qa/area-g/build.py` |
| EXP-04 | k6 sign-in with TOTP | P1 | functional | P | 1) Sign-in plan with a seed from a column and from env. 2) Generate. | Script reads the seed; password listed as required secret. | `tests/qa/area-g/build.py` |
| EXP-05 | k6 TOTP end to end | P2 | functional | Shop restarted with `/auth/mfa` | 1) Run against `mfa001@practice.test`. | Logins succeed. | Manual |
| EXP-06 | k6 browser capture | P2 | functional | P | 1) Plan with browser sign-in capture. 2) Export. 3) `python3 -I browser_sign_in.py`. | Fails cleanly with no password in output. | `tests/qa/area-g/build.py` |
| EXP-07 | k6 bypass header | P1 | security | P | 1) Plan with a bypass header. 2) Generate. | `__ENV.PERF_FILL_BOT_BYPASS`; listed as required secret. | `tests/qa/area-g/build.py` |
| EXP-08 | k6 browser pages and journeys | P2 | functional | P | 1) Generate with a browser journey. | Script valid; CI export says browser checks are left out. | `tests/qa/area-g/build.py` |
| EXP-09 | k6 executors | P2 | functional | P | 1) Constant rate, rate stages, shared iterations. 2) Run on 8010. | Executors correct. | `tests/qa/area-g/build.py` |
| EXP-10 | No secrets in k6 scripts | P1 | security | EXP-01–09 | 1) grep scripts for `Practice-123` and seeds. | None. | `tests/qa/area-g/build.py` |
| EXP-11 | k6 smoke form | P3 | functional | EXP-01 | 1) `k6 run --vus 1 --iterations 1 loadtest.js`. | Runs, or the header explains the smoke tier. | Manual |
| EXP-12 | JMeter status checks | P1 | accuracy | Step with `status < 400` | 1) Generate JMeter. | A less-than-400 check (or a listed gap). | `tests/qa/area-g/build.py` |
| EXP-13 | JMeter target port | P2 | functional | EXP-12 | 1) Read the JMX. | Port 8010 on samplers or HTTP Request Defaults. | `tests/qa/area-g/build.py` |
| EXP-14 | JMeter file valid | P2 | functional | EXP-12 | 1) `xmllint` the JMX. 2) Try unsupported features. | Well-formed; clear 400 for unsupported. | `tests/qa/area-g/build.py` |
| EXP-15 | Gatling checks | P1 | accuracy | EXP-12 | 1) Generate Gatling. | `status < 400` kept; `jsonPath exists` correct. | `tests/qa/area-g/build.py` |
| EXP-16 | Gatling `#{}` escaped | P3 | security | P | 1) Step path or body with `#{PWNED}`. | Rendered as literal text. | `tests/qa/area-e/inj.py` |
| EXP-17 | Locust bypass and rule scope | P2 | functional | Plan with bypass and step rules | 1) Generate Locust. | Bypass header sent or gap listed; step rules scoped or listed. | `tests/qa/area-g/build.py` |
| EXP-18 | Run with real JMeter, Gatling, Locust | P3 | functional | Tools installed | 1) Run each export 10 s on 8010. | Runs pass. | Manual |
| EXP-19 | Script injection | P1 | security | S | 1) 13 payloads in names, paths, headers, bodies. 2) Render all 4 tools. | Marker only inside strings; k6 `node --check`, Locust compiles, JMX parses. | `tests/qa/area-e/inj.py` |

**Results: Exports per tool**

| ID | Title | Priority | 22 Dec result | Bug | Next run | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| EXP-01 | k6 basic script | P1 | Pass |  |  |  |
| EXP-02 | k6 data file each row once | P1 | Pass |  |  |  |
| EXP-03 | k6 made rows | P2 | Pass |  |  |  |
| EXP-04 | k6 sign-in with TOTP | P1 | Pass |  |  |  |
| EXP-05 | k6 TOTP end to end | P2 | Not tested |  |  | Old shop build |
| EXP-06 | k6 browser capture | P2 | Pass |  |  | Misleading "Check Chrome" hint on HTTP 422 |
| EXP-07 | k6 bypass header | P1 | Pass |  |  |  |
| EXP-08 | k6 browser pages and journeys | P2 | Pass |  |  |  |
| EXP-09 | k6 executors | P2 | Pass |  |  |  |
| EXP-10 | No secrets in k6 scripts | P1 | Pass |  |  |  |
| EXP-11 | k6 smoke form | P3 | **Fail** |  |  | No default export (G §4); no bug ID |
| EXP-12 | JMeter status checks | P1 | **Fail** | G-3 |  |  |
| EXP-13 | JMeter target port | P2 | **Fail** | G-6 |  |  |
| EXP-14 | JMeter file valid | P2 | Pass |  |  |  |
| EXP-15 | Gatling checks | P1 | **Fail** | G-3 |  |  |
| EXP-16 | Gatling `#{}` escaped | P3 | **Fail** | E-6 |  |  |
| EXP-17 | Locust bypass and rule scope | P2 | **Fail** | G-7 |  |  |
| EXP-18 | Run with real JMeter, Gatling, Locust | P3 | Not tested |  |  | Tools not installed |
| EXP-19 | Script injection | P1 | Pass |  |  |  |

## 20. Git/CI framework

Framework zip, CI templates, Git push and import.

| ID | Title | Pri | Type | Pre | Steps | Expected | Automate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| GIT-01 | Framework zip contents | P1 | functional | EXP-01 | 1) `POST /api/scripts/{id}/export/zip` with every CI. | Workflow, Jenkinsfile, Azure, GitLab, README, config, scripts, tests. | `tests/qa/area-g/export.py` |
| GIT-02 | Files are valid | P1 | functional | GIT-01 | 1) `yaml.safe_load`, `py_compile -I`, `bash -n`. | All pass. | `tests/qa/area-g/export.py` |
| GIT-03 | Sign-in plan with default rate | P1 | functional | Sign-in plan, rate unset | 1) Generate. 2) Export zip. | Zip, not 409. | `tests/qa/area-g/signin2.py` |
| GIT-04 | Made-rows env secret in CI | P1 | security | Made rows with an env column | 1) Export. 2) Read X-Required-Secrets and the CI files. | Listed and mapped into every CI job. | `tests/qa/area-g/envcol.py` |
| GIT-05 | GitLab image has python3 | P1 | functional | Made-rows export | 1) `docker run --network none grafana/k6:<pinned> sh scripts/run-tests.sh made-rows dev`. | Rows made; test runs. | Manual |
| GIT-06 | run-tests.sh on the shop | P1 | functional | GIT-01 | 1) Run plain, made rows, env column, a region segment against 8010. | All pass. | `tests/qa/area-g/export.py` |
| GIT-07 | Split and merge | P2 | accuracy | GIT-01 | 1) PERFAGENT_PARTS=2. 2) merge_k6.py. | Requests and VUs summed (for example 30+21=51). | `tests/qa/area-g/export.py` |
| GIT-08 | Helpers use the standard library | P2 | functional | GIT-01 | 1) `python3 -I scripts/make_data.py` and `browser_sign_in.py`. | Run with no extra packages. | `tests/qa/area-g/export.py` |
| GIT-09 | Leak scan | P1 | security | GIT-01 | 1) grep the zip for header, bypass and sign-in secrets. | None; `.gitignore` covers results, .env, data. | `tests/qa/area-g/export.py` |
| GIT-10 | Body and query secrets | P1 | security | Uploaded script with `password:'Practice-123'`; step query `api_key=QUERYSECRET555` | 1) Export. | Warned or moved to env. | `tests/qa/area-g/k6imp.py` |
| GIT-11 | Git import fills step secrets | P2 | security | Step header `Authorization` exported | 1) Import with the secret supplied. | Step header filled or reported missing. | `tests/qa/area-g/gitpub.py` |
| GIT-12 | Unique run tag on Jenkins and GitLab | P2 | functional | Made-rows export | 1) `BUILD_NUMBER=333` and `CI_PIPELINE_ID=444` with make_data.py. | Tag differs per run. | Manual |
| GIT-13 | Scan lists all secrets | P3 | security | Bypass test pushed | 1) Scan and import. | Bypass and sign-in secrets listed. | `tests/qa/area-g/gitpub.py` |
| GIT-14 | Zip returns warnings | P3 | functional | Bypass, made-rows, regions tests | 1) Export zip. | Same warnings as Git push. | `tests/qa/area-g/export.py` |
| GIT-15 | Push, re-push, scan, import | P2 | functional | Local bare repo | 1) Push. 2) Push unchanged. 3) Scan. 4) Import. | 3 commits; no-op re-push; round trip. | `tests/qa/area-g/gitpub.py` |
| GIT-16 | Git URL validation | P1 | security | P | 1) `file://`, `ext::`, `-oProxyCommand`, `--upload-pack`, credentials in URL. | All refused. | `tests/qa/area-g/gitpub.py` |
| GIT-17 | Name slugs | P3 | security | P | 1) Test names `../evil`, `.github`, unicode; unknown CI. | Sanitised or refused clearly. | `tests/qa/area-g/export.py` |
| GIT-18 | Regions export | P2 | functional | Project with 3 regions | 1) Export. | Matrix and segments correct (2:1 weight). | `tests/qa/area-g/regions.py` |
| GIT-19 | Push to a real repository | P2 | functional | X | 1) Push through the API to a sandbox repo. | Commit lands. | Manual |
| GIT-20 | include_data warning | P3 | security | Data with seed and password columns | 1) Export with include_data. | Warning names seed/password columns. | Manual |

**Results: Git/CI framework**

| ID | Title | Priority | 22 Dec result | Bug | Next run | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| GIT-01 | Framework zip contents | P1 | Pass |  |  |  |
| GIT-02 | Files are valid | P1 | Pass |  |  |  |
| GIT-03 | Sign-in plan with default rate | P1 | **Fail** | G-1 |  |  |
| GIT-04 | Made-rows env secret in CI | P1 | **Fail** | G-2 |  |  |
| GIT-05 | GitLab image has python3 | P1 | **Fail** | G-4 |  |  |
| GIT-06 | run-tests.sh on the shop | P1 | Pass |  |  |  |
| GIT-07 | Split and merge | P2 | Pass |  |  |  |
| GIT-08 | Helpers use the standard library | P2 | Pass |  |  |  |
| GIT-09 | Leak scan | P1 | Pass |  |  |  |
| GIT-10 | Body and query secrets | P1 | **Fail** | G-8 |  |  |
| GIT-11 | Git import fills step secrets | P2 | **Fail** | G-9 |  |  |
| GIT-12 | Unique run tag on Jenkins and GitLab | P2 | **Fail** | G-10 |  |  |
| GIT-13 | Scan lists all secrets | P3 | **Fail** | G-13 |  |  |
| GIT-14 | Zip returns warnings | P3 | **Fail** | G-14 |  |  |
| GIT-15 | Push, re-push, scan, import | P2 | Pass |  |  |  |
| GIT-16 | Git URL validation | P1 | Pass |  |  |  |
| GIT-17 | Name slugs | P3 | Pass |  |  |  |
| GIT-18 | Regions export | P2 | Pass |  |  |  |
| GIT-19 | Push to a real repository | P2 | Not tested |  |  | No outside services |
| GIT-20 | include_data warning | P3 | **Partial** |  |  | Generic warning only (G §4) |

## 21. Administration

Admin token, overview and AI settings.

| ID | Title | Pri | Type | Pre | Steps | Expected | Automate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ADM-01 | Admin token gate | P1 | security | ADMIN_API_TOKEN set | 1) Administration with empty, wrong, right token. | 403, 403, 200. | `tests/qa/area-d/admin.cjs` |
| ADM-02 | Overview numbers | P2 | accuracy | ADM-01 | 1) Compare runs, requests and pass rate with Runs. | Match. | `tests/qa/area-d/admin.cjs` |
| ADM-03 | Non-ASCII admin header | P3 | security | ADM-01 | 1) `X-PerfAgent-Admin: é`. | 403, never 500. | `tests/qa/area-e/admin_local.py` |
| ADM-04 | AI settings show no keys | P1 | security | S | 1) AI settings. 2) Test a model with no key. | No key in UI or API; "OPENAI_API_KEY is not set". | `tests/qa/area-d/admin.cjs` |
| ADM-05 | Empty token prompt | P3 | UI | S | 1) Load overview with an empty token. | "Enter the admin token" without a server call. | `tests/qa/area-d/admin.cjs` |
| ADM-06 | Timings API | P3 | functional | S | 1) `GET /api/timings`. | Route timings returned. | Manual |

**Results: Administration**

| ID | Title | Priority | 22 Dec result | Bug | Next run | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| ADM-01 | Admin token gate | P1 | Pass |  |  |  |
| ADM-02 | Overview numbers | P2 | Pass |  |  |  |
| ADM-03 | Non-ASCII admin header | P3 | **Fail** | E-3 |  |  |
| ADM-04 | AI settings show no keys | P1 | Pass |  |  |  |
| ADM-05 | Empty token prompt | P3 | **Fail** |  |  | D UX-12; no bug ID |
| ADM-06 | Timings API | P3 | Pass |  |  |  |

## 22. Organizations/hosted

Hosted mode, roles, invitations, export and deletion. Use the in-process harness.

| ID | Title | Pri | Type | Pre | Steps | Expected | Automate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ORG-01 | Gateway checks | P1 | security | H | 1) No headers. 2) Wrong secret. 3) Assurance not `mfa`. 4) Two emails. | 401, 401, 403, 401. | `tests/qa/area-e/roles.py` |
| ORG-02 | Roles matrix | P1 | security | H | 1) 22 routes as viewer, member, admin, owner. | Matches the access table. | `tests/qa/area-e/roles.py` |
| ORG-03 | Viewers and AI routes | P2 | security | H | 1) Viewer `POST /api/scripts/explain`. | 403. | `tests/qa/area-e/roles.py` |
| ORG-04 | Cross-organization ids | P1 | security | H, two orgs | 1) Org A owner reads org B's project, plan, run ids. | 404 everywhere. | `tests/qa/area-e/roles.py` |
| ORG-05 | Invitation rules | P1 | security | H | 1) Reuse, expired, wrong email, member invites, admin invites owner, last owner demoted. | 404, 404, 403, 403, 403, 409. | `tests/qa/area-e/roles.py` |
| ORG-06 | Invitation bound to email | P1 | security | H, gateway sends no email | 1) Owner invites `dana@x.com`. 2) Another user accepts the token. | Refused. | `tests/qa/area-e/roles.py` |
| ORG-07 | Export removes all secrets | P2 | security | H, settings with `api_key`, header `Authorization` | 1) `GET /api/organization/export`. | No secret values. | `tests/qa/area-e/roles.py` |
| ORG-08 | Organization deletion | P2 | functional | H | 1) Non-owner. 2) No slug. 3) Schedule. 4) Cancel. | 403; 422; scheduled banner; cancelled. | `tests/qa/area-e/roles.py` |
| ORG-09 | Limits owner-only | P2 | security | H | 1) Save limits as admin, then owner. | 403, then saved. | `tests/qa/area-e/roles.py` |
| ORG-10 | Organization screens in the browser | P2 | functional | Hosted dev gateway (testing guide §11) on a spare port | 1) Create org, invite Dana, accept, export, schedule and cancel deletion. | Dana sees only Acme. | Manual |
| ORG-11 | Invitation rate limit | P2 | security | H | 1) 11 accepts in a minute. | 11th gets 429 with Retry-After. | `tests/qa/area-e/rl.py` |
| ORG-12 | Hosted WebSocket | P3 | security | H | 1) Open a WebSocket. | Closed with 1008. | `tests/qa/area-e/roles.py` |
| ORG-13 | PostgreSQL row-level security | P2 | security | Throw-away PostgreSQL | 1) Run the cross-org suite on PostgreSQL. | All isolated. | Manual |

**Results: Organizations/hosted**

| ID | Title | Priority | 22 Dec result | Bug | Next run | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| ORG-01 | Gateway checks | P1 | Pass |  |  |  |
| ORG-02 | Roles matrix | P1 | Pass |  |  |  |
| ORG-03 | Viewers and AI routes | P2 | **Fail** | E-4 |  |  |
| ORG-04 | Cross-organization ids | P1 | Pass |  |  |  |
| ORG-05 | Invitation rules | P1 | Pass |  |  |  |
| ORG-06 | Invitation bound to email | P1 | **Fail** | E-1 |  |  |
| ORG-07 | Export removes all secrets | P2 | **Fail** | E-2 |  |  |
| ORG-08 | Organization deletion | P2 | Pass |  |  |  |
| ORG-09 | Limits owner-only | P2 | Pass |  |  |  |
| ORG-10 | Organization screens in the browser | P2 | Not tested |  |  | Local mode only on 22 Dec |
| ORG-11 | Invitation rate limit | P2 | Pass |  |  |  |
| ORG-12 | Hosted WebSocket | P3 | Pass |  |  |  |
| ORG-13 | PostgreSQL row-level security | P2 | Not tested |  |  |  |

## 23. Share links

Read-only client links (F7). Use the in-process harness.

| ID | Title | Pri | Type | Pre | Steps | Expected | Automate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SHR-01 | Create a link | P1 | security | H, member | 1) Create a run link. | Path shown once; only the sha256 stored. | `tests/qa/area-e/f7.py` |
| SHR-02 | Viewer limits | P1 | security | H, viewer | 1) Create, revoke, list. | 404/403; list has no token or path. | `tests/qa/area-e/f7.py` |
| SHR-03 | Expiry validation | P2 | functional | H | 1) `expires_days` 0, 91, −1, 7.5, null. | All refused. | `tests/qa/area-e/f7.py` |
| SHR-04 | Expiry type is strict | P3 | security | H | 1) `expires_days` `true` and `"7"`. | Refused. | `tests/qa/area-e/f7.py` |
| SHR-05 | Public page content | P1 | security | SHR-01 | 1) Open the link. 2) Search for ids. 3) XSS fields. | No ids; everything escaped; one hashed script. | `tests/qa/area-e/f7.py` |
| SHR-06 | Uniform 404 | P1 | security | SHR-01 | 1) Unknown, swapped case, revoked, sharing off, project deleted, org scheduled for deletion. | Byte-identical 404 with the same headers. | `tests/qa/area-e/f7.py` |
| SHR-07 | Malformed paths | P3 | security | H | 1) `/share/<42 chars>`, trailing `/`, `/x`, `%2F`. | Same uniform 404. | `tests/qa/area-e/f7.py` |
| SHR-08 | Sharing switch | P2 | functional | H | 1) Member turns off. 2) Owner turns off, then on. | 403; link 404 then works again. | `tests/qa/area-e/f7.py` |
| SHR-09 | Share rate limit | P2 | security | H | 1) 31 opens from one address; then another address; then `X-Forwarded-For`. | 429; 200; header ignored. | `tests/qa/area-e/rl.py` |
| SHR-10 | Token not logged | P1 | security | H | 1) Open a link. 2) Read access log and audit. | Token hidden. | `tests/qa/area-e/rl.py` |
| SHR-11 | Share headers | P1 | security | SHR-01 | 1) Read headers on 200 and 404. | no-store private, X-Robots-Tag, no-referrer, CSP frame-ancestors none. | `tests/qa/area-e/f7.py` |
| SHR-12 | Release comparison link | P2 | functional | H | 1) Create a releases link. 2) Open it. | Releases page, escaped. | `tests/qa/area-e/f7.py` |
| SHR-13 | Share dialog in a hosted browser | P2 | functional | Hosted dev gateway | 1) Make link, copy, revoke in the UI. 2) Double-click Make link. | One link; revoke works. | Manual |

**Results: Share links**

| ID | Title | Priority | 22 Dec result | Bug | Next run | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| SHR-01 | Create a link | P1 | Pass |  |  |  |
| SHR-02 | Viewer limits | P1 | Pass |  |  |  |
| SHR-03 | Expiry validation | P2 | Pass |  |  |  |
| SHR-04 | Expiry type is strict | P3 | **Fail** | E-7 |  |  |
| SHR-05 | Public page content | P1 | Pass |  |  |  |
| SHR-06 | Uniform 404 | P1 | Pass |  |  |  |
| SHR-07 | Malformed paths | P3 | **Fail** | E-8 |  |  |
| SHR-08 | Sharing switch | P2 | Pass |  |  |  |
| SHR-09 | Share rate limit | P2 | Pass |  |  |  |
| SHR-10 | Token not logged | P1 | Pass |  |  |  |
| SHR-11 | Share headers | P1 | Pass |  |  |  |
| SHR-12 | Release comparison link | P2 | Pass |  |  |  |
| SHR-13 | Share dialog in a hosted browser | P2 | Not tested |  |  | Local mode only on 22 Dec |

## 24. Security

Headers, origin checks, XSS, SSRF, secrets and fuzzing.

| ID | Title | Pri | Type | Pre | Steps | Expected | Automate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SEC-01 | Page security headers | P1 | security | S | 1) `curl -sD- -o/dev/null` on `/`, `/workspace`. | CSP, XFO DENY, nosniff, Referrer-Policy, Permissions-Policy, COOP, CORP. | Manual (curl) |
| SEC-02 | API no-store | P2 | security | S | 1) Headers of `/api/projects` and a 404. | `Cache-Control: no-store`. | Manual (curl) |
| SEC-03 | Download headers | P2 | security | R | 1) Headers of report HTML and PDF. | Content-Disposition, nosniff, no-store, safe file name. | Manual (curl) |
| SEC-04 | CORS | P1 | security | S | 1) Request with `Origin: https://evil.example`; preflight. | No Access-Control-Allow-Origin; 405. | Manual (curl) |
| SEC-05 | Write protection | P1 | security | S | 1) POST with foreign Origin, `null`, two Origins, `Sec-Fetch-Site: cross-site`, text/plain. | 403 each. | Manual (curl) |
| SEC-06 | DNS rebinding | P1 | security | S | 1) Host `evil.example`, `127.0.0.1.nip.io`, `127.1`, `2130706433`, empty. | 400 each; loopback names 200. | Manual (curl) |
| SEC-07 | Stored XSS in pages | P1 | security | S | 1) Seed XSS names. 2) Visit projects, tests, runs, timeline, settings, activity, legacy. | 0 injected elements, 0 dialogs. | `tests/qa/area-e/seed_xss.py, xss_browser.cjs` |
| SEC-08 | XSS in reports and downloads | P1 | security | SEC-07 | 1) Client report with `?client=` XSS, downloads, share snapshot. | Escaped. | `tests/qa/area-e/seed_xss2.py` |
| SEC-09 | Path traversal | P1 | security | S | 1) Data names `../`, `..\`, absolute, `C:\`, NUL, `loadtest.js`, 300 chars; upload `../../etc/passwd`. | Refused. | `tests/qa/area-e/paths.py` |
| SEC-10 | Data-file name hardening | P3 | security | S | 1) Names `.env`, `-rf.csv`, U+202E. | Refused. | `tests/qa/area-e/paths.py` |
| SEC-11 | SSRF in local mode | P1 | security | S | 1) Try request with `file://`, `gopher://`, credentials in URL. | 422. | Manual (curl) |
| SEC-12 | SSRF in hosted mode | P1 | security | H | 1) Verify targets 169.254.169.254, `::ffff:` mapped, 127.0.0.1, `localhost.`, hex, decimal, 10/8, fd00::/8. | All refused. | `tests/qa/area-e/ssrf_h.py` |
| SEC-13 | No planted secret leaks | P1 | security | H with sentinel keys | 1) Every GET route with and without an org header. | 0 sentinels in bodies or headers. | `tests/qa/area-e/secrets_h.py` |
| SEC-14 | API fuzz | P1 | reliability | S | 1) Every route: unknown ids, no body, `{}`, wrong types, broken JSON. | 0 server errors (500). | `tests/qa/area-e/fuzz.py` |
| SEC-15 | Oversized bodies | P2 | reliability | S | 1) 30 MB JSON, 100k-deep JSON, 60 MB upload. | 422, 400, 413. | Manual (curl) |
| SEC-16 | AI rate limit | P2 | security | H | 1) 31 AI calls in a minute. | 31st gets 429. | `tests/qa/area-e/rl.py` |
| SEC-17 | Dependency audit | P2 | security | S | 1) `npm audit --omit=dev --prefix frontend`. 2) `pip-audit`. | 0 issues. | Manual |
| SEC-18 | Chat database follows DATABASE_URL | P2 | security | Scratch server | 1) `lsof -p <pid> \| grep chat`. | Chat file is inside the scratch folder. | Manual |

**Results: Security**

| ID | Title | Priority | 22 Dec result | Bug | Next run | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| SEC-01 | Page security headers | P1 | Pass |  |  |  |
| SEC-02 | API no-store | P2 | Pass |  |  |  |
| SEC-03 | Download headers | P2 | Pass |  |  |  |
| SEC-04 | CORS | P1 | Pass |  |  |  |
| SEC-05 | Write protection | P1 | Pass |  |  |  |
| SEC-06 | DNS rebinding | P1 | Pass |  |  |  |
| SEC-07 | Stored XSS in pages | P1 | Pass |  |  |  |
| SEC-08 | XSS in reports and downloads | P1 | Pass |  |  |  |
| SEC-09 | Path traversal | P1 | Pass |  |  |  |
| SEC-10 | Data-file name hardening | P3 | **Fail** |  |  | Accepted (E §5 hardening); no bug ID |
| SEC-11 | SSRF in local mode | P1 | Pass |  |  |  |
| SEC-12 | SSRF in hosted mode | P1 | Pass |  |  |  |
| SEC-13 | No planted secret leaks | P1 | Pass |  |  |  |
| SEC-14 | API fuzz | P1 | Pass |  |  | Fuzzer resets org limits; run last |
| SEC-15 | Oversized bodies | P2 | Pass |  |  |  |
| SEC-16 | AI rate limit | P2 | Pass |  |  |  |
| SEC-17 | Dependency audit | P2 | **Partial** |  |  | pip-audit not installed |
| SEC-18 | Chat database follows DATABASE_URL | P2 | **Fail** |  |  | Uses repo-root `perfagent_chat.db` (README §6); no bug ID |

## 25. Performance

Speed of PerfAgent itself and accuracy of load results.

| ID | Title | Pri | Type | Pre | Steps | Expected | Automate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| PRF-01 | Responses compressed | P1 | performance | S | 1) `curl -sD- -o/dev/null -H 'Accept-Encoding: gzip, br' $QA_BASE/assets/<main>.js`. | `Content-Encoding` set. | Manual (curl) |
| PRF-02 | First load on Slow 4G | P2 | performance | S | 1) `node routes.cjs slow4g 2`. | Landing and workspace ready under 4 s. | `tests/qa/area-f/routes.cjs` |
| PRF-03 | Routes fast locally | P2 | performance | Sample project | 1) `node routes.cjs normal 3`. | Every route ready under 500 ms. | `tests/qa/area-f/routes.cjs` |
| PRF-04 | Routes on a slow CPU | P3 | performance | Sample project | 1) `node routes.cjs cpu4 3`. | Ready under 2 s. | `tests/qa/area-f/routes.cjs` |
| PRF-05 | Projects list queries | P2 | performance | 20+ projects | 1) Read `Server-Timing` of `GET /api/projects`. | Constant query count. | Manual (curl) |
| PRF-06 | Plans list queries | P2 | performance | 60+ plans | 1) Read `Server-Timing` of `GET /api/plans`. | Constant query count. | Manual (curl) |
| PRF-07 | No duplicate calls | P3 | performance | S | 1) Count API calls per page load. | One fetch per resource. | `tests/qa/area-f/routes.cjs` |
| PRF-08 | Idle polling | P3 | performance | S | 1) `node idle.cjs /workspace 180`. | ≤ 12 requests a minute; one external-runs poller. | `tests/qa/area-f/idle.cjs` |
| PRF-09 | Health route under load | P3 | performance | Sample project | 1) `k6 run -e QA_SAMPLE_PROJECT=… api.js` with 10 VUs. | `/api/health` p95 in line with other routes. | `tests/qa/area-f/api.js` |
| PRF-10 | Uploads do not block others | P3 | performance | 100,000-row CSV | 1) `python3 upload_probe.py <csv>`. | Other requests stay under 100 ms. | `tests/qa/area-f/upload_probe.py` |
| PRF-11 | Main bundle size | P3 | performance | Built SPA | 1) `ls -l src/perfagent/web/spa/assets/index-*.js`. | Not above the last recorded size (824 KB). | Manual |
| PRF-12 | API at 10 clients | P2 | performance | Sample project | 1) `api.js` with 10 VUs, 30 s. | 0 errors; key routes p95 under 100 ms. | `tests/qa/area-f/api.js` |
| PRF-13 | Large data | P2 | performance | S | 1) Upload 100,000-row CSV. 2) Make rows 100,000 × 12. | Under 1 s each. | `tests/qa/area-f/upload_probe.py` |
| PRF-14 | Large plan | P2 | performance | 50-request plan | 1) Create, load, approve, open Review. | Review ready under 1.5 s. | `tests/qa/area-f/rel.cjs` |
| PRF-15 | No memory leak | P2 | reliability | S | 1) `node idle.cjs /workspace 600`. | Heap after GC levels off (about 5 MB). | `tests/qa/area-f/idle.cjs` |
| PRF-16 | Results equal k6 | P1 | accuracy | Accuracy plan (GET /products, GET /search 401) | 1) `python3 accrun.py`. 2) Compare report with k6 summary. | Requests, error rate, p90/p95/p99, max, req/s equal. | `tests/qa/area-f/accrun.py` |
| PRF-17 | Results equal shop counters | P1 | accuracy | PRF-16 | 1) Compare `/practice/stats` before and after. | `/search 401` count equals failed requests. | `tests/qa/area-f/accrun.py` |
| PRF-18 | Concurrent runs stay apart | P1 | accuracy | Two runs at once | 1) Start two runs together. 2) Compare each with its k6 summary. | Exact for both. | `tests/qa/area-f/accrun.py` |
| PRF-19 | Histogram mode accuracy | P3 | accuracy | A run with > 10,000 samples per series | 1) Compare with k6 raw output. | Within stated error. | Manual |
| PRF-20 | Large history | P3 | performance | 300+ runs seeded | 1) Time Runs, Dashboard, Home. | Ready under 1 s. | Manual |

**Results: Performance**

| ID | Title | Priority | 22 Dec result | Bug | Next run | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| PRF-01 | Responses compressed | P1 | **Fail** | F-1 |  |  |
| PRF-02 | First load on Slow 4G | P2 | **Fail** | F-1 |  |  |
| PRF-03 | Routes fast locally | P2 | Pass |  |  |  |
| PRF-04 | Routes on a slow CPU | P3 | Pass |  |  |  |
| PRF-05 | Projects list queries | P2 | **Fail** | F-2 |  |  |
| PRF-06 | Plans list queries | P2 | **Fail** | F-3 |  |  |
| PRF-07 | No duplicate calls | P3 | **Fail** | F-4 |  |  |
| PRF-08 | Idle polling | P3 | **Fail** | F-5 |  |  |
| PRF-09 | Health route under load | P3 | **Fail** | F-6 |  |  |
| PRF-10 | Uploads do not block others | P3 | **Fail** | F-7 |  |  |
| PRF-11 | Main bundle size | P3 | **Fail** | F-8 |  |  |
| PRF-12 | API at 10 clients | P2 | Pass |  |  |  |
| PRF-13 | Large data | P2 | Pass |  |  |  |
| PRF-14 | Large plan | P2 | Pass |  |  |  |
| PRF-15 | No memory leak | P2 | Pass |  |  |  |
| PRF-16 | Results equal k6 | P1 | Pass |  |  |  |
| PRF-17 | Results equal shop counters | P1 | Pass |  |  |  |
| PRF-18 | Concurrent runs stay apart | P1 | Pass |  |  |  |
| PRF-19 | Histogram mode accuracy | P3 | Not tested |  |  | Needs more load than allowed |
| PRF-20 | Large history | P3 | Not tested |  |  |  |

## 26. Accessibility

Keyboard, focus, labels and contrast.

| ID | Title | Pri | Type | Pre | Steps | Expected | Automate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A11Y-01 | Skip link | P2 | accessibility | S | 1) Press Tab once on Home. | Skip link first, with a ring. | `tests/qa/area-a/kbd.cjs` |
| A11Y-02 | Visible focus | P1 | accessibility | S | 1) Tab through Home, header and sidebar. | Every stop has a visible 2 px ring. | `tests/qa/area-a/kbd.cjs` |
| A11Y-03 | Upload logo focus | P3 | accessibility | P | 1) Settings → Client report branding. 2) Tab from Footer line. | Upload logo… shows a ring. | `tests/qa/area-a/kbd.cjs` |
| A11Y-04 | Dialogs return focus | P2 | accessibility | S | 1) Open and Esc: search, shortcuts, help, bell, account. | Each closes and returns focus. | `tests/qa/area-a/esc.cjs` |
| A11Y-05 | Usage and limits returns focus | P3 | accessibility | S | 1) Account → Usage and limits → Esc. | Focus on the account chip. | `tests/qa/area-a/acct.cjs` |
| A11Y-06 | Names and labels | P1 | accessibility | P | 1) Run the a11y probe on every main screen. | Labelled inputs, named buttons, img alt, no duplicate ids. | `tests/qa/area-a/header.cjs (lib.cjs a11y)` |
| A11Y-07 | Public button contrast | P2 | accessibility | S | 1) Contrast sweep on `/` and `/sign-in`. | 4.5:1 or more. | `tests/qa/area-a/contrast.cjs` |
| A11Y-08 | Workspace contrast | P1 | accessibility | P | 1) Contrast sweep on 7 screens, light and dark. | 0 failures. | `tests/qa/area-a/contrast.cjs` |
| A11Y-09 | Mobile drawer | P2 | accessibility | S | 1) At 390 px open the drawer, Tab, Esc. | Tab trapped; Esc closes; hidden when closed. | `tests/qa/area-a/drawer.cjs` |
| A11Y-10 | Form errors tied to fields | P2 | accessibility | S | 1) Save New project with a bad URL. | `aria-invalid` and focus on the field. | `tests/qa/area-a/proj1.cjs` |
| A11Y-11 | Unique ids in Describe | P2 | accessibility | DSC-02 | 1) Try them on my site. 2) Check duplicate ids. | No duplicate ids; labels pair. | `tests/qa/area-b/s09.cjs` |
| A11Y-12 | Status not by colour alone | P2 | accessibility | R | 1) Read status pills. | Text: Passed, Failed, Inconclusive. | Manual |
| A11Y-13 | Charts by keyboard | P2 | accessibility | R | 1) Focus a chart; arrow keys. 2) Show as table. | Readings announced; table matches. | Manual |
| A11Y-14 | Screen reader pass | P2 | accessibility | VoiceOver | 1) Describe → Report with VoiceOver. | Every step usable. | Manual |
| A11Y-15 | Zoom and reduced motion | P3 | accessibility | S | 1) 200% zoom. 2) Reduced motion on. | No clipping; no animation. | Manual |
| A11Y-16 | Hidden file inputs labelled | P3 | accessibility | DSC-01 | 1) Check `#importFile`, `#dataFile`. | Each has a label. | Manual |

**Results: Accessibility**

| ID | Title | Priority | 22 Dec result | Bug | Next run | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| A11Y-01 | Skip link | P2 | Pass |  |  |  |
| A11Y-02 | Visible focus | P1 | Pass |  |  |  |
| A11Y-03 | Upload logo focus | P3 | **Fail** | A-5 |  |  |
| A11Y-04 | Dialogs return focus | P2 | Pass |  |  |  |
| A11Y-05 | Usage and limits returns focus | P3 | **Fail** | A-6 |  |  |
| A11Y-06 | Names and labels | P1 | Pass |  |  |  |
| A11Y-07 | Public button contrast | P2 | **Fail** | A-2 |  |  |
| A11Y-08 | Workspace contrast | P1 | Pass |  |  |  |
| A11Y-09 | Mobile drawer | P2 | Pass |  |  |  |
| A11Y-10 | Form errors tied to fields | P2 | **Fail** |  |  | A U-3; no bug ID |
| A11Y-11 | Unique ids in Describe | P2 | **Fail** | B-5 |  |  |
| A11Y-12 | Status not by colour alone | P2 | Pass |  |  |  |
| A11Y-13 | Charts by keyboard | P2 | Not tested |  |  |  |
| A11Y-14 | Screen reader pass | P2 | Not tested |  |  |  |
| A11Y-15 | Zoom and reduced motion | P3 | Not tested |  |  |  |
| A11Y-16 | Hidden file inputs labelled | P3 | Not tested |  |  | Flagged by area A |

## 27. Responsive/themes

Screen widths, light and dark, browsers.

| ID | Title | Pri | Type | Pre | Steps | Expected | Automate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| RSP-01 | No horizontal scroll | P1 | UI | P | 1) Home, Projects, Settings at 1440, 1024, 768, 390. | No horizontal scroll or clipped buttons. | `tests/qa/area-a/resp.cjs` |
| RSP-02 | Dark theme on every main screen | P1 | UI | R | 1) Screenshot each main screen in dark. | Clean, readable. | `tests/qa/area-d/shots.cjs` |
| RSP-03 | Status bar at 1024 | P3 | UI | S | 1) Home at 1024. | One line. | `tests/qa/area-a/resp.cjs` |
| RSP-04 | Header and cards at 768 | P3 | UI | P | 1) Projects at 768. | Header actions fit; cards do not stretch. | `tests/qa/area-a/resp.cjs` |
| RSP-05 | Public pages theme | P3 | UI | S | 1) `/sign-in` with a light colour scheme. | Matches ui-rules (light), or the rule is updated. | `tests/qa/area-a/public.cjs` |
| RSP-06 | Test steps at 390 | P2 | UI | T | 1) Describe, Review, Verify, Report at 390. | Usable; no horizontal scroll. | Manual |
| RSP-07 | Firefox and Safari | P2 | UI | T | 1) Main path in Firefox and Safari. | Same as Chrome. | Manual |
| RSP-08 | Question cards not clipped | P3 | UI | DSC-02 | 1) Describe question picker in dark. | Full text visible. | Manual |

**Results: Responsive/themes**

| ID | Title | Priority | 22 Dec result | Bug | Next run | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| RSP-01 | No horizontal scroll | P1 | Pass |  |  |  |
| RSP-02 | Dark theme on every main screen | P1 | Pass |  |  |  |
| RSP-03 | Status bar at 1024 | P3 | **Fail** |  |  | A U-10; no bug ID |
| RSP-04 | Header and cards at 768 | P3 | **Partial** |  |  | A U-10 |
| RSP-05 | Public pages theme | P3 | **Partial** |  |  | Always dark (A U-1) |
| RSP-06 | Test steps at 390 | P2 | Not tested |  |  |  |
| RSP-07 | Firefox and Safari | P2 | Not tested |  |  |  |
| RSP-08 | Question cards not clipped | P3 | **Fail** |  |  | B U-5; no bug ID |
