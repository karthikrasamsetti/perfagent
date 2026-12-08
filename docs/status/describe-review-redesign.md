# Describe and Review plan redesign

Status: all five phases done 2026-12-08; not yet merged to develop. Branch `feat/describe-review-redesign`. Screens audited in a real session (practice shop, real AI, both themes, 1440 and 390 px).

## Owner decisions (2026-12-08)

- Describe uses the right-hand rail (sentence, load shape, to-do, Review); a bottom bar on phones and small screens.
- Re-drafting a reopened test updates the same test as a new revision; earlier runs stay linked to their revision; refused during a run.

## Owner asks

- Describe and Review are where people spend their time: make them clear, useful and polished (navy sidebar, depth; not flat).
- Manual: the two kinds, "A journey of requests" and "One request with a data file", shown side by side as a choice.
- Keep the three Describe modes: Quick start (Recommended), Manual form, Conversation (Beta).

## What the audit found

| Where | Problem |
| --- | --- |
| Both | Panels fade in from opacity 0 (`workspace.css` `.panel.show`, `.view`), so the page looks washed out while it loads and motion breaks the UI rules. |
| Both | Sticky action bars (`.ds-footer`, `.rv-actions`) sit at `bottom:0` under the sticky status bar and are half hidden. |
| Quick start | The intro is said twice. Purpose chips share a row with Read input. Template links look out of place. After reading, the input stays large, "What PerfAgent found" is a separate card, and the request panel opens at the bottom of the page. Step chips wrap ("POS T" on phones). The account form sits in a heavy amber box. |
| Quick start | Try's "Use this journey" opens Review directly: a second way into Review. |
| Quick start vs Review | "Will be measured" is guessed locally in Describe; Review uses `criterionStatus`, so the two can disagree. |
| Manual | One very long column; the one-request form is stacked below with its own Review button; both kinds keep separate name and target fields. |
| Review summary | A red block of run-on issues; a title card repeating the header; unequal panels; Ask PerfAgent inside a details; an orphan "Always open the full plan" checkbox. |
| Review full plan | Issues shown twice (top and inside the step); requirements and pass rules shown twice; deep nesting; journey settings inside the step editor; PlanAssistant rendered twice. The login step warns about its own Authorization header. |
| Function | Fixed 2026-12-08: the Quick start data file was not saved with the plan. Open: re-drafting a reopened test gets a 409 name clash because `/api/plan` always creates a new test. |

## Direction

- Keep the navy frame; sections are `--pa-surface` cards (radius 12, `--pa-elev-1`); rail and action bar at `--pa-elev-2`.
- 1440: about 1100 px content on 12 columns; main 8, a sticky rail 4 (about 340 px). At 1024 and below the rail becomes a sticky bottom bar above the status bar.
- Type: page 28/1.15/600, section 18/1.3/600, card label 15/1.3/600, body 14/1.5, meta 12.5 `--pa-text-3`, tabular numbers.
- Status colour only as a dot or a 3 px left rule on neutral surfaces, never a filled block.
- **Signature: the test sentence on the bench.** A navy instrument strip with one plain sentence built live, without AI, for example "Send **50 requests/s** through **5 requests** (sign in → products → cart → items → order) on **127.0.0.1:8010** for **5 min**. Passes if **p95 < 1000 ms** and **errors < 1%**." Each bold value jumps to its field. Beside it, the load trace with the dashed target line. The same strip heads the Describe rail and the Review decision card.

## Describe

- The intro appears once. Tabs become a three-segment control (equal widths on phones, tag on a second line).
- A `DescribeRail` holds the sentence, the to-do list and the one **Review test plan** button.
- Quick start before reading: Read input inside the composer's bottom bar (Cmd/Ctrl+Enter also reads); an "Optional: what should it prove?" chip row; examples as ghost buttons; the name as a quiet "Saving as … Rename" line.
- Quick start after reading: the notes collapse to one line with Edit. "What PerfAgent found" becomes one summary line with Details. The request panel opens inline under its chip. Chips never wrap and show a status dot (hollow suggested, filled confirmed). The account card is neutral with a "Needed" pill. Try's button becomes **Keep these steps**: it updates Describe and does not open Review.
- Manual: two equal choice cards side by side (radiogroup) at every width. `#describeAdvanced` and `#describeSingle` stay as hidden-summary `<details>` that the cards open. One Review action in the rail. Name and target are shared between kinds. The journey form is four numbered sections: What to prove, Target and requests, Traffic, Must pass. Explore is collapsed and the rare traffic settings sit under "More traffic settings". Autosave replaces "Save Describe draft".

## Review

- Summary: no title card. The bench strip with a 3 px verdict rule. **Before you approve** is a checklist: one row per issue with one plain sentence and at most two fix buttons, then passing readiness rows. Equal-height "What we send" and "How we apply load" panels. Ask PerfAgent is a single always-visible bar, rendered once. Summary/Full plan is a segmented control that remembers the choice.
- Full plan: a sticky rail with a mini bench, the checklist, a section index and Ask. Issues show only in the rail and in their own step. One "Must pass" table (requirement plus "measured by"). The step editor uses tabs. Journey settings sit in a journey-header popover. Rare tools are under "Journey tools".

## Better behaviour, ranked

1. Re-draft a reopened test in place (no 409) with `draft_id` and `base_revision` on `/api/plan`, following the guided-post revision rules. Database change: goes to `fixer`.
2. The test sentence (`workspace/testSentence.ts`, unit tested).
3. Inline fixes: "Use data column X", "Add test account". The Authorization-header warning on the step that saves the token is dropped in the review rules.
4. One path into Review from Quick start; shared name and target in Manual.
5. Describe's "will be measured" uses `criterionStatus`.
6. The rail shows the sentence, trace and to-do list, not a fake plan.
7. Manual autosave.
8. Keyboard: Cmd/Ctrl+Enter to read and to ask; Alt+Up/Down between issues; never a shortcut for Approve.

Rejected: an AI-written sentence (must be deterministic); a side drawer for the request panel.

## Phases

Each phase passes lint, type check, vitest, build, `node tests/ui_smoke.cjs` and design shots in both themes at 1440 and 390, and commits the rebuilt SPA.

1. **Foundations and Quick start:** remove the fades, offset sticky bars by `--pa-statusbar-h`, `DescribeRail`, `testSentence`, the Quick start layout, Keep these steps.
2. **Manual side by side:** the choice cards, one Review action, shared fields, four sections, autosave.
3. **Review summary:** the checklist with inline fixes, the segmented control, the Ask bar, equal panels.
4. **Full plan:** the rail, issues once, the merged Must pass table, the step editor tabs, the journey popover.
5. **Re-draft in place** (backend, `fixer`), then the frontend sends `draft_id`.

## Progress

- **P1 done:** Quick start with the test sentence rail; Keep these steps.
- **P5 done:** re-drafting a reopened test updates that test as a new revision (409 on a stale revision, a running run, a guided or imported test).
- **P2 done:** Manual's two kinds side by side as choice cards; four numbered sections beside the bench rail.
- **P3 done:** Review opens on a summary: the plan as one sentence on the bench with a 3 px verdict rule (values open the full plan at their section); **Before you approve**, one row per issue with up to two fixes (*Open step N*, *Attach test data* for a value with no source) then readiness rows for Target, Load, Must pass (requirements measured, from the server's `criterionStatus` catalog) and Test data; **Summary | Full plan** switch remembered in this browser (`perfagent:review-full`), replacing the "Always open the full plan" checkbox; two equal panels; **Ask PerfAgent** as an always-open bar. The separate issue list is hidden on the summary so issues show once. The in-browser check now matches the server: a shared header that uses a token the journey saves (the login token) is a *Check*, not a *Must fix*. 463 browser checks and 101 frontend tests pass.
- **P4 done:** on the full plan, issues sit under the Summary | Full plan switch as quiet rows (a dot and a 3 px rule, no filled block). One Must pass table: each pass rule shows the requirement it proves, with **Edit pass rules** opening the editor; a measured requirement hides its link picker behind *Link another check or rule*. The step editor has a pinned row of jump links (Request, What it sends, Checks, Saved values, Journey) instead of tabs, so no field is hidden. **Ask PerfAgent** is the same always-open bar as on the summary; the sign-in helper, sample requests and journey weights sit under **Journey tools**. Not done: a journey popover (the outline already lists journeys).
- **Describe and Review agree on "measured":** Describe's label now uses the planner's own linking patterns (`workspace/criteriaHint.ts`, mirroring `planner/criteria.py`): *will be measured* only for a latency limit, an error-rate limit, no errors, or the exact rate target; response wording says it needs a response check; anything else asks for a number.

## Risks

- `controller.js` writes into React-rendered nodes by id: keep legacy markup static and grep every moved id.
- A sticky rail fails under an ancestor with `overflow:hidden`.
- Removing the fade changes timing in browser checks that use fixed pauses.
- Re-drafting in place must not orphan runs tied to an earlier revision.
