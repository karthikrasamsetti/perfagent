import { expect, it } from 'vitest'
import { elapsedLabel } from './activeRuns'

it('formats active run time without displaying negative clock skew', () => {
  expect(elapsedLabel(1000, 135000)).toBe('2:14')
  expect(elapsedLabel(1000, 1800)).toBe('0:00')
  expect(elapsedLabel(1000, 500)).toBe('0:00')
})

it('is idle only when no run is moving', async () => {
  const { isIdle } = await import('./activeRuns')
  const ci = (status: string, report_id: string | null = null) => ({ status, report_id }) as never
  expect(isIdle({ local: [], external: [] })).toBe(true)
  expect(isIdle({ local: [], external: [ci('completed', 'r1'), ci('dispatch_error')] })).toBe(true)
  expect(isIdle({ local: [], external: [ci('in_progress')] })).toBe(false)
  expect(isIdle({ local: [{} as never], external: [] })).toBe(false)
})
