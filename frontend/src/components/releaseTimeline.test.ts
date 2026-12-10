import { describe, expect, it } from 'vitest'
import { changeText } from './ReleaseTimeline'

describe('release timeline p95 change', () => {
  it('says slower, faster or the same', () => {
    expect(changeText(0.124)).toEqual({ text: '+12% vs previous', tone: 'worse' })
    expect(changeText(-0.05)).toEqual({ text: '-5% vs previous', tone: 'better' })
    expect(changeText(0.004)).toEqual({ text: 'same as before', tone: '' })
    expect(changeText(null)).toEqual({ text: '', tone: '' })
  })
})

describe('release budget summary', () => {
  it('lists the per-request limits after the whole-test ones', async () => {
    const { budgetSummary } = await import('./releaseBudgets')
    expect(budgetSummary({
      max_p95_ms: 500, max_error_percent: null, min_rps: null, max_p95_regression_percent: null,
      max_request_p95_regression_percent: 15, request_p95_regression_percent: { Search: 20, Checkout: 5 },
    })).toBe("p95 ≤ 500 ms · each request's p95 at most 15% above baseline · Checkout p95 at most 5% above baseline · Search p95 at most 20% above baseline")
  })
})
