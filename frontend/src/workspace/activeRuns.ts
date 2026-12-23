import { useSyncExternalStore } from 'react'
import { requestJson } from '../api/client'
import { stageOf, type ActiveLocalRun, type ExternalRun } from '../runs/model'
import { followWorkspaceUpdates } from './updates'

type ActiveRuns = { local: ActiveLocalRun[]; external: ExternalRun[] }
const empty: ActiveRuns = { local: [], external: [] }
let snapshot = empty
let dispose: (() => void) | undefined
const listeners = new Set<() => void>()

/* Nothing is moving: no local run and every pipeline run has a report or needs attention. */
export function isIdle(runs: ActiveRuns) {
  return !runs.local.length && runs.external.every(run => ['ready', 'attention'].includes(stageOf(run)))
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  const local = document.documentElement.dataset.demo !== 'true' &&
    document.querySelector('meta[name="perfagent-access-mode"]')?.getAttribute('content') !== 'managed'
  if (!dispose && local) {
    const controller = new AbortController()
    const options = { signal: controller.signal }
    const updates = followWorkspaceUpdates({
      enabled: () => true,
      accepts: update => update.kind === 'runs',
      idle: () => isIdle(snapshot),
      async refresh() {
        const [runs, ci] = await Promise.allSettled([
          requestJson<{ active_runs?: ActiveLocalRun[] }>('/api/runs?limit=1&include_active=true', options),
          requestJson<{ runs: ExternalRun[] }>('/api/external-runs', options),
        ])
        if (controller.signal.aborted) return
        snapshot = {
          local: runs.status === 'fulfilled' ? runs.value.active_runs ?? [] : snapshot.local,
          external: ci.status === 'fulfilled' ? ci.value.runs ?? [] : snapshot.external,
        }
        listeners.forEach(callback => callback())
      },
    })
    updates.refresh()
    dispose = () => { controller.abort(); updates.dispose(); snapshot = empty }
  }
  return () => {
    listeners.delete(listener)
    if (!listeners.size) {
      dispose?.()
      dispose = undefined
    }
  }
}

export function useActiveRuns() {
  return useSyncExternalStore(subscribe, () => snapshot)
}

export function elapsedLabel(created: number, now: number) {
  const seconds = Math.max(0, Math.floor((now - created) / 1000))
  return Math.floor(seconds / 60) + ':' + String(seconds % 60).padStart(2, '0')
}
