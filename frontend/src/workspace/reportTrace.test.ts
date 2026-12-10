import { expect, it } from 'vitest'
import { traceStagesFromCapacity } from './reportTrace'

const stage = (index: number, kind: string, start: number, target: number, rps: number | null, p95: number | null, covered = true) =>
  ({ index, kind, start_load: start, target_load: target, unit: 'req/s', planned_load: kind === 'hold' ? `${target} req/s` : `${start} → ${target} req/s`,
    covered, rps, p95_ms: p95 })

it('plots steady stages when a test has several', () => {
  const result = traceStagesFromCapacity({
    rules: [{ metric: 'p95_ms', op: '<', limit: 200 }],
    stages: [stage(1, 'ramp', 0, 5, 3, 60), stage(2, 'hold', 5, 5, 5, 82), stage(3, 'ramp', 5, 10, 7, 90), stage(4, 'hold', 10, 10, 10, 255)],
  })
  expect(result.limit).toBe(200)
  expect(result.stages.map(s => [s.load, s.value, s.label])).toEqual([[5, 82, '5 req/s'], [10, 255, '10 req/s']])
})

it('uses the ramp-up and hold for a single-peak test and drops the ramp-down', () => {
  const result = traceStagesFromCapacity({
    stages: [stage(1, 'ramp', 0, 20, 9.83, 96.4), stage(2, 'hold', 20, 20, 20.1, 121), stage(3, 'ramp', 20, 0, 8.7, 88)],
  })
  expect(result.limit).toBeNull()
  expect(result.stages.map(s => s.load)).toEqual([9.8, 20.1])
  expect(result.stages.map(s => s.value)).toEqual([96, 121])
})

it('draws nothing without two measured stages', () => {
  expect(traceStagesFromCapacity(null).stages).toEqual([])
  expect(traceStagesFromCapacity({ stages: [stage(1, 'hold', 5, 5, 5, 80), stage(2, 'hold', 10, 10, null, null, false)] }).stages).toEqual([])
})

it('ignores error-rate and greater-than rules for the requirement line', () => {
  const result = traceStagesFromCapacity({
    rules: [{ metric: 'error_rate', op: '<', limit: 0.01 }, { metric: 'p95_ms', op: '>', limit: 10 }],
    stages: [stage(1, 'hold', 5, 5, 5, 80), stage(2, 'hold', 10, 10, 10, 90)],
  })
  expect(result.limit).toBeNull()
})

it('keeps not-yet-run stages as empty slots during a live run', () => {
  const live = traceStagesFromCapacity({
    stages: [stage(1, 'hold', 5, 5, 5, 82), stage(2, 'hold', 10, 10, 10, 96), stage(3, 'hold', 15, 15, null, null, false),
      stage(4, 'ramp', 15, 0, null, null, false)],
  }, { live: true })
  expect(live.stages.map(s => [s.load, s.value])).toEqual([[5, 82], [10, 96], [15, null]])
  expect(traceStagesFromCapacity({ stages: [stage(1, 'hold', 5, 5, 5, 82), stage(2, 'hold', 10, 10, null, null, false)] }).stages).toEqual([])
})
