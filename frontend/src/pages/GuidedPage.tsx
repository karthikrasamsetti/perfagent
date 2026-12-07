import { useEffect, useMemo, useRef, useState } from 'react'
import { ApiError, requestJson } from '../api/client'
import { BrandMark } from '../components/BrandMark'
import './guided.css'

/* ------------------------------------------------------------------ types */
type SiteKind = 'test' | 'staging' | 'production'
type Question = 'peak' | 'breaking_point' | 'smoke'
interface Endpoint { method: string; path: string; example_body?: unknown }
interface ExploreRecord {
  method: string; path: string; url: string; status: number | null; ms?: number; outcome?: string
  request: { headers: Record<string, string>; query: Record<string, string>; body: unknown }
  response?: { content_type: string; body: string }
}
interface Step { name: string; method: string; path: string; once_per_user?: boolean; [key: string]: unknown }
interface Exploration {
  requests_sent: number; worked: number; records: ExploreRecord[]
  failed: { method: string; path: string; reason: string }[]
  not_tried: { method: string; path: string; reason: string }[]
  journey: { name: string; steps: Step[] } | null
}
interface Transaction { key: string; name: string; description: string; share: number | null; evidence: string }
interface Analysis {
  mix_source: 'traffic' | 'answers' | 'assumed'
  transactions: Transaction[]; journeys: { name: string; weight: number; steps: Step[] }[]
  busiest_minute: { requests_per_second: number } | null
  recommendation: { summary: string; peak_requests_per_second?: number; peak_journeys_per_second?: number | null }
}
interface DataFile { data_file_id: string; filename: string; fields: string[]; row_count: number }
interface Connection {
  url: string; site: SiteKind; writes: boolean; user: string; password: string
  docs: File | null; accounts: File | null; traffic: File | null
}
interface Proposal {
  origin: string; endpoints: Endpoint[]; exploration: Exploration; analysis: Analysis | null
  dataFile: DataFile | null; projectId: string
}
interface RunState { runId: string; projectId: string; testName: string; plannedSeconds: number }

const json = (body: unknown): RequestInit => ({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
/** Plain words for the planner's technical messages, which are written for testers. */
function plainProblem(message: string): string {
  if (/\$\{(token|access_token|jwt)\}.*no source/i.test(message))
    return 'Some of these customer journeys need a signed-in account. Add a test sign-in on the first step, or choose a question that only reads public pages.'
  if (/\$\{[^}]+\}.*no source/i.test(message))
    return 'One of the requests needs a value PerfAgent could not find on your site. Open “Every request PerfAgent sent” to see which, or add a test sign-in on the first step.'
  if (/Peak users must be at least the number of journeys/i.test(message))
    return 'This needs at least one person per customer journey. Increase the number of people, or choose fewer journeys.'
  return message.replace(/^Value error,\s*/i, '').replace(/^Check the guided inputs\.\s*/i, '')
}
const problem = (error: unknown, fallback: string) => plainProblem(error instanceof ApiError ? error.message : error instanceof Error ? error.message : fallback)
const number = new Intl.NumberFormat(undefined, { maximumFractionDigits: 1 })

/* ------------------------------------------------------------------ helpers */
function firstRow(text: string): Record<string, string> {
  const [head = '', first = ''] = text.replace(/^\uFEFF/, '').split(/\r?\n/).filter(line => line.trim())
  const cells = (line: string) => line.split(',').map(cell => cell.trim().replace(/^"|"$/g, ''))
  const names = cells(head), values = cells(first)
  return Object.fromEntries(names.map((name, index) => [name, values[index] ?? '']))
}

async function findOrCreateProject(origin: string): Promise<string> {
  // Guided tests get their own project per site, so they never land in a tester's project
  // that happens to use the same address.
  type Listed = { project_id: string; name?: string; target_url?: string }
  const listed = await requestJson<{ projects?: Listed[] } | Listed[]>('/api/projects')
  const projects = Array.isArray(listed) ? listed : listed.projects || []
  const name = 'Guided · ' + new URL(origin).host
  const existing = projects.find(project => project.name === name && (project.target_url || '').replace(/\/$/, '') === origin)
  if (existing) return existing.project_id
  const created = await requestJson<{ project_id: string }>('/api/projects', json({ name, target_url: origin }))
  return created.project_id
}

/* ------------------------------------------------------------------ step 1 */
function ConnectStep({ initial, onDone }: { initial: Connection; onDone: (connection: Connection, proposal: Proposal) => void }) {
  const [form, setForm] = useState<Connection>(initial)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const set = <K extends keyof Connection>(key: K, value: Connection[K]) => setForm(current => ({ ...current, [key]: value }))
  const writes = form.writes && form.site !== 'production'

  const start = async () => {
    setError('')
    let url: URL
    try { url = new URL(form.url.trim()) } catch { setError('Enter the full address of the site, starting with https://'); return }
    if (!['http:', 'https:'].includes(url.protocol)) { setError('Enter an address starting with https:// or http://'); return }
    try {
      let endpoints: Endpoint[] = [{ method: 'GET', path: url.pathname || '/' }]
      let origin = url.origin
      if (form.docs) {
        setBusy('Reading your API description…')
        const upload = new FormData(); upload.append('file', form.docs)
        const imported = await requestJson<{ endpoints: Endpoint[]; base_url?: string }>('/api/import-endpoints', { method: 'POST', body: upload })
        if (!imported.endpoints.length) throw new Error('The API description has no requests in it.')
        endpoints = imported.endpoints.map(e => ({ method: e.method, path: e.path, example_body: e.example_body ?? null }))
        if (url.pathname.length > 1 && !imported.base_url) origin = url.origin + url.pathname.replace(/\/$/, '')
      }
      let account: Record<string, string> = {}
      let accountColumns: string[] = []
      let dataFile: DataFile | null = null
      if (form.accounts) {
        setBusy('Checking your test accounts…')
        const upload = new FormData(); upload.append('file', form.accounts)
        dataFile = await requestJson<DataFile>('/api/data', { method: 'POST', body: upload })
        account = firstRow(await form.accounts.text())
        accountColumns = dataFile.fields
      } else if (form.user.trim()) {
        for (const key of ['email', 'username', 'login', 'user']) account[key] = form.user.trim()
        if (form.password) account.password = form.password
      }
      setBusy('Setting up the project…')
      const projectId = await findOrCreateProject(origin)
      setBusy('Trying each request once and reading the replies…')
      const exploration = await requestJson<Exploration>('/api/explore', json({
        target_base_url: origin, endpoints, account, account_columns: accountColumns, site_kind: form.site, allow_writes: writes,
      }))
      let analysis: Analysis | null = null
      if (exploration.journey) {
        setBusy(form.traffic ? 'Reading your traffic to find what customers do…' : 'Working out the main transactions…')
        analysis = await requestJson<Analysis>('/api/transactions', json({
          endpoints, journey: exploration.journey, traffic_filename: form.traffic?.name || '', traffic: form.traffic ? await form.traffic.text() : '',
        }))
      }
      onDone({ ...form, writes }, { origin, endpoints, exploration, analysis, dataFile, projectId })
    } catch (failure) {
      setError(problem(failure, 'PerfAgent could not reach the site. Check the address and try again.'))
    } finally { setBusy('') }
  }

  return (
    <section className="guided-card" aria-labelledby="guidedConnectTitle">
      <h2 id="guidedConnectTitle">Connect your site</h2>
      <p className="guided-lead">Tell PerfAgent where your site is. It tries each request once, works out how your site is used, and proposes a test. Nothing heavy runs until you approve.</p>
      <label className="guided-field"><span>Site address</span>
        <input id="guidedUrl" type="url" inputMode="url" placeholder="https://staging.example.com" value={form.url} onChange={event => set('url', event.target.value)} /></label>
      <fieldset className="guided-field guided-site">
        <legend>What kind of site is it?</legend>
        {([['test', 'Test', 'A test copy of your site'], ['staging', 'Staging', 'A pre-release copy'], ['production', 'Production', 'Your live site: reads only']] as [SiteKind, string, string][]).map(([value, label, help]) => (
          <label key={value} className={form.site === value ? 'is-selected' : ''}>
            <input type="radio" name="guidedSite" value={value} checked={form.site === value} onChange={() => set('site', value)} />
            <span><strong>{label}</strong><small>{help}</small></span></label>))}
      </fieldset>
      <label className="guided-check">
        <input type="checkbox" id="guidedWrites" checked={writes} disabled={form.site === 'production'} onChange={event => set('writes', event.target.checked)} />
        <span>PerfAgent may create or change data, such as placing test orders
          <small>{form.site === 'production' ? 'Never on a production site.' : 'Needed to test buying or signing up. Deletes and resets are never sent.'}</small></span>
      </label>
      <div className="guided-columns">
        <label className="guided-field"><span>API description <em>optional</em></span>
          <input id="guidedDocs" type="file" accept=".json,.yaml,.yml,.har" onChange={event => set('docs', event.target.files?.[0] || null)} />
          <small>OpenAPI, Postman or a HAR recording. Without it, PerfAgent tests the address itself.</small></label>
        <label className="guided-field"><span>Real traffic <em>optional</em></span>
          <input id="guidedTraffic" type="file" accept=".log,.txt,.jsonl,.ndjson,.csv,.har" onChange={event => set('traffic', event.target.files?.[0] || null)} />
          <small>An access log or traffic CSV, so the test matches what customers really do. Only method, route, status and time are read.</small></label>
      </div>
      <div className="guided-account">
        <h3>Test sign-in <em>optional</em></h3>
        <div className="guided-columns">
          <label className="guided-field"><span>Email or username</span>
            <input id="guidedUser" autoComplete="off" value={form.user} disabled={!!form.accounts} onChange={event => set('user', event.target.value)} /></label>
          <label className="guided-field"><span>Password</span>
            <input id="guidedPassword" type="password" autoComplete="new-password" value={form.password} disabled={!!form.accounts} onChange={event => set('password', event.target.value)} /></label>
        </div>
        <label className="guided-field"><span>Or many test accounts</span>
          <input id="guidedAccounts" type="file" accept=".csv" onChange={event => set('accounts', event.target.files?.[0] || null)} />
          <small>A CSV with a header such as <code>email,password</code>. Each simulated customer then signs in as a different person.</small></label>
      </div>
      {error && <p className="guided-error" role="alert">{error}</p>}
      <div className="guided-actions">
        <button type="button" className="btn guided-primary" id="guidedExplore" disabled={!!busy} onClick={() => void start()}>
          {busy ? 'Working…' : 'Explore my site'}</button>
        {busy && <p className="guided-progress" role="status"><span className="guided-spinner" aria-hidden="true" />{busy}</p>}
      </div>
    </section>
  )
}

/* ------------------------------------------------------------------ step 2 */
const QUESTIONS: [Question, string, string][] = [
  ['peak', 'Can my site handle my busiest time?', 'Runs the real mix at your busiest rate and checks every requirement.'],
  ['breaking_point', 'Where does it start to slow down?', 'Raises the load in steps and reports the highest step that still met your requirements.'],
  ['smoke', 'Does everything work under a little load?', 'A short, gentle run with two people. A safe first step.'],
]

function ProposalStep({ connection, proposal, onBack, onStarted }: {
  connection: Connection; proposal: Proposal; onBack: () => void; onStarted: (run: RunState) => void
}) {
  const { exploration, analysis } = proposal
  const journeys = useMemo(() => (analysis?.journeys || []).filter(j => j.weight > 0), [analysis])
  const peak = analysis?.busiest_minute ? analysis.recommendation.peak_journeys_per_second ?? undefined : undefined
  const [question, setQuestion] = useState<Question>(exploration.journey ? 'peak' : 'smoke')
  const [people, setPeople] = useState('50')
  const [minutes, setMinutes] = useState('5')
  const [p95, setP95] = useState('800')
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [openRecord, setOpenRecord] = useState<number | null>(null)
  const rate = peak ? Math.max(journeys.length || 1, Math.ceil(peak)) : null
  const transactions = (analysis?.transactions || []).filter(t => t.share !== null && t.share > 0)

  const approve = async () => {
    setError('')
    const users = Math.round(Number(people)), duration = Math.round(Number(minutes) * 60), limit = Math.round(Number(p95))
    if (!(users >= 1 && users <= 5000)) { setError('Enter between 1 and 5,000 people.'); return }
    if (!(duration >= 30 && duration <= 3600)) { setError('Choose between half a minute and an hour.'); return }
    if (!(limit >= 50)) { setError('Enter a response time of at least 50 ms.'); return }
    const testName = `${new URL(proposal.origin).host} · ${QUESTIONS.find(([key]) => key === question)![1].replace(/\?$/, '')} · ${new Date().toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })}`
    const body: Record<string, unknown> = {
      project_id: proposal.projectId, test_name: testName.slice(0, 120), target_base_url: proposal.origin,
      goal: QUESTIONS.find(([key]) => key === question)![1], test_intent: question,
      success_criteria: [`p95 response time under ${limit} ms`, 'Error rate below 1%'],
      thresholds: [{ metric: 'p95_ms', op: '<', value: limit }, { metric: 'error_rate', op: '<', value: 0.01 }],
      endpoints: proposal.endpoints.map(e => ({ method: e.method, path: e.path, ...(e.example_body != null ? { example_body: e.example_body } : {}) })),
    }
    if (journeys.length) body.explored_journeys = journeys
    else if (exploration.journey) body.explored_journey = exploration.journey
    let planned = duration
    if (question === 'smoke') {
      Object.assign(body, { max_users: Math.max(2, journeys.length), duration_seconds: 60 }); planned = 60   // at least one user per journey
    } else if (question === 'peak' && rate && journeys.length) {
      // Journeys started per second: what traffic logs measure, and fair to multi-step journeys.
      Object.assign(body, { max_users: Math.max(users, rate * 20), duration_seconds: duration, target_iteration_rate: rate })
    } else if (question === 'peak') {
      Object.assign(body, { max_users: users, duration_seconds: duration })
    } else {
      const step = Math.max(30, Math.round(duration / 6))
      const levels = [0.25, 0.5, 1].map(f => Math.max(1, Math.round(users * f)))
      const stages = levels.flatMap(level => [{ duration_seconds: step, target_users: level }, { duration_seconds: step, target_users: level }])
      planned = stages.reduce((sum, s) => sum + s.duration_seconds, 0)
      Object.assign(body, { max_users: users, duration_seconds: planned, stages })
    }
    try {
      setBusy('Writing the test plan…')
      const plan = await requestJson<{ plan_id: string; load_model: Record<string, unknown> }>('/api/plan', json(body))
      const model = { ...plan.load_model } as Record<string, unknown>
      if (proposal.dataFile) model.data_file = { data_file_id: proposal.dataFile.data_file_id, filename: proposal.dataFile.filename,
        fields: proposal.dataFile.fields, row_count: proposal.dataFile.row_count, row_mode: 'random' }
      setBusy('Preparing the test script…')
      const script = await requestJson<{ script_id: string }>(`/api/plan/${plan.plan_id}/generate`, json({ tool: 'k6', load_model: model }))
      setBusy('Starting the test…')
      const run = await requestJson<{ run_id: string }>(`/api/scripts/${script.script_id}/run`, json({ release_label: 'guided' }))
      onStarted({ runId: run.run_id, projectId: proposal.projectId, testName, plannedSeconds: planned })
    } catch (failure) {
      setError(problem(failure, 'The test could not be started.'))
    } finally { setBusy('') }
  }

  return (
    <section className="guided-card" aria-labelledby="guidedProposalTitle">
      <h2 id="guidedProposalTitle">Here is what PerfAgent found</h2>
      <dl className="guided-facts">
        <div><dt>Requests tried</dt><dd>{exploration.requests_sent}</dd></div>
        <div className="is-good"><dt>Worked</dt><dd>{exploration.worked}</dd></div>
        <div className={exploration.failed.length ? 'is-warn' : ''}><dt>Did not work</dt><dd>{exploration.failed.length}</dd></div>
        <div><dt>Left alone</dt><dd>{exploration.not_tried.length}</dd></div>
      </dl>
      {transactions.length > 0 && <div className="guided-mix">
        <h3>What your customers do {analysis?.mix_source !== 'traffic' && <span className="guided-tag is-warn">{analysis?.mix_source === 'assumed' ? 'Assumed mix' : 'From your numbers'}</span>}
          {analysis?.mix_source === 'traffic' && <span className="guided-tag is-good">From your traffic</span>}</h3>
        <ul>{transactions.map(t => (
          <li key={t.key}><span className="guided-mix-name"><strong>{t.name}</strong><small>{t.evidence}</small></span>
            <span className="guided-mix-bar"><span style={{ inlineSize: `${Math.round((t.share || 0) * 100)}%` }} /></span>
            <b>{Math.round((t.share || 0) * 100)}%</b></li>))}</ul>
        {analysis?.mix_source === 'assumed' && <p className="guided-note">No traffic was given, so this mix is a common starting point. Add an access log on the first screen to use your real one.</p>}
      </div>}
      {(exploration.failed.length > 0 || exploration.not_tried.length > 0) && <details className="guided-issues">
        <summary>{exploration.failed.length} did not work, {exploration.not_tried.length} left alone. See why</summary>
        <ul>{[...exploration.failed.map(item => ({ ...item, kind: 'Did not work' })), ...exploration.not_tried.map(item => ({ ...item, kind: 'Left alone' }))].map(item => (
          <li key={item.kind + item.method + item.path}><code>{item.method} {item.path}</code><span>{item.kind}: {item.reason}</span></li>))}</ul>
      </details>}
      <details className="guided-issues">
        <summary>Every request PerfAgent sent ({exploration.records.length})</summary>
        <ol className="guided-records">{exploration.records.map((record, index) => (
          <li key={index}>
            <button type="button" aria-expanded={openRecord === index} onClick={() => setOpenRecord(openRecord === index ? null : index)}>
              <span className={`guided-status is-${record.status === null ? 'bad' : record.status < 300 ? 'good' : record.status < 500 ? 'warn' : 'bad'}`}>{record.status ?? '—'}</span>
              <code>{record.method} {record.url}</code><span>{record.outcome}</span></button>
            {openRecord === index && <div className="guided-record-detail">
              <pre aria-label="Sent">{JSON.stringify({ headers: record.request.headers, body: record.request.body }, null, 2)}</pre>
              <pre aria-label="Reply">{record.response?.body || 'No reply'}</pre></div>}
          </li>))}</ol>
      </details>
      {!exploration.journey ? <p className="guided-error" role="alert">No request worked, so there is nothing to test yet. Open the list above to see what the site replied, then go back and check the address, sign-in or permission.</p> : <>
        <fieldset className="guided-field guided-questions">
          <legend><h3>What do you want to know?</h3></legend>
          {QUESTIONS.map(([key, label, help]) => (
            <label key={key} className={question === key ? 'is-selected' : ''}>
              <input type="radio" name="guidedQuestion" value={key} checked={question === key} onChange={() => setQuestion(key)} />
              <span><strong>{label}</strong><small>{help}</small></span></label>))}
        </fieldset>
        {question !== 'smoke' && <div className="guided-columns guided-size">
          {question === 'peak' && rate && journeys.length ? <p className="guided-note">Your busiest minute had {number.format(peak!)} customer journeys starting each second. The test starts <strong>{rate} per second</strong>{rate > (peak || 0) ? ', rounded up so each transaction starts at least once a second' : ''}.</p>
            : <label className="guided-field"><span>{question === 'peak' ? 'People using the site at once at your busiest' : 'Most people to simulate'}</span>
              <input id="guidedPeople" type="number" min={1} max={5000} value={people} onChange={event => setPeople(event.target.value)} /></label>}
          <label className="guided-field"><span>How long, in minutes</span>
            <input id="guidedMinutes" type="number" min={0.5} max={60} step={0.5} value={minutes} onChange={event => setMinutes(event.target.value)} /></label>
        </div>}
        <div className="guided-requirements">
          <h3>What counts as good</h3>
          <label className="guided-inline">95% of responses within
            <input id="guidedP95" type="number" min={50} step={50} value={p95} onChange={event => setP95(event.target.value)} /> ms</label>
          <p>and fewer than 1% of requests fail.</p>
        </div>
      </>}
      {error && <p className="guided-error" role="alert">{error}</p>}
      <div className="guided-actions">
        <button type="button" className="btn ghost" onClick={onBack} disabled={!!busy}>Back</button>
        {exploration.journey && <button type="button" className="btn guided-primary" id="guidedApprove" disabled={!!busy} onClick={() => void approve()}>
          {busy ? 'Starting…' : 'Approve and run the test'}</button>}
        {busy && <p className="guided-progress" role="status"><span className="guided-spinner" aria-hidden="true" />{busy}</p>}
      </div>
      <p className="guided-small">Testing {proposal.origin} ({connection.site} site{connection.writes ? ', may create test data' : ', reads only'}).</p>
    </section>
  )
}

/* ------------------------------------------------------------------ step 3 */
interface LiveRun { status: string; message?: string; elapsed_s: number; snapshot?: { requests?: number; rps?: number; error_rate?: number; latency?: { p95_ms?: number } } }
interface Report {
  verdict?: { overall_passed?: boolean }
  snapshot?: { requests?: number; error_rate?: number; latency?: { p95_ms?: number }; per_endpoint?: { name: string; requests: number; failed: number; p95_ms?: number }[] }
  evidence?: {
    stakeholder_summary?: { headline: string; tone: string; reasons: string[] }
    capacity?: { answer?: string } | null
    next_experiment?: { title?: string; summary?: string; why?: string } | null
  }
}
const RUNNING = new Set(['starting', 'queued', 'pending', 'running', 'stopping'])
// "p95" in plain words for the answer screen.
const plain = (text: string) => text
  .replace(/\bAll 2 requirements\b/g, 'Both requirements')
  .replace(/\bsampled p95 (\d[\d.,]*) ms/g, '95% of responses took $1 ms or less')
  .replace(/\bp95 response time\b/gi, '95% of responses').replace(/\bp95\b/g, '95% of responses')
  .replace(/\biterations\/s\b/g, 'journeys per second').replace(/ \(stage \d+\)/g, '')

function AnswerStep({ run, onAgain }: { run: RunState; onAgain: () => void }) {
  const [live, setLive] = useState<LiveRun | null>(null)
  const [report, setReport] = useState<Report | null>(null)
  const [error, setError] = useState('')
  const stopped = useRef(false)
  useEffect(() => {
    stopped.current = false
    const tick = async () => {
      if (stopped.current) return
      try {
        const status = await requestJson<LiveRun>(`/api/runs/${run.runId}`)
        setLive(status)
        if (RUNNING.has(status.status)) { setTimeout(() => void tick(), 1000); return }
        setReport(await requestJson<Report>(`/api/runs/${run.runId}/report`))
      } catch (failure) {
        setError(problem(failure, 'The test result could not be read.'))
      }
    }
    void tick()
    return () => { stopped.current = true }
  }, [run.runId])

  const progress = live ? Math.min(100, Math.round((live.elapsed_s / Math.max(1, run.plannedSeconds)) * 100)) : 0
  const summary = report?.evidence?.stakeholder_summary
  const endpoints = (report?.snapshot?.per_endpoint || []).slice().sort((a, b) => (b.p95_ms || 0) - (a.p95_ms || 0))
  return (
    <section className="guided-card" aria-labelledby="guidedAnswerTitle">
      <h2 id="guidedAnswerTitle">{report ? 'Your answer' : 'Your test is running'}</h2>
      {!report && !error && <>
        <div className="guided-meter" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={progress} aria-label="Test progress">
          <span style={{ inlineSize: `${progress}%` }} /></div>
        <dl className="guided-facts">
          <div><dt>Elapsed</dt><dd>{live ? `${Math.round(live.elapsed_s)} s` : '—'}</dd></div>
          <div><dt>Requests per second</dt><dd>{live?.snapshot?.rps !== undefined ? number.format(live.snapshot.rps) : '—'}</dd></div>
          <div><dt>Failing</dt><dd>{live?.snapshot?.error_rate !== undefined ? `${number.format(live.snapshot.error_rate * 100)}%` : '—'}</dd></div>
          <div><dt>95% within</dt><dd>{live?.snapshot?.latency?.p95_ms !== undefined ? `${Math.round(live.snapshot.latency.p95_ms)} ms` : '—'}</dd></div>
        </dl>
        <p className="guided-progress" role="status"><span className="guided-spinner" aria-hidden="true" />{live?.message || 'Sending traffic to your site…'}</p>
      </>}
      {report && <div className={`guided-verdict is-${summary?.tone || (report.verdict?.overall_passed ? 'pass' : 'fail')}`} id="guidedVerdict">
        <p className="guided-headline">{(summary?.headline && plain(summary.headline)) || (report.verdict?.overall_passed ? 'Your site met every requirement.' : 'Your site did not meet every requirement.')}</p>
        {summary?.reasons?.length ? <ul>{summary.reasons.map(reason => <li key={reason}>{plain(reason)}</li>)}</ul> : null}
        {report.evidence?.capacity?.answer && <p className="guided-capacity"><strong>Under load:</strong> {plain(report.evidence.capacity.answer)}</p>}
      </div>}
      {report && endpoints.length > 0 && <table className="guided-table">
        <caption>How each request did</caption>
        <thead><tr><th scope="col">Request</th><th scope="col">Sent</th><th scope="col">Failed</th><th scope="col">95% within</th></tr></thead>
        <tbody>{endpoints.map(e => <tr key={e.name}><th scope="row">{e.name}</th><td>{e.requests.toLocaleString()}</td>
          <td className={e.failed ? 'is-bad' : ''}>{e.failed.toLocaleString()}</td><td>{e.p95_ms !== undefined ? `${Math.round(e.p95_ms)} ms` : '—'}</td></tr>)}</tbody>
      </table>}
      {report?.evidence?.next_experiment?.title && <div className="guided-next"><h3>What to test next</h3>
        <p><strong>{plain(report.evidence.next_experiment.title)}</strong> {plain(report.evidence.next_experiment.why || report.evidence.next_experiment.summary || '')}</p></div>}
      {error && <p className="guided-error" role="alert">{error}</p>}
      <div className="guided-actions">
        {report && <a className="btn guided-primary" id="guidedFullReport" href={`/projects/${encodeURIComponent(run.projectId)}/runs/${encodeURIComponent(run.runId)}`}>Open the full report</a>}
        {report && <a className="btn ghost" id="guidedSummary" href={`/api/runs/${encodeURIComponent(run.runId)}/summary`} target="_blank" rel="noopener">One-page summary to share</a>}
        <button type="button" className="btn ghost" onClick={onAgain}>Test again</button>
      </div>
      <p className="guided-small">Saved as “{run.testName}” in the workspace, where a tester can change and rerun it.</p>
    </section>
  )
}

/* ------------------------------------------------------------------ page */
const EMPTY: Connection = { url: '', site: 'test', writes: false, user: '', password: '', docs: null, accounts: null, traffic: null }
const STEPS = ['Connect your site', 'Review what PerfAgent found', 'Read the answer']

export function GuidedPage() {
  const [step, setStep] = useState(0)
  const [connection, setConnection] = useState<Connection>(EMPTY)
  const [proposal, setProposal] = useState<Proposal | null>(null)
  const [run, setRun] = useState<RunState | null>(null)
  const heading = useRef<HTMLDivElement>(null)
  useEffect(() => { document.title = `${STEPS[step]} · PerfAgent`; heading.current?.focus() }, [step])
  return (
    <div className="guided-page">
      <header className="guided-top">
        <a className="guided-brand" href="/workspace"><BrandMark /> PerfAgent</a>
        <a className="guided-expert" href="/workspace">Open the full workspace</a>
      </header>
      <main className="guided-main">
        <div className="guided-intro" ref={heading} tabIndex={-1}>
          <h1>Test your site’s performance</h1>
          <p>Three steps. PerfAgent does the technical work and explains the result in plain words.</p>
        </div>
        <ol className="guided-steps" aria-label="Progress">
          {STEPS.map((label, index) => <li key={label} className={index === step ? 'is-current' : index < step ? 'is-done' : ''} aria-current={index === step ? 'step' : undefined}>
            <span aria-hidden="true">{index < step ? '✓' : index + 1}</span>{label}</li>)}
        </ol>
        {step === 0 && <ConnectStep initial={connection} onDone={(form, found) => { setConnection(form); setProposal(found); setStep(1) }} />}
        {step === 1 && proposal && <ProposalStep connection={connection} proposal={proposal} onBack={() => setStep(0)} onStarted={started => { setRun(started); setStep(2) }} />}
        {step === 2 && run && <AnswerStep run={run} onAgain={() => { setRun(null); setStep(1) }} />}
      </main>
    </div>
  )
}
