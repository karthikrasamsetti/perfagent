import { requestJson } from '../api/client'

export type NotificationItem = {
  id: string
  kind: 'run' | 'git' | 'pipeline' | 'release'
  level: 'ok' | 'warn' | 'fail' | 'info'
  title: string
  detail: string
  link: string
  project_id: string
  created_at: string
}
export type NotificationFilter = 'All' | 'Runs' | 'Git'
type Feed = {
  items: NotificationItem[]
  seen_at?: string | null
  preference_scope?: string
  budget_warning?: { key: string; percent: number }
}

export const seenKey = 'perfagent.notifications.seen'
export const desktopKey = 'perfagent.notifications.desktop'

export function readPreference(key: string) {
  try { return localStorage.getItem(key) ?? '' } catch { return '' }
}

export function writePreference(key: string, value: string) {
  try { localStorage.setItem(key, value) } catch { /* Browser storage can be unavailable. */ }
}

// The API returns UTC with six fractional digits. Preserve them when comparing read times.
function timeKey(value: string) {
  const utc = Date.parse(value)
  if (!Number.isFinite(utc)) return ''
  return new Date(utc).toISOString().slice(0, -1) + (value.match(/\.(\d{3})(\d{1,3})/)?.[2] ?? '').padEnd(3, '0')
}

export function laterSeen(previous: string, next: string) {
  return timeKey(next) > timeKey(previous) ? next : previous
}

export function isUnread(item: NotificationItem, seen: string) {
  return timeKey(item.created_at) > timeKey(seen)
}

export const readKey = 'perfagent.notifications.read'

/** Items opened one at a time, newer than the seen marker. Kept per browser, capped. */
export function readItems(): Set<string> {
  try {
    const value = JSON.parse(readPreference(readKey) || '[]')
    return new Set(Array.isArray(value) ? value.filter((id): id is string => typeof id === 'string') : [])
  } catch { return new Set() }
}

export function rememberRead(ids: Set<string>, current: NotificationItem[]) {
  // Only ids still in the feed are worth keeping; the seen marker covers everything older.
  const live = new Set(current.map(item => item.id))
  writePreference(readKey, JSON.stringify([...ids].filter(id => live.has(id)).slice(-60)))
}

/**
 * Opening one item marks only that item read. Once every unread item is open, the seen
 * marker moves to the newest one, so the list of opened ids never grows without bound.
 */
export function readOne(item: NotificationItem, unread: NotificationItem[], opened: Set<string>) {
  const next = new Set(opened).add(item.id)
  const allOpen = unread.every(entry => next.has(entry.id))
  return { opened: allOpen ? new Set<string>() : next, marker: allOpen ? unread[0]?.created_at ?? '' : '' }
}

export function mergeNotifications(previous: NotificationItem[], latest: NotificationItem[]) {
  const entries = new Map([...previous, ...latest].map(item => [item.id, item]))
  return [...entries.values()].sort((a, b) => timeKey(b.created_at).localeCompare(timeKey(a.created_at)) ||
    b.id.localeCompare(a.id)).slice(0, 30)
}

export function newRunAlerts(previous: NotificationItem[], latest: NotificationItem[]) {
  const known = new Set(previous.map(item => item.id))
  const newest = previous[0]?.created_at ?? ''
  return latest.filter(item =>
    (item.kind === 'run' || item.kind === 'pipeline') && !known.has(item.id) &&
    (isUnread(item, newest) || item.created_at === newest))
}

export function filterNotifications(items: NotificationItem[], filter: NotificationFilter) {
  if (filter === 'All') return items
  return items.filter(item => filter === 'Git' ? item.kind === 'git' : item.kind !== 'git')
}

export function fetchNotifications(signal: AbortSignal) {
  return requestJson<Feed>('/api/notifications?limit=30', { signal })
}

export async function markNotificationsSeen(seen: string, managed: boolean, signal: AbortSignal) {
  if (!managed) {
    const latest = laterSeen(readPreference(seenKey), seen)
    writePreference(seenKey, latest)
    return latest
  }
  const response = await requestJson<{ seen_at: string | null }>('/api/notifications/seen', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ seen_at: seen }), signal,
  })
  return response.seen_at ?? ''
}

const startedKey = 'perfagent.notifications.started'
const started = new Set<string>()

function startedRuns() {
  try {
    const ids: string[] = JSON.parse(sessionStorage.getItem(startedKey) || '[]')
    ids.forEach(id => started.add(id))
  } catch { /* Use in-memory tracking when session storage is unavailable. */ }
  return started
}

function saveStarted(runs: Set<string>) {
  try { sessionStorage.setItem(startedKey, JSON.stringify([...runs].slice(-30))) } catch { /* In-memory fallback. */ }
}

export function rememberStartedRun(id: string) {
  const runs = startedRuns()
  runs.add(id)
  saveStarted(runs)
}

export function consumeStartedRun(id: string) {
  const runs = startedRuns()
  const own = runs.delete(id)
  if (own) saveStarted(runs)
  return own
}

export type ProjectNotificationPreference = { runs: 'all' | 'failures' | 'none'; git: boolean }
export const defaultProjectPreference: ProjectNotificationPreference = { runs: 'all', git: true }
export type ProjectNotificationPreferences = Record<string, ProjectNotificationPreference>

export function loadProjectPreferences(scope: string): ProjectNotificationPreferences {
  try { return JSON.parse(readPreference('perfagent.notifications.projects:' + scope)) || {} }
  catch { return {} }
}

export function saveProjectPreferences(scope: string, preferences: ProjectNotificationPreferences) {
  writePreference('perfagent.notifications.projects:' + scope, JSON.stringify(preferences))
}

export function allowsNotification(item: NotificationItem, preferences: ProjectNotificationPreferences) {
  const settings = Object.hasOwn(preferences, item.project_id) ? preferences[item.project_id] : defaultProjectPreference
  if (item.kind === 'git') return settings?.git !== false
  return settings?.runs !== 'none' && (settings?.runs !== 'failures' || item.level === 'fail')
}
