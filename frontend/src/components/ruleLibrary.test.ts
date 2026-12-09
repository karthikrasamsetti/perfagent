import { describe, expect, it } from 'vitest'
import { outcomeText, ruleLabel, usageSummary, type LibraryTest } from './ruleLibraryModel'

describe('requirements library wording', () => {
  it('labels rules plainly', () => {
    expect(ruleLabel({ metric: 'p95_ms', op: '<=', value: 800 })).toBe('p95 ≤ 800 ms')
    expect(ruleLabel({ metric: 'error_rate', op: '<', value: 0.007 })).toBe('error rate < 0.7%')
    expect(ruleLabel({ metric: 'p99_ms', op: '<', value: 500, step: 'Checkout' })).toBe('p99 < 500 ms for Checkout')
  })

  it('summarizes who uses a set', () => {
    expect(usageSummary({ id: 'a', tests: [], met: 0, missed: 0, not_run: 0 })).toBe('No test uses these rules yet.')
    const tests = Array(4).fill(null) as LibraryTest[]
    expect(usageSummary({ id: 'a', tests, met: 2, missed: 1, not_run: 1 }))
      .toBe('Used by 4 tests: 2 meet it, 1 misses it, 1 not run yet.')
    expect(usageSummary({ id: 'a', tests: tests.slice(0, 2), met: 1, missed: 0, not_run: 0 }))
      .toBe('Used by 2 tests: 1 meets it, 1 not measured.')
  })

  it('says why a test misses', () => {
    const base = { plan_id: 'p', project_id: 'x', project_name: 'Shop', test_name: 'Checkout', uses: 'all' } as const
    expect(outcomeText({ ...base, latest: null })).toBe('Not run yet')
    expect(outcomeText({ ...base, latest: { run_id: 'r', at: '', outcome: 'missed', missed: ['p95 ≤ 800 ms'], unknown: [] } }))
      .toBe('Misses p95 ≤ 800 ms')
  })
})
