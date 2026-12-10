import { expect, it } from 'vitest'
import fixture from './runChartFixture.json'
import {
  checksSummary, dataSummary, errorTotals, errorsSummary, fmtNum, fmtTime, histogramSummary, integerTicks, latencySummary,
  linePath, nearestIndex, spreadLabels, niceMax, sortedChecks, sparkLabel, throughputPairs, throughputSummary, timeTicks,
  type CheckResult, type LatencyHistogram, type TimelinePoint,
} from './runChartData'

/* The fixture is a real k6 run against the practice shop, aggregated by the server. Its
   python_summaries are the HTML export's chart sentences, so both reports say the same thing. */
const snapshot = fixture.snapshot
const points = snapshot.timeline.points as TimelinePoint[]
const py = fixture.python_summaries

it('words every chart summary exactly as the HTML export does', () => {
  expect(latencySummary(points)).toBe(py.latency)
  expect(throughputSummary(points)).toBe(py.throughput)
  expect(errorsSummary(points)).toBe(py.errors)
  expect(histogramSummary(snapshot.latency_histogram as LatencyHistogram, snapshot.latency)).toBe(py.histogram)
  expect(dataSummary(points)).toBe(py.data)
  expect(checksSummary(sortedChecks(snapshot.checks as CheckResult[]))).toBe(py.checks)
})

it('groups error responses by status class with their codes', () => {
  expect(errorTotals(points)).toEqual([{ key: '4xx', label: 'Client errors (4xx)', total: 128, codes: '401 × 64, 404 × 64' }])
  expect(errorTotals([{ t: 0, errors: { '503': 2, '0': 1, '429': 4 } }]).map(c => [c.key, c.total])).toEqual([['5xx', 2], ['4xx', 4], ['0', 1]])
  expect(errorsSummary([{ t: 0 }])).toBe('No error responses were recorded.')
})

it('leaves the newest, possibly partial interval out of throughput against users', () => {
  const pairs = throughputPairs(points)
  expect(pairs.length).toBe(points.filter(p => (p.vus ?? 0) > 0).length - 1)
  expect(pairs.every(p => p.users > 0)).toBe(true)
  expect(throughputSummary(points.slice(0, 1))).toBe('Not enough intervals yet.')
})

it('sorts checks by pass rate, lowest first', () => {
  expect(sortedChecks(snapshot.checks as CheckResult[]).map(c => c.name)).toEqual(['missing is fast', 'search ok', 'missing is 404', 'products 200'])
  expect(checksSummary([{ name: 'ok', passed: 3, failed: 0, total: 3 }])).toBe('1 check; it passed every time.')
})

it('formats axes and paths', () => {
  expect(niceMax(17.3)).toBe(20)
  expect(niceMax(2.4)).toBe(2.5)
  expect(timeTicks(10)).toEqual([0, 2, 4, 6, 8, 10])
  expect(timeTicks(3600).length).toBeLessThanOrEqual(7)
  expect(integerTicks(3.2)).toEqual([0, 1, 2, 3])
  expect(fmtTime(90)).toBe('1m 30s')
  expect(fmtTime(3900)).toBe('1h 5m')
  expect(fmtNum(17.84)).toBe('17.8')
  expect(fmtNum(1234.4)).toBe('1,234')
  expect(fmtNum(null)).toBe('–')
  expect(linePath([[0, 1], null, [2, 3], [4, 5]])).toBe('M0.0 1.0 M2.0 3.0 L4.0 5.0')
  expect(nearestIndex(points, 4.4)).toBe(4)
  expect(sparkLabel('Search', [1, null, 3])).toBe('Search: p95 over time from 1 to 3 ms, highest 3 ms')
})


it('spreads crowded line labels apart and keeps them centred on their lines', () => {
  const placed = spreadLabels([100, 101, 103])
  expect(placed[1] - placed[0]).toBeGreaterThanOrEqual(15)
  expect(placed[2] - placed[1]).toBeGreaterThanOrEqual(15)
  expect((placed[0] + placed[1] + placed[2]) / 3).toBeCloseTo((100 + 101 + 103) / 3)
  expect(spreadLabels([10, 60])).toEqual([10, 60])
})
