import { useEffect, useId, useRef, useState } from 'react'
import { TRACE_SIZE, traceGeometry, traceSummary, type TraceInput } from './traceGeometry'

/** Track an element's width so the chart is drawn at 1:1 and its text never scales. */
export function useWidth<T extends HTMLElement>(fallback: number) {
  const ref = useRef<T>(null)
  const [width, setWidth] = useState(fallback)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    const measure = () => setWidth(Math.max(280, Math.round(el.getBoundingClientRect().width)))
    measure()
    /* The observer catches layout changes; the resize listener covers browsers that delay it. */
    const observer = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(measure)
    observer?.observe(el)
    window.addEventListener('resize', measure)
    return () => { observer?.disconnect(); window.removeEventListener('resize', measure) }
  }, [])
  return [ref, width] as const
}

interface TraceProps extends TraceInput {
  /** Short name of what was measured, shown above the chart, for example "Search". */
  title?: string
  /** Draw the line once on first render. Reduced-motion users always see it complete. */
  animate?: boolean
  /** Offer the table view. Turn off when the chart sits inside a link. */
  tableToggle?: boolean
  className?: string
}

/** The measurement trace: load stages, the latency line, the requirement line and where it broke. */
export function Trace({ title, animate = false, tableToggle = true, className = '', ...input }: TraceProps) {
  const [asTable, setAsTable] = useState(false)
  const id = useId()
  const [frame, width] = useWidth<HTMLElement>(TRACE_SIZE.width)
  const height = Math.round(Math.min(320, Math.max(200, width * 0.4)))
  const geometry = traceGeometry(input, { width, height })
  const summary = traceSummary(input)
  const metric = input.metric ?? 'p95'
  const unit = input.unit ?? 'ms'
  const loadUnit = input.loadUnit ?? 'req/s'
  const { plot } = geometry
  /* Named stages ("0 → 20 req/s") carry their own unit, so the axis unit is left out. */
  const named = input.stages.some(stage => stage.label)
  const breach = geometry.breachIndex >= 0 ? geometry.points.find(p => p.breached) : undefined

  return (
    <figure ref={frame} className={`pa-trace ${animate ? 'pa-trace-animate' : ''} ${className}`.trim()} aria-labelledby={`${id}-caption`}>
      <div className="pa-trace-head">
        {title && <span className="pa-trace-title">{title}</span>}
        {tableToggle && <button type="button" className="pa-link-button" aria-pressed={asTable} onClick={() => setAsTable(!asTable)}>
          {asTable ? 'Show as chart' : 'Show as table'}
        </button>}
      </div>
      {asTable ? (
        <table className="pa-table pa-trace-table">
          <thead><tr><th scope="col">Load ({loadUnit})</th><th scope="col" className="num">{metric} ({unit})</th>
            {input.limit != null && <th scope="col">Requirement</th>}</tr></thead>
          <tbody>{input.stages.map((s, i) => (
            <tr key={i}>
              <td className="num">{s.label ?? s.load}</td>
              <td className="num">{s.value == null ? 'Not run yet' : s.value}</td>
              {input.limit != null && <td>{s.value == null ? '' : s.value > input.limit ? `Over ${input.limit} ${unit}` : 'Within'}</td>}
            </tr>))}
          </tbody>
        </table>
      ) : (
        <div className="pa-trace-frame">
        <svg className="pa-trace-svg" width={geometry.width} height={geometry.height} viewBox={`0 0 ${geometry.width} ${geometry.height}`}
          role="img" aria-labelledby={`${id}-caption`}>
          <g className="pa-trace-grid" aria-hidden="true">
            {geometry.yTicks.map(t => <g key={t.label}>
              <line x1={plot.left} x2={plot.right} y1={t.y} y2={t.y} />
              <text x={plot.left - 10} y={t.y + 4} textAnchor="end">{t.label}</text>
            </g>)}
            {geometry.xTicks.map((t, i, all) => <text key={i} x={t.x} y={plot.bottom + 22}
              textAnchor={!named || all.length < 2 ? 'middle' : i === 0 ? 'start' : i === all.length - 1 ? 'end' : 'middle'}>{t.label}</text>)}
            {!named && <text className="pa-trace-axis" x={plot.right} y={plot.bottom + 38} textAnchor="end">{loadUnit}</text>}
            <text className="pa-trace-axis" x={plot.left - 10} y={plot.top - 16} textAnchor="end">{unit}</text>
          </g>
          <path className="pa-trace-load" d={geometry.loadPath} aria-hidden="true" />
          {geometry.limitY != null && <g className="pa-trace-limit" aria-hidden="true">
            <line x1={plot.left} x2={plot.right} y1={geometry.limitY} y2={geometry.limitY} />
            <text x={plot.left + 6} y={geometry.limitY - 7}>Requirement: under {input.limit} {unit}</text>
          </g>}
          {geometry.heldPath && <path className="pa-trace-line" d={geometry.heldPath} pathLength={1} />}
          {geometry.breachPath && <path className="pa-trace-line pa-trace-breach" d={geometry.breachPath} pathLength={1} />}
          {geometry.points.map((p, i) => <circle key={i} className={p.breached ? 'pa-trace-dot pa-trace-breach' : 'pa-trace-dot'}
            cx={p.x} cy={p.y} r={p === breach ? 6 : 3.5} aria-hidden="true" />)}
          {breach && <text className="pa-trace-marker" x={breach.x - plot.left > 150 ? breach.x - 12 : breach.x + 12}
            y={Math.max(breach.y - 12, plot.top + 12)} textAnchor={breach.x - plot.left > 150 ? 'end' : 'start'} aria-hidden="true">
            Broke at {breach.load} {loadUnit}
          </text>}
        </svg>
        </div>
      )}
      <figcaption id={`${id}-caption`} className="pa-trace-caption">{summary}</figcaption>
    </figure>
  )
}
