# Script generators

PerfAgent turns an approved plan into a script with deterministic templates (no AI).
k6 is the primary tool. Locust, JMeter and Gatling are **experimental**: the
script is a reviewed starting point that you run in that tool yourself.

The same information is available to the UI from `GET /api/tools` (`details`) and in
every `POST /api/plan/{plan_id}/generate` response (`experimental`, `known_gaps`).
The source of truth is `src/perfagent/generator/catalog.py`; keep this page in step.

| Tool | File | Status | Runs in PerfAgent |
| --- | --- | --- | --- |
| k6 | `loadtest.js` | Primary | Yes: Verify, smoke, run, Git export, release decisions |
| Locust | `locustfile.py` | Experimental | No |
| JMeter | `loadtest.jmx` | Experimental | No |
| Gatling | `LoadSimulation.scala` | Experimental | No |

Every experimental file starts with an `EXPERIMENTAL` comment that lists its gaps.

## Gaps shared by all experimental tools

- Request-rate (arrival-rate) schedules and k6-only executors are not supported;
  generation stops with an error instead of producing a different workload.
- PerfAgent cannot run, verify, smoke-test or export these scripts to Git.
- Release decisions and baselines only use k6 results.

## Locust

PerfAgent generates Locust files but does not install or run Locust. To run an exported `locustfile.py`, install it yourself with `pip install locust`.

Each journey is a `SequentialTaskSet`, so its steps run **in order**, one task per
step (`step_1_…`, `step_2_…`). The journey's user class (`HttpUser`) keeps the plan's
weight. A small runtime in the generated file handles:

- **Captures** (`extract`): JSON paths such as `data.items[0].id`, headers, cookies
  and regex groups. Values are available to later steps as `${name}`.
- **Checks** (`assertions`): status, JSON field, body contains / does not contain and
  response time. An expected non-2xx status (for example 404) counts as a pass.
- **Headers** from the plan, filled per request. A header that still refers to a
  value not captured yet (a token before login) is left out of that request.
- **Data files** (CSV, TSV, TXT, JSON, JSONL) next to the script, with the plan's
  row mode (random, sequential or unique; unique stops the user when rows run out).
- **Generated values** such as `${uuid}`, `${randomInt(1,10)}`, `${timestamp}`.
- **Think time** between steps (`wait_time = between(min, max)`).
- **Pass/fail rules**: when Locust stops, p50/p90/p95/p99/average/max response
  time and error rate are compared with the plan's rules; a broken rule sets exit code 1.
- The load stages become a `LoadTestShape`.

Known gaps:

- Pass/fail rules are checked once at the end, from Locust's own (approximated)
  percentiles; other k6 metrics are ignored. A rule for one step uses that step's
  statistics; journey and tag rules are not checked and are listed when the run ends.
- The bot protection bypass header reads its value from its environment variable.
- Realistic fake data uses a small built-in list, so values differ from k6.
- Unique data rows are shared per Locust process; distributed runs can reuse rows.
- Think time also follows the last step of a journey.

## JMeter

One thread group per journey, sized by weight, with an HTTP sampler per step.

Known gaps:

- Captured values are not wired up. Later steps reference `${name}` JMeter
  variables; add a JSON Extractor (or similar) to define them.
- Plan headers (including authorization) and data files are not added. Add an HTTP
  Header Manager and a CSV Data Set Config. The bot protection bypass header is added
  and reads its value from a property: run JMeter with `-J<NAME>=value`.
- No think time between steps.
- One linear ramp over 20% of the duration replaces the plan's stages.
- Status checks keep their comparison (`< 400` becomes a status-code pattern).
  JSON field checks become "response contains" text checks (equals and exists only);
  response-time and JSON comparison checks are listed in a disabled assertion on the step.
- Pass/fail rules (thresholds) are not added.

## Gatling

One Gatling scenario per journey with a pause after each step and basic checks.

Known gaps:

- Captured values are not saved. Later steps reference `#{name}` session values;
  add `jsonPath(...).saveAs(...)` checks.
- Plan headers (including authorization) and data files are not added; add them to
  the HTTP protocol and a feeder. The bot protection bypass header is added and reads
  its value from the environment.
- `${uuid}`, `${timestamp}` and `${randomInt(a,b)}` become Gatling EL functions; other
  generated values become `#{name}` session references that need a feeder. A literal
  `#{` in plan text is written `##{`, so Gatling does not evaluate it.
- One ramp over 20% of the duration replaces the plan's stages.
- Status, body text, response time and JSON field checks are translated; a check with
  no Gatling equivalent is listed in a comment on the step.
- Pass/fail rules (thresholds) are not added as Gatling assertions.
