import { copy } from '../../copy'
/* The new first page of a test (Describe redesign, P2): one box for whatever the tester has,
 * a short list of what PerfAgent found, and the test as five editable cards. Reading the
 * input sends nothing to the site. "Review test plan" drafts through the same plan API as
 * the older forms (controller.draftFromDescribe). Plan: docs/archive/finished-plans/plan-describe-redesign.md */
import { useEffect, useMemo, useRef, useState, type DragEvent } from 'react'
import { requestJson } from '../../api/client'
import { currentProjectEnvironment, currentProjectId, currentTestName, draftFromDescribe } from '../../workspace/controller'
import { Bench, LOAD_SHAPES } from './Bench'
import { ExplorePanel } from './ExplorePanel'
import { toAssertion } from './tryModel'
import { measurability } from '../../workspace/criteriaHint'
import { testSentence } from '../../workspace/testSentence'
import { bodyWithSources, parseBody, RequestPanel, withSuggested, type DataFile, type Step as PanelStep } from './RequestPanel'
import './describeStart.css'
import { machineHint, purposeFromWords, readNotes, stagesText, thinkText, thresholdsFrom } from './describeRules'
import { confirmedSteps, foundFromRead, missingColumns, readsOnServer, newTestDraftKey, siteKindFor, stepFromRead, suggestTestName, withValueTokens, type LeftOut, type Need, type ReadResult } from './describeRead'
export { machineHint, purposeFromWords } from './describeRules'
import {
  intentTemplateText, TEST_INTENT_ORDER, TEST_INTENTS, type TestIntent,
} from '../../workspace/testIntents'

type Method = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'
type Step = PanelStep
const newStep = (method: Method, path: string, body = ''): Step => ({ method, path, body, sources: {}, checks: [], headers: [], why: {} })
type Found = { ok: boolean, text: string }
type Imported = { target: string, requests: { method: string, path: string, body?: unknown, body_redacted?: boolean }[], skipped: number, skipped_reasons?: string[], notices?: string[] }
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



/** "/products?page=2" → path "/products" and query { page: "2" } (the API keeps them apart). */
function splitPath(raw: string): { path: string, query_params?: Record<string, string> } {
  const [path, query] = (raw.trim() || '/').split('?', 2)
  const params = Object.fromEntries(new URLSearchParams(query || ''))
  return Object.keys(params).length ? { path: path || '/', query_params: params } : { path: path || '/' }
}

const SHAPES = LOAD_SHAPES
function shapeKey(intent: TestIntent): string {
  const w = TEST_INTENTS[intent].workload
  return w.kind === 'rate' ? 'rate' : w.kind === 'arrival-steps' ? 'steps' : w.preset === 'Smoke' ? 'smoke'
    : ({ Average: 'ramp', Stress: 'stress', Spike: 'spike', Soak: 'soak' } as Record<string, string>)[w.preset]
}
/** A small picture of the load over time for the chosen purpose. */
function LoadShape({ intent }: { intent: TestIntent }) {
  const bars = SHAPES[shapeKey(intent)]
  const bw = 120 / bars.length
  return <svg className="ds-shape" viewBox="0 0 120 36" role="img" aria-label="Load over time">
    {bars.map((v, i) => <rect key={i} x={i * bw + 1} y={36 - v * 3.8} width={bw - 2} height={v * 3.8} rx="1.5" />)}</svg>
}

/** What the API description said about a request, for the planner's captures and checks. */
function evidenceFields(step: Step): Record<string, unknown> {
  const e = step.evidence
  if (!e) return {}
  const out: Record<string, unknown> = {}
  if (e.description) out.description = e.description.slice(0, 500)
  if (e.response_fields?.length) out.response_fields = e.response_fields.slice(0, 50)
  if (e.expected_statuses?.length) out.expected_statuses = e.expected_statuses.slice(0, 20)
  return out
}

function plural(n: number, word: string) { return n + ' ' + word + (n === 1 ? '' : 's') }

const RATE_WORDS = /\b(?:per\s+(?:second|sec|minute|min|hour)|a\s+(?:second|minute|hour)|\/\s*(?:s|sec|min|h)\b|rps|rpm|tps|req\/s|requests?\s+per|orders?\s+per)/i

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
  // Ramp stages ([seconds, users]) and pause between steps read from the notes; the stages apply
  // while the Traffic card still matches them.
  const [shape, setShape] = useState<{ stages: [number, number][] | null, think: [number, number] | null } | null>(null)
  const [name, setName] = useState(currentTestName())
  const [editing, setEditing] = useState<Card | null>(null)
  const [confirmed, setConfirmed] = useState<Set<Card>>(new Set())
  // The journey Try learned (where each id comes from), kept while the requests stay as they were tried.
  const [tried, setTried] = useState<{ journey: unknown, key: string } | null>(null)
  const [tryNote, setTryNote] = useState('')
  // The notes gave a number of people but no rate: the requests per second is a guess, and the page says so.
  const [rateAssumed, setRateAssumed] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [why, setWhy] = useState('')
  const [exploreOpen, setExploreOpen] = useState(false)
  const [notesOpen, setNotesOpen] = useState(false)
  const [readSeq, setReadSeq] = useState(0)
  const [setupNotes, setSetupNotes] = useState('')
  const [openStep, setOpenStep] = useState<number | null>(null)
  const [data, setData] = useState<DataFile | null>(null)
  const [dataError, setDataError] = useState('')
  const [leftOut, setLeftOut] = useState<LeftOut[]>([])
  const [needs, setNeeds] = useState<Need[]>([])
  const [account, setAccount] = useState({ email: '', password: '' })
  // Kept in memory only (never saved in the browser draft) so Try them on my site can sign in.
  const [tryAccount, setTryAccount] = useState<{ user: string, password: string } | undefined>()
  const [projectId, setProjectId] = useState(currentProjectId())
  const dataInput = useRef<HTMLInputElement>(null)
  const fileInput = useRef<HTMLInputElement>(null)
  const intent = purpose ? TEST_INTENTS[purpose] : null
  const readRef = useRef<() => Promise<void>>(async () => {})
  const lastRead = useRef('')
  const nameAuto = useRef(false)   // the name was suggested, so a clash may pick the next free one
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
      setName(String(q.name || currentTestName())); nameAuto.current = q.nameAuto === true; setRateAssumed(q.rateAssumed === true); setTarget(String(q.target || '')); setText(''); setFile(null)
      setPurpose((q.purpose as TestIntent) || null); setSteps((q.steps as Step[]) || []); setMust(String(q.must || ''))
      setRate(Number(q.rate) || 50); setUsers(Number(q.users) || 1); setSeconds(Number(q.seconds) || 10)
      setShape((q.shape as typeof shape) || null)
      setData((q.data as DataFile) || null); setSetupNotes(String(q.setupNotes || '')); setWhy(String(q.why || ''))
      setText(String(q.text || '')); setLeftOut((q.leftOut as LeftOut[]) || []); setNeeds((q.needs as Need[]) || [])
      setFound(q.found === false ? null : [{ ok: true, text: q.fromPlan ? 'Opened from the saved test.' : 'Opened as you left it.' }])
      setConfirmed(new Set(['question', 'requests', 'traffic', 'must'] as Card[]))
      setOpenStep(null); setEditing(null); setError(''); setNotesOpen(false)
      drafted.current = Boolean(q.drafted)
    }
    const reset = (event: Event) => {
      const detail = (event as CustomEvent<{ name?: string, projectId?: string, target?: string, notes?: string }>).detail || {}
      setProjectId(detail.projectId || currentProjectId()); setLeftOut([]); setNeeds([])
      setName(detail.name || currentTestName()); setTarget(detail.target || ''); setText(detail.notes || ''); setSetupNotes(detail.notes || '')
      setFile(null); setPurpose(purposeFromWords(detail.notes || '')); setFound(null); setSteps([]); setMust(''); setData(null); setShape(null)
      setEditing(null); setOpenStep(null); setConfirmed(new Set()); setError(''); setWhy('')
      drafted.current = false
      try {
        const key = newTestDraftKey(detail.projectId || currentProjectId())
        const saved = key ? localStorage.getItem(key) : null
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
    const curl = /^(?:\$\s*)?curl(?:\.exe)?\s/.test(value)
    let handled = false, fromDescription = false
    const prose = !curl && !/^https?:\/\/\S+$/.test(value) && value.length > 0
    // Requests written in the notes ("GET /products?page={1-10}"), read on the page without AI.
    const local = prose && !file ? readNotes(value) : null
    try {
      if (readsOnServer(projectId, value, Boolean(file))) {
        // Notes, a file, pasted cURL and the project's own site, read together on the server. A cURL
        // goes as a file, so a recorded sign-in header is left out (and named) and a sign-in body
        // becomes test-account values instead of hidden text.
        const form = new FormData()
        form.set('notes', curl && !file ? '' : value.slice(0, 4000))
        if (file) form.set('file', file)
        else if (curl) form.set('file', new File([value], 'request.curl', { type: 'text/plain' }))
        const result = await requestJson<ReadResult>('/api/projects/' + encodeURIComponent(projectId) + '/describe/read', { method: 'POST', body: form })
        handled = true
        nextTarget = result.target || nextTarget
        nextSteps = result.steps.map(stepFromRead)
        setLeftOut(result.left_out); setNeeds(result.needs)
        fromDescription = result.source.kind === 'openapi'
        notes.push(...foundFromRead(result, file?.name || '', curl && !file, nextTarget, Boolean(local?.steps.length)))
      }
      if (!handled && (file || curl)) {
        const result = await importFile(file || new File([value], 'request.curl', { type: 'text/plain' }))
        nextTarget = result.target || nextTarget
        nextSteps = result.requests.map(r => newStep((METHODS.includes(r.method as Method) ? r.method : 'GET') as Method,
          r.path, r.body == null ? '' : JSON.stringify(r.body, null, 2)))
        notes.push({ ok: true, text: `Read ${file ? file.name : 'the cURL commands'}: ${plural(nextSteps.length, 'request')}` + (result.skipped ? `, ${result.skipped} skipped` : '') })
        // Say which request was left out and why, instead of only a count.
        for (const reason of result.skipped_reasons || []) notes.push({ ok: false, text: 'Skipped ' + reason + '.' })
        for (const notice of result.notices || []) notes.push({ ok: false, text: notice })
        if (result.requests.some(r => r.body_redacted)) notes.push({ ok: false, text: 'Some body values were hidden because they looked secret. Put safe test values in before trying.' })
      }
      // The notes' requests are the journey, in order. They come before a pick from the API
      // description, whose details (response fields, statuses) are kept where a request matches.
      if (local?.steps.length) {
        const shapeOf = (path: string) => path.split('?')[0].replace(/\$\{[^}]*\}|\{[^}]*\}/g, '{}')
        const described = fromDescription ? nextSteps : []
        nextSteps = local.steps.map(([m, p]) => {
          const match = described.find(d => d.method === m && shapeOf(d.path) === shapeOf(p))
          return match ? { ...match, path: p } : newStep(m, p)
        })
        notes.push({ ok: true, text: `Found ${plural(local.steps.length, 'request')} in your notes` + (fromDescription ? ', used instead of picking from the API description' : '') })
        for (const line of local.values) notes.push({ ok: true, text: line })
      }
      if (local?.site && !nextTarget) nextTarget = local.site
      const urls = (value.match(/https?:\/\/[^\s,'"]+/g) || []).map(u => u.replace(/[.:;,)\]]+$/, ''))
      // A site address in the notes is a one-request start when nothing names a request.
      if (!nextSteps.length && !file && urls.length && !curl) {
        try {
          const url = new URL(urls[0] ?? "")
          nextTarget = url.origin
          if (!nextSteps.length) nextSteps = [newStep('GET', (url.pathname || '/') + url.search)]
          notes.push({ ok: true, text: urls.length === 1 && value === urls[0] ? 'One address, so this starts as a one-request test' : `Found the site address ${url.host}` })
        } catch { notes.push({ ok: false, text: 'The address could not be read. Check the site address in Requests.' }) }
      } else if (local?.steps.length && nextTarget) { try { notes.push({ ok: true, text: `Found the site address ${new URL(nextTarget).host}` }) } catch { /* not an address */ } }
      if (prose && (handled || !file)) {
        const notesRead = local ?? readNotes(value)
        if (notesRead.users) { nextUsers = notesRead.users; notes.push({ ok: true, text: `Read your notes: ${plural(notesRead.users, 'virtual user')}` }) }
        if (notesRead.seconds) nextSeconds = notesRead.seconds
        if (notesRead.stages) notes.push({ ok: true, text: 'Read your notes: ' + stagesText(notesRead.stages) })
        if (notesRead.think) notes.push({ ok: true, text: `Read your notes: ${thinkText(notesRead.think)} between steps` })
        if (notesRead.must.length) nextMust = notesRead.must.join('\n')
        try {
          const suggestion = await requestJson<Notes>('/api/guided-post/notes', {
            method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ notes: value.slice(0, 4000) }) })
          const parts = ['ramp_up', 'hold', 'ramp_down'].map(k => Number((suggestion as Record<string, unknown>)[k]) || 0)
          if (parts.some(Boolean) && !local?.stages) { nextSeconds = parts.reduce((a, b) => a + b, 0); notes.push({ ok: true, text: `Read your notes: about ${nextSeconds} seconds of traffic` }) }
          const suggestedRate = Number(suggestion.rate)
          if (Number.isFinite(suggestedRate) && suggestedRate > 0) { nextRate = suggestedRate; notes.push({ ok: true, text: `Read your notes: target ${suggestedRate} requests per second` }) }
          else notes.push({ ok: true, text: 'Read your notes' })
        } catch { notes.push({ ok: false, text: 'Read your notes without AI: AI is not set up or did not answer.' }) }
      }
      const fromWords = purposeFromWords(value)
      // Users with ramp stages is a users test (Release check), even when the notes say "peak".
      const usersShape = Boolean(local?.stages) && !RATE_WORDS.test(value)
      const picked = purpose || (usersShape ? 'release' : fromWords) || (nextSteps.length === 1 && !prose ? 'smoke' : 'release')
      setWhy(purpose ? 'Chosen by you.' : usersShape ? `Your notes give ${plural(nextUsers, 'virtual user')} with ramp stages, so the test counts users at once rather than requests per second.` : fromWords ? 'Your words point to it: ' + (value.match(/\b(429|throttl\w*|rate.?limit|spike|burst|flash sale|hours|overnight|soak|endurance|leak|break\w*|capacity|headroom|sale|peak|launch|campaign|event|season|smoke|sanity)\b/i)?.[0] ?? 'the wording') + '.'
        : nextSteps.length === 1 && !prose ? 'A single address is best checked first with one user.' : 'A release check at normal traffic is the usual starting point; pick another if it fits better.')
      if (!purpose) notes.push({ ok: true, text: `Picked “${TEST_INTENTS[picked].label}”` + (usersShape ? ' from your load profile' : purposeFromWords(value) ? ' from your words' : ' as a starting point') })
      if (!nextSteps.length) nextSteps = steps
      if (!nextSteps.length) notes.push({ ok: false, text: 'No requests yet. Add them in Requests, or drop an API description.' })
      if (!nextTarget) notes.push({ ok: false, text: 'No site address yet. Add it in Requests.' })
      const rateStated = prose && RATE_WORDS.test(value)
      const assumed = prose && !rateStated && nextUsers > 0
      if (assumed) nextRate = nextUsers
      setRateAssumed(assumed)
      setTarget(nextTarget); setSteps(nextSteps); setRate(nextRate)
      applyPurpose(picked, nextRate)
      if (nextSeconds > 0) setSeconds(nextSeconds)
      if (nextUsers > 0) setUsers(nextUsers)
      // Rules from the notes replace the template's rules on the same measure; the others stay suggested.
      if (nextMust) {
        const given = new Set(thresholdsFrom(nextMust).map(rule => rule.metric))
        const template = intentTemplateText(picked, TEST_INTENTS[picked].workload.kind === 'rate' ? nextRate : null).split('\n')
          .filter(line => line.trim() && !thresholdsFrom(line).some(rule => given.has(rule.metric)))
        setMust([...template, ...nextMust.split('\n')].join('\n'))
      }
      setShape(local && (local.stages || local.think) ? { stages: local.stages, think: local.think } : null)
      setReadSeq(n => n + 1)
      if (!name) { setName(suggestTestName(TEST_INTENTS[picked].label, nextSteps)); nameAuto.current = true }
      setConfirmed(new Set())
      setFound(notes); setNotesOpen(false)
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
  // A chosen or dropped file is read straight away.
  useEffect(() => { if (file) void readRef.current() }, [file])

  // A new test's page survives a reload: saved in this browser until the plan is drafted.
  const draftKey = newTestDraftKey(projectId)
  const drafted = useRef(false)   // once a plan exists, the page is not an unfinished new test
  useEffect(() => {
    if (!draftKey || drafted.current || (!found && !text.trim() && !name.trim())) return
    const timer = window.setTimeout(() => {
      if (drafted.current) return
      try { localStorage.setItem(draftKey, JSON.stringify({ name, nameAuto: nameAuto.current, rateAssumed, text, target, purpose, steps, must, rate, users, seconds, shape, data, setupNotes, why, leftOut, needs, found: Boolean(found) })) } catch { /* private window */ }
    }, 400)
    return () => window.clearTimeout(timer)
  }, [draftKey, found, text, target, purpose, steps, must, rate, rateAssumed, users, seconds, shape, data, setupNotes, why, name, leftOut, needs])

  const readiness = useMemo(() => {
    const items: { card: Card, text: string }[] = []
    if (!name.trim()) items.push({ card: 'question', text: 'Name the test' })
    if (!target) items.push({ card: 'requests', text: 'Add the site address' })
    else { try { const u = new URL(target); if (!['http:', 'https:'].includes(u.protocol)) throw Error() } catch { items.push({ card: 'requests', text: 'Fix the site address' }) } }
    if (!steps.length) items.push({ card: 'requests', text: 'Add at least one request' })
    steps.forEach((s, i) => { if (s.body.trim()) { try { JSON.parse(s.body) } catch { items.push({ card: 'requests', text: `Request ${i + 1}: the body is not valid JSON` }) } } })
    if (intent?.workload.kind === 'rate' && !(rate > 0)) items.push({ card: 'traffic', text: 'Set the requests per second' })
    if (!(users >= 1)) items.push({ card: 'traffic', text: 'Set at least 1 virtual user' })
    if (intent?.workload.kind !== 'arrival-steps' && !(seconds >= 1)) items.push({ card: 'traffic', text: 'Set the duration in seconds' })
    else if (intent?.workload.kind === 'rate' && seconds < 5) items.push({ card: 'traffic', text: 'Run for at least 5 seconds so the rate can ramp up and hold' })
    if (steps.some(s => /<[A-Z_]*REDACTED>/.test(s.body))) items.push({ card: 'requests', text: 'Replace hidden values (<…REDACTED>) with safe test values' })
    if (missingColumns(needs, data).length) items.push({ card: 'data', text: 'Add a test account for signing in' })
    if (!must.trim()) items.push({ card: 'must', text: 'Add at least one requirement' })
    return items
  }, [name, target, steps, rate, must, intent, users, seconds, needs, data])

  /** What was tried: an edit to any request after Try means its journey no longer applies. */
  function stepsKey(list: Step[]) {
    return JSON.stringify(list.map(st => [st.method, st.path, st.body, st.headers, st.checks]))
  }

  // The notes' ramp stages apply while the Traffic card still says the same users and length of time.
  const stagesFit = Boolean(shape?.stages && intent?.workload.kind === 'preset' && PRESETS[intent.workload.preset][0] === 'ramp' && !PRESETS[intent.workload.preset][3]
    && shape.stages.reduce((sum, [s]) => sum + s, 0) === seconds && Math.max(...shape.stages.map(([, u]) => u)) === users)
  const fromNotesLine = [stagesFit && shape?.stages ? stagesText(shape.stages) : '', shape?.think ? thinkText(shape.think) + ' between steps' : ''].filter(Boolean).join(' · ')

  function planFields(): Record<string, unknown> {
    if (!purpose) throw new Error('Pick what the test should prove.')
    const workload = TEST_INTENTS[purpose].workload
    const traffic: Record<string, unknown> = { max_users: users, duration_seconds: seconds }
    if (workload.kind === 'preset') {
      const [profile, , , executor] = PRESETS[workload.preset]
      traffic.profile_type = profile
      if (executor) traffic.executor_options = { executor }
      else if (stagesFit && shape?.stages) traffic.stages = shape.stages.map(([duration_seconds, target_users]) => ({ duration_seconds, target_users }))
    } else if (workload.kind === 'rate') Object.assign(traffic, { target_request_rate: rate, ramp_request_rate: true })
    else traffic.executor_options = { executor: 'ramping-arrival-rate', start_rate: workload.startRate,
      rate_stages: workload.stages.map(([duration_seconds, target_rate]) => ({ duration_seconds, target_rate })) }
    if (shape?.think) traffic.think_time = { min_seconds: shape.think[0], max_seconds: shape.think[1] }
    return {
        test_name: name.trim(), target_base_url: new URL(target).origin, test_intent: purpose,
        goal: (setupNotes.trim() || (/^(?:(?:\$\s*)?curl|https?:\/\/\S+$)/.test(text.trim()) ? '' : text.trim()) || TEST_INTENTS[purpose].question).slice(0, 2000),
        ...(thresholdsFrom(must).length ? { thresholds: thresholdsFrom(must) } : {}),
        success_criteria: must.split('\n').map(line => line.trim()).filter(Boolean).slice(0, 30),
        endpoints: steps.map((step, i) => withSuggested(step, steps.slice(0, i).map(x => x.path), data)).map(s => ({ method: s.method, ...splitPath(s.path), example_body: s.body.trim() ? bodyWithSources(s) ?? parseBody(s.body) : null,
          ...(s.checks.length ? { assertions: s.checks.map(toAssertion) } : {}),
          ...(s.headers.some(([k]) => k.trim()) ? { headers: Object.fromEntries(s.headers.filter(([k]) => k.trim())) } : {}),
          ...evidenceFields(s) })),
        ...traffic,
      }
  }

  async function review(extra: Record<string, unknown> = {}): Promise<string> {
    if (!purpose || readiness.length) { setEditing(readiness[0]?.card ?? 'question'); return readiness[0]?.text ?? 'Pick what the test should prove.' }
    setBusy(true); setError('')
    try {
      const fields = planFields()
      if (tried && tried.key === stepsKey(steps) && !extra.explored_journeys) fields.explored_journey = { ...(tried.journey as object), name: name.trim() || 'Main journey' }
      // A journey rate from the traffic replaces the purpose's own load settings.
      if (extra.target_iteration_rate) for (const key of ['executor_options', 'target_request_rate', 'ramp_request_rate', 'profile_type']) delete fields[key]
      try { if (draftKey) localStorage.removeItem(draftKey) } catch { /* private window */ }
      drafted.current = true
      // A suggested name that is already taken gets the next free number; a typed one is the tester's to change.
      for (let attempt = 1; ; attempt++) {
        const testName = attempt === 1 ? name.trim() : name.trim() + ' ' + attempt
        try {
          await draftFromDescribe({ ...fields, test_name: testName, ...extra }, data,
            { name: testName, target, purpose, steps, must, rate, users, seconds, data, setupNotes, why, drafted: true })
          if (testName !== name.trim()) setName(testName)
          return ''
        } catch (reason) {
          if (!nameAuto.current || attempt >= 9 || !/already exists/i.test((reason as Error).message)) {
            if (/already exists/i.test((reason as Error).message)) document.getElementById('describeStartName')?.focus()
            throw reason
          }
        }
      }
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
  const trafficLine = !intent ? '' : intent.workload.kind === 'rate' ? `${rate} requests per second, ramped up, held and ramped down over ${seconds >= 120 ? Math.round(seconds / 60) + ' min' : seconds + ' s'} · up to ${users} virtual users`
    : intent.workload.kind === 'arrival-steps' ? `Journey starts rise in steps to ${Math.max(...intent.workload.stages.map(s => s[1]))} per second over ${seconds} s`
      : `${plural(users, 'virtual user')} for ${seconds >= 120 ? Math.round(seconds / 60) + ' min' : seconds + ' s'} (${intent.workload.preset.toLowerCase()} shape)`

  const okFound = (found || []).filter(item => item.ok), warnFound = (found || []).filter(item => !item.ok)
  const ruleLines = must.split('\n').filter(line => line.trim())
  const sentence = useMemo(() => !found || !intent ? null : testSentence({
    kind: intent.workload.kind, rate, users, seconds, steps, target, rules: thresholdsFrom(must),
    peakStartsPerSecond: intent.workload.kind === 'arrival-steps' ? Math.max(...intent.workload.stages.map(st => st[1])) : undefined,
  }), [found, intent, rate, users, seconds, steps, target, must])
  const goTo = (card: Card) => {
    setEditing(card); setConfirmed(current => new Set(current).add(card))
    window.setTimeout(() => document.querySelector(`.ds-card[data-card="${card}"]`)?.scrollIntoView({ block: 'center', behavior: 'smooth' }), 0)
  }
  /** Try's journey becomes the page's requests, in the order that worked; Review stays one click away. */
  const keepJourney = async (journey: unknown) => {
    const tried = (journey as { steps?: { method: string, path: string, body?: unknown, headers?: Record<string, string>, query_params?: Record<string, string> }[] }).steps || []
    if (!tried.length) return 'The journey has no steps to keep.'
    setSteps(tried.map(st => {
      const query = new URLSearchParams(st.query_params || {}).toString()
      const headers = Object.fromEntries(Object.entries(st.headers || {}).filter(([k]) => !/^(authorization|cookie)$/i.test(k)))
      return { ...stepFromRead({ method: st.method, path: st.path + (query ? '?' + query : ''), body: st.body ?? null, headers, why: 'Worked on your site.' }), confirmed: true }
    }))
    setOpenStep(null); setExploreOpen(false); setEditing(null)
    setConfirmed(current => new Set(current).add('requests'))
    return ''
  }
  const collapsed = Boolean(found) && !notesOpen

  return <section className="describe-start" aria-labelledby="describeStartTitle" data-read={found ? 'yes' : undefined}>
    <div className="ds-main">
    <div className="card ds-box" data-collapsed={collapsed || undefined}>
      <h3 id="describeStartTitle" className="sr-only">Start with what you have</h3>
      <div className="ds-box-head">
        <label className="ds-name">Test name <input id="describeStartName" value={name} onChange={event => { setName(event.target.value); nameAuto.current = false }} placeholder="Suggested after Read input" /></label>
        {collapsed && <button type="button" className="btn ghost sm ds-edit-notes" onClick={() => { setNotesOpen(true); window.setTimeout(() => document.getElementById('describeStartInput')?.focus(), 0) }}>Edit what you gave</button>}
      </div>
      {collapsed && <p className="ds-notes-line"><span className="ds-label">You gave</span>{file ? <span className="ds-file">{file.name}</span> : <q>{text.trim() || 'a template'}</q>}</p>}
      <div className="ds-compose" hidden={collapsed}>
        <div className={'ds-drop' + (over ? ' is-over' : '')} onDragOver={event => { event.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)} onDrop={onDrop}>
          <textarea id="describeStartInput" aria-label="URL, cURL commands or notes" value={text} onChange={event => setText(event.target.value)}
            onKeyDown={event => { if (event.key === 'Enter' && (event.metaKey || event.ctrlKey)) { event.preventDefault(); void read() } }}
            placeholder="Paste a URL, cURL commands or notes, or drop a file. For example: people browse products, add to cart and order during a sale." />
          <div className="ds-files">
            {file ? <span className="ds-file">{file.name} <button type="button" aria-label={'Remove ' + file.name} onClick={() => setFile(null)}>×</button></span>
              : <span className="ds-kinds">Or drop a file: {FILE_KINDS.map(kind => <span key={kind} className="ds-kind">{kind}</span>)}</span>}
            <span className="ds-files-actions">
              <button type="button" className="btn ghost sm" onClick={() => fileInput.current?.click()}>Choose a file</button>
              <button type="button" className="btn" id="describeStartRead" onClick={() => void read()} disabled={reading} aria-keyshortcuts="Control+Enter Meta+Enter">{reading ? 'Reading…' : 'Read input'}</button>
            </span>
            <input ref={fileInput} type="file" hidden accept=".json,.yaml,.yml,.har,.jmx,.curl,.txt" onChange={event => setFile(event.target.files?.[0] ?? null)} />
          </div>
        </div>
        <p className="hint ds-auto">A URL or cURL command is read as you type. Notes are read when you click Read input or press Ctrl+Enter; they go to your AI provider. Nothing is sent to your site.</p>
        <div className="ds-purpose">
          <span className="ds-label" id="dsPurposeLabel">Optional: what should it prove?</span>
          <div className="ds-chips" role="group" aria-labelledby="dsPurposeLabel">
            {TEST_INTENT_ORDER.map(id => <button key={id} type="button" className="ds-chip" aria-pressed={purpose === id}
              title={TEST_INTENTS[id].question} onClick={() => applyPurpose(id)}>{TEST_INTENTS[id].label}</button>)}
          </div>
        </div>
        {!found && <p className="ds-examples"><span className="ds-label">Or start from an example</span><span className="ds-templates">{TEMPLATES.map(([label, , id, reqs]) => <button key={label} type="button" className="btn ghost sm" onClick={() => {
            setSteps(reqs.map(([m, p, b]) => newStep(m, p, b))); applyPurpose(id); setWhy('From the “' + label + '” template.')
            if (!name) setName(label); setConfirmed(new Set()); setOpenStep(null); setNotesOpen(false)
            setFound([{ ok: true, text: `Started from the “${label}” template: ${plural(reqs.length, 'request')}` }, ...(target ? [] : [{ ok: false, text: 'Add your site address in Requests.' }])])
          }}>{label}</button>)}</span></p>}
      </div>
      {error && <p className="note err" role="alert">{error}</p>}
    </div>

    {found && <div className="card ds-test" aria-labelledby="describeTestTitle">
      <div className="ds-test-head"><h3 id="describeTestTitle">Your test</h3><p className="hint">Suggested values are marked. Change anything; nothing is sent until you try it.</p></div>
      <div className="ds-found" aria-live="polite">
        {okFound.length > 0 && <details className="ds-found-more"><summary><span className="ds-dot is-ok" aria-hidden="true" />{okFound[0].text}{okFound.length > 1 && <span className="ds-more"> · {okFound.length - 1} more</span>}</summary>
          {okFound.length > 1 && <ol>{okFound.slice(1).map((item, index) => <li key={index}><span className="ds-dot is-ok" aria-hidden="true" />{item.text}</li>)}</ol>}</details>}
        {warnFound.length > 0 && <ul className="ds-found-warn">{warnFound.map((item, index) => <li key={index} className="is-warn"><span className="ds-dot is-warn" aria-hidden="true" />{item.text}</li>)}</ul>}
      </div>

      {intent && <>
      <div className="ds-card" data-card="question"><h4>Question{suggested('question')}</h4>
        <div><strong>{intent.question}</strong><p className="hint">{intent.reportAnswers}</p>
          {why && <details className="ds-why"><summary>Why this?</summary>{why}</details>}</div>{editButton('question')}
        {editing === 'question' && <div className="ds-editor ds-options">{TEST_INTENT_ORDER.map(id => <button key={id} type="button" className="ds-option" aria-pressed={purpose === id}
          onClick={() => applyPurpose(id)}><b>{TEST_INTENTS[id].label}</b>{TEST_INTENTS[id].question}</button>)}</div>}
      </div>

      <div className="ds-card" data-card="requests"><h4>Requests{steps.length > 0 && steps.every(st => st.confirmed) ? <span className="ds-confirmed-tag">Confirmed on your site</span> : suggested('requests')}</h4>
        <div>{steps.length ? <ol className="ds-journey">{steps.map((s, i) => <li key={i}><button type="button" className="ds-step" aria-pressed={openStep === i} onClick={() => setOpenStep(openStep === i ? null : i)}
            title={s.confirmed ? 'Worked on your site. Open this request: body, data and checks' : 'Open this request: body, data and checks'} data-confirmed={s.confirmed || undefined}><code>{s.method}</code>{s.path || '/'}{s.confirmed && <span className="ds-confirmed" aria-label="worked on your site"> ✓</span>}{s.checks.length > 0 && <small> · {s.checks.length} check{s.checks.length === 1 ? '' : 's'}</small>}</button></li>)}</ol>
            : <p className="hint">No requests yet</p>}
          <p className="hint ds-on">{target ? <>On <b>{target}</b> · click a request to set its data and checks</> : 'No site address yet'}</p>
          {uses.length > 0 && <p className="ds-saves">Uses {uses.join(' · ')}</p>}
          <div className="ds-request-meta">
            {steps.some(st => st.reason) && <details className="ds-why ds-reasons"><summary>Why these requests?</summary>
              <ol>{steps.map((st, i) => <li key={i}><code>{st.method}</code> {st.path}<span>{st.reason || 'Added by you.'}</span></li>)}</ol></details>}
            {leftOut.length > 0 && <details className="ds-left-out"><summary>Left out ({leftOut.length})</summary>
              <ul>{leftOut.map((item, i) => <li key={item.method + item.path}><code>{item.method}</code> <span className="ds-left-path">{item.path}</span>
                <span className="ds-left-reason">{item.reason}</span>
                {item.reason === 'Not in your notes' && <button type="button" className="btn ghost sm" aria-label={`Add ${item.method} ${item.path}`} onClick={() => {
                  setSteps(current => [...current, { ...newStep(item.method as Method, withValueTokens(item.path)), reason: 'Added by you.' }])
                  setLeftOut(current => current.filter((_, j) => j !== i))
                }}>Add</button>}</li>)}</ul></details>}
          </div>
          {tryNote && tried?.key === stepsKey(steps) && <p className="ds-try-note" role="status">{tryNote}</p>}
          {steps.length > 0 && <div className="btnrow ds-tries">
            {openStep == null && <button type="button" className="btn ghost sm" onClick={() => { setExploreOpen(false); setOpenStep(Math.max(0, steps.findIndex(s => s.method !== 'GET'))) }}>{copy.tryRequest}</button>}
            <button type="button" className="btn ghost sm" onClick={() => { setOpenStep(null); setExploreOpen(true) }}>Try them on my site</button></div>}</div>{editButton('requests')}
        {openStep != null && steps[openStep] && <div className="ds-card-panel">
          <RequestPanel key={readSeq + ':' + openStep} step={steps[openStep]} index={openStep} target={target} data={data}
            earlierPaths={steps.slice(0, openStep).map(s => s.path)} onClose={() => setOpenStep(null)}
            onChange={next => setSteps(current => current.map((s, i) => i === openStep ? next : s))} /></div>}
        {exploreOpen && steps.length > 0 && <section className="ds-card-panel ds-try" aria-labelledby="dsTryTitle">
          <header className="ds-try-head">
            <div><h5 id="dsTryTitle">Try them on my site</h5>
              <p className="hint">Sends each of the {plural(steps.length, 'request')} once to {(() => { try { return new URL(target).host } catch { return 'your site' } })()} and keeps what works.</p></div>
            <button type="button" className="btn ghost sm" onClick={() => setExploreOpen(false)}>Close</button>
          </header>
          <ExplorePanel bare input={() => {
              let origin: string
              try { origin = new URL(target).origin } catch { throw new Error('Enter the site address first, for example https://staging.example.com.') }
              if (!steps.length) throw new Error('Add the requests to try first.')
              return { target: origin, endpoints: steps.map(s => ({ method: s.method, ...splitPath(s.path), example_body: parseBody(s.body),
                ...(s.headers.some(([k]) => k.trim()) ? { headers: Object.fromEntries(s.headers.filter(([k]) => k.trim())) } : {}) })) }
            }} account={tryAccount} accountColumns={data?.fields} accountFile={data && !missingColumns(needs, data).length && needs.length ? { id: data.data_file_id, name: data.filename } : undefined} siteKind={siteKindFor(currentProjectEnvironment())}
              allowWrites={steps.some(st => st.method !== 'GET')}
              onResult={result => {
                const ok = confirmedSteps(steps, result.records)
                setSteps(current => current.map((st, i) => ({ ...st, confirmed: ok.has(i) })))
                setTried(result.journey && ok.size === steps.length ? { journey: result.journey, key: stepsKey(steps) } : null)
                // Everything worked: close the editor so the Requests card shows the confirmed steps.
                if (ok.size === steps.length && steps.length) { setExploreOpen(false); if (editing === 'requests') setEditing(null); setTryNote(`All ${plural(steps.length, 'request')} worked on your site. Review uses what Try learned.`) }
                else setTryNote('')
              }}
              onUseJourney={keepJourney}
              useJourney={{ label: 'Keep these steps', busy: 'Keeping…', hint: 'Replaces the requests above with the ones that worked, in the order that worked. Review stays one click away.' }}
              onUseTransactions={(journeys, rate) => review({ explored_journeys: journeys, ...(rate ? { target_iteration_rate: rate, max_users: Math.max(users, rate * 2) } : {}) })} />
          <p className="hint ds-try-edit">Need to fix a request first? <button type="button" className="btn ghost sm" onClick={() => setEditing('requests')}>Change requests</button></p>
        </section>}
        {editing === 'requests' && <div className="ds-editor">
          <label className="ds-field">Site address <input value={target} onChange={event => setTarget(event.target.value.trim())} placeholder="https://your-site" /></label>
          {steps.map((s, i) => <div key={i} className="ds-request">
            <select aria-label={'Method of request ' + (i + 1)} value={s.method} onChange={event => updateStep(i, { method: event.target.value as Method })}>{METHODS.map(m => <option key={m}>{m}</option>)}</select>
            <input aria-label={'Path of request ' + (i + 1)} value={s.path} onChange={event => updateStep(i, { path: event.target.value })} />
            <button type="button" className="iconbtn" aria-label={'Remove request ' + (i + 1)} onClick={() => setSteps(current => current.filter((_, j) => j !== i))}>×</button>
            {s.method !== 'GET' && <textarea aria-label={'Example JSON body of request ' + (i + 1)} value={s.body} placeholder="No body" onChange={event => updateStep(i, { body: event.target.value })} />}
          </div>)}
          <div className="btnrow"><button type="button" className="btn ghost sm" onClick={() => setSteps(current => [...current, newStep('GET', '/')])}>+ Add request</button></div>
        </div>}
      </div>

      <div className="ds-card" data-card="data"><h4>Test data{missingColumns(needs, data).length > 0 && <span className="ds-needed">Needed</span>}</h4>
        <div>{missingColumns(needs, data).length > 0 && <form className="ds-account" aria-labelledby="dsAccountTitle" onSubmit={event => {
            event.preventDefault()
            const cell = (v: string) => /[",\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v
            const columns = needs.find(n => n.kind === 'account')?.columns ?? ['email', 'password']
            const values: Record<string, string> = { email: account.email, username: account.email, password: account.password }
            const csv = columns.join(',') + '\n' + columns.map(c => cell(values[c] ?? '')).join(',') + '\n'
            void uploadData(new File([csv], 'test-account.csv', { type: 'text/csv' })).then(() => { setTryAccount({ user: account.email, password: account.password }); setAccount({ email: '', password: '' }) })
          }}>
            <p id="dsAccountTitle"><strong>A test account for signing in</strong> Use an account made for testing, or attach a CSV with
              {' '}{needs.flatMap(n => n.columns).join(' and ')} columns so each virtual user signs in as its own account.</p>
            <label className="ds-field">Email <input type="email" autoComplete="off" value={account.email} onChange={event => setAccount({ ...account, email: event.target.value })} required /></label>
            <label className="ds-field">Password <input type="password" autoComplete="new-password" value={account.password} onChange={event => setAccount({ ...account, password: event.target.value })} required /></label>
            <button type="submit" className="btn sm">Use this account</button>
          </form>}
          {data ? <><strong>{data.filename}</strong> · {plural(data.row_count, 'row')} · columns {data.fields.join(', ')}
          {data.row_count < users && <p className="ds-repeat">{plural(data.row_count, 'row')} for up to {users} users: rows will repeat.{data.mode === 'unique' ? ' “Use each row once” will run out; choose another way.' : ''}</p>}
          <label className="ds-field ds-mode">How rows are used <select value={data.mode} onChange={event => setData({ ...data, mode: event.target.value })}>
            <option value="random">Random rows</option><option value="sequential">Read in order</option><option value="unique">Use each row once</option></select></label></>
          : missingColumns(needs, data).length === 0 && <span className="hint">Each virtual user sends the example values. Attach a CSV of accounts so each user signs in as a different person.</span>}
          {dataError && <p className="note err" role="alert">{dataError}</p>}</div>
        <div className="btnrow">{data && <button type="button" className="btn ghost sm" onClick={() => setData(null)}>Remove</button>}
          <button type="button" className="btn ghost sm" onClick={() => dataInput.current?.click()}>{data ? 'Replace' : 'Attach a CSV'}</button>
          <input ref={dataInput} type="file" hidden accept=".csv,.tsv,.txt,.json,.jsonl" aria-label="Data file" onChange={event => { const f = event.target.files?.[0]; event.target.value = ''; if (f) void uploadData(f) }} /></div>
      </div>

      <div className="ds-card" data-card="traffic"><h4>Traffic{suggested('traffic')}</h4>
        <div className="ds-traffic"><LoadShape intent={purpose!} /><span><strong>{intent.label}:</strong> {trafficLine}{fromNotesLine && <small className="ds-assumed"> From your notes: {fromNotesLine}.</small>}{rateAssumed && intent.workload.kind === 'rate' && <small className="ds-assumed"> Your notes give {users} {users === 1 ? 'person' : 'people'} at once, not a rate, so this assumes about one request per second per person. Change it if you know the real rate.</small>}</span></div>{editButton('traffic')}
        {editing === 'traffic' && <div className="ds-editor ds-numbers">
          {intent.workload.kind === 'rate' && <label className="ds-field">Requests per second <input type="number" min={1} value={rate} onChange={event => { setRate(event.target.valueAsNumber); setRateAssumed(false); setMust(intentTemplateText('peak', event.target.valueAsNumber)) }} /></label>}
          <label className="ds-field">{intent.workload.kind === 'preset' ? 'Virtual users' : 'Most virtual users'} <input type="number" min={1} value={users} onChange={event => setUsers(event.target.valueAsNumber)} /></label>
          {intent.workload.kind !== 'arrival-steps' && <label className="ds-field">Duration (seconds) <input type="number" min={1} value={seconds} onChange={event => setSeconds(event.target.valueAsNumber)} /></label>}
          <p className="hint ds-machine">{machineHint(intent.workload.kind === 'rate' ? rate : null, users)}</p>
          <p className="hint">Exact stages, the k6 executor and traffic from a log stay in Review under Load and pass rules.</p>
        </div>}
      </div>

      <div className="ds-card" data-card="must"><h4>Must pass{suggested('must')}</h4>
        <div><ul className="ds-must">{ruleLines.map((line, i) => <li key={i}>{line}
          {(() => {
            const how = measurability(line, intent.workload.kind === 'rate' ? rate : null)
            return how === 'measured' ? <span className="ds-linked">will be measured</span>
              : how === 'response' ? <span className="ds-unlinked">needs a response check; Review links it</span>
                : <span className="ds-unlinked">no number to measure; add one such as "p95 under 800 ms"</span>
          })()}</li>)}</ul></div>{editButton('must')}
        {editing === 'must' && <div className="ds-editor"><textarea aria-label="Requirements, one per line" value={must} onChange={event => setMust(event.target.value)} />
          <p className="hint">One requirement per line, in plain words. PerfAgent links each to a check or pass rule; Review shows any it cannot measure.</p></div>}
      </div>
      </>}
    </div>}
    </div>

    <aside className="ds-rail ds-footer" aria-label="Your test so far">
      <h3 className="ds-rail-title">Your test so far</h3>
      <Bench parts={sentence} shape={purpose ? SHAPES[shapeKey(purpose)] : undefined} target={intent?.workload.kind === 'rate' ? `${rate} req/s` : undefined}
        onPart={part => goTo(part === 'target' ? 'requests' : part)} />
      <div className="ds-rail-status">
        <p role="status">{!found ? 'Nothing read yet. Paste or drop something, then Read input.' : readiness.length ? <><span className="ds-label">To do</span>{readiness.map((item, i) => <button key={i} type="button" onClick={() => goTo(item.card)}>{item.text}</button>)}</>
          : <><b>{plural(steps.length, 'request')}</b> · <b>{plural(ruleLines.length, 'requirement')}</b>
            {/* The detail is its own line, so a wrap never starts a line with a separator. */}
            <span className="ds-rail-detail">
            {uses.some(u => u.includes('earlier reply')) && <>{plural(uses.filter(u => u.includes('earlier reply')).length, 'value')} from earlier replies to confirm on your site · </>}
            {(['question', 'requests', 'traffic', 'must'] as Card[]).filter(c => !confirmed.has(c)).length > 0 && <>{(['question', 'requests', 'traffic', 'must'] as Card[]).filter(c => !confirmed.has(c)).length} suggested · </>}ready to review</span></>}</p>
        <button type="button" className="btn" id="describeStartReview" disabled={busy || !found} onClick={() => void review()}>{busy ? 'Drafting…' : 'Review test plan'}</button>
      </div>
    </aside>
  </section>
}
