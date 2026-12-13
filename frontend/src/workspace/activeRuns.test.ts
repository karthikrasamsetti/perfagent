import { expect, it } from 'vitest'
import { elapsedLabel } from './activeRuns'

it('formats active run time without displaying negative clock skew', () => {
  expect(elapsedLabel(1000, 135000)).toBe('2:14')
  expect(elapsedLabel(1000, 1800)).toBe('0:00')
  expect(elapsedLabel(1000, 500)).toBe('0:00')
})
