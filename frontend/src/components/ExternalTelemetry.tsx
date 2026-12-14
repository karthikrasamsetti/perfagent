import { formatDuration, formatNumber, formatPercent } from '../format'
import { useEffect, useState } from 'react'

export interface TelemetrySample {
  received_at: number
  t: number
  rps: number
  p95: number | null
  err: number | null
  active_vus: number | null
}

export function ExternalTelemetry({ sample, live = true }: { sample?: TelemetrySample | null; live?: boolean }) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    if (!live || !sample) return
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [live, sample])
  if (!sample) return <p className="hint">CI status only. Live k6 measurements appear when the runner sends telemetry.</p>
  const age = Math.max(0, Math.floor(now / 1000 - sample.received_at))
  const freshness = live ? `Last sample ${age}s ago · ${age > 20 ? 'Awaiting fresh telemetry' : 'Receiving measurements'}` : 'Final sample received'
  return <section aria-label="Live k6 telemetry">
    <h3>Runner measurements</h3>
    <p className="hint">{freshness} · {formatDuration(sample.t * 1000)} into the workload</p>
    <dl className="verify-execution-summary">
      <div><dt>Throughput</dt><dd>{formatNumber(sample.rps)} req/s</dd></div>
      <div><dt>Sample p95</dt><dd>{formatDuration(sample.p95)}</dd></div>
      <div><dt>HTTP errors</dt><dd>{formatPercent(sample.err)}</dd></div>
      <div><dt>Active virtual users</dt><dd>{sample.active_vus ?? 'Unavailable'}</dd></div>
    </dl>
  </section>
}
