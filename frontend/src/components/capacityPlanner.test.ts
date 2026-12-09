import { describe, expect, it } from 'vitest'
import { whatIf, type Capacity, type CapacityPoint } from './capacityModel'

const point = (load: number, within: boolean, over: Partial<CapacityPoint> = {}): CapacityPoint => ({
  load, unit: 'VUs', kind: 'hold', rps: load * 2, p95_ms: 100 + load, error_rate: within ? 0 : 0.05,
  within, breaches: within ? [] : ['error rate < 1%: 5%'], run_id: 'r' + load, at: '2026-12-01', ...over,
})
const capacity = (points: CapacityPoint[]): Capacity => {
  const passing = points.filter(p => p.within), failing = points.filter(p => !p.within)
  return {
    plan_id: 'p', unit: 'VUs', rules: ['p95 < 800 ms'], runs: 1, points,
    proven: passing.length ? passing.reduce((a, b) => (b.load > a.load ? b : a)) : null,
    first_break: failing.length ? failing.reduce((a, b) => (b.load < a.load ? b : a)) : null, unstable: false,
  }
}

describe('capacity what-if', () => {
  const data = capacity([point(50, true), point(100, true), point(200, false)])

  it('answers from the nearest proven load at or above the expected one', () => {
    const answer = whatIf(data, 40)!
    expect(answer.tone).toBe('good')
    expect(answer.point?.load).toBe(50)
    expect(answer.text).toContain('The highest proven load is 2.5× this.')
    expect(whatIf(data, 100)!.text).toContain('little headroom')
  })

  it('warns between the proven load and the first break, and refuses to extrapolate', () => {
    expect(whatIf(data, 150)).toMatchObject({ tone: 'warn', point: null })
    expect(whatIf(data, 150)!.text).toContain('Run a breaking-point test between them')
    const open = whatIf(capacity([point(50, true)]), 80)!
    expect(open.text).toContain('does not extrapolate')
  })

  it('says not safe when a load at or below the expected one broke the rules', () => {
    expect(whatIf(data, 250)).toMatchObject({ tone: 'bad' })
    expect(whatIf(data, 250)!.text).toContain('error rate < 1%: 5%')
    const flaky = capacity([point(100, true), point(80, false)])
    expect(whatIf(flaky, 90)!.tone).toBe('bad')
  })

  it('ignores empty input and asks for a run when nothing was judged', () => {
    expect(whatIf(data, 0)).toBeNull()
    expect(whatIf(capacity([]), 10)!.text).toContain('No judged full run yet')
  })
})
