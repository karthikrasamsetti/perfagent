import { useId, useState } from 'react'
import { ApiError, requestJson } from '../../api/client'
import { describeRequests, planFromExploration } from '../../workspace/controller'
import { TransactionsPanel } from './TransactionsPanel'

export type SiteKind = 'test' | 'staging' | 'production'
interface ExploreRecord {
  method: string; path: string; url: string; status: number | null; ms?: number; outcome?: string
  request: { headers: Record<string, string>; query: Record<string, string>; body: unknown }
  response?: { content_type: string; body: string }
}
interface Skipped { method: string; path: string; reason: string }
interface JourneyStep {
  name: string; method: string; path: string; once_per_user?: boolean
  extract?: { var: string }[]; headers?: Record<string, string>
}
export interface Exploration {
  requests_sent: number; worked: number; records: ExploreRecord[]; captured: string[]
  failed: Skipped[]; not_tried: Skipped[]; journey: { name: string; steps: JourneyStep[] } | null
  site_kind: SiteKind; writes_allowed: boolean
}

const SITE_KINDS: [SiteKind, string, string][] = [
  ['test', 'Test', 'A test copy of the site'],
  ['staging', 'Staging', 'A pre-release copy'],
  ['production', 'Production', 'The live site: reads only'],
]

function tone(status: number | null) {
  if (status === null) return 'fail'
  return status < 300 ? 'pass' : status < 500 ? 'warn' : 'fail'
}

function pretty(value: unknown) {
  if (value === null || value === undefined || value === '') return '—'
  if (typeof value === 'string') {
    try { return JSON.stringify(JSON.parse(value), null, 2) } catch { return value }
  }
  return JSON.stringify(value, null, 2)
}

function Record({ record, index }: { record: ExploreRecord; index: number }) {
  const [open, setOpen] = useState(false)
  const id = useId()
  const headers = Object.keys(record.request.headers || {}).length ? record.request.headers : null
  const query = Object.keys(record.request.query || {}).length ? record.request.query : null
  return (
    <li className={`explore-record is-${tone(record.status)}`}>
      <button type="button" className="explore-record-row" aria-expanded={open} aria-controls={id} onClick={() => setOpen(!open)}>
        <span className="explore-step-number" aria-hidden="true">{index + 1}</span>
        <span className="explore-status">{record.status ?? 'No reply'}</span>
        <code className="explore-request-line"><b>{record.method}</b> {record.url}</code>
        <span className="explore-outcome">{record.outcome}</span>
        {record.ms !== undefined && <span className="explore-ms">{Math.round(record.ms)} ms</span>}
      </button>
      {open && <div className="explore-record-detail" id={id}>
        <section aria-label="Request sent">
          <h6>Sent</h6>
          {headers && <><small>Headers</small><pre>{pretty(headers)}</pre></>}
          {query && <><small>Query</small><pre>{pretty(query)}</pre></>}
          <small>Body</small><pre>{pretty(record.request.body)}</pre>
        </section>
        <section aria-label="Reply received">
          <h6>Reply{record.response?.content_type ? ` · ${record.response.content_type.split(';')[0]}` : ''}</h6>
          <pre>{record.response ? pretty(record.response.body) : 'No reply'}</pre>
        </section>
      </div>}
    </li>
  )
}

/** Let PerfAgent try Describe's requests against the site and build a working journey (G2). */
type Input = { target: string; endpoints: unknown[] }
/** Explore the requests once each. Without props it reads the older Describe form; the new
 * Describe page passes its own requests and drafts through its own handlers. */
export function ExplorePanel({ input: readInput, onUseJourney, onUseTransactions, account: given, accountColumns, accountFile, siteKind, allowWrites, onResult, useJourney, bare }: {
  input?: () => Input, onUseJourney?: (journey: unknown) => Promise<string>,
  /** The journey button's words when it keeps the steps on the page instead of opening Review. */
  useJourney?: { label: string, busy: string, hint: string },
  onUseTransactions?: (journeys: unknown[], rate: number | null) => Promise<string>,
  /** The test account from the Describe page, so the tester does not type it twice. */
  account?: { user: string, password: string },
  /** Account fields that are data-file columns: the journey sends ${column} for them. */
  accountColumns?: string[],
  /** The attached test-data file: Try signs in with its first row when no account is typed. */
  accountFile?: { id: string, name: string },
  /** Inside a panel that already has its own title: drop the heading and intro. */
  bare?: boolean,
  /** Starting choices from the project (its environment) and the journey (writes it needs). */
  siteKind?: SiteKind, allowWrites?: boolean,
  onResult?: (result: Exploration) => void,
} = {}) {
  // Each mounted panel (Quick start and the Manual form) needs its own radio group.
  const siteGroup = useId() + '-site'
  const [site, setSite] = useState<SiteKind>(siteKind ?? 'test')
  const [writes, setWrites] = useState(allowWrites ?? false)
  const [user, setUser] = useState(given?.user ?? '')
  const [password, setPassword] = useState(given?.password ?? '')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [result, setResult] = useState<Exploration | null>(null)
  const [explored, setExplored] = useState<unknown[]>([])
  const writesAllowed = writes && site !== 'production'
  const [drafting, setDrafting] = useState(false)
  const [draftError, setDraftError] = useState('')
  const draftFromJourney = async () => {
    if (!result?.journey) return
    setDraftError(''); setDrafting(true)
    try {
      const problem = await (onUseJourney ?? planFromExploration)(result.journey)
      if (problem) setDraftError(problem)
    } finally { setDrafting(false) }
  }

  const explore = async () => {
    setError('')
    let input: { target: string; endpoints: unknown[] }
    try { input = (readInput ?? describeRequests)() } catch (problem) { setError((problem as Error).message); return }
    setExplored(input.endpoints)
    const account: Record<string, string> = {}
    if (user.trim()) for (const key of ['email', 'username', 'login', 'user']) account[key] = user.trim()
    if (password) account.password = password
    setBusy(true)
    try {
      const found = await requestJson<Exploration>('/api/explore', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ target_base_url: input.target, endpoints: input.endpoints, account,
          ...(accountColumns?.length ? { account_columns: accountColumns.filter(c => c in account) } : {}),
          ...(!Object.keys(account).length && accountFile ? { data_file_id: accountFile.id } : {}),
          site_kind: site, allow_writes: writesAllowed }),
      })
      setResult(found)
      onResult?.(found)
    } catch (problem) {
      setResult(null)
      setError(problem instanceof ApiError ? problem.message : 'The requests could not be tried. Check the target and try again.')
    } finally { setBusy(false) }
  }

  const failed = result?.failed.length ?? 0
  const skipped = result?.not_tried.length ?? 0
  return (
    <section className="explore-panel" id="explorePanel" aria-labelledby={bare ? undefined : "exploreTitle"}>
      {!bare && <header>
        <h4 id="exploreTitle">Let PerfAgent try these requests</h4>
        <p className="hint">PerfAgent sends each request once, reads the reply, fixes what it can (sign-in, a missing header, the order requests must run in) and keeps returned IDs for later requests. Nothing is sent until you choose Try.</p>
      </header>}
      <div className="explore-controls">
        <fieldset className="explore-site">
          <legend>What kind of site is this?</legend>
          <div className="explore-site-options">
            {SITE_KINDS.map(([value, label, help]) => (
              <label key={value} className={site === value ? 'is-selected' : ''}>
                <input type="radio" name={siteGroup} value={value} checked={site === value} onChange={() => setSite(value)} />
                <span><strong>{label}</strong><small>{help}</small></span>
              </label>))}
          </div>
        </fieldset>
        <label className="explore-writes">
          <input type="checkbox" id="exploreWrites" checked={writesAllowed} disabled={site === 'production'}
            onChange={event => setWrites(event.target.checked)} />
          <span>Allow requests that create or change data
            <small>{site === 'production' ? 'Never on a production site.' : 'Such as creating a cart or placing an order. Sign-in is always allowed; deletes and resets are never sent.'}</small></span>
        </label>
        {accountFile && !user.trim() && !password && <p className="hint" id="exploreAccountFromFile">Signs in with the first account in {accountFile.name}. Type an account below to use a different one.</p>}
        <div className="explore-account">
          <label>Test account email or username
            <input id="exploreUser" value={user} autoComplete="off" onChange={event => setUser(event.target.value)} placeholder="user001@practice.test" /></label>
          <label>Password
            <input id="explorePassword" type="password" value={password} autoComplete="new-password" onChange={event => setPassword(event.target.value)} /></label>
        </div>
        <button type="button" className="btn" id="exploreRun" disabled={busy} onClick={() => void explore()}>
          {busy ? 'Trying, one request at a time…' : 'Try these requests'}</button>
      </div>
      {error && <p className="note err" role="alert">{error}</p>}
      {result && <div className="explore-results" id="exploreResults" aria-live="polite">
        <dl className="explore-summary">
          <div><dt>Requests sent</dt><dd>{result.requests_sent}</dd></div>
          <div className="is-pass"><dt>Worked</dt><dd>{result.worked}</dd></div>
          <div className={failed ? 'is-warn' : ''}><dt>Did not work</dt><dd>{failed}</dd></div>
          <div><dt>Not tried</dt><dd>{skipped}</dd></div>
        </dl>
        <h5>Requests and replies</h5>
        <p className="hint">Open a request to see exactly what was sent and what came back. Passwords and tokens are hidden.</p>
        <ol className="explore-records">{result.records.map((record, index) => <Record key={index} record={record} index={index} />)}</ol>
        {(failed > 0 || skipped > 0) && <div className="explore-issues">
          {failed > 0 && <div><h5>Did not work</h5><ul>{result.failed.map(item =>
            <li key={item.method + item.path}><code>{item.method} {item.path}</code><span>{item.reason}</span></li>)}</ul></div>}
          {skipped > 0 && <div><h5>Not tried</h5><ul>{result.not_tried.map(item =>
            <li key={item.method + item.path}><code>{item.method} {item.path}</code><span>{item.reason}</span></li>)}</ul></div>}
        </div>}
        {result.journey ? <div className="explore-journey">
          <h5>The journey PerfAgent built</h5>
          <ol>{result.journey.steps.map(step => (
            <li key={step.name}>
              <code>{step.method} {step.path}</code>
              {step.once_per_user && <span className="explore-tag">Once per virtual user</span>}
              {(step.extract || []).map(rule => <span key={rule.var} className="explore-tag is-keeps">Keeps {rule.var}</span>)}
            </li>))}</ol>
          <div className="explore-use">
            <button type="button" className="btn" id="exploreUseJourney" disabled={drafting} onClick={() => void draftFromJourney()}>
              {drafting ? useJourney?.busy ?? 'Opening Review…' : useJourney?.label ?? 'Use this journey'}</button>
            <small>{useJourney?.hint ?? 'Opens Review with these steps and your traffic settings. Nothing runs until you approve.'}</small>
          </div>
          {draftError && <p className="note err" role="alert" id="exploreDraftError">{draftError}</p>}
          <TransactionsPanel journey={result.journey} endpoints={explored} onUse={onUseTransactions} />
        </div> : <p className="note warn">No request worked, so there is no journey yet. Open the requests above to see why.</p>}
      </div>}
    </section>
  )
}
