# Branches and releases

[Back to PerfAgent](../../README.md) · [Local setup](../getting-started/local-setup.md)

PerfAgent uses two long-lived branches.

| Branch | What it holds | Who updates it |
| --- | --- | --- |
| `master` | The latest checked release. Always runnable. | Only by merging `develop` after the release checks pass |
| `develop` | Integrated work for the next release | Feature branches merge here |

Short-lived feature branches come off `develop` and go back into it. Name them by type and topic, for example `feat/report-next-experiment`, `fix/capacity-step-rules` or `docs/testing-guide`.

## Day-to-day work

1. Start from an up-to-date `develop`.

   ```bash
   git switch develop && git pull
   git switch -c feat/<topic>
   ```

2. Commit in small, self-contained steps. Each message says what changed and why, and the body lists anything a reviewer needs (for example, which cleanup or tracker item it closes).
3. Before merging, run the checks locally.

   ```bash
   uv run pytest -q -m "not k6"                 # quick backend run, about 45 s
   uv run pytest -q                             # full run with real k6, about 3 min
   (cd frontend && npm test && npm run build)    # typecheck, unit tests, and rebuild the SPA (commit it) after frontend changes
   PERFAGENT_EDGE_PATH="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" node tests/ui_smoke.cjs   # browser checks (macOS path shown)
   ```

4. Push the branch and open a pull request into `develop`. GitHub Actions runs the release checks on every pull request. Merge when they pass.
5. Delete the feature branch after it merges.

## Releasing to master

1. Confirm `develop` is green in GitHub Actions and that [docs/model-handoff.md](../model-handoff.md) and the [feature tracker](../status/feature-tracker.md) are current.
2. Open a pull request from `develop` into `master`, or merge locally with a merge commit that summarizes the release.

   ```bash
   git switch master && git pull
   git merge --no-ff develop
   git push origin master
   ```

3. Tag the release when it is something the team will refer to, for example `git tag -a v0.3.0 -m "Requirement-led reports"`.

## Fixes needed on master

Branch from `master` as `fix/<topic>`, merge the fix into `master`, then merge `master` back into `develop` so both carry it.

## Rules

- Nothing is pushed, and no load test runs against a non-local target, without the owner's approval.
- Tests never write to the database configured in `.env`.
- Never force-push `master` or `develop`.
