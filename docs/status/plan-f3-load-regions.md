# F3: load from several regions

Status: built (batches 1–6, 21 December 2026). Planned by the planner agent. A live run on real runners in two regions is still to do (F3-live, the owner's checklist item K).

Goal: one CI run sends load from 1 to 5 named regions at the same time, each using a runner the client already has there. The imported report shows the overall numbers plus a **By region** table, and flags a region that is clearly slower or failing more. It is item 3 of [plan-real-world-acceptance.md](plan-real-world-acceptance.md) §3b and builds on S3.

## Found while planning: merged S3 results could not be imported

`merge_k6` writes `parts` and `approximate_metrics`, and `missing_parts` when a machine sent nothing. `CiEvidence` (`analyzer/ci_evidence.py`) forbids unknown keys, so every import of a merged result failed with "Invalid k6 JSON summary." This affected GitHub import, Azure through the result publisher, and manual upload. Merged `retained` could also pass the 2048 limit. Batch 1 fixed both, and the live S3 check needs that fix.

## What exists

- **S3 split:** `collect_k6.segment_args(part, parts)` gives an even split. `PERFAGENT_PART` and `PERFAGENT_PARTS` come from the GitHub matrix or Azure `strategy: parallel`. `merge_k6.merge_folder` merges `parts/*/` into `results/`. Only part 1 sends live telemetry.
- **Templates:** `templates.github(ctx)` and `templates.azure(ctx)`, with ctx built by `framework.build_framework`. There is one CI file per framework.
- **Dispatch:** `LaunchBody.parts` (`api/github_actions.py`) and `AzureLaunch.parts` (`api/azure_pipelines.py`). The UI field is `MachineCount.tsx`.
- **Import:** `_import_ci_result` and `_parse_ci_artifact` in `api/projects.py`. The report is in `analyzer/report.py` and findings come from `analyzer/diagnostics.py`.

## Decisions (v1)

- **Regions are set at export, not at dispatch.**
  - They live in Project settings under `load_regions`, next to `framework_name` and `ci`.
  - The runner labels and pool names are written into the YAML as checked, fixed values. No dispatch input can choose a runner.
  - Azure gets one job per region. Changing regions means exporting again.
- **Stored shape** (no key means no regions):
  ```json
  "load_regions": [
    {"name": "eu-west", "github_runs_on": ["self-hosted", "eu-west"], "azure_pool": "perf-eu-west", "weight": 2, "machines": 2},
    {"name": "us-east", "github_runs_on": ["self-hosted", "us-east"], "azure_pool": "perf-us-east", "weight": 1, "machines": 1}
  ]
  ```
- **Validation** (`LoadRegion`, checked in `ProjectBody` and again in `build_framework`):

  | Field | Rule |
  | --- | --- |
  | Number of regions | 0, or 1–5 |
  | `name` | `^[a-z][a-z0-9-]{0,23}$`, unique, not `all` |
  | `github_runs_on` | 1–3 labels matching `^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$`, no duplicates. Required when GitHub is exported |
  | `azure_pool` | `^[A-Za-z0-9][A-Za-z0-9 ._-]{0,62}[A-Za-z0-9]$` or one character. Not `Microsoft-hosted`. Required when Azure is exported |
  | `weight` | 1–10, default 1 |
  | `machines` | 1–10, default 1. All machines together at most 20 |

  Values reach YAML through `json.dumps`.
- **Warnings at export** (they do not block):
  - Jenkins and GitLab ignore regions.
  - A GitHub-hosted label such as `ubuntu-*` does not pin a region.
  - Two regions share labels or a pool.
  - A region gets no users.
- **Splitting.**
  - A region's share is `weight / Σweights`, split evenly over its machines.
  - `regions.region_parts()` uses `fractions.Fraction` and gives each part an explicit `PERFAGENT_SEGMENT`, plus one `PERFAGENT_SEGMENT_SEQUENCE`.
- **Starting together.**
  - A plan job sets `PERFAGENT_START_AT` to now + 180 s. The collector waits until then, at most 15 minutes.
  - The merge records `start_spread_s`. Over 30 s, the report warns "Regions did not start together."
- **Tagging.**
  - `perfagent_evidence` gets `region`, `segment` and `started_at`, but only when `PERFAGENT_REGION` is set.
  - Artifacts are named `perf-results-<fw>-part-<n>-<region>`.
- **Pass rules stay global.** A slow region is a finding, not a failure.
- **Local runs** ignore regions, with the note "Regions apply to CI runs only."
- **The Machines field** becomes a "Load from …" line when the project has regions. The API refuses `parts > 1` (409).
- **Merged per region:** `perfagent_evidence.regions[]` holds `name, parts, share, requests, failed, error_rate, rps, p50_ms, p95_ms, p99_ms, avg_ms, exact, missing_parts`.
- **Shown in:**
  - `snapshot.per_region`;
  - a **By region** table in the report and the run view;
  - findings "Slower from {region}" (p95 ≥ 1.5× the others' median and at least 100 ms more) and "More errors from {region}" (at least 1% and at least 3× the others).

## Batches

| # | Batch | Status |
| --- | --- | --- |
| 1 | Fix S3 import (`CiEvidence` accepts `parts`, `approximate_metrics`, `missing_parts`; `retained` capped; `execution.parts`/`missing_parts`). Golden CI files frozen in `tests/fixtures/ci_templates/` | Done |
| 2 | Contract and validation: `gitexport/regions.py` (`LoadRegion`, `parse_regions`, `require_runners`, `region_parts`, `region_warnings`), `ProjectBody.load_regions` | Done |
| 3 | Collector and merge: explicit segments, region tag, start wait, `merge_regions`, `start_spread_s` | Done |
| 4 | Templates: GitHub matrix include with `runs-on` per region, Azure job per region, plan job; manifest and warnings | Done |
| 5 | Import, report, findings, dispatch guard | Done |
| 6 | UI: Project settings "Load regions", "Load from" line, By region table | Done |
| 7 | Docs and the owner's live check (F3-live: one GitHub run on two self-hosted runners with different labels) | Docs done; live check waits for the owner |

## Found while building

- **k6 rounds users to whole numbers.** Four users at 2:1 run as 3 and 1, so iterations split 300 and 100, not 267 and 133. The merge therefore reports `share` (the requests each region really sent) next to `planned_share` (from its segment).
- **The shipped scripts avoid `zip(strict=)`**, because self-hosted runners may have an older Python.
- **Regenerating `schema.d.ts`** needs `openapi-typescript --default-non-nullable false`. Without the flag, every field with a default becomes required.

## Out of scope

- Starting machines in any cloud.
- Regions for Jenkins or GitLab.
- Regions for local runs (that is S5).
- Pass rules per region.
- Live telemetry per region (only part 1 reports during the run).
- Region trends.

## Risks

- `runs-on` with a list from the matrix is documented by GitHub but not yet proven here.
- A tiny share can give a part 0 users.
- Queue delays longer than 180 s break the overlap; the report warns.
- Self-hosted runners need `python3`, `curl`, `sha256sum` and `tar`.
- Each region's IP addresses must be on the client's allowlist.
- Each part checks the global thresholds on its own share and can turn red even when the merged result passes (already true in S3).

## Open questions for the owner (defaults used until answered)

1. Should a later version add an optional p95 rule per region? Default: no.
2. Is 180 s the right shared start delay? Default: 180 s.
3. Are 5 regions and 20 machines the right limits? Default: yes.
