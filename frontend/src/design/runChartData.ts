/* Data helpers for the run charts (R5). Pure functions, so they are unit tested.
   The server records the series (src/perfagent/stats/timeline.py) and the HTML export draws
   the same charts with the same wording (src/perfagent/analyzer/run_charts.py). */

export interface TimelinePoint {
  t: number
  seconds?: number
  requests?: number
  rps?: number
  p50?: number | null
  p95?: number | null
  p99?: number | null
  vus?: number | null
  failed?: number
  errors?: Record<string, number>
  checks_passed?: number
  checks_failed?: number
  iterations?: number
  sent?: number
  received?: number
}
export interface EndpointSeries { name: string; requests: number[]; p95: (number | null)[] }
export interface RunTimeline { version?: number; bucket_seconds?: number; points?: TimelinePoint[]; endpoints?: EndpointSeries[] }
export interface LatencyHistogram { start_ms: number; bin_ms: number; counts: number[]; over?: number; max_ms?: number; total?: number }
export interface LatencySummary { p50_ms?: number | null; p95_ms?: number | null; p99_ms?: number | null }
export interface CheckResult { name: string; passed: number; failed: number; total: number }
export interface EndpointResult { name: string; requests?: number; p95_ms?: number | null; status_codes?: Record<string, number> }

export const finite = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value)

export function niceMax(value: number): number {
  if (!(value > 0)) return 1
  const power = 10 ** Math.floor(Math.log10(value))
  for (const step of [1, 2, 2.5, 5, 10]) if (step * power >= value * (1 - 1e-9)) return step * power
  return 10 * power
}

export function valueTicks(maximum: number, count = 4): { ticks: number[]; top: number } {
  const top = maximum > 0 ? niceMax(maximum) : 1
  return { ticks: Array.from({ length: count + 1 }, (_, i) => top * i / count), top }
}

export function timeTicks(end: number): number[] {
  for (const step of [1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200]) {
    if (end / step <= 6) return Array.from({ length: Math.floor(end / step) + 1 }, (_, i) => step * i)
  }
  return [0, end]
}

/** Whole-number ticks for counts such as virtual users. */
export function integerTicks(end: number): number[] {
  const step = end > 0 ? Math.max(1, Math.ceil(niceMax(end / 5))) : 1
  return Array.from({ length: Math.floor(end / step) + 1 }, (_, i) => step * i)
}

export function fmtNum(value: number | null | undefined): string {
  if (!finite(value)) return '–'
  const abs = Math.abs(value)
  if (abs >= 1000) return Math.round(value).toLocaleString('en-US')
  if (abs >= 100 || Number.isInteger(value)) return String(Math.round(value))
  if (abs >= 10) return String(Math.round(value * 10) / 10)
  return String(Math.round(value * 100) / 100)
}

export function fmtTime(seconds: number): string {
  const s = Math.round(seconds)
  if (s < 60) return `${s}s`
  if (s < 3600) return `${Math.floor(s / 60)}m${s % 60 ? ` ${s % 60}s` : ''}`
  const minutes = Math.floor((s % 3600) / 60)
  return `${Math.floor(s / 3600)}h${minutes ? ` ${minutes}m` : ''}`
}

export function byteUnit(peak: number): { unit: string; size: number } {
  return peak >= 1e6 ? { unit: 'MB/s', size: 1e6 } : peak >= 1e3 ? { unit: 'KB/s', size: 1e3 } : { unit: 'B/s', size: 1 }
}

export function fmtBytesRate(value: number): string {
  const { unit, size } = byteUnit(value)
  return `${fmtNum(value / size)} ${unit}`
}

/** An SVG path through the points that lifts the pen at missing values. */
export function linePath(coords: ([number, number] | null)[]): string {
  let pen = false
  const parts: string[] = []
  for (const c of coords) {
    if (!c) { pen = false; continue }
    parts.push(`${pen ? 'L' : 'M'}${c[0].toFixed(1)} ${c[1].toFixed(1)}`)
    pen = true
  }
  return parts.join(' ')
}

export const span = (points: TimelinePoint[]) => points.length ? points[points.length - 1].t + (points[points.length - 1].seconds ?? 1) : 1
export const mid = (p: TimelinePoint) => p.t + (p.seconds ?? 1) / 2

/** Index of the interval nearest to an elapsed time. */
export function nearestIndex(points: TimelinePoint[], seconds: number): number {
  let best = 0
  points.forEach((p, i) => { if (Math.abs(mid(p) - seconds) < Math.abs(mid(points[best]) - seconds)) best = i })
  return best
}

export type ErrorClass = '5xx' | '4xx' | '0'
export const ERROR_CLASSES: { key: ErrorClass; label: string }[] = [
  { key: '5xx', label: 'Server errors (5xx)' }, { key: '4xx', label: 'Client errors (4xx)' }, { key: '0', label: 'No response' },
]
export const errorClass = (status: string): ErrorClass => status === '0' ? '0' : status.startsWith('5') ? '5xx' : '4xx'

export function errorStack(point: TimelinePoint): Partial<Record<ErrorClass, number>> {
  const stack: Partial<Record<ErrorClass, number>> = {}
  for (const [status, count] of Object.entries(point.errors ?? {})) stack[errorClass(status)] = (stack[errorClass(status)] ?? 0) + count
  return stack
}

/** Error totals by class, each with its status codes (for the legend and the summary). */
export function errorTotals(points: TimelinePoint[]): { key: ErrorClass; label: string; total: number; codes: string }[] {
  const byClass = new Map<ErrorClass, Map<string, number>>()
  for (const p of points) for (const [status, count] of Object.entries(p.errors ?? {})) {
    const codes = byClass.get(errorClass(status)) ?? new Map<string, number>()
    codes.set(status, (codes.get(status) ?? 0) + count)
    byClass.set(errorClass(status), codes)
  }
  return ERROR_CLASSES.filter(c => byClass.has(c.key)).map(c => {
    const codes = [...byClass.get(c.key)!.entries()].sort(([a], [b]) => a.localeCompare(b))
    return { ...c, total: codes.reduce((sum, [, n]) => sum + n, 0), codes: codes.map(([code, n]) => `${code} × ${n}`).join(', ') }
  })
}

export function latencySummary(points: TimelinePoint[]): string {
  const measured = points.filter(p => finite(p.p95))
  if (!measured.length) return 'No requests have completed yet.'
  const worst = measured.reduce((a, b) => (b.p95! > a.p95! ? b : a))
  const low = Math.min(...measured.map(p => p.p95!))
  const peak = Math.max(...measured.map(p => (finite(p.p99) ? p.p99 : p.p95!)))
  const users = points.map(p => p.vus).filter(finite)
  return `p95 ranged from ${fmtNum(low)} to ${fmtNum(worst.p95)} ms (highest at ${fmtTime(worst.t)}); p99 peaked at ${fmtNum(peak)} ms.`
    + (users.length ? ` Virtual users peaked at ${fmtNum(Math.max(...users))}.` : '')
}

/** (users, req/s) per interval; the newest interval is left out while it may still be filling. */
export function throughputPairs(points: TimelinePoint[]): { users: number; rps: number; t: number }[] {
  const complete = points.length > 1 ? points.slice(0, -1) : points
  return complete.filter(p => finite(p.vus) && p.vus > 0 && finite(p.rps)).map(p => ({ users: p.vus as number, rps: p.rps as number, t: p.t }))
}

export function throughputSummary(points: TimelinePoint[]): string {
  const pairs = throughputPairs(points)
  if (pairs.length < 2) return 'Not enough intervals yet.'
  const groups = new Map<number, number[]>()
  for (const p of pairs) groups.set(p.users, [...(groups.get(p.users) ?? []), p.rps])
  const keys = [...groups.keys()]
  const low = Math.min(...keys), high = Math.max(...keys)
  const mean = (values: number[]) => values.reduce((a, b) => a + b, 0) / values.length
  const users = (n: number) => `${fmtNum(n)} ${n === 1 ? 'user' : 'users'}`
  return `Each dot is one ${fmtTime(points[0].seconds ?? 1)} interval. At ${users(low)} the run averaged `
    + `${fmtNum(mean(groups.get(low)!))} req/s; at ${users(high)}, ${fmtNum(mean(groups.get(high)!))} req/s.`
}

export function errorsSummary(points: TimelinePoint[]): string {
  const totals = errorTotals(points)
  if (!totals.length) return 'No error responses were recorded.'
  return 'Error responses by interval: ' + totals.map(c => `${c.label.toLowerCase()} ${c.total} (${c.codes})`).join('; ') + '.'
}

export function histogramSummary(h: LatencyHistogram, latency?: LatencySummary | null): string {
  const over = h.over ?? 0
  const end = h.start_ms + h.counts.length * h.bin_ms
  const total = h.total ?? h.counts.reduce((a, b) => a + b, 0) + over
  let text = `${total} requests in ${fmtNum(h.bin_ms)} ms bins from ${fmtNum(h.start_ms)} ms.`
  if (over) text += ` ${over} were slower than ${fmtNum(end)} ms (slowest ${fmtNum(h.max_ms)} ms).`
  if (latency && finite(latency.p50_ms)) text += ` p50 ${fmtNum(latency.p50_ms)} ms, p95 ${fmtNum(latency.p95_ms)} ms, p99 ${fmtNum(latency.p99_ms)} ms.`
  return text
}

export function dataRates(points: TimelinePoint[]) {
  const rate = (p: TimelinePoint, key: 'sent' | 'received') => (p[key] ?? 0) / Math.max(p.seconds ?? 1, 1)
  return { sent: points.map(p => rate(p, 'sent')), received: points.map(p => rate(p, 'received')) }
}

export function dataSummary(points: TimelinePoint[]): string {
  const seconds = points.reduce((sum, p) => sum + (p.seconds ?? 1), 0) || 1
  const total = (key: 'sent' | 'received') => points.reduce((sum, p) => sum + (p[key] ?? 0), 0)
  const rates = dataRates(points)
  return `Received ${fmtBytesRate(total('received') / seconds)} and sent ${fmtBytesRate(total('sent') / seconds)} on average; `
    + `received peaked at ${fmtBytesRate(Math.max(0, ...rates.received))}.`
}

/** Checks, lowest pass rate first (at most 20). */
export function sortedChecks(checks: CheckResult[] | null | undefined): CheckResult[] {
  return (checks ?? []).filter(c => c && c.total > 0)
    .sort((a, b) => a.passed / a.total - b.passed / b.total || String(a.name).localeCompare(String(b.name))).slice(0, 20)
}

export function checksSummary(rows: CheckResult[]): string {
  const failing = rows.filter(c => c.failed)
  if (!failing.length) return rows.length === 1 ? '1 check; it passed every time.' : `${rows.length} checks; all passed every time.`
  return `${failing.length} of ${rows.length} checks failed at least once; lowest pass rate `
    + `${fmtNum(rows[0].passed / rows[0].total * 100)}% (${rows[0].name}).`
}

export function errorCodes(statusCodes: Record<string, number> | undefined): string {
  return Object.entries(statusCodes ?? {}).filter(([code]) => code === '0' || Number(code) >= 400)
    .sort(([a], [b]) => a.localeCompare(b)).map(([code, n]) => `${code} × ${n}`).join(', ') || 'none'
}

export function sparkLabel(name: string, values: (number | null)[]): string {
  const known = values.filter(finite)
  return known.length >= 2
    ? `${name}: p95 over time from ${fmtNum(known[0])} to ${fmtNum(known[known.length - 1])} ms, highest ${fmtNum(Math.max(...known))} ms`
    : `${name}: not enough intervals for a trend`
}


/** Positions for right-edge line labels (sorted top to bottom): at least `gap` px apart,
 * and centred on the lines they name so a crowded group does not drift downwards. */
export function spreadLabels(ys: number[], gap = 15): number[] {
  const placed: number[] = []
  for (const y of ys) placed.push(placed.length ? Math.max(y, placed[placed.length - 1] + gap) : y)
  if (!placed.length) return placed
  const shift = ys.reduce((a, b) => a + b, 0) / ys.length - placed.reduce((a, b) => a + b, 0) / placed.length
  return placed.map(y => y + shift)
}
