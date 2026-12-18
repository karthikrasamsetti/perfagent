import { useEffect, useState, type FormEvent } from 'react'
import { requestJson } from '../api/client'
import { notify } from './Toasts'

/* The project's server-metrics source (F1). Keys are sent once and never come back:
   the server returns only which keys are saved. Local mode only until the secret store. */

export type ServerMetricsStatus = { state: 'Connected' | 'Not set up' | 'Needs attention'; account?: string }

type Saved = {
  connected: boolean
  vendor?: string
  label?: string
  config?: { url?: string; queries?: Record<string, string> }
  saved_keys?: string[]
}
type TestResult = {
  ok: boolean
  errors: string[]
  metrics: { key: string; name: string; unit: string; points: number; last_value: number | null; error?: string }[]
}
type Row = { id: number; metric: string; name: string; query: string }

/* The names PerfAgent judges in the report; anything else is shown but not judged. */
export const STANDARD_METRICS: [string, string][] = [
  ['latency_p95_ms', 'Server p95 response time (ms)'],
  ['error_rate_pct', 'Server error rate (%)'],
  ['throughput_rpm', 'Throughput (requests per minute)'],
  ['cpu_pct', 'CPU (%)'],
  ['memory_pct', 'Memory (%)'],
  ['db_time_ms', 'Database time (ms)'],
]
const STANDARD = new Set(STANDARD_METRICS.map(([key]) => key))
const OWN = 'own'

function rowsFrom(queries: Record<string, string> | undefined): Row[] {
  const entries = Object.entries(queries || {})
  if (!entries.length) return [{ id: 0, metric: 'latency_p95_ms', name: '', query: '' }, { id: 1, metric: 'cpu_pct', name: '', query: '' }]
  return entries.map(([name, query], id) => STANDARD.has(name) ? { id, metric: name, name: '', query } : { id, metric: OWN, name, query })
}

function reading(metric: TestResult['metrics'][number]) {
  if (metric.error) return metric.error
  if (!metric.points) return 'No points in the last 15 minutes.'
  const value = metric.last_value === null ? '' : `, latest ${Number(metric.last_value.toPrecision(4))}${metric.unit === '%' ? '%' : metric.unit ? ' ' + metric.unit : ''}`
  return `${metric.points} point${metric.points === 1 ? '' : 's'}${value}`
}

export function ServerMetricsConnection({ projectId, local, onStatus }: {
  projectId: string
  local: boolean
  onStatus: (status: ServerMetricsStatus) => void
}) {
  const endpoint = '/api/projects/' + encodeURIComponent(projectId) + '/apm'
  const [saved, setSaved] = useState<Saved | null>(null)
  const [loadError, setLoadError] = useState('')
  const [editing, setEditing] = useState(false)
  const [rows, setRows] = useState<Row[]>(() => rowsFrom(undefined))
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<{ text: string; failed: boolean } | null>(null)
  const [result, setResult] = useState<TestResult | null>(null)

  useEffect(() => {
    if (!local) { onStatus({ state: 'Not set up' }); return }
    const controller = new AbortController()
    requestJson<Saved>(endpoint, { signal: controller.signal }).then(value => {
      if (controller.signal.aborted) return
      setSaved(value)
      setRows(rowsFrom(value.config?.queries))
      setLoadError('')
    }).catch(() => { if (!controller.signal.aborted) setLoadError('Server metrics settings could not be loaded.') })
    return () => controller.abort()
  }, [endpoint, local, onStatus])

  useEffect(() => {
    if (!local) return
    onStatus(saved?.connected ? { state: 'Connected', account: saved.label } : loadError ? { state: 'Needs attention' } : { state: 'Not set up' })
  }, [saved, loadError, local, onStatus])

  if (!local) {
    return <section className="card" aria-labelledby="serverMetricsTitle">
      <h3 id="serverMetricsTitle">Server metrics</h3>
      <p>Monitoring keys need a secret store, which hosted PerfAgent does not have yet. Server metrics work when PerfAgent runs on your own machine.</p>
    </section>
  }

  function body(form: HTMLFormElement) {
    const data = new FormData(form)
    const queries: Record<string, string> = {}
    for (const row of rows) {
      const name = row.metric === OWN ? String(data.get(`name-${row.id}`) || '').trim() : row.metric
      const query = String(data.get(`query-${row.id}`) || '').trim()
      if (name && query) queries[name] = query
    }
    const token = String(data.get('token') || '')
    return JSON.stringify({ vendor: 'prometheus', config: { url: data.get('url'), queries }, keys: token ? { token } : {} })
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const form = event.currentTarget
    const save = ((event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null)?.value === 'save'
    setBusy(true)
    setMessage({ text: save ? 'Saving…' : 'Asking Prometheus for the last 15 minutes…', failed: false })
    try {
      if (save) {
        const value = await requestJson<Saved>(endpoint, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: body(form) })
        setSaved(value)
        setEditing(false)
        setResult(null)
        setMessage({ text: 'Saved. The next test of this project will compare its response times with these metrics.', failed: false })
        notify({ kind: 'success', text: 'Server metrics connected' })
      } else {
        const value = await requestJson<TestResult>(endpoint + '/test', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: body(form) })
        setResult(value)
        setMessage(value.ok
          ? { text: 'Prometheus answered. Check each metric below, then save.', failed: false }
          : { text: value.errors[0] || 'Prometheus answered, but no metric had points in the last 15 minutes.', failed: true })
      }
    } catch (error) {
      setMessage({ text: (error as Error).message, failed: true })
    } finally { setBusy(false) }
  }

  async function disconnect() {
    if (busy || !window.confirm('Disconnect server metrics from this project? Saved reports keep their server metrics.')) return
    setBusy(true)
    try {
      setSaved(await requestJson<Saved>(endpoint, { method: 'DELETE' }))
      setRows(rowsFrom(undefined))
      setResult(null)
      setMessage({ text: 'Server metrics disconnected.', failed: false })
    } catch (error) { setMessage({ text: (error as Error).message, failed: true }) }
    finally { setBusy(false) }
  }

  const showForm = !saved?.connected || editing
  const tokenSaved = saved?.saved_keys?.includes('token')
  return <section className="card server-metrics" aria-labelledby="serverMetricsTitle">
    <h3 id="serverMetricsTitle">Server metrics</h3>
    <p className="hint">Each test of this project is compared with the server's own numbers, so the report can say whether the server was the bottleneck.</p>
    {saved?.connected && <div className="btnrow">
      <strong className="connected-repository">Connected · {saved.label} · {saved.config?.url}</strong>
      <button className="btn ghost sm" type="button" disabled={busy} onClick={() => setEditing(!editing)}>{editing ? 'Cancel changes' : 'Change settings'}</button>
      <button className="btn ghost sm" type="button" disabled={busy} onClick={() => void disconnect()}>Disconnect</button>
    </div>}
    {loadError && <p className="note err" role="alert">{loadError}</p>}
    {showForm && <form className="integration-github-form" onSubmit={submit} onChange={() => setResult(null)}>
      <fieldset className="integration-github-fields" disabled={busy}>
        <div className="grid2">
          <div className="field"><label htmlFor="apmSource">Source</label>
            <select id="apmSource" name="vendor" defaultValue="prometheus"><option value="prometheus">Prometheus</option></select>
            <small className="hint">Datadog, New Relic, Dynatrace and Azure Monitor come next.</small></div>
          <div className="field"><label htmlFor="apmUrl">Prometheus address</label>
            <input id="apmUrl" name="url" type="url" required maxLength={2048} defaultValue={saved?.config?.url || ''} placeholder="https://prometheus.example.com" /></div>
        </div>
        <div className="field"><label htmlFor="apmToken">Bearer token (optional)</label>
          <input id="apmToken" name="token" type="password" maxLength={4096} autoComplete="off" aria-describedby="apmTokenHint"
            placeholder={tokenSaved ? 'Saved. Leave empty to keep it.' : ''} />
          <small id="apmTokenHint" className="hint">Use a read-only token. It is sealed on this machine and never shown again.</small></div>
        <fieldset className="server-metrics-queries">
          <legend>What to read</legend>
          <p className="hint">Name each query by what it measures. The report judges the six standard measures; your own names are shown but not judged.</p>
          {rows.map((row, index) => <div className="server-metrics-row" key={row.id}>
            <div className="field"><label htmlFor={`apmMetric-${row.id}`}>Measure {index + 1}</label>
              <select id={`apmMetric-${row.id}`} value={row.metric}
                onChange={event => setRows(rows.map(item => item.id === row.id ? { ...item, metric: event.target.value } : item))}>
                {STANDARD_METRICS.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
                <option value={OWN}>Your own name</option>
              </select></div>
            {row.metric === OWN && <div className="field"><label htmlFor={`apmName-${row.id}`}>Name</label>
              <input id={`apmName-${row.id}`} name={`name-${row.id}`} required maxLength={60} defaultValue={row.name} /></div>}
            <div className="field server-metrics-query"><label htmlFor={`apmQuery-${row.id}`}>PromQL</label>
              <input id={`apmQuery-${row.id}`} name={`query-${row.id}`} required maxLength={2000} defaultValue={row.query}
                placeholder={row.metric === 'cpu_pct' ? 'avg(rate(process_cpu_seconds_total[1m])) * 100' : ''} /></div>
            {rows.length > 1 && <button className="btn ghost sm" type="button" aria-label={`Remove measure ${index + 1}`}
              onClick={() => setRows(rows.filter(item => item.id !== row.id))}>Remove</button>}
          </div>)}
          {rows.length < 12 && <button className="btn ghost sm" type="button"
            onClick={() => setRows([...rows, { id: Math.max(...rows.map(item => item.id)) + 1, metric: OWN, name: '', query: '' }])}>Add a measure</button>}
        </fieldset>
        <div className="btnrow">
          <button className="btn ghost sm" type="submit" value="test">Test connection</button>
          <button className="btn sm" type="submit" value="save">Save</button>
        </div>
      </fieldset>
    </form>}
    {message && <p className={`note ${message.failed ? 'err' : 'info'}`} role={message.failed ? 'alert' : 'status'}>{message.text}</p>}
    {result && result.metrics.length > 0 && <ul className="server-metrics-results" aria-label="Test results">
      {result.metrics.map(metric => <li key={metric.key} data-state={metric.error || !metric.points ? 'missing' : 'ok'}>
        <strong>{metric.name}</strong> <span>{reading(metric)}</span>
      </li>)}
    </ul>}
  </section>
}
