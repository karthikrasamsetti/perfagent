import { createRoot, type Root } from 'react-dom/client'
import { Trace } from '../design/Trace'
import type { TraceStage } from '../design/traceGeometry'

/* The measurement trace at the top of a report (D2), drawn from the server's capacity
   findings (src/perfagent/analyzer/capacity.py). Only measured values are plotted. */

export interface CapacityStageData {
  index: number
  kind?: string
  planned_load: string
  covered: boolean
  rps: number | null
  p95_ms: number | null
  start_load?: number | null
  target_load?: number | null
  unit?: string
}
export interface CapacityData {
  stages?: CapacityStageData[]
  rules?: { metric?: string; op?: string; limit?: number; label?: string }[]
}

const finite = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value)

/** Stages worth plotting: measured, not ramping down; steady stages only when there are several. */
export function traceStagesFromCapacity(capacity: CapacityData | null | undefined, { live = false } = {}):
  { stages: TraceStage[]; limit: number | null } {
  const measured = (s: CapacityStageData) => s.covered && finite(s.p95_ms)
  const all = (capacity?.stages ?? []).filter(s => (live || measured(s))
    && !(finite(s.start_load) && finite(s.target_load) && s.target_load < s.start_load))
  const holds = all.filter(s => s.kind === 'hold')
  const chosen = holds.length >= 2 ? holds : all
  const stages = chosen.map(s => ({
    load: measured(s) && finite(s.rps) ? Math.round(s.rps * 10) / 10 : finite(s.target_load) ? s.target_load : s.index,
    // During a live run, stages that have not run yet keep their place with no value.
    value: measured(s) ? Math.round(s.p95_ms as number) : null,
    label: s.planned_load || `Stage ${s.index}`,
  }))
  const rule = (capacity?.rules ?? []).find(r => r.metric === 'p95_ms' && (r.op === '<' || r.op === '<=') && finite(r.limit))
  return { stages: stages.length >= 2 ? stages : [], limit: rule ? rule.limit as number : null }
}

const roots = new WeakMap<HTMLElement, Root>()

export function renderReportTrace(host: HTMLElement | null, capacity: CapacityData | null | undefined, { live = false } = {}) {
  if (!host) return
  const { stages, limit } = traceStagesFromCapacity(capacity, { live })
  host.hidden = !stages.length
  let root = roots.get(host)
  if (!stages.length) { root?.render(null); return }
  if (!root) { root = createRoot(host); roots.set(host, root) }
  root.render(<Trace title={live ? 'p95 latency by load stage, so far' : 'p95 latency by load stage'} stages={stages}
    limit={limit} loadUnit="req/s" animate={!live} />)
}
