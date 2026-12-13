import { expect, it } from 'vitest'
import { formatChange, formatCount, formatDuration, formatPercent, formatRuleOperator, measurementTicks, urlParts } from './format'

it('formats measured values and distinguishes zero from missing data', () => {
  expect(formatDuration(412)).toBe('412 ms')
  expect(formatDuration(1401)).toBe('1.4 s')
  expect(formatDuration(null)).toBe('Unavailable')
  expect(formatPercent(0)).toBe('0%')
  expect(formatPercent(0.24)).toBe('0.2%')
  expect(formatCount(1432)).toBe('1,432')
})

it('formats signed changes and consistent rule operators', () => {
  expect(formatChange(-100, '%')).toBe('−100%')
  expect(formatChange(12, '%')).toBe('+12%')
  expect(formatChange(-1400, 'ms')).toBe('−1.4 s')
  expect(formatChange(-0.01, '%')).toBe('0%')
  expect(formatRuleOperator('<=')).toBe('≤')
  expect(formatRuleOperator('>=')).toBe('≥')
})

it('uses round chart ticks and breaks URLs at separators', () => {
  expect(measurementTicks(842).ticks).toEqual([0, 250, 500, 750, 1000])
  const url = 'https://example.test/long-path?search=unbroken'
  expect(urlParts(url)).toEqual(['https:/', '/', 'example.test/', 'long-path?', 'search=unbroken'])
  expect(urlParts(url).join('')).toBe(url)
})
