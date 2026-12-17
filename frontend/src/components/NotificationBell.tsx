import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { relativeTime } from '../runs/model'
import { requestJson } from '../api/client'
import { resolveRoute } from '../routing/routes'
import {
  allowsNotification, defaultProjectPreference, loadProjectPreferences, saveProjectPreferences,
  consumeStartedRun, desktopKey, fetchNotifications, filterNotifications, isUnread, laterSeen,
  markNotificationsSeen, mergeNotifications, newRunAlerts, readItems, readOne, readPreference, rememberRead, seenKey, writePreference,
  type NotificationFilter, type NotificationItem, type ProjectNotificationPreference,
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
      // Links outside PerfAgent (Jenkins, GitHub) open in a new tab instead of replacing the workspace.
      if (item.link.startsWith('/projects/')) {
        window.focus()
        window.location.assign(item.link)
      } else window.open(item.link, '_blank', 'noopener')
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
  const [scope, setScope] = useState(managed ? '' : 'local')
  const [preferences, setPreferences] = useState(() => loadProjectPreferences(scope))
  const [projects, setProjects] = useState<{ project_id: string; name: string }[]>([])
  const [projectId, setProjectId] = useState('')
  const [editingPreferences, setEditingPreferences] = useState(false)
  const [projectError, setProjectError] = useState(false)
  const [budget, setBudget] = useState<{ key: string; percent: number }>()
  const allowedItems = items.filter(item => allowsNotification(item, preferences))
  const [opened, setOpened] = useState(readItems)
  const unreadItems = allowedItems.filter(item => isUnread(item, seen) && !opened.has(item.id))
  const unread = unreadItems.length

  useEffect(() => {
    if (!editingPreferences) return
    const controller = new AbortController()
    requestJson<{ projects: { project_id: string; name: string }[] }>('/api/projects', { signal: controller.signal })
      .then(result => {
        if (controller.signal.aborted) return
        setProjects(result.projects)
        setProjectId(previous => result.projects.some(project => project.project_id === previous) ? previous : result.projects[0]?.project_id || '')
        setProjectError(false)
      })
      .catch(() => { if (!controller.signal.aborted) setProjectError(true) })
    return () => controller.abort()
  }, [editingPreferences])

  function setProjectPreference(patch: Partial<ProjectNotificationPreference>) {
    if (!scope || !projectId) return
    const next = { ...loadProjectPreferences(scope), [projectId]: { ...defaultProjectPreference, ...preferences[projectId], ...patch } }
    saveProjectPreferences(scope, next)
    setPreferences(next)
  }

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
          const source = feed.preference_scope ?? (Object.hasOwn(feed, 'seen_at') ? '' : 'local')
          const stored = loadProjectPreferences(source)
          setScope(source)
          setPreferences(stored)
          setBudget(feed.budget_warning)
          if (feed.budget_warning && document.visibilityState === 'visible') {
            const key = 'perfagent.notifications.budget:' + feed.budget_warning.key
            if (!readPreference(key)) {
              writePreference(key, 'shown')
              notify({ kind: 'info', text: `Monthly AI budget is ${feed.budget_warning.percent}% used.` })
            }
          }
          latest.current = next
          const hosted = Object.hasOwn(feed, 'seen_at')
          setManaged(hosted)
          setSeen(value => laterSeen(value, hosted ? feed.seen_at ?? '' : readPreference(seenKey)))
          setItems(next)
          setLoaded(true)
          setError('')
          const activeRoute = resolveRoute(window.location.href)
          if (previous && document.visibilityState === 'hidden' && allowed()) {
            for (const item of newRunAlerts(previous, next).filter(entry => allowsNotification(entry, stored))) {
              showDesktop(item)
              // The desktop alert already told the user; no toast follows when they come back.
              const report = resolveRoute(item.link)
              if (report.kind === 'report' && report.runId) consumeStartedRun(report.runId)
            }
          }
          if (document.visibilityState !== 'visible') return
          for (const item of next) {
            if (item.kind !== 'run') continue
            const result = resolveRoute(item.link)
            if (result.kind !== 'report' || !result.runId || !consumeStartedRun(result.runId) || !allowsNotification(item, stored)) continue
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

  const visible = filterNotifications(allowedItems, filter)
  const projectPreference = preferences[projectId] ?? defaultProjectPreference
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
          onClick={() => { rememberRead(new Set(), items); setOpened(new Set()); void readThrough(allowedItems[0]?.created_at) }}>Mark all read</button>
      </header>
      <div className="notification-filters" role="group" aria-label="Notification filter">
        {filters.map(value => <button className="btn ghost sm" type="button" key={value}
          aria-pressed={value === filter} onClick={() => setFilter(value)}>{value}</button>)}
      </div>
      {error && <p role="status">{error}</p>}
      {budget && <p className="note warn">Monthly AI budget is {budget.percent}% used. <Link to="/activity" onClick={() => panel.current?.hidePopover()}>Open Activity</Link></p>}
      {visible.length > 0 ? <ul className="notification-list">
        {visible.map(item => {
          const current = isUnread(item, seen) && !opened.has(item.id)
          const rerun = item.kind === 'run' && resolveRoute(item.link).kind === 'report'
          const content = <>
            <span className="notification-mark" aria-label={levelLabels[item.level]}>{marks[item.level]}</span>
            <span className="notification-copy"><strong>{item.title}</strong>{item.detail && <span>{item.detail}</span>}</span>
            <time dateTime={item.created_at}>{relativeTime(item.created_at)}</time>
          </>
          const read = () => {
            if (current) {
              const result = readOne(item, unreadItems, opened)
              rememberRead(result.opened, items)
              setOpened(result.opened)
              if (result.marker) void readThrough(result.marker)
            }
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
        <details onToggle={event => setEditingPreferences(event.currentTarget.open)}>
          <summary>Project notification preferences</summary>
          {projectError && <p role="status">Projects could not be loaded.</p>}
          {projects.length > 0 && <fieldset disabled={!scope} className="notification-preferences">
            <legend>Saved in this browser</legend>
            <label>Project <select aria-label="Notification project" value={projectId} onChange={event => setProjectId(event.target.value)}>
              {projects.map(project => <option key={project.project_id} value={project.project_id}>{project.name}</option>)}
            </select></label>
            <label>Run notifications <select aria-label="Run notifications" value={projectPreference.runs}
              onChange={event => setProjectPreference({ runs: event.target.value as ProjectNotificationPreference['runs'] })}>
              <option value="all">All runs</option><option value="failures">Failures only</option><option value="none">None</option>
            </select></label>
            <label><input type="checkbox" checked={projectPreference.git}
              onChange={event => setProjectPreference({ git: event.target.checked })} /> Git notifications</label>
          </fieldset>}
        </details>
        <label><input type="checkbox" role="switch" checked={desktop && permission === 'granted'}
          disabled={permission === 'unavailable'} onChange={event => void changeDesktop(event.target.checked)} />
          Tell me when a run finishes, even in another tab</label>
        {permission === 'denied' && <p>Desktop alerts are blocked. Allow them in your browser settings.</p>}
        {permission === 'unavailable' && <p>Desktop alerts are unavailable in this browser.</p>}
      </footer>
    </section>
  </>
}
