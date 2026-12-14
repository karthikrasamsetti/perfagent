import { formatCount, formatDuration, formatPercent, formatRuleOperator } from '../format'
import { useId, useState, type KeyboardEvent, type PointerEvent, type ReactNode } from 'react'
import { useWidth } from './Trace'
import { spreadLabels,
  ERROR_CLASSES, checksSummary, dataRates, dataSummary, errorCodes, errorStack, errorTotals, errorsSummary, finite,
  fmtNum, fmtTime, byteUnit, histogramSummary, integerTicks, latencySummary, linePath, mid, nearestIndex, sortedChecks,
  span, sparkLabel, throughputPairs, throughputSummary, timeTicks, valueTicks,
  type CheckResult, type EndpointResult, type LatencyHistogram, type LatencySummary, type RunTimeline, type TimelinePoint,
} from './runChartData'
import './runCharts.css'

/* Run charts (R5): small hand-written SVG charts, no chart library. Each chart is a figure with
   a title, a legend when it has more than one series, a one-line summary that doubles as its
   text alternative, and a table view. Time charts show a crosshair readout on hover, and the
   arrow keys step through intervals when the chart has focus. Colours come from CSS variables
   in runCharts.css (validated for colour-vision deficiency); series are also told apart by
   line style and direct labels. */

export interface RunPhase { label?: string; start_s?: number; end_s?: number }
export type LatencyLimit = { target: number; op: string }

export interface RunChartsProps {
  timeline?: RunTimeline | null
  histogram?: LatencyHistogram | null
  latency?: LatencySummary | null
  checks?: CheckResult[] | null
  endpoints?: EndpointResult[] | null
  phases?: RunPhase[] | null
  live?: boolean
  latencyLimit?: LatencyLimit | null
}

const LEFT = 56
const RIGHT_LABELS = 44
const TOP = 30

interface LegendItem { label: string; className: string; kind?: 'line' | 'bold' | 'dash' | 'box' }

function Legend({ items }: { items: LegendItem[] }) {
  if (items.length < 2) return null
  return (
    <ul className="pa-rc-legend">
      {items.map(item => <li key={item.label}>
        <svg width={item.kind === 'box' ? 12 : 20} height={12} aria-hidden="true">
          {item.kind === 'box'
            ? <rect width={12} height={12} rx={3} className={`pa-rc-fill ${item.className}`} />
            : <line x1={1} x2={19} y1={6} y2={6} className={`pa-rc-stroke ${item.className}`}
              strokeWidth={item.kind === 'bold' ? 3 : 2} strokeDasharray={item.kind === 'dash' ? '4 3' : undefined} />}
        </svg>
        {item.label}
      </li>)}
    </ul>
  )
}

function ChartCard({ title, summary, legend, table, wide, children, testId }: {
  title: string; summary: string; legend?: LegendItem[]; table?: ReactNode; wide?: boolean; children: ReactNode; testId: string
}) {
  const id = useId()
  const [asTable, setAsTable] = useState(false)
  return (
    <figure className={`pa-rc${wide ? ' pa-rc-wide' : ''}`} aria-labelledby={`${id}-t`} data-chart={testId}>
      <div className="pa-rc-head">
        <span className="pa-rc-title" id={`${id}-t`}>{title}</span>
        {table && <button type="button" className="pa-link-button" aria-pressed={asTable} onClick={() => setAsTable(!asTable)}>
          {asTable ? 'Show as chart' : 'Show as table'}
        </button>}
      </div>
      {!asTable && legend && <Legend items={legend} />}
      {asTable
        ? <div className="pa-rc-table-wrap" role="region" aria-label={`${title}, data`} tabIndex={0}>{table}</div>
        : children}
      <figcaption id={`${id}-s`} className="pa-rc-summary">{summary}</figcaption>
    </figure>
  )
}

/** Hover and keyboard readout over evenly spaced intervals. */
function useReadout(count: number, indexAt: (x: number) => number) {
  const [index, setIndex] = useState<number | null>(null)
  const handlers = {
    tabIndex: 0,
    onPointerMove: (event: PointerEvent<SVGSVGElement>) => {
      const box = event.currentTarget.getBoundingClientRect()
      setIndex(indexAt(event.clientX - box.left))
    },
    onPointerLeave: () => setIndex(null),
    onBlur: () => setIndex(null),
    onKeyDown: (event: KeyboardEvent<SVGSVGElement>) => {
      const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key]
      if (step) setIndex(i => Math.max(0, Math.min(count - 1, (i ?? (step > 0 ? -1 : count)) + step)))
      else if (event.key === 'Home') setIndex(0)
      else if (event.key === 'End') setIndex(count - 1)
      else if (event.key === 'Escape') setIndex(null)
      else return
      event.preventDefault()
    },
  }
  return { index: index != null && index < count ? index : null, handlers }
}

function Tip({ x, width, children }: { x: number; width: number; children: ReactNode }) {
  const left = Math.max(90, Math.min(width - 90, x))
  return <div className="pa-rc-tip" style={{ left }} role="status">{children}</div>
}

interface Scale { left: number; right: number; top: number; bottom: number; xMax: number; yTop: number }
const sx = (s: Scale, v: number) => s.left + v / s.xMax * (s.right - s.left)
const sy = (s: Scale, v: number) => s.bottom - v / s.yTop * (s.bottom - s.top)

function YAxis({ scale, ticks, unit }: { scale: Scale; ticks: number[]; unit?: string }) {
  return <g className="pa-rc-grid" aria-hidden="true">
    {ticks.map(t => <g key={t}>
      <line x1={scale.left} x2={scale.right} y1={sy(scale, t)} y2={sy(scale, t)} />
      <text x={scale.left - 8} y={sy(scale, t) + 4} textAnchor="end">{fmtNum(t)}</text>
    </g>)}
    {unit && <text x={scale.left - 8} y={scale.top - 12} textAnchor="end">{unit}</text>}
    <line className="pa-rc-baseline" x1={scale.left} x2={scale.right} y1={scale.bottom} y2={scale.bottom} />
  </g>
}

function TimeAxis({ scale, y }: { scale: Scale; y: number }) {
  return <g className="pa-rc-grid" aria-hidden="true">
    {timeTicks(scale.xMax).filter(t => t <= scale.xMax * 1.001).map(t => <text key={t} x={sx(scale, t)} y={y}
      textAnchor={t === 0 ? 'start' : t >= scale.xMax * 0.97 ? 'end' : 'middle'}>{fmtTime(t)}</text>)}
  </g>
}

function PhaseLines({ phases, scale, bottom }: { phases?: RunPhase[] | null; scale: Scale; bottom: number }) {
  return <g className="pa-rc-phase" aria-hidden="true">
    {(phases ?? []).filter(p => finite(p.end_s) && p.end_s > 0 && p.end_s < scale.xMax).map((p, i) =>
      <line key={i} x1={sx(scale, p.end_s!)} x2={sx(scale, p.end_s!)} y1={scale.top} y2={bottom}>
        <title>{`End of ${p.label ?? 'phase'} at ${fmtTime(p.end_s!)}`}</title>
      </line>)}
  </g>
}

/** Right-edge labels for lines, nudged apart so they never overlap. */
function DirectLabels({ entries, x }: { entries: { label: string; y: number; className: string }[]; x: number }) {
  const ordered = [...entries].sort((a, b) => a.y - b.y)
  const placed = spreadLabels(ordered.map(e => e.y))
  return <g aria-hidden="true">{ordered.map((e, i) =>
    <text key={e.label} x={x + 6} y={placed[i] + 4} className={`pa-rc-direct ${e.className}`}>{e.label}</text>)}</g>
}

function Crosshair({ x, top, bottom }: { x: number; top: number; bottom: number }) {
  return <line className="pa-rc-cross" x1={x} x2={x} y1={top} y2={bottom} aria-hidden="true" />
}

function LatencyChart({ points, phases, limit }: { points: TimelinePoint[]; phases?: RunPhase[] | null; limit?: LatencyLimit | null }) {
  const [frame, width] = useWidth<HTMLDivElement>(640)
  const end = span(points)
  const measured = points.filter(p => finite(p.p95))
  const peak = Math.max(...measured.map(p => (finite(p.p99) ? p.p99 : p.p95!)))
  const y = valueTicks(Math.max(peak, limit?.target ?? 0) * 1.08)
  const top: Scale = { left: LEFT, right: width - RIGHT_LABELS, top: TOP, bottom: TOP + 180, xMax: end, yTop: y.top }
  const users = points.map(p => p.vus).filter(finite)
  const u = valueTicks(Math.max(1, ...users), 2)
  const strip: Scale = { ...top, top: top.bottom + 44, bottom: top.bottom + 100, yTop: u.top }
  const height = strip.bottom + 26
  const { index, handlers } = useReadout(points.length, x => nearestIndex(points, (x - LEFT) / (top.right - LEFT) * end))
  const series = [
    { key: 'p50' as const, className: 'pa-rc-p50', width: 1.75, dash: undefined },
    { key: 'p95' as const, className: 'pa-rc-p95', width: 2.5, dash: undefined },
    { key: 'p99' as const, className: 'pa-rc-p99', width: 1.75, dash: '5 4' },
  ]
  const lines = series.map(s => {
    const coords = points.map(p => (finite(p[s.key]) ? [sx(top, mid(p)), sy(top, p[s.key] as number)] as [number, number] : null))
    const last = [...coords].reverse().find(Boolean)
    return { ...s, d: linePath(coords), lastY: last ? last[1] : null }
  })
  const steps: ([number, number] | null)[] = []
  points.forEach(p => {
    if (!finite(p.vus)) { steps.push(null); return }
    steps.push([sx(strip, p.t), sy(strip, p.vus)], [sx(strip, p.t + (p.seconds ?? 1)), sy(strip, p.vus)])
  })
  const stepLine = linePath(steps)
  const area = steps.length && steps.every(Boolean)
    ? `${stepLine} L${steps[steps.length - 1]![0].toFixed(1)} ${strip.bottom} L${steps[0]![0].toFixed(1)} ${strip.bottom} Z` : ''
  const hovered = index != null ? points[index] : null
  return (
    <ChartCard testId="latency" wide title="Response time over time, with virtual users" summary={latencySummary(points)}
      legend={[{ label: 'p50', className: 'pa-rc-p50' }, { label: 'p95', className: 'pa-rc-p95', kind: 'bold' },
        { label: 'p99', className: 'pa-rc-p99', kind: 'dash' }, { label: 'Virtual users (lower panel)', className: 'pa-rc-users' }]}
      table={<IntervalTable points={points} columns={[['p50', 'p50 (ms)'], ['p95', 'p95 (ms)'], ['p99', 'p99 (ms)'], ['vus', 'Virtual users']]} />}>
      <div ref={frame} className="pa-rc-frame">
        <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={latencySummary(points)} {...handlers}>
          <YAxis scale={top} ticks={y.ticks} unit="ms" />
          <YAxis scale={strip} ticks={u.ticks.filter(t => Number.isInteger(t))} unit="users" />
          <PhaseLines phases={phases} scale={top} bottom={strip.bottom} />
          {limit && <g className="pa-rc-limit">
            <line x1={top.left} x2={top.right} y1={sy(top, limit.target)} y2={sy(top, limit.target)} />
            <text x={top.left + 6} y={sy(top, limit.target) - 6}>p95 limit {formatRuleOperator(limit.op)} {formatDuration(limit.target)}</text>
          </g>}
          {lines.map(l => <path key={l.key} d={l.d} className={`pa-rc-line ${l.className}`} strokeWidth={l.width} strokeDasharray={l.dash} />)}
          <DirectLabels x={top.right} entries={lines.filter(l => l.lastY != null).map(l => ({ label: l.key, y: l.lastY!, className: l.className }))} />
          {area && <path d={area} className="pa-rc-users-area" aria-hidden="true" />}
          <path d={stepLine} className="pa-rc-line pa-rc-users" strokeWidth={1.5} aria-hidden="true" />
          <TimeAxis scale={strip} y={strip.bottom + 16} />
          {hovered && <Crosshair x={sx(top, mid(hovered))} top={top.top} bottom={strip.bottom} />}
          {hovered && lines.map(l => finite(hovered[l.key])
            ? <circle key={l.key} cx={sx(top, mid(hovered))} cy={sy(top, hovered[l.key] as number)} r={4} className={`pa-rc-dot ${l.className}`} /> : null)}
        </svg>
        {hovered && <Tip x={sx(top, mid(hovered))} width={width}>
          <strong>{fmtTime(hovered.t)}</strong>
          <span>p50 {formatDuration(hovered.p50, '–')} · p95 {formatDuration(hovered.p95, '–')} · p99 {formatDuration(hovered.p99, '–')}</span>
          <span>{finite(hovered.vus) ? `${fmtNum(hovered.vus)} users · ` : ''}{fmtNum(hovered.rps)} req/s</span>
        </Tip>}
      </div>
    </ChartCard>
  )
}

function IntervalTable({ points, columns }: { points: TimelinePoint[]; columns: [keyof TimelinePoint | string, string, ((p: TimelinePoint) => string)?][] }) {
  return <table className="pa-table pa-rc-table">
    <thead><tr><th scope="col">Elapsed</th>{columns.map(([, label]) => <th key={label} scope="col" className="num">{label}</th>)}</tr></thead>
    <tbody>{points.map(p => <tr key={p.t}><th scope="row">{fmtTime(p.t)}</th>
      {columns.map(([key, label, format]) => <td key={label} className="num">
        {format ? format(p) : fmtNum((p as unknown as Record<string, number | null | undefined>)[key as string])}</td>)}
    </tr>)}</tbody>
  </table>
}

function ThroughputChart({ points }: { points: TimelinePoint[] }) {
  const [frame, width] = useWidth<HTMLDivElement>(640)
  const pairs = throughputPairs(points)
  const xMax = Math.max(...pairs.map(p => p.users)) * 1.05
  const y = valueTicks(Math.max(...pairs.map(p => p.rps)) * 1.08)
  const scale: Scale = { left: LEFT, right: width - 20, top: TOP, bottom: TOP + 180, xMax, yTop: y.top }
  const height = scale.bottom + 40
  const [hover, setHover] = useState<number | null>(null)
  const nearest = (event: PointerEvent<SVGSVGElement>) => {
    const box = event.currentTarget.getBoundingClientRect()
    const x = event.clientX - box.left, yy = event.clientY - box.top
    let best = -1, distance = 24 ** 2
    pairs.forEach((p, i) => {
      const d = (sx(scale, p.users) - x) ** 2 + (sy(scale, p.rps) - yy) ** 2
      if (d < distance) { best = i; distance = d }
    })
    setHover(best >= 0 ? best : null)
  }
  const hovered = hover != null ? pairs[hover] : null
  return (
    <ChartCard testId="throughput" title="Throughput against virtual users" summary={throughputSummary(points)}
      table={<table className="pa-table pa-rc-table"><thead><tr><th scope="col">Elapsed</th><th scope="col" className="num">Virtual users</th>
        <th scope="col" className="num">Requests/s</th></tr></thead>
        <tbody>{pairs.map(p => <tr key={p.t}><th scope="row">{fmtTime(p.t)}</th><td className="num">{fmtNum(p.users)}</td><td className="num">{fmtNum(p.rps)}</td></tr>)}</tbody></table>}>
      <div ref={frame} className="pa-rc-frame">
        <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={throughputSummary(points)}
          onPointerMove={nearest} onPointerLeave={() => setHover(null)}>
          <YAxis scale={scale} ticks={y.ticks} unit="req/s" />
          <g className="pa-rc-grid" aria-hidden="true">
            {integerTicks(xMax).map(t => <text key={t} x={sx(scale, t)} y={scale.bottom + 16} textAnchor={t === 0 ? 'start' : 'middle'}>{t}</text>)}
            <text x={scale.right} y={scale.bottom + 34} textAnchor="end">virtual users</text>
          </g>
          {pairs.map((p, i) => <circle key={p.t} cx={sx(scale, p.users)} cy={sy(scale, p.rps)} r={hover === i ? 6 : 4.5}
            className={`pa-rc-scatter${hover === i ? ' is-active' : ''}`}><title>{`${fmtTime(p.t)}: ${fmtNum(p.users)} users, ${fmtNum(p.rps)} req/s`}</title></circle>)}
        </svg>
        {hovered && <Tip x={sx(scale, hovered.users)} width={width}>
          <strong>{fmtTime(hovered.t)}</strong><span>{fmtNum(hovered.users)} users · {fmtNum(hovered.rps)} req/s</span>
        </Tip>}
      </div>
    </ChartCard>
  )
}

function ErrorsChart({ points, live }: { points: TimelinePoint[]; live?: boolean }) {
  const [frame, width] = useWidth<HTMLDivElement>(640)
  const totals = errorTotals(points)
  const stacks = points.map(errorStack)
  const end = span(points)
  const y = valueTicks(Math.max(1, ...stacks.map(s => Object.values(s).reduce((a, b) => a + (b ?? 0), 0))))
  const scale: Scale = { left: LEFT, right: width - 20, top: TOP, bottom: TOP + 160, xMax: end, yTop: y.top }
  const height = scale.bottom + 26
  const { index, handlers } = useReadout(points.length, x => nearestIndex(points, (x - LEFT) / (scale.right - LEFT) * end))
  if (!totals.length) {
    return <ChartCard testId="errors" title="Errors over time by status code" summary={live ? 'No HTTP errors or missing responses recorded so far.' : 'No HTTP errors or missing responses were recorded.'}>
      <p className="pa-rc-empty">This chart counts HTTP 4xx and 5xx responses and requests with no response.</p>
    </ChartCard>
  }
  const hovered = index != null ? points[index] : null
  return (
    <ChartCard testId="errors" title="Errors over time by status code" summary={errorsSummary(points)}
      legend={totals.length > 1 ? totals.map(t => ({ label: `${t.label}: ${t.codes}`, className: `pa-rc-err-${t.key}`, kind: 'box' as const })) : undefined}
      table={<IntervalTable points={points} columns={[
        ...ERROR_CLASSES.filter(c => totals.some(t => t.key === c.key)).map(c => [c.key, c.label, (p: TimelinePoint) => fmtNum(errorStack(p)[c.key] ?? 0)] as [string, string, (p: TimelinePoint) => string]),
        ['codes', 'Status codes', (p: TimelinePoint) => Object.entries(p.errors ?? {}).map(([code, n]) => `${code} × ${n}`).join(', ') || '–'],
      ]} />}>
      {totals.length === 1 && <p className="pa-rc-single"><svg width={12} height={12} aria-hidden="true"><rect width={12} height={12} rx={3} className={`pa-rc-fill pa-rc-err-${totals[0].key}`} /></svg>
        {totals[0].label}: {totals[0].codes}</p>}
      <div ref={frame} className="pa-rc-frame">
        <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={errorsSummary(points)} {...handlers}>
          <YAxis scale={scale} ticks={y.ticks.filter(t => Number.isInteger(t))} unit="responses" />
          {points.map((p, i) => {
            const x0 = sx(scale, p.t), x1 = sx(scale, p.t + (p.seconds ?? 1))
            const w = Math.max(1, x1 - x0 - (x1 - x0 > 4 ? 2 : 0.5))
            let base = 0
            return <g key={p.t} className={index === i ? 'is-active' : undefined}>{ERROR_CLASSES.map(c => {
              const count = stacks[i][c.key]
              if (!count) return null
              const yTop = sy(scale, base + count), yBase = sy(scale, base)
              base += count
              return <rect key={c.key} x={x0} y={yTop} width={w} height={Math.max(0.5, yBase - yTop - 1)} className={`pa-rc-fill pa-rc-err-${c.key}`} />
            })}</g>
          })}
          <TimeAxis scale={scale} y={scale.bottom + 16} />
          {hovered && <Crosshair x={sx(scale, mid(hovered))} top={scale.top} bottom={scale.bottom} />}
        </svg>
        {hovered && <Tip x={sx(scale, mid(hovered))} width={width}>
          <strong>{fmtTime(hovered.t)}</strong>
          {Object.keys(hovered.errors ?? {}).length
            ? Object.entries(hovered.errors ?? {}).map(([code, n]) => <span key={code}>{code === '0' ? 'No response' : `HTTP ${code}`} × {n}</span>)
            : <span>No error responses</span>}
        </Tip>}
      </div>
    </ChartCard>
  )
}

function HistogramChart({ histogram, latency }: { histogram: LatencyHistogram; latency?: LatencySummary | null }) {
  const [frame, width] = useWidth<HTMLDivElement>(640)
  const { counts, start_ms: start, bin_ms: step } = histogram
  const over = histogram.over ?? 0
  const slots = counts.length + (over ? 1 : 0)
  const end = start + counts.length * step
  const y = valueTicks(Math.max(...counts, over) * 1.1)
  const scale: Scale = { left: LEFT, right: width - 20, top: TOP + 10, bottom: TOP + 170, xMax: slots, yTop: y.top }
  const slot = (scale.right - scale.left) / slots
  const height = scale.bottom + 40
  const { index, handlers } = useReadout(slots, x => Math.max(0, Math.min(slots - 1, Math.floor((x - LEFT) / slot))))
  const every = Math.max(1, Math.ceil(counts.length / Math.max(2, Math.floor((scale.right - scale.left) / 70))))
  const marks = (['p50', 'p95', 'p99'] as const).map(key => ({ key, value: latency?.[`${key}_ms`] }))
    .filter((m): m is { key: 'p50' | 'p95' | 'p99'; value: number } => finite(m.value) && m.value >= start && m.value <= end)
  let lastX = -100
  const summary = histogramSummary(histogram, latency)
  return (
    <ChartCard testId="histogram" title="Latency distribution" summary={summary}
      table={<table className="pa-table pa-rc-table"><thead><tr><th scope="col">Response time (ms)</th><th scope="col" className="num">Requests</th></tr></thead>
        <tbody>{counts.map((n, i) => <tr key={i}><th scope="row">{fmtNum(start + i * step)}–{fmtNum(start + (i + 1) * step)}</th><td className="num">{n}</td></tr>)}
          {over > 0 && <tr><th scope="row">Slower than {fmtNum(end)} (max {fmtNum(histogram.max_ms)})</th><td className="num">{over}</td></tr>}</tbody></table>}>
      <div ref={frame} className="pa-rc-frame">
        <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={summary} {...handlers}>
          <YAxis scale={scale} ticks={y.ticks} unit="requests" />
          {counts.map((n, i) => <rect key={i} x={scale.left + i * slot + 1} y={sy(scale, n)} width={Math.max(1, slot - 2)}
            height={scale.bottom - sy(scale, n)} rx={Math.min(3, slot / 4)} className={`pa-rc-bar${index === i ? ' is-active' : ''}`} />)}
          {over > 0 && <rect x={scale.left + counts.length * slot + 1} y={sy(scale, over)} width={Math.max(1, slot - 2)}
            height={scale.bottom - sy(scale, over)} className={`pa-rc-bar-over${index === counts.length ? ' is-active' : ''}`} />}
          <g className="pa-rc-grid" aria-hidden="true">
            {counts.map((_, i) => i).filter(i => i % every === 0).concat(counts.length % every === 0 ? [counts.length] : [])
              .map(i => <text key={i} x={scale.left + i * slot} y={scale.bottom + 16} textAnchor="middle">{fmtNum(start + i * step)}</text>)}
            {over > 0 && <text x={scale.right} y={scale.bottom + 16} textAnchor="end">slower</text>}
            <text x={scale.right} y={scale.bottom + 34} textAnchor="end">response time (ms)</text>
          </g>
          {marks.map(m => {
            const x = scale.left + (m.value - start) / step * slot
            const labelY = x - lastX > 64 ? scale.top - 6 : scale.top + 8
            lastX = x
            return <g key={m.key} className="pa-rc-mark" aria-hidden="true">
              <line x1={x} x2={x} y1={scale.top} y2={scale.bottom} /><text x={x + 4} y={labelY}>{m.key} {fmtNum(m.value)}</text>
            </g>
          })}
        </svg>
        {index != null && <Tip x={scale.left + (index + 0.5) * slot} width={width}>
          {index < counts.length
            ? <><strong>{fmtNum(start + index * step)}–{fmtNum(start + (index + 1) * step)} ms</strong><span>{counts[index]} requests</span></>
            : <><strong>Slower than {fmtNum(end)} ms</strong><span>{over} requests, slowest {fmtNum(histogram.max_ms)} ms</span></>}
        </Tip>}
      </div>
    </ChartCard>
  )
}

function DataChart({ points }: { points: TimelinePoint[] }) {
  const [frame, width] = useWidth<HTMLDivElement>(640)
  const end = span(points)
  const rates = dataRates(points)
  const { unit, size } = byteUnit(Math.max(0, ...rates.sent, ...rates.received))
  const y = valueTicks(Math.max(0, ...rates.sent, ...rates.received) / size * 1.08)
  const scale: Scale = { left: LEFT, right: width - RIGHT_LABELS - 20, top: TOP, bottom: TOP + 150, xMax: end, yTop: y.top }
  const height = scale.bottom + 26
  const { index, handlers } = useReadout(points.length, x => nearestIndex(points, (x - LEFT) / (scale.right - LEFT) * end))
  const lines = (['received', 'sent'] as const).map(key => {
    const coords = points.map((p, i) => [sx(scale, mid(p)), sy(scale, rates[key][i] / size)] as [number, number])
    return { key, d: linePath(coords), lastY: coords[coords.length - 1][1], className: `pa-rc-${key}` }
  })
  const hovered = index != null ? points[index] : null
  return (
    <ChartCard testId="data" title="Data sent and received" summary={dataSummary(points)}
      legend={[{ label: 'Received', className: 'pa-rc-received' }, { label: 'Sent', className: 'pa-rc-sent', kind: 'dash' }]}
      table={<IntervalTable points={points} columns={[
        ['received', 'Received / s', p => fmtNum((p.received ?? 0) / Math.max(1, p.seconds ?? 1) / size) + ' ' + unit],
        ['sent', 'Sent / s', p => fmtNum((p.sent ?? 0) / Math.max(1, p.seconds ?? 1) / size) + ' ' + unit]]} />}>
      <div ref={frame} className="pa-rc-frame">
        <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={dataSummary(points)} {...handlers}>
          <YAxis scale={scale} ticks={y.ticks} unit={unit} />
          {lines.map(l => <path key={l.key} d={l.d} className={`pa-rc-line ${l.className}`} strokeWidth={2} strokeDasharray={l.key === 'sent' ? '5 4' : undefined} />)}
          <DirectLabels x={scale.right} entries={lines.map(l => ({ label: l.key, y: l.lastY, className: l.className }))} />
          <TimeAxis scale={scale} y={scale.bottom + 16} />
          {hovered && <Crosshair x={sx(scale, mid(hovered))} top={scale.top} bottom={scale.bottom} />}
        </svg>
        {hovered && index != null && <Tip x={sx(scale, mid(hovered))} width={width}>
          <strong>{fmtTime(hovered.t)}</strong>
          <span>Received {fmtNum(rates.received[index] / size)} {unit} · sent {fmtNum(rates.sent[index] / size)} {unit}</span>
        </Tip>}
      </div>
    </ChartCard>
  )
}

function ChecksChart({ checks }: { checks: CheckResult[] }) {
  const rows = sortedChecks(checks)
  return (
    <ChartCard testId="checks" title="Check pass rate per check" summary={checksSummary(rows)}
      legend={[{ label: 'Passed', className: 'pa-rc-pass', kind: 'box' }, { label: 'Failed', className: 'pa-rc-fail', kind: 'box' }]}>
      <ul className="pa-rc-checks">
        {rows.map(c => {
          const rate = c.passed / c.total
          return <li key={c.name} className={rate < 1 ? 'is-failing' : undefined}>
            <span className="pa-rc-check-name" title={c.name}>{c.name}</span>
            <span className="pa-rc-check-bar" aria-hidden="true"><span style={{ width: `${rate * 100}%` }} /></span>
            <span className="pa-rc-check-rate"><span aria-hidden="true">{rate === 1 ? '✓' : '✕'}</span> {formatPercent(rate * 100)}
              <span className="pa-rc-check-count"> ({c.passed} of {c.total})</span></span>
          </li>
        })}
      </ul>
    </ChartCard>
  )
}

export function Sparkline({ values, label, width = 120, height = 28 }: { values: (number | null)[]; label: string; width?: number; height?: number }) {
  const known = values.map((v, i) => [i, v] as const).filter((e): e is readonly [number, number] => finite(e[1]))
  if (known.length < 2) return <span className="pa-rc-muted" aria-label={label}>–</span>
  const top = Math.max(...known.map(([, v]) => v)) || 1
  const count = Math.max(1, values.length - 1)
  const at = (i: number, v: number): [number, number] => [2 + i / count * (width - 4), height - 3 - v / top * (height - 6)]
  const [lx, ly] = at(...known[known.length - 1])
  return <svg className="pa-rc-spark" width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label}>
    <path d={linePath(values.map((v, i) => (finite(v) ? at(i, v) : null)))} />
    <circle cx={lx} cy={ly} r={2.5} />
  </svg>
}

function EndpointTable({ timeline, endpoints }: { timeline?: RunTimeline | null; endpoints: EndpointResult[] }) {
  const series = new Map((timeline?.endpoints ?? []).map(e => [e.name, e]))
  const rows = [...endpoints].sort((a, b) => (b.p95_ms ?? 0) - (a.p95_ms ?? 0))
  const slowest = rows[0]
  return (
    <ChartCard testId="endpoints" wide title="Endpoints, slowest first, with p95 over time"
      summary={slowest ? `${rows.length} endpoint${rows.length === 1 ? '' : 's'}; slowest p95 ${formatDuration(slowest.p95_ms)} (${slowest.name}).` : ''}>
      <div className="pa-rc-table-wrap" role="region" aria-label="Endpoints with p95 trend" tabIndex={0}>
        <table className="pa-table pa-rc-table pa-rc-endpoints">
          <thead><tr><th scope="col">Endpoint</th><th scope="col" className="num">Requests</th><th scope="col" className="num">p95</th>
            <th scope="col">Error responses</th><th scope="col">p95 over time</th></tr></thead>
          <tbody>{rows.map(e => {
            const values = series.get(e.name)?.p95 ?? []
            return <tr key={e.name}><th scope="row">{e.name}</th><td className="num">{formatCount(e.requests, '–')}</td>
              <td className="num">{formatDuration(e.p95_ms, '–')}</td><td>{errorCodes(e.status_codes)}</td>
              <td><Sparkline values={values} label={sparkLabel(e.name, values)} /></td></tr>
          })}</tbody>
        </table>
      </div>
    </ChartCard>
  )
}

/** All run charts that the recorded data supports; nothing when there is no data. */
export function RunCharts({ timeline, histogram, latency, checks, endpoints, phases, latencyLimit, live = false }: RunChartsProps) {
  const points = (timeline?.points ?? []).filter(p => p && finite(p.t))
  const hasLatency = points.some(p => finite(p.p95))
  const hasData = points.some(p => p.sent || p.received)
  const checkRows = sortedChecks(checks)
  return (
    <div className={`pa-run-charts${live ? ' is-live' : ''}`}>
      {hasLatency && <LatencyChart points={points} phases={phases} limit={latencyLimit} />}
      {throughputPairs(points).length >= 2 && <ThroughputChart points={points} />}
      {points.length > 0 && <ErrorsChart points={points} live={live} />}
      {histogram && histogram.counts?.length > 0 && <HistogramChart histogram={histogram} latency={latency} />}
      {checkRows.length > 0 && <ChecksChart checks={checkRows} />}
      {hasData && <DataChart points={points} />}
      {points.length > 0 && (endpoints?.length ?? 0) > 0 && <EndpointTable timeline={timeline} endpoints={endpoints!} />}
    </div>
  )
}
