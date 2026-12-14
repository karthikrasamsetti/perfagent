import { createRoot, type Root } from 'react-dom/client'
import { RunCharts, type LatencyLimit, type RunPhase } from '../design/RunCharts'
import type { CheckResult, EndpointResult, LatencyHistogram, LatencySummary, RunTimeline } from '../design/runChartData'

/* Draws the R5 run charts into a host element from a run snapshot (live or finished).
   Older runs have no per-interval series; then only what the snapshot supports is drawn,
   and nothing at all when it holds no measurements. */

export interface RunChartSnapshot {
  timeline?: RunTimeline | null
  latency_histogram?: LatencyHistogram | null
  latency?: LatencySummary | null
  checks?: CheckResult[] | null
  per_endpoint?: EndpointResult[] | null
}

const roots = new WeakMap<HTMLElement, Root>()

export function hasRunCharts(snapshot: RunChartSnapshot | null | undefined): boolean {
  return Boolean(snapshot?.timeline?.points?.length || snapshot?.latency_histogram?.counts?.length || snapshot?.checks?.some(check => check.total > 0))
}

export function renderRunCharts(host: HTMLElement | null, snapshot: RunChartSnapshot | null | undefined,
  { live = false, phases = null, latencyLimit = null }: { live?: boolean; phases?: RunPhase[] | null; latencyLimit?: LatencyLimit | null } = {}) {
  if (!host) return
  const show = hasRunCharts(snapshot)
  host.hidden = !show
  let root = roots.get(host)
  if (!show) { root?.render(null); return }
  if (!root) { root = createRoot(host); roots.set(host, root) }
  root.render(<RunCharts live={live} phases={phases} latencyLimit={latencyLimit} timeline={snapshot?.timeline} histogram={snapshot?.latency_histogram}
    latency={snapshot?.latency} checks={snapshot?.checks} endpoints={snapshot?.per_endpoint} />)
}
