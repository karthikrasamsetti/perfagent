# F5: test data at scale

Goal: a big test (thousands of users, several machines, several regions) gets enough
unique rows without anyone building a CSV by hand, and PerfAgent says before the run
whether the rows will last. The planner agent drafted this design on 21 December 2026.

## Problems found while planning

- **Per-user rows repeat across machines.** A per-user row is `DATA[(__VU-1) % len]`
  (`generator/k6_renderer.py`). `__VU` starts at 1 on every machine, so with Machines = 2
  (S3) or two regions (F3) user 1 on each machine gets the same row. Fix: `exec.vu.idInTest`,
  which k6 numbers across the whole test when segments are used.
- **The integrations guide overstates uniqueness.** `docs/guides/integrations.md` says each
  machine gets its own rows. That is true only for `unique` mode; it is corrected in batch 2.
- Every run starts again at row 0, so a second run reuses the first run's users.
- The Docker worker refuses data over 5 MiB; uploads stop at 5 MiB too.
- Snapshots copy the whole `data_content`, so a large file is stored once per run.

## What exists

- `DataFile` in `contracts/load_model.py`: `row_mode` random, sequential or unique.
- `DataFileRow.content` stores uploads; `POST /api/data` reads them (`load_data`).
- `generator/k6_data.py`: `SharedArray` and `k6_row_pick`; unique mode aborts with
  "Data file exhausted".
- Test data manager (`api/test_data.py`), the readiness `data` check, and
  `include_data` in the framework export.

## Decisions

- **Generated rows.** `DataFile.generator` is a spec: `rows` (up to 100,000), `seed`,
  `start` and up to 12 columns.
  - Column kinds:
    - `pattern`: text with `{n}`, `{n:06}` or `{run}`;
    - `pick`: one of up to 50 values;
    - `number`: between min and max;
    - `text`: 4 to 32 letters and digits;
    - `env`: read from a `PERF_FILL_*` value at run time.
  - The key is left out when it is unset, so older plans keep their fingerprint.
  - `data/generate.py` is standard library only. Each column has its own seeded generator, so adding a column leaves the others unchanged.
  - `{run}` is a short run tag, the PerfAgent run id or the CI run number, so two runs do not reuse users.
- **When rows are made.** Rows are made when the run starts. The snapshot keeps the spec, not the rows, and `data_version` is a hash of the spec.
- **`env` columns.** They are never written to a file; k6 merges them from `__ENV` by row.
- **Uploads.** Up to 25 MiB and 100,000 rows. Column repeat counts are kept in `DataFileRow.stats_json` (migration 0027). The Docker worker accepts 32 MiB.
- **Rows needed** (`data/rows_needed.py`). Unique rows are dealt out to journeys in turn, so n journeys need n times the busiest journey's iterations:
  - random mode always passes;
  - sequential mode warns;
  - unique per-iteration journeys need iterations:
    - exact for fixed iterations;
    - exact plus 2% for arrival rate;
    - for closed models, an estimate from the last run times 1.1, or an upper bound;
  - per-user rows need the peak users plus the browser users;
  - each extra machine adds 2%.
  - An exact shortage fails. An estimate, a margin under 10% or repeated values give a warning.
- **Readiness.** A `data_rows` check called "Enough rows". A failed check blocks the run with 409. Smoke and verify runs need one row per journey.
- **Unique per-user.** When users outnumber rows, the run stops instead of wrapping.
- **CI.** The export writes `tests/<t>/data.spec.json` and `scripts/make_data.py`. `collect_k6` makes the rows before k6 runs. The manifest gets `rows_needed`. Exit code 108 sets `stopped_reason`.
- **API:**
  - `POST /api/data/generate` returns the fields, the row count and 3 masked rows;
  - `POST /api/data/generate.csv`;
  - `POST /api/data/rows-needed`;
  - no separate `data_generator` body field: the edited plan sent to Generate already carries `data_file.generator`.

## Batches

| Batch | Work | Status |
| --- | --- | --- |
| 1 | Generator and contract (`data/generate.py`, `DataFile.generator`) | Done |
| 2 | Run paths and k6: rows made at run start, `exec.vu.idInTest`, env columns, a real k6 test of segment uniqueness | Done |
| 3 | Uploads at scale: 25 MiB, column stats, migration 0027, Docker worker | Done |
| 4 | Rows needed, readiness check, API | Done |
| 5 | CI export: `data.spec.json`, `make_data.py`, collector | Done |
| 6 | UI (Review → Test data → Make rows), docs, build | Done |

## Open questions and defaults

1. Should the cap be 100,000 rows? Default: yes.
2. Should a shortage block the run? Default: yes, when it is exact; an estimate only warns.
3. Should unique per-user rows wrap when users outnumber rows? Default: no, the run stops.
4. Should snapshots share identical uploads? Default: not now.
5. Should `{run}` be allowed in pass-rule names? Default: allowed, with a warning.
