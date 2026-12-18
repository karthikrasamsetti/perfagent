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
  config?: Record<string, string | number | Record<string, string> | undefined> & { queries?: Record<string, string> }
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

type KeyField = { name: string; label: string; required: boolean }
type ConfigField = {
  name: string; label: string; kind: 'url' | 'text' | 'select'
  options?: [string, string][]; placeholder?: string; hint?: string; inputMode?: 'numeric'
}
type VendorForm = {
  label: string; queryLabel: string; fields: ConfigField[]; keys: KeyField[]; keyHint: string
  unitHint?: string; examples: Record<string, string>
}

/* Datadog sites as shown in the Datadog address bar, with Datadog's region names. */
export const DATADOG_SITES: [string, string][] = [
  ['datadoghq.com', 'US1 (datadoghq.com)'],
  ['us3.datadoghq.com', 'US3 (us3.datadoghq.com)'],
  ['us5.datadoghq.com', 'US5 (us5.datadoghq.com)'],
  ['datadoghq.eu', 'EU1 (datadoghq.eu)'],
  ['ap1.datadoghq.com', 'AP1 (ap1.datadoghq.com)'],
  ['ap2.datadoghq.com', 'AP2 (ap2.datadoghq.com)'],
  ['ddog-gov.com', 'US1-FED (ddog-gov.com)'],
]
const SECONDS_TO_MS = 'Durations come in seconds and are turned into milliseconds, unless the query multiplies (*).'
const GUID_PLACEHOLDER = '00000000-0000-0000-0000-000000000000'

/* What each source asks for. The examples are shown as placeholders, never sent. */
export const VENDOR_FORMS: Record<string, VendorForm> = {
  prometheus: {
    label: 'Prometheus',
    queryLabel: 'PromQL',
    fields: [{ name: 'url', label: 'Prometheus address', kind: 'url', placeholder: 'https://prometheus.example.com' }],
    keys: [{ name: 'token', label: 'Bearer token (optional)', required: false }],
    keyHint: 'Use a read-only token. It is sealed on this machine and never shown again.',
    examples: {
      latency_p95_ms: 'histogram_quantile(0.95, sum(rate(http_server_duration_seconds_bucket[1m])) by (le)) * 1000',
      cpu_pct: 'avg(rate(process_cpu_seconds_total[1m])) * 100',
    },
  },
  datadog: {
    label: 'Datadog',
    queryLabel: 'Datadog query',
    fields: [{ name: 'site', label: 'Datadog site', kind: 'select', options: DATADOG_SITES, hint: 'The address you sign in to Datadog at.' }],
    keys: [{ name: 'api_key', label: 'API key', required: true }, { name: 'app_key', label: 'Application key', required: true }],
    keyHint: 'Use an application key scoped to timeseries_query. Keys are sealed on this machine and never shown again.',
    unitHint: SECONDS_TO_MS,
    examples: {
      latency_p95_ms: 'p95:trace.http.request{service:shop,env:prod}',
      error_rate_pct: '100 * sum:trace.http.request.errors{service:shop}.as_count() / sum:trace.http.request.hits{service:shop}.as_count()',
      throughput_rpm: 'sum:trace.http.request.hits{service:shop}.as_rate() * 60',
      cpu_pct: 'avg:system.cpu.user{service:shop} + avg:system.cpu.system{service:shop}',
      memory_pct: '100 * avg:system.mem.used{service:shop} / avg:system.mem.total{service:shop}',
      db_time_ms: 'avg:trace.postgres.query{service:shop}',
    },
  },
  newrelic: {
    label: 'New Relic',
    queryLabel: 'NRQL',
    fields: [
      { name: 'region', label: 'Data region', kind: 'select', options: [['us', 'US (one.newrelic.com)'], ['eu', 'EU (one.eu.newrelic.com)']] },
      { name: 'account_id', label: 'Account ID', kind: 'text', inputMode: 'numeric', placeholder: '1234567', hint: 'Shown under your name in New Relic.' },
    ],
    keys: [{ name: 'user_key', label: 'User key', required: true }],
    keyHint: 'Use a user key (NRAK-…) of a user with read-only access. It is sealed on this machine and never shown again.',
    unitHint: 'Leave out SINCE, UNTIL, TIMESERIES and FACET: PerfAgent adds the time range itself. ' + SECONDS_TO_MS,
    examples: {
      latency_p95_ms: "SELECT percentile(duration, 95) FROM Transaction WHERE appName = 'shop'",
      error_rate_pct: "SELECT percentage(count(*), WHERE error IS true) FROM Transaction WHERE appName = 'shop'",
      throughput_rpm: "SELECT rate(count(*), 1 minute) FROM Transaction WHERE appName = 'shop'",
      cpu_pct: "SELECT average(cpuPercent) FROM SystemSample WHERE apmApplicationNames LIKE '%shop%'",
      memory_pct: "SELECT average(memoryUsedPercent) FROM SystemSample WHERE apmApplicationNames LIKE '%shop%'",
      db_time_ms: "SELECT average(databaseDuration) FROM Transaction WHERE appName = 'shop'",
    },
  },
  dynatrace: {
    label: 'Dynatrace',
    queryLabel: 'Metric selector',
    fields: [{ name: 'url', label: 'Environment address', kind: 'url', placeholder: 'https://abc12345.live.dynatrace.com' }],
    keys: [{ name: 'token', label: 'API token', required: true }],
    keyHint: 'Use an access token with only the metrics.read scope. It is sealed on this machine and never shown again.',
    unitHint: 'Built-in service times come in microseconds and are turned into milliseconds, unless the selector uses :toUnit(). Add :splitBy() so each selector gives one series.',
    examples: {
      latency_p95_ms: 'builtin:service.response.time:filter(eq("dt.entity.service","SERVICE-1234567890ABCDEF")):splitBy():percentile(95)',
      error_rate_pct: 'builtin:service.errors.total.rate:splitBy()',
      throughput_rpm: 'builtin:service.requestCount.total:splitBy():value',
      cpu_pct: 'builtin:host.cpu.usage:splitBy()',
      memory_pct: 'builtin:host.mem.usage:splitBy()',
      db_time_ms: 'builtin:service.dbChildCallTime:splitBy()',
    },
  },
  azure: {
    label: 'Azure Monitor',
    queryLabel: 'KQL',
    fields: [
      { name: 'tenant_id', label: 'Directory (tenant) ID', kind: 'text', placeholder: GUID_PLACEHOLDER },
      { name: 'client_id', label: 'Application (client) ID', kind: 'text', placeholder: GUID_PLACEHOLDER },
      { name: 'workspace_id', label: 'Log Analytics workspace ID', kind: 'text', placeholder: GUID_PLACEHOLDER,
        hint: 'The workspace behind your Application Insights resource.' },
    ],
    keys: [{ name: 'client_secret', label: 'Client secret', required: true }],
    keyHint: 'Give the app registration the Log Analytics Reader role on the workspace. The secret is sealed on this machine and never shown again.',
    unitHint: 'Each query returns a time column and one number per minute: summarize value = … by bin(TimeGenerated, 1m).',
    examples: {
      latency_p95_ms: 'AppRequests | summarize value = percentile(DurationMs, 95) by bin(TimeGenerated, 1m)',
      error_rate_pct: 'AppRequests | summarize value = 100.0 * countif(Success == false) / count() by bin(TimeGenerated, 1m)',
      throughput_rpm: 'AppRequests | summarize value = count() by bin(TimeGenerated, 1m)',
      cpu_pct: 'AppPerformanceCounters | where Name == "% Processor Time Normalized" | summarize value = avg(Value) by bin(TimeGenerated, 1m)',
      memory_pct: 'AppPerformanceCounters | where Name == "Available Bytes" | summarize value = avg(Value) by bin(TimeGenerated, 1m)',
      db_time_ms: 'AppDependencies | where DependencyType == "SQL" | summarize value = avg(DurationMs) by bin(TimeGenerated, 1m)',
    },
  },
}

const fieldId = (name: string) => 'apm' + name.split('_').map(part => part[0].toUpperCase() + part.slice(1)).join('')

/* Where the saved source points, for the connected line. */
function savedWhere(config: Saved['config']) {
  const value = config?.url || config?.site || (config?.account_id ? `account ${config.account_id}` : '') ||
    (config?.workspace_id ? `workspace ${config.workspace_id}` : '')
  return String(value || '')
}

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
  const [vendor, setVendor] = useState('prometheus')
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
      if (value.vendor && VENDOR_FORMS[value.vendor]) setVendor(value.vendor)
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

  const form = VENDOR_FORMS[vendor]
  const sameVendor = saved?.connected && saved.vendor === vendor

  function chooseVendor(next: string) {
    setVendor(next)
    setResult(null)
    setMessage(null)
    // Queries are in each vendor's own language, so a switch starts from that vendor's saved ones or none.
    setRows(rowsFrom(saved?.vendor === next ? saved.config?.queries : undefined))
  }

  function body(element: HTMLFormElement) {
    const data = new FormData(element)
    const queries: Record<string, string> = {}
    for (const row of rows) {
      const name = row.metric === OWN ? String(data.get(`name-${row.id}`) || '').trim() : row.metric
      const query = String(data.get(`query-${row.id}`) || '').trim()
      if (name && query) queries[name] = query
    }
    const keys: Record<string, string> = {}
    for (const field of form.keys) {
      const value = String(data.get(field.name) || '')
      if (value) keys[field.name] = value
    }
    const config: Record<string, unknown> = { queries }
    for (const field of form.fields) config[field.name] = String(data.get(field.name) || '').trim()
    return JSON.stringify({ vendor, config, keys })
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const element = event.currentTarget
    const save = ((event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null)?.value === 'save'
    setBusy(true)
    setMessage({ text: save ? 'Saving…' : `Asking ${form.label} for the last 15 minutes…`, failed: false })
    try {
      if (save) {
        const value = await requestJson<Saved>(endpoint, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: body(element) })
        setSaved(value)
        setEditing(false)
        setResult(null)
        setMessage({ text: 'Saved. The next test of this project will compare its response times with these metrics.', failed: false })
        notify({ kind: 'success', text: 'Server metrics connected' })
      } else {
        const value = await requestJson<TestResult>(endpoint + '/test', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: body(element) })
        setResult(value)
        setMessage(value.ok
          ? { text: `${form.label} answered. Check each metric below, then save.`, failed: false }
          : { text: value.errors[0] || `${form.label} answered, but no metric had points in the last 15 minutes.`, failed: true })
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
      setVendor('prometheus')
      setResult(null)
      setMessage({ text: 'Server metrics disconnected.', failed: false })
    } catch (error) { setMessage({ text: (error as Error).message, failed: true }) }
    finally { setBusy(false) }
  }

  const showForm = !saved?.connected || editing
  return <section className="card server-metrics" aria-labelledby="serverMetricsTitle">
    <h3 id="serverMetricsTitle">Server metrics</h3>
    <p className="hint">Each test of this project is compared with the server's own numbers, so the report can say whether the server was the bottleneck.</p>
    {saved?.connected && <div className="btnrow">
      <strong className="connected-repository">Connected · {saved.label} · {savedWhere(saved.config)}</strong>
      <button className="btn ghost sm" type="button" disabled={busy} onClick={() => setEditing(!editing)}>{editing ? 'Cancel changes' : 'Change settings'}</button>
      <button className="btn ghost sm" type="button" disabled={busy} onClick={() => void disconnect()}>Disconnect</button>
    </div>}
    {loadError && <p className="note err" role="alert">{loadError}</p>}
    {showForm && <form className="integration-github-form" onSubmit={submit} onChange={() => setResult(null)}>
      <fieldset className="integration-github-fields" disabled={busy}>
        <div className="grid2">
          <div className="field"><label htmlFor="apmSource">Source</label>
            <select id="apmSource" name="vendor" value={vendor} onChange={event => chooseVendor(event.target.value)}>
              {Object.entries(VENDOR_FORMS).map(([key, item]) => <option key={key} value={key}>{item.label}</option>)}
            </select>
          </div>
          {form.fields.map(field => {
            const id = fieldId(field.name)
            const value = sameVendor ? String(saved?.config?.[field.name] ?? '') : ''
            return <div className="field" key={vendor + field.name}><label htmlFor={id}>{field.label}</label>
              {field.kind === 'select'
                ? <select id={id} name={field.name} defaultValue={value || field.options?.[0][0]} aria-describedby={field.hint ? id + 'Hint' : undefined}>
                  {field.options?.map(([option, label]) => <option key={option} value={option}>{label}</option>)}
                </select>
                : <input id={id} name={field.name} type={field.kind === 'url' ? 'url' : 'text'} required maxLength={field.kind === 'url' ? 2048 : 253}
                  inputMode={field.inputMode} spellCheck={false} autoComplete="off" defaultValue={value} placeholder={field.placeholder}
                  aria-describedby={field.hint ? id + 'Hint' : undefined} />}
              {field.hint && <small id={id + 'Hint'} className="hint">{field.hint}</small>}</div>
          })}
        </div>
        <div className="grid2" key={vendor}>
          {form.keys.map(field => {
            const kept = sameVendor && saved?.saved_keys?.includes(field.name)
            return <div className="field" key={field.name}><label htmlFor={`apmKey-${field.name}`}>{field.label}</label>
              <input id={`apmKey-${field.name}`} name={field.name} type="password" maxLength={4096} autoComplete="off"
                required={field.required && !kept} aria-describedby="apmKeyHint" placeholder={kept ? 'Saved. Leave empty to keep it.' : ''} /></div>
          })}
        </div>
        <small id="apmKeyHint" className="hint">{form.keyHint}</small>
        <fieldset className="server-metrics-queries">
          <legend>What to read</legend>
          <p className="hint">Name each query by what it measures. The report judges the six standard measures; your own names are shown but not judged.{form.unitHint && ' ' + form.unitHint}</p>
          {rows.map((row, index) => <div className="server-metrics-row" key={vendor + row.id}>
            <div className="field"><label htmlFor={`apmMetric-${row.id}`}>Measure {index + 1}</label>
              <select id={`apmMetric-${row.id}`} value={row.metric}
                onChange={event => setRows(rows.map(item => item.id === row.id ? { ...item, metric: event.target.value } : item))}>
                {STANDARD_METRICS.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
                <option value={OWN}>Your own name</option>
              </select></div>
            {row.metric === OWN && <div className="field"><label htmlFor={`apmName-${row.id}`}>Name</label>
              <input id={`apmName-${row.id}`} name={`name-${row.id}`} required maxLength={60} defaultValue={row.name} /></div>}
            <div className="field server-metrics-query"><label htmlFor={`apmQuery-${row.id}`}>{form.queryLabel}</label>
              <input id={`apmQuery-${row.id}`} name={`query-${row.id}`} required maxLength={2000} defaultValue={row.query}
                placeholder={form.examples[row.metric] || ''} /></div>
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
