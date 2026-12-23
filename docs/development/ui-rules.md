# UI rules

How PerfAgent screens look and why. The tokens live in `frontend/src/styles/ui-rules.css`, which loads last.
Based on the unslop skill by Damir Sokolovsky (@heydamir), CC BY 4.0.

## Direction

- **Product:** proves a site can take real traffic before a release, in plain words.
- **Character:** exact, calm under load, plain-spoken.
- **World:** a test bench at night: a navy frame around quiet paper surfaces.
- **Where colour goes:** the measurement trace and the live numbers. The chrome stays quiet.
- **Signature:** the dashed requirement line with its value tag on every latency chart.
- **Owner preference:** keep the navy sidebar, depth and polish. Flat and bare reads as basic.

## Layout and shape

| Rule | What we do |
| --- | --- |
| 4-point spacing | Every gap, padding and margin is a multiple of 4 (`--pa-space-1` to `--pa-space-12`). |
| Concentric radius | Radius grows with size: tag 6, control 8, card 12, panel 16. An inner item's radius is the outer radius minus the padding, never below 4. |
| Three-layer depth | Shadows combine a soft ambient layer, a tight contact layer and a 1px inset edge highlight (`--pa-elev-1/2/3`). Shadows are neutral, never violet. |
| Dark surface elevation | On dark surfaces, lighter means closer: `--pa-surface-0` to `--pa-surface-3`, with an edge highlight instead of a heavy shadow. |
| 60:30:10 colour | 60% paper and white surfaces, 30% navy frame and neutrals, 10% violet accent (`--pa-trace`). Pass and fail colours only where they mean pass or fail. |

## Type

| Rule | What we do |
| --- | --- |
| Hierarchy | One clear heading per area; size and weight carry the order, not colour. |
| Line height | Headings 1.15, small headings 1.3, body 1.5. |
| Letter spacing | Large headings -0.01em; body 0. No all-caps labels with wide tracking. |
| Three text levels | `--pa-text-1` primary, `--pa-text-2` secondary, `--pa-text-3` for meta only. |
| Proximity | A label sits closer to its own content than to the next group. |

Numbers use tabular figures so columns and live values do not jump.

## Themes

The workspace has **System** (the default), **Light** and **Dark**. People switch with the sun/moon button in the header or under **Appearance** in the account menu; the choice is kept in this browser (`perfagent:theme`). Public pages (landing, sign-in) keep their own dark navy look (`frontend/src/pages/landing.css`) whatever the theme; their main button uses `--pa-action` for AA contrast.

Dark is designed, not inverted:

- **Layers:** the navy frame becomes the deepest layer (`--pa-frame #080b12`), the page sits above it (`--pa-paper #0d1119`), and cards step lighter (`--pa-surface`, `-2`, `-3`). Lighter means closer.
- **Depth:** a 1px top edge highlight does the work a shadow does on paper.
- **Accent:** lines and marks use a brighter violet (`--pa-trace #8b7cf7`); filled buttons use a deeper one (`--pa-action #6656ec`) so white text stays at AA.
- **Status:** pass, breach, caution and info have their own dark tints and text colours, each AA on its tint.
- **The night detail:** chart areas carry a faint 24px graticule, like an instrument screen. Nowhere else.

How to keep it working:

- Use tokens, never raw colours. Surfaces: `--pa-surface`, `--pa-surface-2`, `--pa-surface-3`; lines: `--pa-rule`, `--pa-rule-soft`; text: `--pa-ink`, `--pa-text-2`, `--pa-text-3`; status: `--pa-<status>`, `-tint`, `-text`, `-ring`.
- A filled button with white text uses `--pa-action`, not `--pa-trace`.
- Canvas charts cannot read CSS: pass a token name (`'--pa-chart-p95'`) as the colour and the chart resolves it; charts redraw on the `perfagent:theme` event.
- Tokens live in `frontend/src/styles/themes.css`; the browser checks run in light and include dark-theme checks.

## Details

- **No decoration without meaning:** no gradient washes, no emoji in the UI, no shimmer on loading placeholders.
- **Focus:** every interactive element shows a 2px accent focus ring when reached by keyboard.
- **Motion:** one curve (`--pa-ease`), 150 ms, on colour and shadow only. `prefers-reduced-motion` turns it off.
- **Words:** plain, sentence case, and say what happens next (see CONTRIBUTING).

## Dashboard layout

The answer first, then the numbers, then the evidence:

1. A bar with the project, freshness and **Compare runs**; audience tabs; **Filters** as a popover.
2. The release decision, with the verdict colour as a 3px top rule (no washes) and the two deciding numbers beside it.
3. One ruled strip of four measurements.
4. A main column (decision by test, the performance trend with its dashed requirement line, comparable runs as four readouts in one panel) and a side column with what is running and what needs attention.
5. Recent runs.

## Checking a UI change

1. `npm --prefix frontend run lint`, type check and `npm --prefix frontend test`.
2. `npm --prefix frontend run build`, then `node tests/ui_smoke.cjs`.
3. Look at the screenshots of the screens you touched before committing, in both themes:
   `PERFAGENT_DESIGN_SHOTS=<folder> PERFAGENT_DESIGN_ALL=1 node tests/ui_smoke.cjs` saves a light and a dark copy of every captured screen.
   `PERFAGENT_UI_STOP=dashboard` stops after the dashboard's full-page shots.
