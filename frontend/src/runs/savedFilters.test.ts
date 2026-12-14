import { expect, it } from 'vitest'
import { matchesRunPeriod } from './savedFilters'

it('uses the local Monday boundary for a saved this-week filter', () => {
  const now = new Date(2026, 11, 16, 12)
  expect(matchesRunPeriod(new Date(2026, 11, 14).toISOString(), 'week', now)).toBe(true)
  expect(matchesRunPeriod(new Date(2026, 11, 13, 23, 59).toISOString(), 'week', now)).toBe(false)
  expect(matchesRunPeriod(new Date(2026, 11, 13, 23, 59).toISOString(), 'sevenDays', now)).toBe(true)
  expect(matchesRunPeriod('unknown', 'sevenDays', now)).toBe(false)
})
