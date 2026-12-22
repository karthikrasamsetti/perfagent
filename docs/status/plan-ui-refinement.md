# Plan: UI refinement, success messages and notifications

Batches 1 through 6 are complete as of 14 December 2026.

Where this comes from:
- The owner's request:
  - show success clearly, for example "Committed" after Save to Git;
  - add a notifications area in the header for Git pushes and for runs that passed or failed;
  - polish every screen;
  - suggest new things the UI could do.
- An audit of 79 screenshots, desktop and mobile, covering every workspace screen, the landing page and the demo, checked against [ui-rules.md](../development/ui-rules.md).

What stays the same: the navy sidebar, depth and polish, tokens only, and the unslop rules. Nothing in this plan makes the UI flatter.

## 1. How messages work today

- **The one message box.** There is a single box, `#appNotice` in `WorkspaceLayout.tsx`. It sits fixed at the bottom right, with z-index 4000. The controller fills it through `showInfo()` and `showError()`, and `ProjectDelete.tsx` fills it directly.
- **It never closes by itself.** It hides only when the user clicks Dismiss, or on a page change more than 400 ms after it appeared.
- **That is the bug the audit found.** "Created New app. Start its first test with Create test." stays up through Describe and Review, where it covers the sticky Approve button.
- **Save to Git.** The result ("Committed abc123 to main: …") is written only into `#gitStatus` inside the Git dialog. Once the dialog closes, nothing shows that the push happened.
- **No notification history.** Nothing records run results, pipeline reports or push results for later reading. The audit log (`GET /api/audit`) already holds most of these events: `run.finished`, `git.pushed`, `git.push_unchanged`, `git.push_auth_failed` and `jenkins.finished`. GitHub and Azure runs are kept in `ExternalRunRow`.

## 2. Notifications and success messages

### N1. Toasts for the user's own actions (size: S)

- Replace `#appNotice` with a small toast stack:
  - React component `Toasts.tsx`;
  - one shared `notify({kind, text, action?})` for React, exported to the controller as well;
  - `showInfo()` and `showError()` become thin wrappers, so the many existing calls keep working.
- Kinds and how long they stay:
  - success: 5 s;
  - info: 6 s;
  - error: stays until dismissed.
  
  Hovering or focusing a toast pauses its timer. At most 3 show at once; the oldest goes first.
- Placement:
  - top right, under the header, so it never covers a sticky action bar (Approve, Save, Run);
  - on mobile, full width under the header.
- A toast can carry one action link, for example "Open report" or "View commit".
- Uses the existing `note` tokens, with a 3px left rule in the kind's colour and the card shadow. No colour washes.
- Accessibility: `role="status"` for success and info, `role="alert"` for errors.
- Fixes the stuck "Created New app" message as a side effect.

### N2. Clear success for actions that are quiet today (size: S)

Each of these gets a success toast and, where the result matters later, a notification (N3):

| Action | Toast | Notification |
| --- | --- | --- |
| Save to Git | "Committed to main: fw/tests/test.js" with "View commit" | Yes |
| Save to Git, nothing changed | "Already up to date in Git" | Yes |
| Save to Git, sign-in failed | Error that stays, naming the fix | Yes |
| Recheck files (GitHub, Azure) | "Files match. Ready to run" or what differs | No |
| Save test / Save draft | "Saved" (the inline status stays too) | No |
| Approve plan | "Plan approved. Script ready" | No |
| Project push access saved | "Push access saved" (now plain text) | No |
| Integration connected | "Connected to GitHub" | No |
| Run started | "Run started" with "Watch" | No |

Inside the Git dialog, `#gitStatus` keeps its text and gains a green or red rule. Today that text is plain grey.

### N3. Notifications bell in the header (done)

**Header**
- A bell sits in `maintop-actions`, before the theme toggle, with an unread count badge capped at "9+".
- It opens a panel: the newest 30 items, "Mark all read", and a filter for All, Runs or Git.

**Each item**
- Icon, title, one line of detail, time ("4 min ago") and a link.
- Examples:
  - "Checkout load passed · p95 412 ms · 0.2% errors" opens the report;
  - "Run failed: 12% errors" opens the report;
  - "Committed to main" opens the commit;
  - "Push failed: token expired" opens project push access;
  - "GitHub run finished: Passed" opens the pipeline run.

**Backend: `GET /api/notifications?since=&limit=30`**
- No new table. Items are read from audit rows of the types above, plus finished `ExternalRunRow` rows, within the user's projects.
- Each item is `{id, kind, level (ok|warn|fail|info), title, detail, link, created_at}`.
- It applies the caller’s project grants and organization scope. It is registered in the API docs and rate limits.

**Read state**
- Local mode: last seen time in localStorage.
- Hosted mode: `POST /api/notifications/seen` advances the `notifications_seen_at` time on the organization membership.

**Freshness**
- The bell follows `followWorkspaceUpdates`, which polls every 10 s while the page is visible and listens on the BroadcastChannel. A run that finishes in another tab shows up straight away.
- When a run the user started finishes while they are on another screen, a toast also appears ("Checkout load passed", with "Open report").

**Opt-in desktop alerts**
- One switch in the panel: "Tell me when a run finishes, even in another tab". It uses the browser Notification API only after the user turns it on, and only when the tab is hidden.

**Tests**
- API tests for building items, access filtering and `since`.
- Vitest for the unread count and read state.
- A smoke check: bell, panel and link.

### N4. Live run in the status bar (done)

- While a local run is active, `StatusBar.tsx` shows the test name, elapsed time and virtual user count. A pipeline link names the provider.
- The dashboard and status bar share a poll of the existing run endpoints.

## 3. Fixes from the audit, in phases

### Phase A: bugs users hit (complete)

1. The stuck "Created …" message that covers Approve. Fixed by N1.
2. On mobile, the four header buttons cut off page titles. Below 640 px:
   - the command palette, tour and theme buttons move into one "More" menu;
   - the title gets the space it needs.
3. The report hero says "Release blocked" next to "Target met / k6 thresholds met".
   - The hero states one verdict, from the release decision, with its reason ("Blocked: p95 up 34% against the baseline").
   - Thresholds become a secondary line.
   - The Release decision card moves up, directly under the hero.
4. Review on mobile:
   - the Check label overlaps its input;
   - the tabs wrap into 3 rows. They become one row that scrolls sideways.
5. Review redesign: the tab strip overlaps the inputs, and the cards touch. Fix the spacing with tokens.
6. Describe request panel: the "User 1 sends" column is 40 px wide. Give it a minimum width and let the table scroll.
7. Verify:
   - a green dot shows next to "Not checked";
   - "Ready — Ready" is repeated;
   - two primary buttons sit side by side. Only one stays primary.
8. Live run:
   - "Stop run" looks disabled. Give it the danger style;
   - the metrics wrap badly;
   - the title says "Test workspace" instead of the test's name.
9. Describe sample checks expect 200 when the sample returned 201. Suggest the status that actually came back.
10. Admin AI models shows the wrong message for a token problem.

### Phase B: one vocabulary (complete)

- One verdict set everywhere: **Passed, Failed, Inconclusive, Running, Stopped**. CI runs that show only "Report ready" also show the verdict.
- One name per action across the flow:
  - Describe, Review, Verify, Run, Report;
  - "Create test" (never also "New test");
  - "Try one request" (shown once);
  - "Ask AI" (replacing Suggest and Ask AI to…);
  - "Save draft" and "Restore draft".
- Check wording settles on one pattern: "Status is 201", "items.0.id exists", "Response time under 500 ms". The audit found six variants.
- k6 terms in tester copy get plain names. VUs become "virtual users" the first time they appear on a screen. A `thresholds` failure becomes "a pass rule failed". The raw k6 names stay in tooltips and in the advanced view.
- The demo has five names on the landing page and in the guided tour. One name stays.
- A small `copy.ts` holds the shared labels, so React and the controller use the same words.

### Phase C: numbers and formatting (complete)

- One formatter module, `format.ts`:
  - durations: "412 ms", then "1.4 s" from 1000 ms;
  - percentages: one decimal ("0.2%"), and "0%" rather than "0.00%";
  - changes: "+12%" or "−34%", with a real minus sign, colour from the verdict tokens, and arrows only where they help;
  - counts with thousands separators;
  - rule operators shown as words or ≤/≥ the same way everywhere.
- Fixes "-100.00" in Compare, the uncoloured Change column, the odd chart tick values, the "↓" arrow, and the caret that renders as a dot in the release report.
- Long URLs break at "/" and "?" (`overflow-wrap:anywhere` with a word-break helper), never mid-word.

### Phase D: layout and consistency (size: M)

- **Colour washes.** Replace the full colour washes on the report verdict hero and on "What to test next" with the rule from ui-rules: a 3px top rule in the verdict colour on a normal card.
- **Collapsed cards.** In the Test Library and Verify, collapsed cards leave tall empty space. Make them shrink to their content.
- **Modals.** Use one close style (an icon button at the top right). Footer order is always secondary on the left, primary on the right.
- **Disabled buttons** say why, in a tooltip and inline text, for example "Approve the plan first" or "Wait for the current run".
- **Focus after navigation.** After a page change, focus moves to the page heading with no visible ring (`:focus-visible` only), so a leftover ring no longer sits on the old button.
- **Monitoring** has three primary buttons. One stays primary.

### Phase E: per-screen polish (size: M, spread over several batches)

| Screen | Change |
| --- | --- |
| Runs list | Add verdict, p95, error rate and duration columns. Add a count on "Needs attention" |
| Pipeline (external) run | Show the verdict and the key numbers, not only "Report ready" |
| Verify | "Did not pass: 0% errors" names the rule that failed. "Under Runs" becomes a link |
| Compare | A coloured Change column, and better and worse in plain words |
| Integrations | Each one shows Connected, Not set up or Needs attention, with the account name |
| Project push access | The result shows as a status note with a toast (N2) |
| Describe cards | One "Try one request" and one Close |
| Charts | Round tick values (0, 250, 500 ms), and threshold lines labelled |
| Landing | The chart animation no longer hides the red segment at rest |

## 4. New things the UI could do

In rough order of value to a tester:

1. **"Needs attention" card on Home** (M). It shows failed or inconclusive runs from the last 7 days, tests whose script differs from Git, integrations that need attention, and drafts left unapproved. Each row links to the fix.
2. **Last verdict in the project picker and Test Library** (S). A small Passed or Failed dot with the date of the last run, so the state shows without opening the test.
3. **Activity rows that link** (S). Each row opens the run, test, plan or commit it describes. Today they are plain text.
4. **Re-run from the report** (S). "Run again with the same settings" on the report and in the run notification.
5. **Compare with the previous run in one click** (S). It sits on the report hero, next to the baseline picker.
6. **Notification preferences** (S, after N3). Per project: all runs, failures only, or none. Git events on or off.
7. **AI budget warning** (S). A notification at 90% of the monthly AI budget, for admins.
8. **Keyboard shortcuts sheet** (S). The `?` key lists the command palette shortcuts that already exist.
9. **Saved filters on Runs** (M). For example "Failed this week, project Checkout".
10. **Share a report link** (M). Copies a link to the report with a note on who can open it. Hosted mode only. **Done:** *Copy report link* for the team, and F7 *Share with client* for people outside the workspace ([plan-f7-share-link.md](plan-f7-share-link.md)).

## 5. Recommended order

| Batch | Contents | Size | Why first |
| --- | --- | --- | --- |
| 1 (Done) | N1 toasts + N2 success messages + Phase A items 1, 3, 7, 8 | M | The owner's request; fixes the bugs users hit most |
| 2 (Done) | N3 bell + notifications API + N4 status bar | M | Push and run results become something to check later |
| 3 (Done) | Phase A rest + Phase C formatting | M | Layout bugs, and numbers that read the same everywhere |
| 4 (Done) | Phase B vocabulary | M | Touches copy on many screens, so it goes in one pass |
| 5 (Done) | Phase D + Phase E | M–L | Consistency and per-screen polish |
| 6 (Done) | New ideas 1–10 | M each | Builds on the bell and the formatters |

Every batch:
- Works on its own branch from develop and merges with `--no-ff`.
- Is checked with Vitest, the browser smoke test (new checks for toasts and the bell), the Python suite where the API changes, and screenshots at desktop and 390 px width.
- Rebuilds and commits `src/perfagent/web/spa`.
- Updates CHANGELOG, `every-feature-explained.md`, the feature tracker and `docs/model-handoff.md`.

## 6. Not in this plan

- Email, Slack or Teams alerts. These belong in a later plan, built on the same notification items.
- Web push for a closed browser.
- A redesign of the Describe and Review layouts, which were redesigned recently. Only their bugs are fixed here.
