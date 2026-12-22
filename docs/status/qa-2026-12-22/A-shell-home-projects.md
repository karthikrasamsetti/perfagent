# QA area A: app shell, public pages, Home, Projects, Project settings, themes, responsive, accessibility

Tested against http://127.0.0.1:8091 (local mode, shared throw-away DB) on 2026-12-22 with headless Chrome (playwright-core).
Scripts: `/private/tmp/claude-501/-Users-karthikrasamsetti-Desktop-projects-perfagent/3672a227-be66-4a21-b1ba-09da42207b08/scratchpad/qa/area-a/*.cjs`. Screenshots: `/private/tmp/claude-501/-Users-karthikrasamsetti-Desktop-projects-perfagent/3672a227-be66-4a21-b1ba-09da42207b08/scratchpad/qa/shots/a-*.png`.
Data I created: project **QA-A Shop** (renamed to **QA-A Shop edited** during the edit test, with branding and a bot-bypass header set) and **QA-A Delete me** (deleted through the UI). I sent no load.

## 1. Summary

- **Checks run:** about 70. **Passed:** 58. **Failed:** 12 (7 bugs plus 5 accessibility or UX failures).
- **Bugs by severity:** Critical 0, High 0, Medium 2, Low 5.
- No console errors and no unexpected 4xx/5xx on any page. The only 4xx were the intended validation answers (422 bad URL, 409 duplicate name, 415 bad logo, 422 light accent) and three 404s after opening a deleted project's settings.
- **Light and dark:** the workspace screens passed a computed text-contrast sweep, with 0 failures on Home, Projects, New project, Settings and 404 in both themes. The only contrast failure is the public pages' primary button (A-2).
- **Responsive:** no horizontal scroll at 1440, 1024, 768 or 390 on Home, Projects or Settings. The closed mobile drawer is hidden from keyboard and screen readers (`visibility:hidden`).
- **Escaping:** project names with HTML in them (QA-E's test data) are shown as plain text in cards and in the picker. Nothing ran.

## 2. Feature results

| Feature | What was tested | Result | Evidence |
| --- | --- | --- | --- |
| Landing `/` | Render, headings, console, 1440 and 390, light and dark | Pass (contrast fail, A-2) | a-public_-1440-light.png, a-public_-390-light.png |
| `/sign-in`, `/sign-up` | Render, labels, console, both widths | Pass (copy note U-1) | a-public_sign_in-1440-dark.png |
| `/demo` guided demo | Loads with the demo backend; tour runs steps 1 to 8 and Done returns to /demo; no errors | Pass | a-demo-tour-step3-light.png, a-demo-tour-step7-light.png |
| 404 (`/nope-404`, `/projects/doesnotexist`) | Shows "Page unavailable" and "Go to projects" | Partial (tab title wrong, A-7; U-8) | a-public_nope_404-1440-dark.png |
| Sidebar links | All 11 items go to the right route and get the active state | Pass (U-9: Import script shows "Create test" title) | a-nav-*.png |
| Sidebar collapse | Collapses to 68 px, aria-label becomes "Expand sidebar", kept after reload | Pass (U-6: no tooltips) | a-sidebar-collapsed-light.png |
| Tools group toggle | aria-expanded and hidden stay in step | Pass | - |
| Project picker | Lists projects, escapes names, choosing one opens its Tests | Pass (stray dot, A-4) | a-project-created-light.png |
| Cmd+K palette | Opens, searches (project, screen and test results), shows a no-results message, Enter navigates, Esc | Partial (A-3; U-5) | a-cmdk-light.png, a-cmdk-noresults-light.png |
| `?` shortcuts sheet | Opens from page focus, Esc closes, focus goes back to the h1 | Pass | a-shortcuts-light.png |
| Help / tour intro | Opens, Esc closes, focus goes back to Help | Pass | a-help-light.png |
| Notification bell | Opens, Esc closes, aria-expanded toggles, focus goes back | Pass | a-bell-light.png |
| Theme toggle | Light to dark, saved in `perfagent:theme`, kept after reload | Pass | a-home-1440-dark.png |
| Account menu, Appearance | System, Light and Dark radios work; System clears the stored choice; Esc closes and focus goes back to the chip | Pass | a-account-dark.png |
| Usage and limits | Dialog content and Esc | Partial (focus lost, A-6) | a-usage-limits-dark.png |
| Status bar | Workspace, engine, data and active-run link | Pass (wraps to 2 lines at 1024, U-10) | a-home-1024-light.png |
| Home first-run checklist | Renders progress (3 of 4) | Partial (Hide not tested: the shared DB finished all 4 steps, so it disappeared) | a-home-1440-light.png |
| Home sample offer | Shown for an empty workspace (`/api/projects` mocked to []); "Add the sample project" | Fail (A-1) | a-home-empty-sample-offer-light.png, a-sample-added-6s-light.png |
| Home queue | Needs attention, In progress and Latest results lists | Pass | a-home-1024-light.png |
| Create project validation | Empty name, spaces-only name, "not a url", ftp://, duplicate name | Pass (a11y of errors, U-3) | a-project-badurl-light.png |
| Create project | Valid project made, toast shown, routes to its Tests | Pass (toast covers buttons, U-4) | a-project-created-light.png |
| Edit project | Name, description and bypass saved and kept | Pass (no confirmation, U-2) | - |
| Delete project | Confirm text names project and test count; Cancel keeps it; OK deletes, toast, back to /projects | Pass (native confirm, U-7) | a-after-delete-dark.png |
| Bot protection bypass | Bad env name refused with a clear message; lowercase is upper-cased; saved | Pass | a-settings-region-save-light.png |
| Load regions | Add region, empty name refused, at most 5 (Add then disabled) | Pass (copy U-11) | a-settings-region-light.png |
| Push access | Explains it needs a repository first | Pass (pushing itself not tested) | a-settings-full-light.png |
| Presets / pass-rule sets / saved workloads | Render and empty states | Pass (saving not tested) | a-settings-full-light.png |
| Branding: logo | PNG accepted; SVG refused; 145 KB PNG refused; fake .png refused by the server; SVG sent as image/png refused by the API (415) | Pass | a-branding-saved-light.png |
| Branding: accent | #ffff00 shows "too light (1.1:1)" and Save is disabled; "blue" gets a format hint; API refuses a light accent (422) | Pass | a-branding-accent-error-light.png |
| Branding: preview, save, remove | Preview updates live; saved values kept after reload; Remove logo works; HTML in Client shown as text | Pass (focus ring, A-5) | a-branding-saved-light.png, a-settings-branding-1440-dark.png |
| Client links (local) | Says links are hosted-only and to send the Client report file instead | Pass | a-settings-full-light.png |
| Themes | Contrast sweep on 7 screens, light and dark | Pass, except A-2 | a-*-dark.png |
| Responsive | 1440, 1024, 768, 390: horizontal scroll and clipped buttons; mobile drawer open, Esc, focus | Pass (U-10) | a-home-390-dark.png, a-mobnav-390-light.png, a-settings-390-light.png |
| Keyboard | Skip link, Tab order in sidebar and header, visible focus rings, Esc on every dialog | Partial (A-3, A-5, A-6) | a-kbd-*.png |
| Console and network | Every page above | Pass | - |

## 3. Bugs

### A-1 (Medium): "Add the sample project" changes the address to the report but leaves the Tests page on screen
- **Steps:** Open Home in a workspace with no projects (the offer only shows then; I simulated it by mocking `GET /api/projects` to []). Click **Add the sample project**. The sample already existed, so the POST was idempotent.
- **Expected:** The sample's latest run report opens, as the toast says ("…This is its latest run.").
- **Actual:** The address becomes `/projects/<sample>/runs/<run>`, but the screen stays on the Sample shop **Tests** page (checked at 1, 3 and 6 s). Reloading the same address shows the report. The same function runs from the checklist's "Add the sample" and from the Projects page's "Add the sample project".
- **Evidence:** a-sample-added-6s-light.png, a-sample-added-light.png
- **Suspected cause:** `frontend/src/workspace/controller.js:5902-5912` (`addSampleProject`). `selectProject()` shows the Tests view, then `publishRoute(run path)` is called. `publishRoute` (controller.js:7251) only reports the current view to the router, and `App.tsx:20-27` sets `skip` so the route is never resolved. The report needs to be opened, not just published.

### A-2 (Medium, accessibility): Public pages' main button fails text contrast
- **Steps:** Open `/` or `/sign-in` and look at **Try the demo** or **Continue to workspace**.
- **Expected:** White text at 4.5:1 or more (WCAG AA). ui-rules says a filled button with white text uses `--pa-action`.
- **Actual:** White on #7c6aff measures **3.92:1**. The hover colour #8f7dff is lower still. The colours are raw hex, not tokens.
- **Evidence:** a-public_-1440-light.png, a-public_sign_in-1440-dark.png
- **Cause:** `frontend/src/pages/landing.css:307-308`.

### A-3 (Low): Esc does not close search after you type
- **Steps:** Press Cmd+K, type "proj", press Esc.
- **Expected:** Search closes (the footer says "Esc closes", and so does the shortcuts sheet).
- **Actual:** The first Esc only clears the field (the native `type="search"` behaviour) and the dialog stays open. A second Esc closes it. With an empty field, one Esc closes it and focus goes back to Search.
- **Cause:** `frontend/src/components/CommandPalette.tsx:138`: the input is `type="search"` and its onKeyDown does not handle Escape.

### A-4 (Low): Stray dot under the sidebar project picker
- **Steps:** Open any workspace page with no project chosen, or with a project that has no runs.
- **Actual:** A lone bullet dot appears under the picker in light and dark. The badge has `hidden=true`, but its computed display is `block`.
- **Evidence:** a-home-1440-light.png, a-account-dark.png, a-project-created-light.png
- **Cause:** `frontend/src/styles/ui-rules.css:394`: `.project-picker-verdict { display:block }` overrides the `[hidden]` attribute that `controller.js:6060` sets. The `::before` dot (ui-rules.css:395-398) still draws.

### A-5 (Low, accessibility): "Upload logo…" shows no focus ring
- **Steps:** Project settings, then Client report branding. Tab from **Footer line**.
- **Actual:** Focus lands on the visually hidden file input. The **Upload logo…** label shows no outline (computed `outline: none`). Enter or Space opens the picker, but nothing shows where focus is.
- **Evidence:** a-kbd-upload-focus-light.png
- **Cause:** `frontend/src/components/ProjectReportBranding.tsx:116-118` (sr-only input inside `label.btn`). There is no `:focus-within` rule for it, unlike Test data's `spa.css:1196`.

### A-6 (Low, accessibility): Closing "Usage and limits" loses focus
- **Steps:** Account chip, then **Usage and limits**, then Esc (or ×).
- **Actual:** `document.activeElement` is `<body>`. The button that opened the dialog sits in the account menu, which has closed, so focus is not returned. Keyboard users start again from the top of the page.
- **Cause:** `frontend/src/components/WorkspaceAccount.tsx:68` closes the `<details>` before opening `MembersDialog`, and nothing moves focus back to the account chip on close.

### A-7 (Low): The not-found page's tab title says "Projects"
- **Steps:** Open `/nope-404` or a deleted project's `/projects/<id>/settings`.
- **Actual:** The tab reads **Projects · PerfAgent** while the page shows "Page unavailable".
- **Cause:** `frontend/src/components/Topbar.tsx:27`: `#viewTitle` starts as "Projects", and `syncTabTitle` (controller.js:5630) copies it. The error view in `App.tsx:80` never sets the title.

## 4. UX, visual and copy issues (not bugs)

- **U-1, copy:** `/sign-in` in local mode says "Use the organization account from your invitation and complete multi-factor sign-in". Local mode has no accounts (`LandingPage.tsx:118`). Also, ui-rules says "Public pages (landing, sign-in) stay light", but they are always dark (a-public_sign_in-1440-light.png was taken with a light colour scheme). Either the docs or the pages are out of date.
- **U-2:** Saving an edited project gives no confirmation. The form closes and you land on Tests, and the status line still reads "Saving project…". Only creating a project shows a toast (`controller.js:6198`).
- **U-3, form errors:** Project form errors appear as grey text under Save, far from the field. The field gets no `aria-invalid` and focus stays on Save. The wording repeats itself: "Target URL: Use a full HTTP or HTTPS target URL." (a-project-badurl-light.png)
- **U-4:** The toast covers the page header buttons (Resume Describe draft, Import a result) on the Tests page for several seconds. "Resume Describe draft" also shows on a brand-new project. (a-project-created-light.png)
- **U-5:** Searching "settings" in Cmd+K finds only "Admin, Organization settings". There is no Project settings entry.
- **U-6:** The collapsed sidebar is icon-only with no hover tooltips (no `title` on `NavItem`, `Sidebar.tsx:35`).
- **U-7:** Delete project uses the browser's native `window.confirm`, which looks nothing like the app's other dialogs. Its wording is clear ("…and its 0 tests… This cannot be undone.").
- **U-8:** The 404 page hides the whole shell (no sidebar or header). Its second button, "Open the previous workspace", goes to `/legacy`, which a new user will not understand. In dark mode that button's text is underlined inside a button frame (a-public_nope_404-1440-dark.png).
- **U-9:** Sidebar **Import script** opens a page titled **Create test**.
- **U-10, responsive:** At 1024 the status bar wraps to two lines. At 768 the header actions drop to a second row with wide gaps. Project cards stretch to the tallest card in the row, which leaves big empty areas. (a-home-1024-light.png, a-projects-768-dark.png)
- **U-11, copy:** An empty region name gives "A region: use lowercase letters…". "Region 1: enter a name" would be clearer. Region placeholders (eu-west, perf-eu-west) look like filled-in values. (a-settings-region-save-light.png)
- **U-12:** The tour intro moves focus to its heading, and the heading's focus ring looks like a text field border (a-public_demo-390-dark.png, a-home-1440-light.png).
- **U-13, spacing:** In the project form, the gap between field rows (20 px margin plus 24 px grid gap) is much larger than the gap between a label and its input. This shows most at 390 (a-settings-390-light.png).

## 5. Accessibility findings

- **Good:**
  - Skip link comes first and has a ring.
  - Every interactive element reached in the Tab sweep (30 stops on Home, the header and the sidebar) has a visible 2px ring.
  - All visible inputs have labels.
  - No unnamed buttons or links, no images without alt, no duplicate ids on these screens.
  - Heading order is sensible (one h1 per view).
  - The mobile drawer traps Tab when open, Esc closes it, and it is hidden when closed.
  - The palette, shortcuts, Help, bell and account menu all close on Esc and return focus.
  - Status pills carry text (Passed, Failed, Inconclusive), not colour alone.
- **Problems:** A-2 (contrast), A-3 (Esc), A-5 (focus not visible), A-6 (focus lost), U-3 (errors not tied to fields).
- **Hidden DOM:** file inputs `#importFile` and `#dataFile` (and one with no id) have no label. They sit in views hidden on these screens (Describe and Test data), so they are outside this area. Worth a check in the area that owns them.

## 6. Not tested and why

- **Hosted mode:** sign-in, hosted share links, organization switcher and invitation flow. The server runs in local mode.
- **Git push access with a real repository:** needs Git credentials.
- **Saving environment presets, pass-rule sets and saved workloads:** these are owned by Review and other areas; I only checked that they render.
- **Hide on the first-run checklist:** the shared DB already had all four steps done, so the checklist was gone.
- **Sample offer on a truly empty DB:** other agents share the DB, so I mocked `/api/projects`. The POST was real and idempotent.
- **Screen reader output, 200% zoom, reduced motion:** headless run only.
- **AI buttons:** none in this area.
