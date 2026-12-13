import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { elapsedLabel, useActiveRuns } from '../workspace/activeRuns'
import { localLivePath, runPath, runTimestamp, stageOf } from '../runs/model'
import { requestJson } from '../api/client'

/* Status bar (D1): the facts that decide whether work can go ahead: where you are working,
   whether the load engine is ready, and whether data is being saved. Each item says its state
   in words; colour only repeats it. */

type Tone = 'pass' | 'caution' | 'breach' | 'neutral'
interface Item { key: string; label: string; value: string; tone: Tone; detail?: string }

interface Health { status?: string; database?: { backend?: string; schema_up_to_date?: boolean } }
interface Available { k6?: boolean; reason?: string }
interface Session { managed?: boolean }

const DATABASE_NAMES: Record<string, string> = { sqlite: 'SQLite', postgresql: 'PostgreSQL' }

export function statusItems(health: Health | null, available: Available | null, session: Session | null): Item[] {
  const workspace: Item = session == null
    ? { key: 'workspace', label: 'Workspace', value: 'Checking…', tone: 'neutral' }
    : { key: 'workspace', label: 'Workspace', value: session.managed ? 'Organization' : 'Local', tone: 'neutral',
        detail: session.managed ? 'Signed in through your organization' : 'Running on this machine without sign-in' }
  const engine: Item = available == null
    ? { key: 'engine', label: 'Load engine', value: 'Checking…', tone: 'neutral' }
    : available.k6
      ? { key: 'engine', label: 'Load engine', value: 'k6 ready', tone: 'pass' }
      : { key: 'engine', label: 'Load engine', value: 'Unavailable', tone: 'caution',
          detail: available.reason || 'k6 is downloaded on the first run, or set PERFAGENT_K6_PATH.' }
  let data: Item = { key: 'data', label: 'Data', value: 'Checking…', tone: 'neutral' }
  if (health) {
    const db = health.database
    const name = DATABASE_NAMES[db?.backend ?? ''] ?? (db?.backend || 'Database')
    data = health.status !== 'ok' || !db
      ? { key: 'data', label: 'Data', value: 'Not reachable', tone: 'breach', detail: 'Results cannot be saved until the database responds.' }
      : db.schema_up_to_date === false
        ? { key: 'data', label: 'Data', value: `${name}, update pending`, tone: 'caution', detail: 'Restart the app to apply database updates.' }
        : { key: 'data', label: 'Data', value: `${name}, saved`, tone: 'pass' }
  }
  return [workspace, engine, data]
}

function StatusRun() {
  const { local, external } = useActiveRuns()
  const running = local.filter(run => run.project_id && run.stage === 'running')
    .sort((a, b) => runTimestamp(b.created_at) - runTimestamp(a.created_at))[0]
  const pipeline = external.find(run => !run.conclusion && stageOf(run) === 'running')
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    if (!running) return
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [running])

  if (!running && !pipeline) return null
  const elapsed = running ? elapsedLabel(runTimestamp(running.created_at), now) : ''
  const provider = pipeline?.provider === 'Azure Pipelines' ? 'Azure' : 'GitHub'
  return <li className="statusbar-item statusbar-run">
    {running ? <Link to={localLivePath(running)}>
      <span>Running</span><span className="statusbar-run-name"> {running.test_name || 'load test'}</span>
      {' · '}{elapsed}
      {running.active_vus != null && <span className="statusbar-run-users"> · {running.active_vus} virtual users</span>}
    </Link> : pipeline && <Link to={runPath(pipeline)}>{provider} run in progress</Link>}
  </li>
}

export function StatusBar() {
  const demo = document.documentElement.dataset.demo === 'true'
  const [items, setItems] = useState<Item[]>(() => demo
    ? [{ key: 'workspace', label: 'Workspace', value: 'Demo, sample data', tone: 'neutral', detail: 'Runs and verification are simulated.' }]
    : statusItems(null, null, null))

  useEffect(() => {
    if (demo) return
    const controller = new AbortController()
    const get = <T,>(path: string) => requestJson<T>(path, { signal: controller.signal }).catch(() => null)
    const load = () => Promise.all([get<Health>('/api/health'), get<Available>('/api/run/available'), get<Session>('/api/workspace/session')])
      .then(([health, available, session]) => {
        if (controller.signal.aborted) return
        setItems(statusItems(health ?? { status: 'unreachable' }, available ?? { k6: false, reason: 'The server did not answer.' }, session ?? { managed: false }))
      })
    void load()
    const refresh = () => { if (document.visibilityState === 'visible') void load() }
    document.addEventListener('visibilitychange', refresh)
    return () => { controller.abort(); document.removeEventListener('visibilitychange', refresh) }
  }, [demo])

  // Sticky action bars sit just above this bar, so they need its real height (it wraps on phones).
  const bar = useRef<HTMLElement>(null)
  useEffect(() => {
    const el = bar.current
    if (!el || typeof ResizeObserver === 'undefined') return
    const root = document.documentElement
    const observer = new ResizeObserver(() => root.style.setProperty('--pa-statusbar-h', el.offsetHeight + 'px'))
    observer.observe(el)
    return () => { observer.disconnect(); root.style.removeProperty('--pa-statusbar-h') }
  }, [])

  return (
    <footer ref={bar} className="statusbar" aria-label="Workspace status">
      <ul>
        <StatusRun />
        {items.map(item => (
          <li key={item.key} className={`statusbar-item statusbar-${item.tone}`} title={item.detail}>
            <span className="statusbar-dot" aria-hidden="true" />
            <span className="statusbar-label">{item.label}</span>
            <span className="statusbar-value">{item.value}</span>
            {item.detail && item.tone !== 'pass' && item.tone !== 'neutral' && <span className="statusbar-detail">{item.detail}</span>}
          </li>
        ))}
      </ul>
    </footer>
  )
}
