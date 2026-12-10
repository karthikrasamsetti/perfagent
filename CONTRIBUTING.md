# Contributing to PerfAgent

How we build PerfAgent: set up, branch, change, check and release. Read this once before your first change.

## Set up

```bash
uv sync                                   # Python 3.12 and locked dependencies into .venv
npm --prefix frontend ci                  # frontend dependencies
uv run pre-commit install                 # checks before each commit
cp .env.example .env                      # then fill in your own values; never commit .env
```

Run the app locally on three ports:

| Port | What | Command |
| --- | --- | --- |
| 5173 | Frontend (all screens) | `npm --prefix frontend run dev` |
| 8080 | Backend API | `uv run uvicorn perfagent.api.app:app --reload --reload-dir src --host 127.0.0.1 --port 8080` |
| 8010 | Practice shop (safe test target) | `uv run python -m perfagent.practice_api --port 8010` |
| 8011 | Practice gRPC service (optional, for gRPC steps) | `uv sync --group grpc`, then add `--grpc-port 8011` to the practice shop command |

`--reload-dir src` makes the backend restart only when Python code changes. Without it the reloader watches the whole folder (frontend builds, screenshots, `node_modules`) and keeps a CPU core busy.

Set `PERFAGENT_FRONTEND_URL=http://localhost:5173` in `.env` so the backend stays API-only in development.

## Branches

- `master` is the latest checked release.
- `develop` collects work for the next release.
- Work on a short branch from `develop` named by type and topic, for example `feat/secret-store`, `fix/review-weights` or `docs/testing-guide`.
- Merge back into `develop` with `--no-ff` after the checks pass. Release by merging `develop` into `master`.
- Never force-push `master` or `develop`.

The full process is in [docs/development/branching.md](docs/development/branching.md).

## Commits

- One logical change per commit, with a subject line in the imperative ("Add the request inspector").
- The body says why, and what a reviewer should know.
- Formatting-only commits go into `.git-blame-ignore-revs`.

## Before you open a pull request

| Check | Command |
| --- | --- |
| Python lint and format | `uv run ruff check src tests` and `uv run ruff format --check src tests` |
| Python tests (quick) | `uv run pytest -q -m "not k6"` |
| Python tests (full, real k6) | `uv run pytest -q` |
| Frontend lint and types | `npm --prefix frontend run lint` and `npx --prefix frontend tsc --noEmit -p frontend` |
| Frontend tests | `npm --prefix frontend test` |
| Browser checks | `npm --prefix frontend run build`, then `node tests/ui_smoke.cjs` (set `PERFAGENT_EDGE_PATH` to Chrome) |
| Page speed runs | Need Chrome or Chromium; found automatically, or set `PERFAGENT_BROWSER_PATH` in `.env` |

After a frontend change, commit the rebuilt app in `src/perfagent/web/spa`.

## Rules we keep

- **Secrets:** never commit secrets, tokens, real customer data or `.env`.
- **Masking:** screens, logs, reports and AI prompts mask credentials.
- **Test isolation:** tests never write to the database named in `.env`; `tests/conftest.py` gives each test its own database.
- **Load targets:** load goes only to the practice shop or verified sites. Never load-test third-party sites.
- **AI:** AI drafts and suggests. Pass or fail always comes from fixed rules on measured numbers.
- **Clean-up after checks:** stop every scratch server and browser you start for a check.
- **Writing:** UI text is plain, sentence case, and says what happens next. Errors say what went wrong and how to fix it.
- **Docs:** keep `docs/model-handoff.md` and the status pages current when behaviour changes.

## Dependencies

- **Python:** add to `pyproject.toml`, then run `uv lock`.
- **Requirements files:** regenerate `requirements.txt` with `uv export --no-dev --no-hashes --no-emit-project -o requirements.txt`, keeping its header.
- **Frontend:** pin exact versions with `npm install --save-exact`.
- **Automatic updates:** Dependabot opens weekly grouped pull requests for minor and patch updates.
- **Major upgrades:** each one is its own change, with the full test run.
