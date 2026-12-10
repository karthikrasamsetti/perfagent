## What changes

<!-- One or two sentences: what this does and why. Link the issue or plan section. -->

## How it was checked

- [ ] `uv run pytest -q` (add `-m "not k6"` for a quick run; CI runs real k6)
- [ ] `uv run ruff check src tests` and `uv run ruff format --check src tests`
- [ ] `npm --prefix frontend run lint`, `npm --prefix frontend test`, `npx --prefix frontend tsc --noEmit -p frontend`
- [ ] UI changes: `npm --prefix frontend run build` (built SPA committed) and `node tests/ui_smoke.cjs`
- [ ] Screenshots for visible changes

## Safety

- [ ] No secrets, tokens or real customer data in code, tests, fixtures or screenshots
- [ ] Tests never write to the `.env` database
- [ ] Load is only sent to approved targets (the practice shop or verified sites)
- [ ] Docs updated (`docs/model-handoff.md`, status pages) when behaviour changes
