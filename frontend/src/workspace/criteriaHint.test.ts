import { expect, it } from 'vitest'
import { measurability } from './criteriaHint'

it('promises measurement only where the planner links a rule', () => {
  expect(measurability('p95 under 1000 ms at the peak rate', 50)).toBe('measured')
  expect(measurability('Error rate below 1% at the peak rate', 50)).toBe('measured')
  expect(measurability('No errors during checkout', null)).toBe('measured')
  expect(measurability('Sustains 50 req/s', 50)).toBe('measured')
  expect(measurability('Sustains 80 req/s', 50)).toBe('unmeasured')
  expect(measurability('Sustains 50 req/s', null)).toBe('unmeasured')
  expect(measurability('Fast enough for customers', 50)).toBe('unmeasured')
  expect(measurability('Checkout returns an order id', 50)).toBe('response')
  expect(measurability('p95 is fine', 50)).toBe('unmeasured')
})
