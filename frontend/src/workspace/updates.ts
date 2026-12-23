// These messages invalidate cached queries. API responses remain the source of truth.
import { forgetSharedRequests } from '../api/client'

type Update = { kind: 'runs' | 'plan' | 'notifications'; projectId?: string; planId?: string }
type Listener = (update?: Update) => void

const listeners = new Set<Listener>()
let channel: BroadcastChannel | undefined

export function subscribeWorkspaceUpdates(listener: Listener) {
  if (!channel && document.documentElement.dataset.demo !== 'true' && typeof BroadcastChannel !== 'undefined') {
    channel = new BroadcastChannel('perfagent-workspace')
    channel.onmessage = ({ data }) => {
      if (data?.kind === 'runs' || data?.kind === 'plan' || data?.kind === 'notifications') {
        forgetSharedRequests()
        for (const receive of listeners) receive(data)
      }
    }
  }
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
    if (!listeners.size) {
      channel?.close()
      channel = undefined
    }
  }
}

export function publishWorkspaceUpdate(update: Update) {
  forgetSharedRequests()
  for (const listener of listeners) listener(update)
  channel?.postMessage(update)
}

export function followWorkspaceUpdates({
  refresh, enabled, accepts = () => true, allowHidden = () => false, interval = 10000,
  idle = () => false, idleInterval = 30000,
}: {
  refresh: () => void | Promise<void>
  enabled: () => boolean
  accepts?: (update: Update) => boolean
  interval?: number
  allowHidden?: () => boolean
  /* When nothing is moving, poll every idleInterval instead of every interval. Updates,
     focus and visibility changes still refresh at once. */
  idle?: () => boolean
  idleInterval?: number
}) {
  let inFlight = false
  let pending = false
  let disposed = false
  async function refreshVisible() {
    if (disposed || (document.visibilityState !== 'visible' && !allowHidden()) || !enabled()) return
    if (inFlight) { pending = true; return }
    inFlight = true
    try { await refresh() }
    catch { /* The next update retries; each view reports its own fetch errors. */ }
    finally {
      inFlight = false
      if (pending) { pending = false; void refreshVisible() }
    }
  }
  const update = subscribeWorkspaceUpdates(event => {
    if (!event || accepts(event)) void refreshVisible()
  })
  const refreshOnVisibility = () => { void refreshVisible() }
  let timer = 0
  const tick = () => {
    void refreshVisible()
    timer = window.setTimeout(tick, idle() ? idleInterval : interval)
  }
  timer = window.setTimeout(tick, interval)
  window.addEventListener('online', refreshOnVisibility)
  window.addEventListener('focus', refreshOnVisibility)
  document.addEventListener('visibilitychange', refreshOnVisibility)
  return {
    refresh: refreshOnVisibility,
    dispose() {
      disposed = true
      update()
      clearTimeout(timer)
      window.removeEventListener('online', refreshOnVisibility)
      window.removeEventListener('focus', refreshOnVisibility)
      document.removeEventListener('visibilitychange', refreshOnVisibility)
    },
  }
}
