export type CapacityPoint = {
  load: number; unit: string; kind: string; rps: number | null; p95_ms: number | null; error_rate: number | null
  within: boolean; breaches: string[]; run_id: string; at: string
}
export type Capacity = {
  plan_id: string; unit: string | null; rules: string[]; runs: number; points: CapacityPoint[]
  proven: CapacityPoint | null; first_break: CapacityPoint | null; unstable: boolean
}
export type WhatIf = { tone: 'good' | 'warn' | 'bad'; text: string; point: CapacityPoint | null }

const num = (value: number) => value.toLocaleString('en-US', { maximumFractionDigits: 2 })
export const pointText = (point: CapacityPoint) => [
  point.p95_ms !== null ? `p95 ${num(point.p95_ms)} ms` : '',
  point.error_rate !== null ? `errors ${num(point.error_rate * 100)}%` : '',
  point.rps !== null ? `${num(point.rps)} req/s` : '',
].filter(Boolean).join(', ')

/** What past runs say about an expected load. Never extrapolates beyond the loads tested. */
export function whatIf(capacity: Capacity, expected: number): WhatIf | null {
  if (!Number.isFinite(expected) || expected <= 0) return null
  const unit = capacity.unit || ''
  if (!capacity.points.length) return { tone: 'warn', text: 'No judged full run yet. Run the test with pass rules first.', point: null }
  const broke = capacity.points.filter(p => !p.within && p.load <= expected).sort((a, b) => a.load - b.load)[0]
  if (broke) {
    return {
      tone: 'bad', point: broke,
      text: `Not safe: at ${num(broke.load)} ${unit} a run broke the rules (${broke.breaches.join('; ') || pointText(broke)}).`,
    }
  }
  const held = capacity.points.filter(p => p.within && p.load >= expected).sort((a, b) => a.load - b.load)[0]
  if (held) {
    const top = capacity.proven ? capacity.proven.load / expected : 1
    return {
      tone: 'good', point: held,
      text: `Proven: at ${num(held.load)} ${unit} the test stayed within its rules (${pointText(held)}).` +
        (top >= 1.05 ? ` The highest proven load is ${num(top)}× this.` : ' There is little headroom above it.'),
    }
  }
  const proven = capacity.proven ? num(capacity.proven.load) + ' ' + unit : 'nothing yet'
  if (capacity.first_break) {
    return {
      tone: 'warn', point: null,
      text: `Not tested: proven up to ${proven}, and the rules broke at ${num(capacity.first_break.load)} ${unit}. Run a breaking-point test between them.`,
    }
  }
  return {
    tone: 'warn', point: null,
    text: `Above anything tested (proven up to ${proven}). PerfAgent does not extrapolate: run a test at ${num(expected)} ${unit} or more.`,
  }
}
