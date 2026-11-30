/* Geometry and wording for the measurement trace: load stages on the x axis, a latency
   percentile on the y axis, an optional requirement line, and the first stage that breached it.
   Pure functions, so the chart and its text summary are tested without a browser. */

export interface TraceStage {
  /** Load at this stage, for example requests per second or virtual users. */
  load: number
  /** Measured latency at this stage; null when the stage has not run yet. */
  value: number | null
  /** Axis label when the stage is better named than numbered, for example "0 → 20 req/s". */
  label?: string
}

export interface TraceInput {
  stages: TraceStage[]
  /** The requirement, for example 300 for "p95 under 300 ms". */
  limit?: number | null
  loadUnit?: string
  metric?: string
  unit?: string
}

export interface TracePoint { x: number; y: number; load: number; value: number; breached: boolean }

export interface TraceGeometry {
  width: number
  height: number
  plot: { left: number; right: number; top: number; bottom: number }
  points: TracePoint[]
  /** Path through the measured points up to and including the first breach. */
  heldPath: string
  /** Path from the last held point through the breached points. */
  breachPath: string
  /** Stepped outline of the load at each stage, drawn as a quiet band. */
  loadPath: string
  limitY: number | null
  yTicks: { y: number; label: string }[]
  xTicks: { x: number; label: string }[]
  breachIndex: number
}

export const TRACE_SIZE = { width: 640, height: 260 }
const PAD = { left: 48, right: 16, top: 30, bottom: 40 }

/** Round up to a readable axis maximum: 1, 2, 2.5 or 5 times a power of ten. */
export function niceMax(value: number): number {
  if (!(value > 0)) return 1
  const power = 10 ** Math.floor(Math.log10(value))
  const step = [1, 2, 2.5, 5, 10].find(f => f * power >= value)!
  return step * power
}

function format(value: number): string {
  if (Math.abs(value) >= 100 || Number.isInteger(value)) return String(Math.round(value))
  return value.toFixed(1).replace(/\.0$/, '')
}

export function firstBreach(stages: TraceStage[], limit?: number | null): number {
  if (limit == null) return -1
  return stages.findIndex(s => s.value != null && s.value > limit)
}

export function traceGeometry(input: TraceInput, size = TRACE_SIZE): TraceGeometry {
  const { width, height } = size
  const plot = { left: PAD.left, right: width - PAD.right, top: PAD.top, bottom: height - PAD.bottom }
  const stages = input.stages
  const measured = stages.map(s => s.value).filter((v): v is number => v != null)
  const limit = input.limit ?? null
  const yMax = niceMax(Math.max(limit != null ? limit * 1.2 : 0, ...measured.map(v => v * 1.1), 1))
  const slot = stages.length > 1 ? (plot.right - plot.left) / (stages.length - 1) : 0
  const xAt = (i: number) => stages.length > 1 ? plot.left + i * slot : (plot.left + plot.right) / 2
  const yAt = (v: number) => plot.bottom - (v / yMax) * (plot.bottom - plot.top)
  const breachIndex = firstBreach(stages, limit)

  const points: TracePoint[] = []
  stages.forEach((s, i) => {
    if (s.value == null) return
    points.push({ x: xAt(i), y: yAt(s.value), load: s.load, value: s.value, breached: breachIndex >= 0 && i >= breachIndex })
  })
  const path = (pts: TracePoint[]) => pts.map((p, i) => `${i ? 'L' : 'M'}${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(' ')
  const held = points.filter(p => !p.breached)
  const breached = points.filter(p => p.breached)
  const heldPath = path(held)
  const breachPath = breached.length ? path(held.length ? [held[held.length - 1], ...breached] : breached) : ''

  /* The load band rises to at most a quarter of the plot so it never competes with the trace. */
  const loadMax = Math.max(...stages.map(s => s.load), 1)
  const bandTop = (load: number) => plot.bottom - (load / loadMax) * (plot.bottom - plot.top) * 0.25
  let loadPath = ''
  if (stages.length) {
    const half = stages.length > 1 ? slot / 2 : (plot.right - plot.left) / 2
    loadPath = `M${plot.left} ${plot.bottom}`
    stages.forEach((s, i) => {
      const from = Math.max(plot.left, xAt(i) - half)
      const to = Math.min(plot.right, xAt(i) + half)
      loadPath += ` L${from.toFixed(1)} ${bandTop(s.load).toFixed(1)} L${to.toFixed(1)} ${bandTop(s.load).toFixed(1)}`
    })
    loadPath += ` L${plot.right} ${plot.bottom} Z`
  }

  const yTicks = [0, 0.25, 0.5, 0.75, 1].map(f => ({ y: yAt(yMax * f), label: format(yMax * f) }))
  const xTicks = stages.map((s, i) => ({ x: xAt(i), label: s.label ?? format(s.load) }))
  return { width, height, plot, points, heldPath, breachPath, loadPath, limitY: limit != null ? yAt(limit) : null,
    yTicks, xTicks, breachIndex }
}

/** One sentence that says what the chart shows, for screen readers and captions. */
export function traceSummary(input: TraceInput): string {
  const metric = input.metric ?? 'p95'
  const unit = input.unit ?? 'ms'
  const loadUnit = input.loadUnit ?? 'req/s'
  const measured = input.stages.filter((s): s is { load: number; value: number } => s.value != null)
  if (!measured.length) return 'No measurements yet.'
  const at = (s: TraceStage) => `${format(s.load)} ${loadUnit}`
  const val = (v: number) => `${format(v)} ${unit}`
  const first = measured[0]
  const last = measured[measured.length - 1]
  const pending = input.stages.length - measured.length
  const tail = pending ? ` ${pending} of ${input.stages.length} stages still to run.` : ''
  const limit = input.limit
  if (limit == null) {
    return measured.length === 1
      ? `${metric} was ${val(first.value)} at ${at(first)}.${tail}`
      : `${metric} went from ${val(first.value)} at ${at(first)} to ${val(last.value)} at ${at(last)}.${tail}`
  }
  const index = firstBreach(input.stages, limit)
  if (index < 0) return `${metric} stayed under ${val(limit)} at every stage up to ${at(last)}.${tail}`
  const breach = input.stages[index] as { load: number; value: number }
  const before = input.stages.slice(0, index).filter(s => s.value != null)
  if (!before.length) return `${metric} was already over ${val(limit)} at ${at(breach)}, reaching ${val(breach.value)}.${tail}`
  return `${metric} stayed under ${val(limit)} up to ${at(before[before.length - 1])} and reached ${val(breach.value)} at ${at(breach)}.${tail}`
}
