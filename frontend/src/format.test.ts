import { expect, it } from 'vitest'
import { formatChange, formatCount, formatDuration, formatPercent, formatRuleOperator, formatTick, measurementTicks, urlParts } from './format'

it('formats measured values and distinguishes zero from missing data', () => {
  expect(formatDuration(412)).toBe('412 ms')
  expect(formatDuration(1401)).toBe('1.4 s')
  expect(formatDuration(null)).toBe('Unavailable')
  expect(formatPercent(0)).toBe('0%')
  expect(formatPercent(0.24)).toBe('0.24%')
  expect(formatCount(1432)).toBe('1,432')
})

it('formats signed changes and consistent rule operators', () => {
  expect(formatChange(-100, '%')).toBe('−100%')
  expect(formatChange(12, '%')).toBe('+12%')
  expect(formatChange(-1400, 'ms')).toBe('−1.4 s')
  expect(formatChange(-0.01, '%')).toBe('−0.01%')
  expect(formatRuleOperator('<=')).toBe('≤')
  expect(formatRuleOperator('>=')).toBe('≥')
})

it('uses round chart ticks and breaks URLs at separators', () => {
  expect(measurementTicks(842).ticks).toEqual([0, 250, 500, 750, 1000])
  const url = 'https://example.test/long-path?search=unbroken'
  expect(urlParts(url)).toEqual(['https:/', '/', 'example.test/', 'long-path?', 'search=unbroken'])
  expect(urlParts(url).join('')).toBe(url)
})

it('never rounds a non-zero error rate down to 0%', () => {
  expect(formatPercent(0.03)).toBe('0.03%')
  expect(formatPercent(0.08)).toBe('0.08%')
  expect(formatPercent(0.5)).toBe('0.5%')
  expect(formatPercent(0.004)).toBe('<0.01%')
  expect(formatPercent(-0.03)).toBe('−0.03%')
  expect(formatPercent(12.34)).toBe('12.3%')
  expect(formatChange(0.03, '%')).toBe('+0.03%')
  expect(formatChange(-0.004, '%')).toBe('0%')
})

it('reads durations after rounding and never shows a negative zero', () => {
  expect(formatDuration(999.996)).toBe('1 s')
  expect(formatDuration(-0.001)).toBe('0 ms')
  expect(formatDuration(999.4)).toBe('999.4 ms')
})

it('labels chart ticks by their step and keeps large values compact', () => {
  const small = measurementTicks(0.004)
  expect(small.ticks.map(tick => formatTick(tick, small.ticks[1]))).toEqual(['0', '0.001', '0.002', '0.003', '0.004'])
  expect(formatTick(10000, 2500)).toBe('10K')
  expect(formatTick(2500, 2500)).toBe('2.5K')
  expect(formatTick(250, 250)).toBe('250')
  expect(formatTick(0.5, 0.25)).toBe('0.5')
})
