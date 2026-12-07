/* The new first page of a test (Describe redesign, P2): one box for whatever the tester has,
 * a short list of what PerfAgent found, and the test as five editable cards. Reading the
 * input sends nothing to the site. "Review test plan" drafts through the same plan API as
 * the older forms (controller.draftFromDescribe). Plan: docs/status/plan-describe-redesign.md */
import { useEffect, useMemo, useRef, useState, type DragEvent } from 'react'
import { requestJson } from '../../api/client'
import { currentTestName, draftFromDescribe } from '../../workspace/controller'
import { ExplorePanel } from './ExplorePanel'
import { bodyWithSources, parseBody, RequestPanel, withSuggested, type DataFile, type Step as PanelStep } from './RequestPanel'
import './describeStart.css'
import { machineHint, purposeFromWords, readNotes, thresholdsFrom } from './describeRules'
export { machineHint, purposeFromWords } from './describeRules'
import {
  intentTemplateText, TEST_INTENT_ORDER, TEST_INTENTS, type TestIntent,
} from '../../workspace/testIntents'

type Method = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'
type Step = PanelStep
const newStep = (method: Method, path: string, body = ''): Step => ({ method, path, body, sources: {}, checks: [], headers: [], why: {} })
type Found = { ok: boolean, text: string }
type Imported = { target: string, requests: { method: string, path: string, body?: unknown, body_redacted?: boolean }[], skipped: number }
type Notes = { rate?: number | string | null, question?: string }
type Card = 'question' | 'requests' | 'data' | 'traffic' | 'must'

const METHODS: Method[] = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE']
const FILE_KINDS = ['OpenAPI', 'Postman', 'HAR', 'JMeter', 'cURL']
/** Ready-made starting points: [label, site, purpose, requests]. */
const TEMPLATES: [string, string, TestIntent, [Method, string, string][]][] = [
  ['Login API', 'https://staging.example.com', 'release', [['POST', '/auth/login', '{\n  "email": "user001@example.test",\n  "password": "Practice-123"\n}'], ['GET', '/me', '']]],
  ['E-commerce checkout', 'https://staging.example.com', 'peak', [['POST', '/auth/login', '{\n  "email": "user001@example.test",\n  "password": "Practice-123"\n}'],
    ['GET', '/products', ''], ['POST', '/cart/items', '{\n  "product_id": 1,\n  "quantity": 1\n}'], ['POST', '/orders', '{\n  "cart_id": "c_1",\n  "idempotency_key": "k-1"\n}']]],
  ['Public page smoke', 'https://www.example.com', 'smoke', [['GET', '/', '']]],
]

/** Starting workloads, the same as Describe's presets: [profile, users, seconds, executor]. */
const PRESETS: Record<string, [string, number, number, string | null]> = {
  Smoke: ['ramp', 1, 10, 'constant-vus'], Average: ['ramp', 10, 60, null], Stress: ['stress', 20, 120, null],
  Spike: ['spike', 20, 60, null], Soak: ['soak', 5, 600, null],
}



/** Requirement wording the planner can link to a check or pass rule (planner/criteria.py). */
function measurable(line: string, hasRate: boolean) {
  if (/req\/s|requests? (a|per) second|throughput|sustains?/i.test(line)) return hasRate   // only against a rate target
  return /p\d\d|percentile|latency|response time|error|status|429|exists|returns/i.test(line)
}

/** "/products?page=2" → path "/products" and query { page: "2" } (the API keeps them apart). */
function splitPath(raw: string): { path: string, query_params?: Record<string, string> } {
  const [path, query] = (raw.trim() || '/').split('?', 2)
  const params = Object.fromEntries(new URLSearchParams(query || ''))
  return Object.keys(params).length ? { path: path || '/', query_params: params } : { path: path || '/' }
}

const SHAPES: Record<string, number[]> = { ramp: [2, 5, 8, 8, 8, 8, 5, 2], stress: [2, 3, 4, 5, 6, 7, 8, 9], spike: [2, 2, 2, 9, 9, 2, 2, 2],
  soak: [6, 6, 6, 6, 6, 6, 6, 6], smoke: [3, 3, 3, 3], rate: [1, 3, 5, 7, 9, 9, 9, 9, 7, 3], steps: [3, 3, 3, 6, 6, 6, 9, 9, 9] }
/** A small picture of the load over time for the chosen purpose. */
function LoadShape({ intent }: { intent: TestIntent }) {
  const w = TEST_INTENTS[intent].workload
  const bars = SHAPES[w.kind === 'rate' ? 'rate' : w.kind === 'arrival-steps' ? 'steps' : w.preset === 'Smoke' ? 'smoke'
    : ({ Average: 'ramp', Stress: 'stress', Spike: 'spike', Soak: 'soak' } as Record<string, string>)[w.preset]]
  const bw = 120 / bars.length
  return <svg className="ds-shape" viewBox="0 0 120 36" role="img" aria-label="Load over time">
    {bars.map((v, i) => <rect key={i} x={i * bw + 1} y={36 - v * 3.8} width={bw - 2} height={v * 3.8} rx="1.5" />)}</svg>
}

function plural(n: number, word: string) { return n + ' ' + word + (n === 1 ? '' : 's') }

export function DescribeStart() {
  const [text, setText] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [over, setOver] = useState(false)
  const [purpose, setPurpose] = useState<TestIntent | null>(null)
  const [reading, setReading] = useState(false)
  const [found, setFound] = useState<Found[] | null>(null)
  const [target, setTarget] = useState('')
  const [steps, setSteps] = useState<Step[]>([])
  const [rate, setRate] = useState(50)
  const [users, setUsers] = useState(10)
  const [seconds, setSeconds] = useState(60)
  const [must, setMust] = useState('')
  const [name, setName] = useState(currentTestName())
  const [editing, setEditing] = useState<Card | null>(null)
  const [confirmed, setConfirmed] = useState<Set<Card>>(new Set())
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [why, setWhy] = useState('')
  const [exploreOpen, setExploreOpen] = useState(false)
  const [readSeq, setReadSeq] = useState(0)
  const [setupNotes, setSetupNotes] = useState('')
  const [openStep, setOpenStep] = useState<number | null>(null)
  const [data, setData] = useState<DataFile | null>(null)
  const [dataError, setDataError] = useState('')
  const dataInput = useRef<HTMLInputElement>(null)
  const fileInput = useRef<HTMLInputElement>(null)
  const intent = purpose ? TEST_INTENTS[purpose] : null
  const readRef = useRef<() => Promise<void>>(async () => {})
  const lastRead = useRef('')
  useEffect(() => {
    const value = text.trim()
    if (value === lastRead.current || !/^(?:(?:\$\s*)?curl(?:\.exe)?\s.+|https?:\/\/\S+)$/s.test(value)) return
    const timer = window.setTimeout(() => { if (lastRead.current !== value) void readRef.current() }, 700)
    return () => window.clearTimeout(timer)
  }, [text])

  // A new test starts from what was entered at New test: its name, the project's site and
  // the purpose written there (put in the box; reading it is still the tester's click).
  useEffect(() => {
    // Reopening a test made here brings back what the tester left (saved when it was drafted).
    const restore = (event: Event) => {
      const q = (event as CustomEvent<Record<string, unknown>>).detail || {}
      setName(String(q.name || currentTestName())); setTarget(String(q.target || '')); setText(''); setFile(null)
      setPurpose((q.purpose as TestIntent) || null); setSteps((q.steps as Step[]) || []); setMust(String(q.must || ''))
      setRate(Number(q.rate) || 50); setUsers(Number(q.users) || 1); setSeconds(Number(q.seconds) || 10)
      setData((q.data as DataFile) || null); setSetupNotes(String(q.setupNotes || '')); setWhy(String(q.why || ''))
      setFound([{ ok: true, text: 'Opened as you left it.' }]); setConfirmed(new Set(['question', 'requests', 'traffic', 'must'] as Card[]))
      setOpenStep(null); setEditing(null); setError('')
      drafted.current = Boolean(q.drafted)
    }
    const reset = (event: Event) => {
      const detail = (event as CustomEvent<{ name?: string, target?: string, notes?: string }>).detail || {}
      setName(detail.name || currentTestName()); setTarget(detail.target || ''); setText(detail.notes || ''); setSetupNotes(detail.notes || '')
      setFile(null); setPurpose(purposeFromWords(detail.notes || '')); setFound(null); setSteps([]); setMust(''); setData(null)
      setEditing(null); setOpenStep(null); setConfirmed(new Set()); setError(''); setWhy('')
      drafted.current = false
      try {
        const saved = detail.name ? localStorage.getItem('perfagent:quick:new:' + detail.name.trim().toLowerCase()) : null
        if (saved) restore(new CustomEvent('perfagent:restore-quick', { detail: JSON.parse(saved) }))
      } catch { /* nothing saved */ }
    }
    window.addEventListener('perfagent:reset-guided-post', reset)
    window.addEventListener('perfagent:restore-quick', restore)
    return () => { window.removeEventListener('perfagent:reset-guided-post', reset); window.removeEventListener('perfagent:restore-quick', restore) }
  }, [])

  function applyPurpose(next: TestIntent, rateValue = rate) {
    setPurpose(next)
    const workload = TEST_INTENTS[next].workload
    if (workload.kind === 'preset') { const [, u, s] = PRESETS[workload.preset]; setUsers(u); setSeconds(s) }
    else { setUsers(workload.maxUsers); setSeconds(workload.duration) }
    setMust(intentTemplateText(next, workload.kind === 'rate' ? rateValue : null))
  }

  async function importFile(upload: File) {
    const data = new FormData()
    data.set('file', upload)
    return requestJson<Imported>('/api/describe/import', { method: 'POST', body: data })
  }

  async function read() {
    const value = text.trim()
    if (!value && !file) { setError('Paste a URL, cURL commands or notes, or drop a file first.'); return }
    if (reading) return
    lastRead.current = value
    setError('')
    setReading(true)
    const notes: Found[] = []
    let nextTarget = target, nextSteps: Step[] = [], nextRate = rate, nextSeconds = 0, nextUsers = 0, nextMust = ''
    try {
      if (file || /^(?:\$\s*)?curl(?:\.exe)?\s/.test(value)) {
        const result = await importFile(file || new File([value], 'request.curl', { type: 'text/plain' }))
        nextTarget = result.target || nextTarget
        nextSteps = result.requests.map(r => newStep((METHODS.includes(r.method as Method) ? r.method : 'GET') as Method,
          r.path, r.body == null ? '' : JSON.stringify(r.body, null, 2)))
        notes.push({ ok: true, text: `Read ${file ? file.name : 'the cURL commands'}: ${plural(nextSteps.length, 'request')}` + (result.skipped ? `, ${result.skipped} skipped` : '') })
        if (result.requests.some(r => r.body_redacted)) notes.push({ ok: false, text: 'Some body values were hidden because they looked secret. Put safe test values in before trying.' })
      }
      const urls = (value.match(/https?:\/\/[^\s,'"]+/g) || []).map(u => u.replace(/[.:;,)\]]+$/, ''))
      if (!file && urls.length && !/^(?:\$\s*)?curl/.test(value)) {
        try {
          const url = new URL(urls[0] ?? "")
          nextTarget = url.origin
          if (!nextSteps.length) nextSteps = [newStep('GET', (url.pathname || '/') + url.search)]
          notes.push({ ok: true, text: urls.length === 1 && value === urls[0] ? 'One address, so this starts as a one-request test' : `Found the site address ${url.host}` })
        } catch { notes.push({ ok: false, text: 'The address could not be read. Check the site address in Requests.' }) }
      }
      const prose = !file && !/^(?:\$\s*)?curl/.test(value) && !/^https?:\/\/\S+$/.test(value) && value.length > 0
      if (prose) {
        const local = readNotes(value)
        if (local.steps.length && !nextSteps.length) { nextSteps = local.steps.map(([m, p]) => newStep(m, p)); notes.push({ ok: true, text: `Found ${plural(local.steps.length, 'request')} in your notes` }) }
        if (local.users) { nextUsers = local.users; notes.push({ ok: true, text: `Read your notes: ${plural(local.users, 'virtual user')}` }) }
        if (local.seconds) nextSeconds = local.seconds
        if (local.must.length) nextMust = local.must.join('\n')
        try {
          const suggestion = await requestJson<Notes>('/api/guided-post/notes', {
            method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ notes: value.slice(0, 4000) }) })
          const parts = ['ramp_up', 'hold', 'ramp_down'].map(k => Number((suggestion as Record<string, unknown>)[k]) || 0)
          if (parts.some(Boolean)) { nextSeconds = parts.reduce((a, b) => a + b, 0); notes.push({ ok: true, text: `Read your notes: about ${nextSeconds} seconds of traffic` }) }
          const suggestedRate = Number(suggestion.rate)
          if (Number.isFinite(suggestedRate) && suggestedRate > 0) { nextRate = suggestedRate; notes.push({ ok: true, text: `Read your notes: target ${suggestedRate} requests per second` }) }
          else notes.push({ ok: true, text: 'Read your notes' })
        } catch (reason) { notes.push({ ok: false, text: 'Your notes could not be read with AI (' + (reason as Error).message + '). The rest was read without it.' }) }
      }
      const fromWords = purposeFromWords(value)
      const picked = purpose || fromWords || (nextSteps.length === 1 && !prose ? 'smoke' : 'release')
      setWhy(purpose ? 'Chosen by you.' : fromWords ? 'Your words point to it: ' + (value.match(/\b(429|throttl\w*|rate.?limit|spike|burst|flash sale|hours|overnight|soak|endurance|leak|break\w*|capacity|headroom|sale|peak|launch|campaign|event|season|smoke|sanity)\b/i)?.[0] ?? 'the wording') + '.'
        : nextSteps.length === 1 && !prose ? 'A single address is best checked first with one user.' : 'A release check at normal traffic is the usual starting point; pick another if it fits better.')
      if (!purpose) notes.push({ ok: true, text: `Picked “${TEST_INTENTS[picked].label}”` + (purposeFromWords(value) ? ' from your words' : ' as a starting point') })
      if (!nextSteps.length) nextSteps = steps
      if (!nextSteps.length) notes.push({ ok: false, text: 'No requests yet. Add them in Requests, or drop an API description.' })
      if (!nextTarget) notes.push({ ok: false, text: 'No site address yet. Add it in Requests.' })
      setTarget(nextTarget); setSteps(nextSteps); setRate(nextRate)
      applyPurpose(picked, nextRate)
      if (nextSeconds > 0) setSeconds(nextSeconds)
      if (nextUsers > 0) setUsers(nextUsers)
      if (nextMust) setMust(nextMust)
      setReadSeq(n => n + 1)
      if (!name) setName((TEST_INTENTS[picked].label + ' ' + (nextSteps[0]?.path.split(/[/?]/).filter(Boolean)[0] || '')).trim())
      setConfirmed(new Set())
      setFound(notes)
      const withBody = nextSteps.findIndex(s => s.method !== 'GET' && s.body.trim())
      setOpenStep(withBody >= 0 ? withBody : nextSteps.length ? 0 : null)
    } catch (reason) { setError((reason as Error).message) }
    finally { setReading(false) }
  }

  const uses = useMemo(() => steps.flatMap((step, i) => {
    const full = withSuggested(step, steps.slice(0, i).map(s => s.path), data)
    return Object.entries(full.sources).flatMap(([field, src]) => src.kind === 'resp' ? [`${src.name} from an earlier reply in ${step.method} ${step.path}`]
      : src.kind === 'data' ? [`${field} from ${data?.filename ?? 'the data file'}`] : [])
  }), [steps, data])

  readRef.current = read

  // A new test's page survives a reload: saved in this browser until the plan is drafted.
  const draftKey = name.trim() ? 'perfagent:quick:new:' + name.trim().toLowerCase() : ''
  const drafted = useRef(false)   // once a plan exists, the page is not an unfinished new test
  useEffect(() => {
    if (!draftKey || !found || drafted.current) return
    const timer = window.setTimeout(() => {
      if (drafted.current) return
      try { localStorage.setItem(draftKey, JSON.stringify({ name, target, purpose, steps, must, rate, users, seconds, data, setupNotes, why })) } catch { /* private window */ }
    }, 400)
    return () => window.clearTimeout(timer)
  }, [draftKey, found, target, purpose, steps, must, rate, users, seconds, data, setupNotes, why, name])

  const readiness = useMemo(() => {
    const items: { card: Card, text: string }[] = []
    if (!target) items.push({ card: 'requests', text: 'Add the site address' })
    else { try { const u = new URL(target); if (!['http:', 'https:'].includes(u.protocol)) throw Error() } catch { items.push({ card: 'requests', text: 'Fix the site address' }) } }
    if (!steps.length) items.push({ card: 'requests', text: 'Add at least one request' })
    steps.forEach((s, i) => { if (s.body.trim()) { try { JSON.parse(s.body) } catch { items.push({ card: 'requests', text: `Request ${i + 1}: the body is not valid JSON` }) } } })
    if (intent?.workload.kind === 'rate' && !(rate > 0)) items.push({ card: 'traffic', text: 'Set the requests per second' })
    if (!(users >= 1)) items.push({ card: 'traffic', text: 'Set at least 1 virtual user' })
    if (intent?.workload.kind !== 'arrival-steps' && !(seconds >= 1)) items.push({ card: 'traffic', text: 'Set the duration in seconds' })
    if (steps.some(s => /<[A-Z_]*REDACTED>/.test(s.body))) items.push({ card: 'requests', text: 'Replace hidden values (<…REDACTED>) with safe test values' })
    if (!must.trim()) items.push({ card: 'must', text: 'Add at least one requirement' })
    return items
  }, [target, steps, rate, must, intent, users, seconds])

  function planFields(): Record<string, unknown> {
    if (!purpose) throw new Error('Pick what the test should prove.')
    const workload = TEST_INTENTS[purpose].workload
    const traffic: Record<string, unknown> = { max_users: users, duration_seconds: seconds }
    if (workload.kind === 'preset') {
      const [profile, , , executor] = PRESETS[workload.preset]
      traffic.profile_type = profile
      if (executor) traffic.executor_options = { executor }
    } else if (workload.kind === 'rate') Object.assign(traffic, { target_request_rate: rate, ramp_request_rate: true })
    else traffic.executor_options = { executor: 'ramping-arrival-rate', start_rate: workload.startRate,
      rate_stages: workload.stages.map(([duration_seconds, target_rate]) => ({ duration_seconds, target_rate })) }
    return {
        test_name: name.trim(), target_base_url: new URL(target).origin, test_intent: purpose,
        goal: (setupNotes.trim() || (/^(?:(?:\$\s*)?curl|https?:\/\/\S+$)/.test(text.trim()) ? '' : text.trim()) || TEST_INTENTS[purpose].question).slice(0, 2000),
        ...(thresholdsFrom(must).length ? { thresholds: thresholdsFrom(must) } : {}),
        success_criteria: must.split('\n').map(line => line.trim()).filter(Boolean).slice(0, 30),
        endpoints: steps.map((step, i) => withSuggested(step, steps.slice(0, i).map(x => x.path), data)).map(s => ({ method: s.method, ...splitPath(s.path), example_body: s.body.trim() ? bodyWithSources(s) ?? parseBody(s.body) : null,
          ...(s.checks.length ? { assertions: s.checks.map(c => c.kind === 'status' ? { kind: 'status', op: 'eq', value: c.value } : { kind: 'json_path', op: 'exists', path: c.path }) } : {}),
          ...(s.headers.some(([k]) => k.trim()) ? { headers: Object.fromEntries(s.headers.filter(([k]) => k.trim())) } : {}) })),
        ...traffic,
      }
  }

  async function review(extra: Record<string, unknown> = {}): Promise<string> {
    if (!purpose || readiness.length) { setEditing(readiness[0]?.card ?? 'question'); return readiness[0]?.text ?? 'Pick what the test should prove.' }
    setBusy(true); setError('')
    try {
      const fields = planFields()
      // A journey rate from the traffic replaces the purpose's own load settings.
      if (extra.target_iteration_rate) for (const key of ['executor_options', 'target_request_rate', 'ramp_request_rate', 'profile_type']) delete fields[key]
      try { if (draftKey) localStorage.removeItem(draftKey) } catch { /* private window */ }
      drafted.current = true
      await draftFromDescribe({ ...fields, ...extra }, data,
        { name, target, purpose, steps, must, rate, users, seconds, data, setupNotes, why, drafted: true })
      return ''
    } catch (reason) { setError((reason as Error).message); return (reason as Error).message }
    finally { setBusy(false) }
  }

  async function uploadData(upload: File) {
    setDataError('')
    try {
      const form = new FormData(); form.append('file', upload)
      const result = await requestJson<Omit<DataFile, 'mode'>>('/api/data', { method: 'POST', body: form })
      setData({ ...result, sample_rows: result.sample_rows ?? [], mode: 'random' })
    } catch (reason) { setDataError('Could not use that file: ' + (reason as Error).message) }
  }

  function open(card: Card) { setConfirmed(current => new Set(current).add(card)); setEditing(current => current === card ? null : card) }
  function onDrop(event: DragEvent) { event.preventDefault(); setOver(false); const dropped = event.dataTransfer.files[0]; if (dropped) setFile(dropped) }
  const suggested = (card: Card) => !confirmed.has(card) && <span className="ds-suggested">Suggested</span>
  const editButton = (card: Card) => <button type="button" className="btn ghost sm" aria-expanded={editing === card} onClick={() => open(card)}>{editing === card ? 'Done' : 'Change'}</button>
  const updateStep = (index: number, patch: Partial<Step>) => setSteps(current => current.map((s, i) => i === index ? { ...s, ...patch } : s))
  const trafficLine = !intent ? '' : intent.workload.kind === 'rate' ? `${rate} requests per second, ramped up, held and ramped down over ${Math.round(seconds / 60)} min · up to ${users} virtual users`
    : intent.workload.kind === 'arrival-steps' ? `Journey starts rise in steps to ${Math.max(...intent.workload.stages.map(s => s[1]))} per second over ${seconds} s`
      : `${plural(users, 'virtual user')} for ${seconds >= 120 ? Math.round(seconds / 60) + ' min' : seconds + ' s'} (${intent.workload.preset.toLowerCase()} shape)`

  return <section className="describe-start" aria-labelledby="describeStartTitle">
    <div className="card ds-box">
      <h3 id="describeStartTitle" className="sr-only">Start with what you have</h3>
      <p className="hint ds-lead">Start with what you have. Paste or drop anything below. PerfAgent reads it and suggests the whole test; nothing is sent to your site.</p>
      <label className="ds-name">Test name <input value={name} onChange={event => setName(event.target.value)} placeholder="Test name" /></label>
      <div className={'ds-drop' + (over ? ' is-over' : '')} onDragOver={event => { event.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)} onDrop={onDrop}>
        <textarea id="describeStartInput" aria-label="URL, cURL commands or notes" value={text} onChange={event => setText(event.target.value)}
          placeholder="Paste a URL, cURL commands or notes, or drop a file" />
        <div className="ds-files">
          {file ? <span className="ds-file">{file.name} <button type="button" aria-label={'Remove ' + file.name} onClick={() => setFile(null)}>×</button></span>
            : <span>Or drop a file: {FILE_KINDS.map(kind => <span key={kind} className="ds-kind">{kind}</span>)}</span>}
          <button type="button" className="btn ghost sm" onClick={() => fileInput.current?.click()}>Choose a file</button>
          <input ref={fileInput} type="file" hidden accept=".json,.yaml,.yml,.har,.jmx,.curl,.txt" onChange={event => setFile(event.target.files?.[0] ?? null)} />
        </div>
      </div>
      <div className="ds-row">
        <div className="ds-chips" role="group" aria-label="What do you need to prove?">
          {TEST_INTENT_ORDER.map(id => <button key={id} type="button" className="ds-chip" aria-pressed={purpose === id}
            title={TEST_INTENTS[id].question} onClick={() => applyPurpose(id)}>{TEST_INTENTS[id].label}</button>)}
        </div>
        <button type="button" className="btn" id="describeStartRead" onClick={() => void read()} disabled={reading}>{reading ? 'Reading…' : 'Read input'}</button>
      </div>
      <p className="hint ds-auto">A URL or cURL command is read as you type. Notes are read when you click Read input (they go to your AI provider).</p>
      <div hidden>
      </div>
      {!found && <p className="ds-examples"><span className="ds-templates">Or start from a template: {TEMPLATES.map(([label, , id, reqs]) => <button key={label} type="button" onClick={() => {
          setSteps(reqs.map(([m, p, b]) => newStep(m, p, b))); applyPurpose(id); setWhy('From the “' + label + '” template.')
          if (!name) setName(label); setConfirmed(new Set()); setOpenStep(null)
          setFound([{ ok: true, text: `Started from the “${label}” template: ${plural(reqs.length, 'request')}` }, ...(target ? [] : [{ ok: false, text: 'Add your site address in Requests.' }])])
        }}>{label}</button>)}</span></p>}
      {error && <p className="note err" role="alert">{error}</p>}
    </div>

    {found && <div className="card ds-found" aria-live="polite">
      <h3>What PerfAgent found</h3>
      <ol>{found.map((item, index) => <li key={index} className={item.ok ? '' : 'is-warn'}><span aria-hidden="true">{item.ok ? '✓' : '!'}</span>{item.text}</li>)}</ol>
    </div>}

    {found && intent && <div className="card ds-test" aria-labelledby="describeTestTitle">
      <div className="ds-test-head"><h3 id="describeTestTitle">Your test</h3><p className="hint">Suggested values are marked. Change anything; nothing is sent until you try it.</p></div>

      <div className="ds-card" data-card="question"><h4>Question</h4>
        <div><strong>{intent.question}</strong>{suggested('question')}<p className="hint">{intent.reportAnswers}</p>
          {why && <details className="ds-why"><summary>Why this?</summary>{why}</details>}</div>{editButton('question')}
        {editing === 'question' && <div className="ds-editor ds-options">{TEST_INTENT_ORDER.map(id => <button key={id} type="button" className="ds-option" aria-pressed={purpose === id}
          onClick={() => applyPurpose(id)}><b>{TEST_INTENTS[id].label}</b>{TEST_INTENTS[id].question}</button>)}</div>}
      </div>

      <div className="ds-card" data-card="requests"><h4>Requests</h4>
        <div><p className="ds-journey">{steps.length ? steps.map((s, i) => [i > 0 && <span key={'a' + i} className="ds-arrow" aria-hidden="true">→</span>, <button key={i} type="button" className="ds-step" aria-pressed={openStep === i} onClick={() => setOpenStep(openStep === i ? null : i)}
            title="Open this request: body, data and checks"><code>{s.method}</code>{s.path || '/'}{s.checks.length > 0 && <small> · {s.checks.length} check{s.checks.length === 1 ? '' : 's'}</small>}</button>]) : <span className="hint">No requests yet</span>}{suggested('requests')}</p>
          {uses.length > 0 && <p className="ds-saves">Uses {uses.join(' · ')}</p>}
          <p className="hint">{target ? 'On ' + target + ' · click a request to set its data and checks' : 'No site address yet'}</p>
          {steps.length > 0 && <div className="btnrow ds-tries">
            <button type="button" className="btn ghost sm" onClick={() => setOpenStep(Math.max(0, steps.findIndex(s => s.method !== 'GET')))}>Try one request</button>
            <button type="button" className="btn ghost sm" onClick={() => { setEditing('requests'); setExploreOpen(true) }}>Try them on my site</button></div>}</div>{editButton('requests')}
        {editing === 'requests' && <div className="ds-editor">
          <label className="ds-field">Site address <input value={target} onChange={event => setTarget(event.target.value.trim())} placeholder="https://your-site" /></label>
          {steps.map((s, i) => <div key={i} className="ds-request">
            <select aria-label={'Method of request ' + (i + 1)} value={s.method} onChange={event => updateStep(i, { method: event.target.value as Method })}>{METHODS.map(m => <option key={m}>{m}</option>)}</select>
            <input aria-label={'Path of request ' + (i + 1)} value={s.path} onChange={event => updateStep(i, { path: event.target.value })} />
            <button type="button" className="iconbtn" aria-label={'Remove request ' + (i + 1)} onClick={() => setSteps(current => current.filter((_, j) => j !== i))}>×</button>
            {s.method !== 'GET' && <textarea aria-label={'Example JSON body of request ' + (i + 1)} value={s.body} placeholder='{"email":"user@example.test"}' onChange={event => updateStep(i, { body: event.target.value })} />}
          </div>)}
          <div className="btnrow"><button type="button" className="btn ghost sm" onClick={() => setSteps(current => [...current, newStep('GET', '/')])}>+ Add request</button></div>
          <details className="ds-explore" open={exploreOpen} onToggle={event => setExploreOpen((event.target as HTMLDetailsElement).open)}><summary>Try them on my site</summary>
            <ExplorePanel input={() => {
              let origin: string
              try { origin = new URL(target).origin } catch { throw new Error('Enter the site address first, for example https://staging.example.com.') }
              if (!steps.length) throw new Error('Add the requests to try first.')
              return { target: origin, endpoints: steps.map(s => ({ method: s.method, ...splitPath(s.path), example_body: parseBody(s.body),
                ...(s.headers.some(([k]) => k.trim()) ? { headers: Object.fromEntries(s.headers.filter(([k]) => k.trim())) } : {}) })) }
            }} onUseJourney={journey => review({ explored_journey: journey })}
              onUseTransactions={(journeys, rate) => review({ explored_journeys: journeys, ...(rate ? { target_iteration_rate: rate, max_users: Math.max(users, rate * 2) } : {}) })} />
          </details>
        </div>}
      </div>

      <div className="ds-card" data-card="data"><h4>Test data</h4>
        <div>{data ? <><strong>{data.filename}</strong> · {plural(data.row_count, 'row')} · columns {data.fields.join(', ')}
          {data.row_count < users && <p className="ds-repeat">{data.row_count} rows for up to {users} users: rows will repeat.{data.mode === 'unique' ? ' “Use each row once” will run out; choose another way.' : ''}</p>}
          <label className="ds-field ds-mode">How rows are used <select value={data.mode} onChange={event => setData({ ...data, mode: event.target.value })}>
            <option value="random">Random rows</option><option value="sequential">Read in order</option><option value="unique">Use each row once</option></select></label></>
          : <span className="hint">Each virtual user sends the example values. Attach a CSV of accounts so each user signs in as a different person.</span>}
          {dataError && <p className="note err" role="alert">{dataError}</p>}</div>
        <div className="btnrow">{data && <button type="button" className="btn ghost sm" onClick={() => setData(null)}>Remove</button>}
          <button type="button" className="btn ghost sm" onClick={() => dataInput.current?.click()}>{data ? 'Replace' : 'Attach a CSV'}</button>
          <input ref={dataInput} type="file" hidden accept=".csv,.tsv,.txt,.json,.jsonl" aria-label="Data file" onChange={event => { const f = event.target.files?.[0]; event.target.value = ''; if (f) void uploadData(f) }} /></div>
      </div>

      <div className="ds-card" data-card="traffic"><h4>Traffic</h4>
        <div className="ds-traffic"><LoadShape intent={purpose!} /><span><strong>{intent.label}:</strong> {trafficLine}{suggested('traffic')}</span></div>{editButton('traffic')}
        {editing === 'traffic' && <div className="ds-editor ds-numbers">
          {intent.workload.kind === 'rate' && <label className="ds-field">Requests per second <input type="number" min={1} value={rate} onChange={event => { setRate(event.target.valueAsNumber); setMust(intentTemplateText('peak', event.target.valueAsNumber)) }} /></label>}
          <label className="ds-field">{intent.workload.kind === 'preset' ? 'Virtual users' : 'Most virtual users'} <input type="number" min={1} value={users} onChange={event => setUsers(event.target.valueAsNumber)} /></label>
          {intent.workload.kind !== 'arrival-steps' && <label className="ds-field">Duration (seconds) <input type="number" min={1} value={seconds} onChange={event => setSeconds(event.target.valueAsNumber)} /></label>}
          <p className="hint ds-machine">{machineHint(intent.workload.kind === 'rate' ? rate : null, users)}</p>
          <p className="hint">Exact stages, the k6 executor and traffic from a log stay in Review under Load and pass rules.</p>
        </div>}
      </div>

      <div className="ds-card" data-card="must"><h4>Must pass</h4>
        <div>{suggested('must')}<ul className="ds-must">{must.split('\n').filter(line => line.trim()).map((line, i) => <li key={i}>{line}
          {measurable(line, intent.workload.kind === 'rate') ? <span className="ds-linked">✓ will be measured</span> : <span className="ds-unlinked">⚠ may not be measured; Review will say</span>}</li>)}</ul></div>{editButton('must')}
        {editing === 'must' && <div className="ds-editor"><textarea aria-label="Requirements, one per line" value={must} onChange={event => setMust(event.target.value)} />
          <p className="hint">One requirement per line, in plain words. PerfAgent links each to a check or pass rule; Review shows any it cannot measure.</p></div>}
      </div>
    </div>}

    {found && openStep != null && steps[openStep] && <RequestPanel key={readSeq + ':' + openStep} step={steps[openStep]} index={openStep} target={target} data={data}
      earlierPaths={steps.slice(0, openStep).map(s => s.path)} onClose={() => setOpenStep(null)}
      onChange={next => setSteps(current => current.map((s, i) => i === openStep ? next : s))} />}

    <div className="ds-footer">
      <p role="status">{!found ? 'Nothing read yet. Paste or drop something above, then Read input.' : readiness.length ? <>To do: {readiness.map((item, i) => <button key={i} type="button" onClick={() => setEditing(item.card)}>{item.text}</button>)}</>
        : <><b>{plural(steps.length, 'request')}</b> · <b>{plural(must.split('\n').filter(l => l.trim()).length, 'requirement')}</b>
          {uses.some(u => u.includes('earlier reply')) && <> · {plural(uses.filter(u => u.includes('earlier reply')).length, 'value')} from earlier replies to confirm on your site</>}
          {(['question', 'requests', 'traffic', 'must'] as Card[]).filter(c => !confirmed.has(c)).length > 0 && <> · {(['question', 'requests', 'traffic', 'must'] as Card[]).filter(c => !confirmed.has(c)).length} suggested</>} · ready to review</>}</p>
      <button type="button" className="btn" id="describeStartReview" disabled={busy || !found} onClick={() => void review()}>{busy ? 'Drafting…' : 'Review test plan'}</button>
    </div>
  </section>
}
