# PerfAgent: notes for Claude Code

Read [CONTRIBUTING.md](CONTRIBUTING.md) for setup, ports, branches, checks and the rules we keep, and
[docs/development/claude-handoff.md](docs/development/claude-handoff.md) for where the work stands.

## Which model does which job

The main chat runs on Sonnet (set it once with `/model sonnet`). It does the building: writing and editing code.

- Searching, reading files, running tests and simple mechanical edits go to `scout` (Haiku).
- A bug that is still there after one attempt, or a risky change to login, payments or the database, goes to `fixer` (Opus).
- Planning a big feature, or reviewing logins, payments and user data, goes to `planner` (Fable).

Rules:
- Small, clear tasks stay in the main chat. Do not call `planner` or `fixer` for them.
- Use `scout` whenever a job is mostly searching, reading or running something.
- Never move the main chat to a bigger model yourself. If a task is too hard, hand that part to `fixer` or `planner`.

## Project rules (short)

- Work on a branch from `develop`; merge with `--no-ff`; push only when the owner says so.
- Tests never write to the `.env` database. Load goes only to the practice shop (port 8010) or verified sites.
- Ports: frontend 5173, backend API 8080, practice shop 8010. Stop every scratch server and browser after a check.
- After frontend changes, rebuild (`npm --prefix frontend run build`) and commit `src/perfagent/web/spa`.
- UI work follows the unslop skill and the UI rules in `docs/development/ui-rules.md`.
- Keep `docs/model-handoff.md` and the status pages current.
