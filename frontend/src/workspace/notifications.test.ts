import { describe, expect, it } from 'vitest'
import { allowsNotification, filterNotifications, isUnread, laterSeen, mergeNotifications, newRunAlerts, readOne, type NotificationItem } from './notifications'

const item = (id: string, kind: NotificationItem['kind'], created_at: string): NotificationItem => ({
  id, kind, created_at, level: 'ok', title: id, detail: '', link: '/projects/example', project_id: 'example',
})
const older = '2026-12-08T12:00:09.000001Z'
const newer = '2026-12-08T12:00:09.000002Z'

describe('workspace notifications', () => {
  it('advances the read watermark and preserves time precision', () => {
    const seen = laterSeen(older, newer)
    expect(laterSeen(seen, older)).toBe(newer)
    expect(isUnread(item('new', 'run', newer), older)).toBe(true)
    expect(isUnread(item('new', 'run', newer), seen)).toBe(false)
    expect(isUnread(item('old', 'run', older), '')).toBe(true)
    expect(laterSeen(seen, 'invalid')).toBe(seen)
  })

  it('merges by ID and orders the newest 30', () => {
    const old = item('same', 'run', older)
    const updated = item('same', 'run', newer)
    const history = Array.from({ length: 35 }, (_, index) => item('old' + index, 'git', older))
    const result = mergeNotifications([old, ...history], [updated])
    expect(result).toHaveLength(30)
    expect(result[0]).toEqual(updated)
    expect(result.filter(entry => entry.id === old.id)).toHaveLength(1)
  })

  it('alerts for new completions without repeating a pipeline update or alerting for Git', () => {
    const known = item('pipeline', 'pipeline', older)
    const updated = item('pipeline', 'pipeline', newer)
    const finished = item('new-run', 'run', newer)
    expect(newRunAlerts([known], [updated, finished, item('git', 'git', newer)])).toEqual([finished])
  })

  it('groups release and pipeline updates with runs', () => {
    const entries = (['run', 'pipeline', 'release', 'git'] as const).map(kind => item(kind, kind, older))
    expect(filterNotifications(entries, 'Runs').map(entry => entry.kind)).toEqual(['run', 'pipeline', 'release'])
    expect(filterNotifications(entries, 'Git').map(entry => entry.kind)).toEqual(['git'])
    expect(filterNotifications(entries, 'All')).toEqual(entries)
  })
})

it('applies per-project run and Git preferences independently', () => {
  const success = item('success', 'run', newer)
  const failure = { ...success, level: 'fail' as const }
  const git = item('commit', 'git', newer)
  const preferences = { example: { runs: 'failures' as const, git: false } }
  expect(allowsNotification(success, preferences)).toBe(false)
  expect(allowsNotification(failure, preferences)).toBe(true)
  expect(allowsNotification(git, preferences)).toBe(false)
  expect(allowsNotification({ ...success, project_id: 'different' }, preferences)).toBe(true)
})

it('opening one notification marks only that one read until every unread item is open', () => {
  const newest = item('c', 'run', '2026-12-08T12:00:03Z')
  const middle = item('b', 'git', '2026-12-08T12:00:02Z')
  const oldest = item('a', 'run', '2026-12-08T12:00:01Z')
  const unread = [newest, middle, oldest]
  const first = readOne(middle, unread, new Set())
  expect([...first.opened]).toEqual(['b'])
  expect(first.marker).toBe('')
  const second = readOne(newest, unread, first.opened)
  expect(second.marker).toBe('')
  const last = readOne(oldest, unread, second.opened)
  expect(last.marker).toBe('2026-12-08T12:00:03Z')
  expect(last.opened.size).toBe(0)
})
