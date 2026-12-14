import { readPreference, writePreference } from '../workspace/notifications'
import { runTimestamp } from './model'

export type RunFilter = {
  tab: 'all' | 'active' | 'attention'
  verdict: 'any' | 'pass' | 'fail' | 'inconclusive' | 'stopped'
  period: 'any' | 'week' | 'sevenDays'
}

export type SavedRunFilter = RunFilter & { name: string }

export function loadRunFilters(projectId: string): SavedRunFilter[] {
  try {
    const data: unknown = JSON.parse(readPreference('perfagent.runs.filters:' + projectId))
    return Array.isArray(data) ? data.filter((entry): entry is SavedRunFilter =>
      entry && typeof entry.name === 'string' && ['all', 'active', 'attention'].includes(entry.tab) &&
      ['any', 'pass', 'fail', 'inconclusive', 'stopped'].includes(entry.verdict) &&
      ['any', 'week', 'sevenDays'].includes(entry.period)) : []
  } catch { return [] }
}

export function storeRunFilters(projectId: string, filters: SavedRunFilter[]) {
  writePreference('perfagent.runs.filters:' + projectId, JSON.stringify(filters))
}

export function matchesRunPeriod(when: string, period: RunFilter['period'], now = new Date()) {
  if (period === 'any') return true
  const start = new Date(now)
  if (period === 'week') {
    start.setHours(0, 0, 0, 0)
    start.setDate(start.getDate() - (start.getDay() + 6) % 7)
  } else start.setDate(start.getDate() - 7)
  const timestamp = runTimestamp(when)
  return timestamp >= start.getTime() && timestamp <= now.getTime()
}
