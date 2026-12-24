# UI rules

How PerfAgent screens look and why. The direction was chosen on 24 December 2026 after design research ([direction board](https://claude.ai/artifact/V8dJUYhmDLiARvLeED3ALx)). Based on the unslop skill by Damir Sokolovsky (@heydamir), CC BY 4.0.

## Direction

- **Product:** proves a site can take real traffic before a release, in plain words.
- **Character:** exact, calm, sure of the numbers.
- **Light theme, Bench:** an engineer's bench in daylight. A graphite frame, cool neutral paper, white working surfaces.
- **Dark theme, Scope:** the same bench at night, like an oscilloscope. Graphite field, surfaces step lighter as they come closer, each percentile keeps its channel colour.
- **Where colour goes:** the measured trace, the next action and the selection. Status colours mean status and nothing else. The chrome stays neutral.
- **Signature:** the dashed requirement line with its value in a solid tag at the right end, on every latency chart. A readout strip of mono figures (`.pa-readouts`) can sit under a chart.

What we left behind, and why: a violet accent, IBM Plex for everything, a navy gradient sidebar and white cards with soft shadows all read as generated templates in 2026. The research also warned against the next cliché (oatmeal paper, big serif headlines, terracotta). Every choice here comes from the instrument world instead.

## Where the rules live

| File | Holds |
| --- | --- |
| `frontend/src/styles/tokens.css` | **Every** colour, font, radius, shadow and spacing value, light and dark. No other stylesheet declares tokens at `:root`; a test (`design.test.ts`) enforces it. |
| `frontend/src/styles/shell.css` | Sidebar, header, search, status bar, workflow track. |
| `frontend/src/styles/bench.css` | Base components: type, buttons, fields, cards, tables, chips, notes, segmented controls, readouts. |
| Screen stylesheets | Layout of a screen only. Use tokens, never raw colours. |

`shell.css` and `bench.css` load last (see `main.tsx`). The older screen files (`workspace`, `spa`, `redesign`, `theme`, `polish`, `screens`, `fixes`, `ui-rules`, `themes`, `dashboard`) are being folded into these step by step; do not add new layers.

## Colour

| Role | Bench (light) | Scope (dark) |
| --- | --- | --- |
| Page | `#f2f4f7` | `#0f1317` |
| Surface / raised / sunk | `#ffffff` / `#f7f9fb` / `#eceff3` | `#161a1e` / `#1d2125` / `#262b2f` |
| Lines | `#dde1e6`, soft `#e9edf2` | `#33373c`, soft `#262b2f` |
| Text 1 / 2 / 3 | `#16191c` / `#565a5f` / `#666a6f` | `#e8edf4` / `#a3a8ae` / `#8b9096` |
| Frame (sidebar, status bar) | `#0f1317` | `#090d11` |
| Accent (trace, selection, focus) | teal `#067976` | scope yellow `#e8c547` |
| Primary button | teal, white text | off-white `#e8edf4`, dark text |
| Pass / breach / caution / info | `#139948` / `#cd4b47` / `#a86a00` / `#3a6ea5` | `#43b966` / `#f2716a` / `#f0883e` / `#79aee8` |

- Teal clashes with no status colour. In Scope, caution is orange so it never reads as the yellow trace.
- Text meets WCAG AA (4.5:1) on its surface; status text meets AA on its tint; chart lines reach 3:1. `design.test.ts` checks the palette in `design/tokens.ts`, which mirrors `tokens.css`.
- A filled button uses `--pa-action` with `--pa-on-action` for its text, never `--pa-trace`.

## Charts

- **Bench:** p50, p95 and p99 are one teal stepped light to dark (`--pa-chart-p50/p95/p99`). **Scope:** p50 cyan, p95 yellow, p99 magenta, like scope channels.
- The requirement line is dashed 1px in `--pa-chart-limit` with a solid value tag at the right end. Breaches are marked in the breach colour.
- Gridlines are horizontal only, in `--pa-chart-grid`; axis figures are mono 11px in `--pa-chart-axis`.
- Canvas charts cannot read CSS: pass a token name (`'--pa-chart-p95'`) and the chart resolves it; charts redraw on the `perfagent:theme` event. Canvas fonts use `CHART_SANS` and `CHART_MONO` in `controller.js`.
- In Scope, chart areas carry a faint dotted graticule. Nowhere else.
- The HTML exports (`src/perfagent/analyzer/run_charts.py`, `trace.py`) use the Bench light values.

## Type

- **Mona Sans** (variable) for the interface; **JetBrains Mono** (variable) for IDs, axes, small figures (13px and under) and code. Figures of 20px and up use Mona Sans 500 with `tabular-nums` and -0.02em tracking, because large mono figures read wide. Both OFL, from `@fontsource-variable`.
- Sizes: 11 axis, 12 meta and table heads, 13 secondary and table cells, 14 body and controls, 16 section titles, 18–20 page titles, 24–32 figures (Mona Sans 500, tabular).
- Weights 400, 500 and 600. Hierarchy comes from size and colour, not width or heavy weight.
- Letter spacing −0.01em from 18px up, 0 below. Sentence case; no tracked uppercase labels. Tabular figures on all numbers.

## Layout and shape

| Rule | What we do |
| --- | --- |
| 4-point spacing | Every gap, padding and margin is a multiple of 4 (`--pa-space-1` to `--pa-space-12`). |
| Density | 36px controls (32 small, 40 for the step's main action), 34px navigation rows 2px apart, 40px table rows, 24px card padding. |
| Radius | Tag 6, control 8, card and panel 12. Inner radius = outer − padding, never below 4. No full pills. |
| Depth | Light: hairline borders and a small neutral shadow (`--pa-elev-1`); floating things use `--pa-elev-3`. Dark: surface steps and a 1px top highlight. Never coloured shadows or glows. |
| Status | A verdict carries a 3px status rule on its leading edge and a tag with icon and word, never colour alone. |

## Details

- No decoration without meaning: no gradient washes, glows, emoji, or shimmer.
- Focus: a 2px `--pa-focus` ring on every interactive element reached by keyboard.
- Motion: see the Motion section.
- Words: plain, sentence case, and say what happens next (see CONTRIBUTING).
- The logo is a flat graphite tile with the requirement line and a teal trace (`frontend/src/assets/perfagent-mark.svg`).

## Motion

Motion tells you what you pressed, what opened, what changed and what is live. It never decorates. The shared rules live in `frontend/src/styles/motion.css`, which loads after `bench.css`.

- **One curve and three durations:** `--pa-ease-out`, with `--pa-dur-1` 120ms for feedback (hover, press), `--pa-dur-2` 200ms for state (open, select, fill) and `--pa-dur-3` 320ms for things that enter (views, toasts, dialogs).
- **What moves:** only colour, opacity and transform. Never width, height, top or margins; progress bars may animate their width.
- **Feedback:** a press scales buttons to 0.98 and icon buttons to 0.94. Arrows move the way they point on hover (↗ up-right, ↓ down).
- **Enter:** a new screen fades in without sliding, so nothing moves under the pointer. Toasts rise 8px. Dialogs scale up from 0.98. Menus drop 4px from their trigger.
- **Live:** the only loop is the dot of a running status chip.
- **Charts play their run once** (`.pa-trace-animate`):
  - the load steps rise and the requirement line settles;
  - the measured line climbs and the part over the requirement follows in red;
  - the break point pings once.
  On the landing page the readouts count up in step with it.
- **Landing:** one entrance on load (the hero text rises with a 60ms stagger, the ground trace draws). Each section then fades up once as it scrolls into view; the journey rail fills with scroll.
- **Figures in the app never count up.** Tests, screen readers and copying must see the real value at once. `settleFigures()` (`workspace/motion.ts`) makes figures settle in the first time they appear, flash once when the value changes, and stay still on an unchanged refresh. The count-up is only on the landing page.
- **The main chart sweeps in** from left to right when its data changes (`sweepChart()`), for example a new metric or new runs. It does not sweep on its first draw, so the page and screenshots open with the chart whole, and not on resize or a theme change.
- **Budget meter:** each release budget row shows a 64px meter. Its scale runs from 0 to twice the limit, with the limit as a dashed mark in the middle, and it fills once when it appears.
- **Reduced motion:** every animation sits inside `@media (prefers-reduced-motion: no-preference)`, and reduced motion makes transitions instant. `design.test.ts` fails if an animation is added outside that block, or if anything other than live status loops.

## Controls

- **Dropdowns stay real `<select>` elements.** `styles/controls.css` switches them to `appearance: base-select` where the browser supports it (Chrome and Edge 135+):
  - the list is a raised panel that drops 4px from the field;
  - rows are 32px with a hover step;
  - the chosen row has a teal check, and the chevron turns while the list is open.
  Other browsers keep their native list. Keyboard use, forms, screen readers and tests are unchanged.
- **The sidebar project switcher** is graphite and shows two lines per project: a status dot and the name, then the last result and date in muted text. The option text still reads "Name · Result · Date", so the native list and the tests see the same words.
- **Checkboxes, radios and sliders** keep the browser control, tinted with the action teal and with a pointer cursor.

## Dashboard layout

The answer first, then the measurement that decided it, then the evidence:

1. A bar with the project, freshness and **Compare runs**; audience tabs; **Filters** as a popover.
2. The release decision, with the verdict as a 3px leading rule and the two deciding numbers beside it as large tabular figures.
3. A main column led by the performance trend (the largest chart, with the requirement line), then decision by test and comparable runs; a side column with what is running and what needs attention.
4. The totals strip, then recent runs.

## Checking a UI change

1. `npm --prefix frontend run lint`, type check and `npm --prefix frontend test`.
2. `npm --prefix frontend run build`, then `node tests/ui_smoke.cjs`.
3. Look at the screenshots of the screens you touched before committing, in both themes:
   `PERFAGENT_DESIGN_SHOTS=<folder> PERFAGENT_DESIGN_ALL=1 node tests/ui_smoke.cjs` saves a light and a dark copy of every captured screen.
   `PERFAGENT_UI_STOP=dashboard` stops after the dashboard's full-page shots.

## Public pages (landing, sign-in, get access)

- These always render in Bench light. The one rich object is the hero instrument: a Scope (dark) trace on a dotted graticule.
- The landing tells one story: a sample test followed from sentence to verdict. Order: hero → "One test, start to finish" → purposes → release budget → health check → footer. No layout repeats; there are no numbered 01/02/03 rows and no product screenshots.
- The hero sits on paper with a faint dotted graticule. Behind it a full-width trace draws once on load and crosses the dashed requirement line, turning to the breach colour above it. It is masked out behind the headline.
- "One test, start to finish" is a full-width graphite band in Scope values. Each of the four steps pins its dark frame while its text scrolls past. The rail on the left fills with the trace colour as you read; the step in view is lit and the others recede. Each frame plays its moment once (sentence highlights, k6 threshold line, the run trace, the verdict figures).
- Purposes show the load shape each one runs. Pointing at or focusing a row draws that shape large with its workload summary.
- The release budget section shows the baseline and candidate as two bars, the k6 threshold that passed, and a slider that moves the "allowed" mark and flips the decision.
- The health check types a site address once, then its findings arrive one by one.
- All landing motion sits behind `prefers-reduced-motion: no-preference` and `[data-motion]`; with reduced motion everything is complete and still. Full-width grounds use a spread shadow clipped to the section, so the content column stays the same.
- Inside a dialog, `select` stays native. The customizable select is only for app selects outside dialogs (it moved the run dialog off centre).
- Large live and report figures use Mona Sans 500 with tabular figures, so "32s / 60s" fits at 390 px. Mono is only for small meta.
- Headlines use Mona Sans 500, are left-aligned and have no trailing period. The hero has one primary button (teal action) and one secondary button. "Get access" in the nav is the only dark button.
- Sections are divided by hairlines. There are no equal-card grids where a ruled list will do, no hover lift, and no violet or navy.
- Standalone links (tables, lists, card heads, status bar) underline on hover. Links inside running text keep their underline.

## Editors with repeated rows (browser journeys)

- Move and remove are one row of 32 px icon buttons (16 px line icons, 1.5 stroke). Each button keeps its full label in `aria-label` and as the tooltip. They are neutral until you hover; remove turns red only on hover.
- The step number is a small neutral disc, level with the first input, not with the label.
- A pair of selects (value source, then column) gets fixed room for the first select and a capped width for the second, so neither is cramped.
- The planned-load area in "What will run" is a quiet single-hue tone shift of the load colour on the run-chart grid, inside a neutral panel. There is no coloured top border and no teal-to-tint gradient.

## Report release decision

- The status band sits on the report header. The decision below it is a section of the same sheet, with one hairline on top. It is not a card inside a card.
- The evidence figures ("Overall p95", "Largest endpoint p95 increase") are ruled columns in Mona Sans 500 at 32 px, as on the dashboard. They have no boxes.
- Disclosures ("How the release decision is made", "Make this run the new baseline") are 48 px rows on a hairline, with a chevron that turns when opened. They are not boxed bars.
- Menu buttons (Download) draw their chevron in CSS. The "▾" glyph is missing from the UI font and showed as a dot.
- When the decision section follows the report header, the header drops its bottom border, so only one line divides them.

## Dashboard lower half

- On attention cards, the leading 3 px rule means status only: breach for a failed run, caution for a regression, otherwise a neutral hairline. Teal is never used for it.
- The regression card lists each change as a figure row ("p95 latency 100 ms → 140 ms") on hairlines. The second action is a text button.
- In Recent runs, "Open report" is quiet teal text until its row is hovered or focused. Long targets end in an ellipsis and never break mid-word.
- Capacity facts are ruled columns. The capacity answer is a neutral box with a 3 px status rule and no red wash.
- The "Inspect a run" picker is a control row on a hairline, not a tinted box.

## Describe

- The bench ("Your test so far") is the screen's one instrument. It is graphite with a dotted graticule, a flat tint under the load line and the dashed target line. It has no fading gradient.
- "Suggested" is a neutral dashed tag. Amber is only for real problems. "Recommended" on Quick start uses the accent tint, not pass green.
- An opened request panel is a neutral card with a 3 px accent leading rule (the accent means selection). There is no caret.
- The rail status puts its counts on one line and the detail ("4 suggested · ready to review") on the next, so a wrapped line never starts with a separator.
- "Will be measured" is accent text at weight 500, not pass green. The small traffic shape is a quiet tint; the rail's bench carries the strong trace.
- Dialogs: the close button is a 32 px neutral button on the title row, not on its own band above the title.

## Verify

- The failure inspector uses one leading rule per level on neutral surfaces, not nested tints. A failed step's "Fix it" is a hairline note with a breach rule. The AI's proposed change is the one raised element: a white card with an accent rule, because it is the action.
- Workload facts are a ruled row like the report's context facts. Values wrap at word boundaries, never mid-word.
- The pre-run release note is neutral with a caution leading rule. It has no dashed amber box, and "Needs evidence" is bold, not italic.

## Live run

- "Running" is a neutral pill with the live dot, the app's only loop. It is never pass green.
- The four live figures sit on hairlines on the card, not on a grey slab.
- A dialog that is also a `.card` resets its margin to `auto`, so the card's bottom margin cannot push it off centre.
- Standalone link buttons ("Show as table") underline only on hover.

## Home

- The demo headline sets its own line height (1.1) and balanced wrapping. A generic h2 rule had made its lines overlap.
- The "Your work" cards size to their content and do not stretch to the tallest card.

## Projects, Runs and Pipeline run

- Project cards are at least 320 px wide. Their three facts are fixed columns on hairlines that never break mid-word. The initials mark is a neutral tile.
- In Runs, "Saved filters" is a disclosure row under the tabs, not a card of its own.
- On the pipeline run page, the result figures are Mona Sans 500 at 24 px on hairlines, and a card's first heading has no extra top margin.

## Settings, integrations, dialogs and access pages

- Panels and dialog headers keep a plain hairline on top. The old teal bands said nothing, because teal means action or selection.
- The delete-project card is the one danger area. It has a breach leading rule, and its button stays outlined until hovered.
- Toasts are compact: a 32 px dismiss button, with the text centred against it.
- A card's first heading starts at the card's padding, with no extra top band.
- The sign-in and get-access pages share the landing hero's dotted paper ground. Their help disclosure uses the drawn chevron.
- A closed disclosure card ("Import a result", "Test data", "Runs & reports") is one compact row, not a tall card holding a single line.

## Scope (dark) and shared quiet states

- In dark mode the yellow accent is rare. Disclosure summaries, run and test names in lists are ink; the accent comes back on hover.
- A selected row or card (Review step, chosen connection, Describe option) is a surface step with a 3px accent rule, never a tinted fill or a glow ring.
- Notes (`.note.warn`, `.note.info`) are a quiet row with a 3px status rule and ink text, in both themes.
- Segmented tabs (Activity) select with a surface step in ink at weight 500.
- Secondary actions such as report links on Compare runs and file pickers in the guided flow are plain buttons, not accent chips.
- The guided flow in dark uses one ground; there is no frame band seam.
