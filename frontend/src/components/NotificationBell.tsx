import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { relativeTime } from '../runs/model'
import { resolveRoute } from '../routing/routes'
import {
  consumeStartedRun, desktopKey, fetchNotifications, filterNotifications, isUnread, laterSeen,
  markNotificationsSeen, mergeNotifications, newRunAlerts, readPreference, seenKey, writePreference,
  type NotificationFilter, type NotificationItem,
} from '../workspace/notifications'
import { followWorkspaceUpdates, publishWorkspaceUpdate } from '../workspace/updates'
import { Icon } from './Icon'
import { notify } from './Toasts'

const filters: NotificationFilter[] = ['All', 'Runs', 'Git']
const marks = { ok: '✓', warn: '!', fail: '×', info: 'i' }
const levelLabels = { ok: 'Success', warn: 'Warning', fail: 'Failed', info: 'Information' }

function showDesktop(item: NotificationItem) {
  try {
    const alert = new Notification(item.title, { body: item.detail, tag: item.id })
    alert.onclick = () => {
      window.focus()
      window.location.assign(item.link)
      alert.close()
    }
  } catch { /* Some browsers expose the API but cannot send page notifications. */ }
}

export function NotificationBell() {
  const demo = document.documentElement.dataset.demo === 'true'
  return demo ? null : <WorkspaceNotifications />
}

function WorkspaceNotifications() {
  const navigate = useNavigate()
  const navigation = useRef(navigate)
  useEffect(() => { navigation.current = navigate }, [navigate])
  const button = useRef<HTMLButtonElement>(null)
  const panel = useRef<HTMLElement>(null)
  const request = useRef<AbortController | null>(null)
  const latest = useRef<NotificationItem[] | null>(null)
  const [items, setItems] = useState<NotificationItem[]>([])
  const [managed, setManaged] = useState(() =>
    document.querySelector('meta[name="perfagent-access-mode"]')?.getAttribute('content') === 'managed')
  const [seen, setSeen] = useState(() => managed ? '' : readPreference(seenKey))
  const [filter, setFilter] = useState<NotificationFilter>('All')
  const [open, setOpen] = useState(false)
  const [loaded, setLoaded] = useState(false)
  const [error, setError] = useState('')
  const [desktop, setDesktop] = useState(() => readPreference(desktopKey) === 'true')
  const [permission, setPermission] = useState(() => typeof Notification === 'undefined' ? 'unavailable' : Notification.permission)
  const unread = items.filter(item => isUnread(item, seen)).length

  useEffect(() => {
    const controller = new AbortController()
    request.current = controller
    const allowed = () => typeof Notification !== 'undefined' && Notification.permission === 'granted' &&
      readPreference(desktopKey) === 'true'
    const updates = followWorkspaceUpdates({
      enabled: () => true,
      allowHidden: allowed,
      accepts: update => update.kind === 'runs' || update.kind === 'notifications',
      async refresh() {
        try {
          const feed = await fetchNotifications(controller.signal)
          if (controller.signal.aborted) return
          const next = mergeNotifications([], feed.items)
          const previous = latest.current
          latest.current = next
          const hosted = Object.hasOwn(feed, 'seen_at')
          setManaged(hosted)
          setSeen(value => laterSeen(value, hosted ? feed.seen_at ?? '' : readPreference(seenKey)))
          setItems(next)
          setLoaded(true)
          setError('')
          const activeRoute = resolveRoute(window.location.href)
          if (previous && document.visibilityState === 'hidden' && allowed()) {
            newRunAlerts(previous, next).forEach(showDesktop)
          }
          if (document.visibilityState !== 'visible') return
          for (const item of next) {
            if (item.kind !== 'run') continue
            const result = resolveRoute(item.link)
            if (result.kind !== 'report' || !result.runId || !consumeStartedRun(result.runId)) continue
            if (activeRoute.projectId === item.project_id &&
                (activeRoute.liveRunId === result.runId || activeRoute.runId === result.runId)) continue
            notify({
              kind: item.level === 'fail' ? 'error' : item.level === 'ok' ? 'success' : 'info', text: item.title,
              action: { label: 'Open report', onClick: () => void navigation.current(item.link) },
            })
          }
        } catch {
          if (!controller.signal.aborted) setError('Could not load notifications. Try again shortly.')
        }
      },
    })
    updates.refresh()
    return () => { controller.abort(); updates.dispose() }
  }, [])

  async function readThrough(value: string) {
    if (!value || !request.current) return
    try {
      const next = await markNotificationsSeen(value, managed, request.current.signal)
      setSeen(previous => laterSeen(previous, next))
      publishWorkspaceUpdate({ kind: 'notifications' })
    } catch {
      if (!request.current.signal.aborted) setError('Could not mark notifications as read. Try again.')
    }
  }

  async function changeDesktop(checked: boolean) {
    if (!checked) {
      writePreference(desktopKey, 'false')
      setDesktop(false)
      return
    }
    if (typeof Notification === 'undefined') return
    try {
      const result = Notification.permission === 'granted' ? 'granted' : await Notification.requestPermission()
      setPermission(result)
      writePreference(desktopKey, String(result === 'granted'))
      setDesktop(result === 'granted')
    } catch {
      setPermission('unavailable')
    }
  }

  const visible = filterNotifications(items, filter)
  return <>
    <button className="btn ghost sm icon-only notification-trigger" type="button" ref={button}
      aria-label={`Notifications, ${unread} unread`} aria-expanded={open} aria-controls="workspaceNotifications"
      popoverTarget="workspaceNotifications">
      <Icon name="bell" />
      {unread > 0 && <span className="notification-count" aria-hidden="true">{unread > 9 ? '9+' : unread}</span>}
    </button>
    <section className="notification-panel" id="workspaceNotifications" popover="auto" ref={panel}
      aria-labelledby="notificationsHeading" onToggle={event => {
        const showing = event.currentTarget.matches(':popover-open')
        setOpen(showing)
        if (showing) event.currentTarget.querySelector<HTMLElement>('h2')?.focus()
        else button.current?.focus({ preventScroll: true })
      }}>
      <header>
        <h2 id="notificationsHeading" tabIndex={-1}>Notifications</h2>
        <button type="button" className="btn ghost sm" disabled={!unread}
          onClick={() => void readThrough(items[0]?.created_at)}>Mark all read</button>
      </header>
      <div className="notification-filters" role="group" aria-label="Notification filter">
        {filters.map(value => <button className="btn ghost sm" type="button" key={value}
          aria-pressed={value === filter} onClick={() => setFilter(value)}>{value}</button>)}
      </div>
      {error && <p role="status">{error}</p>}
      {visible.length > 0 ? <ul className="notification-list">
        {visible.map(item => {
          const current = isUnread(item, seen)
          const rerun = item.kind === 'run' && resolveRoute(item.link).kind === 'report'
          const content = <>
            <span className="notification-mark" aria-label={levelLabels[item.level]}>{marks[item.level]}</span>
            <span className="notification-copy"><strong>{item.title}</strong>{item.detail && <span>{item.detail}</span>}</span>
            <time dateTime={item.created_at}>{relativeTime(item.created_at)}</time>
          </>
          const read = () => {
            if (current) void readThrough(item.created_at)
            panel.current?.hidePopover()
          }
          return <li key={item.id} data-level={item.level} data-unread={current}>
            {item.link.startsWith('/projects/') ? <Link to={item.link} onClick={read}>{content}</Link>
              : <a href={item.link} target="_blank" rel="noreferrer" onClick={read}>{content}</a>}
            {rerun && <Link className="notification-rerun" to={item.link + '?rerun=1'} onClick={read}>Run again</Link>}
          </li>
        })}
      </ul> : <p className="notification-empty">{!loaded ? (error ? '' : 'Loading notifications…')
        : filter === 'All' ? 'Nothing yet. Run results and Git saves will show here.' : 'No matching notifications.'}</p>}
      <footer>
        <label><input type="checkbox" role="switch" checked={desktop && permission === 'granted'}
          disabled={permission === 'unavailable'} onChange={event => void changeDesktop(event.target.checked)} />
          Tell me when a run finishes, even in another tab</label>
        {permission === 'denied' && <p>Desktop alerts are blocked. Allow them in your browser settings.</p>}
        {permission === 'unavailable' && <p>Desktop alerts are unavailable in this browser.</p>}
      </footer>
    </section>
  </>
}
