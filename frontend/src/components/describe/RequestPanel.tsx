/* One request in the new Describe page (P3): where each body value comes from (layout A
 * with the per-user preview of layout C), checks from a real reply (layout 2), and More.
 * Sources become plan tokens: ${column}, ${randomEmail}, ${uuid}, ${randomInt(a,b)},
 * or ${name} for a value from an earlier reply (the planner captures it). */
import { useRef, useState } from 'react'
import { requestJson } from '../../api/client'
import { sampleDescribeRequest } from '../../workspace/controller'
import { hostOf } from './GuidedPostForm'
import type { Sample } from './SampleExchange'

export type Source =
  | { kind: 'keep' } | { kind: 'data', column: string }
  | { kind: 'gen', gen: Gen, a?: string, b?: string } | { kind: 'resp', name: string }
export type Gen = 'randomEmail' | 'uuid' | 'randomInt' | 'randomString' | 'timestamp' | 'sequential' | 'randomFrom'
export type Check = { kind: 'status', value: string } | { kind: 'json_path', path: string, op: 'exists' }
export type DataFile = { data_file_id: string, filename: string, fields: string[], row_count: number, sample_rows: Record<string, unknown>[], mode: string }
export type Step = { method: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE', path: string, body: string,
  sources: Record<string, Source>, checks: Check[], headers: [string, string][], why: Record<string, string> }

export const GENS: [Gen, string][] = [['randomEmail', 'Random test email'], ['uuid', 'Unique ID (UUID)'], ['randomInt', 'Number between'],
  ['randomString', 'Random text'], ['timestamp', 'Current time'], ['sequential', 'Counter, unique per user'], ['randomFrom', 'One of a list']]
const TRY_GENERATORS: Partial<Record<Gen, string>> = { uuid: 'uuid', randomEmail: 'randomEmail', timestamp: 'timestamp' }
const UNIQUE = /email|username|idempot|reference|order_?id|nonce|request_?id|signup|sku_code/i
const SECRET = /pass|secret|token|api_?key/i

/** Leaves of a JSON object as [dotted path, value]. */
export function leaves(value: unknown, prefix = ''): [string, unknown][] {
  if (value && typeof value === 'object' && !Array.isArray(value))
    return Object.entries(value).flatMap(([k, v]) => leaves(v, prefix ? prefix + '.' + k : k))
  return prefix ? [[prefix, value]] : []
}
export function parseBody(text: string): Record<string, unknown> | null {
  if (!text.trim()) return null
  try { const v = JSON.parse(text); return v && typeof v === 'object' && !Array.isArray(v) ? v : null } catch { return null }
}

/** A suggested source for one field, with the reason shown as "Why this?". */
export function suggestSource(path: string, value: unknown, method: string, earlierPaths: string[], data: DataFile | null): [Source, string] {
  const key = path.split('.').pop()!.toLowerCase()
  const column = data?.fields.find(f => f.toLowerCase() === key)
  if (column) return [{ kind: 'data', column }, `Your data file has a “${column}” column, so each user sends its own row.`]
  const noun = key.replace(/(_id|id|_uuid|_ref)$/, '')
  if (/(_id|id)$/.test(key) && noun && earlierPaths.some(p => p.toLowerCase().includes(noun)))
    return [{ kind: 'resp', name: key }, `An earlier request (${earlierPaths.find(p => p.toLowerCase().includes(noun))}) returns ${noun} items, so the value is taken from its reply.`]
  if (/idempot|request_?id|nonce|uuid|reference/.test(key)) return [{ kind: 'gen', gen: 'uuid' }, 'Must be different on every request, so a unique ID is generated.']
  if (/email/.test(key) && method !== 'GET') return [{ kind: 'gen', gen: 'randomEmail' }, 'Sites usually reject a repeated email, so each request gets a new test email.']
  if (/^(quantity|qty|count)$/.test(key)) return [{ kind: 'gen', gen: 'randomInt', a: '1', b: '3' }, 'A small varying number makes requests less identical.']
  return [{ kind: 'keep' }, typeof value === 'string' && SECRET.test(key) ? 'Sent as written. Use a data file for real accounts.' : 'Sent as written in the example.']
}

export function sourceToken(source: Source): string | null {
  if (source.kind === 'data') return '${' + source.column + '}'
  if (source.kind === 'resp') return '${' + source.name + '}'
  if (source.kind === 'gen') {
    if (source.gen === 'randomInt') return '${randomInt(' + (source.a || '1') + ',' + (source.b || '10') + ')}'
    if (source.gen === 'randomString') return '${randomString(' + (source.a || '8') + ')}'
    if (source.gen === 'randomFrom') return '${randomFrom(' + (source.a || 'a,b').replace(/\s+/g, '') + ')}'
    return '${' + source.gen + '}'
  }
  return null
}

/** The step with PerfAgent's suggestion filled in for every field the tester did not set. */
export function withSuggested(step: Step, earlierPaths: string[], data: DataFile | null): Step {
  const body = parseBody(step.body)
  if (!body) return step
  const sources = { ...step.sources }
  for (const [path, value] of leaves(body)) if (!sources[path]) sources[path] = suggestSource(path, value, step.method, earlierPaths, data)[0]
  return { ...step, sources }
}

/** The example body with every chosen source written in as a plan token. */
export function bodyWithSources(step: Step): Record<string, unknown> | null {
  const body = parseBody(step.body)
  if (!body) return null
  const copy = JSON.parse(JSON.stringify(body))
  for (const [path, source] of Object.entries(step.sources)) {
    const token = sourceToken(source)
    if (!token) continue
    const keys = path.split('.'), last = keys.pop()!
    const parent = keys.reduce((node, k) => (node && typeof node === 'object' ? node[k] : undefined), copy)
    if (parent && typeof parent === 'object' && last in parent) parent[last] = token
  }
  return copy
}

function preview(source: Source | undefined, value: unknown, row: number, data: DataFile | null): string {
  if (!source || source.kind === 'keep') return JSON.stringify(value)
  if (source.kind === 'data') {
    if (SECRET.test(source.column)) return '"••••••"'
    const v = data?.sample_rows?.[row - 1]?.[source.column]
    return v == null ? `row ${row} · ${source.column}` : JSON.stringify(v)
  }
  if (source.kind === 'resp') return `from the earlier reply (${source.name})`
  return ({ randomEmail: [`"user_k3f9@loadtest.test"`, `"user_x81q@loadtest.test"`, `"user_m2zd@loadtest.test"`],
    uuid: ['"6f1c…4b2e"', '"a90b…77d1"', '"3e7d…0c9a"'], randomInt: [source.a || '1', source.b || '10', source.a || '1'],
    randomString: ['"qwmzhpto"', '"zkeavbnr"', '"lpoiuytr"'], timestamp: ['1764838800123', '1764838801456', '1764838802789'],
    sequential: ['1000000', '2000000', '3000000'], randomFrom: (source.a || 'a,b').split(',').map(s => JSON.stringify(s.trim())) } as Record<Gen, string[]>)[source.gen][(row - 1) % 3] ?? '…'
}

export function RequestPanel({ step, index, earlierPaths, data, target, onChange, onClose }: {
  step: Step, index: number, earlierPaths: string[], data: DataFile | null, target: string,
  onChange: (next: Step) => void, onClose: () => void,
}) {
  const [tab, setTab] = useState<'data' | 'checks' | 'more'>(step.method === 'GET' ? 'checks' : 'data')
  const [sample, setSample] = useState<Sample | null>(null)
  const [sampleError, setSampleError] = useState('')
  const [busy, setBusy] = useState(false)
  const [aiChecks, setAiChecks] = useState<string[] | null>(null)
  const dialog = useRef<HTMLDialogElement>(null)
  const body = parseBody(step.body)
  const fields = body ? leaves(body) : []
  const set = (patch: Partial<Step>) => onChange({ ...step, ...patch })
  const setSource = (path: string, source: Source) => set({ sources: { ...step.sources, [path]: source }, why: { ...step.why, [path]: 'Chosen by you.' } })
  const sourceOf = (path: string, value: unknown) => step.sources[path] ?? suggestSource(path, value, step.method, earlierPaths, data)[0]
  const hasCheck = (check: Check) => step.checks.some(c => JSON.stringify(c) === JSON.stringify(check))
  const toggleCheck = (check: Check) => set({ checks: hasCheck(check) ? step.checks.filter(c => JSON.stringify(c) !== JSON.stringify(check)) : [...step.checks, check] })
  const canTry = step.method === 'GET' || step.method === 'POST'

  async function send() {
    dialog.current?.close()
    setBusy(true); setSampleError(''); setSample(null); setAiChecks(null)
    try {
      const bindings = fields.flatMap(([path, value]) => {
        const source = sourceOf(path, value)
        const gen = source.kind === 'gen' ? TRY_GENERATORS[source.gen] : undefined
        return gen ? [{ path: path.split('.'), source: 'generated', value: gen }] : []
      })
      const payload = new FormData()
      payload.set('design', JSON.stringify({ method: step.method, target, notes: '', path: step.path, body: step.method === 'POST' ? body ?? {} : {},
        bindings, response_field: '', response_minimum: null, independent_files: false, expected_status: 200,
        rate: 1, ramp_up: 1, hold: 1, ramp_down: 1, users: 1, p95_ms: 1000, error_percent: 1 }))
      payload.set('confirmed', 'true')
      setSample(await sampleDescribeRequest(payload) as Sample)
    } catch (reason) { setSampleError((reason as Error).message) }
    finally { setBusy(false) }
  }
  async function suggest() {
    if (!sample?.response_preview) return
    setBusy(true)
    try {
      const result = await requestJson<{ checks: { kind: string, path?: string }[] }>('/api/suggest-checks', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ sample_response: JSON.stringify(sample.response_preview) }) })
      setAiChecks([...new Set(result.checks.filter(c => c.kind === 'json_path' && c.path).map(c => c.path!))])
    } catch (reason) { setSampleError((reason as Error).message) }
    finally { setBusy(false) }
  }

  return <div className="card ds-panel" aria-labelledby={'dsPanelTitle' + index}>
    <div className="ds-panel-head">
      <h3 id={'dsPanelTitle' + index}><code>{step.method}</code> {step.path}</h3>
      <div className="btnrow">
        <button type="button" className="btn ghost sm" disabled={!canTry || busy || !target} title={canTry ? '' : 'Verify sends every request once'}
          onClick={() => dialog.current?.showModal()}>{busy ? 'Sending…' : 'Try one request'}</button>
        <button type="button" className="btn ghost sm" onClick={onClose}>Close</button>
      </div>
    </div>
    <div className="ds-tabs" role="tablist">{([['data', 'Body and data'], ['checks', `Checks${step.checks.length ? ' (' + step.checks.length + ')' : ''}`], ['more', 'More']] as const).map(([id, label]) =>
      <button key={id} type="button" role="tab" aria-selected={tab === id} onClick={() => setTab(id)}>{label}</button>)}</div>

    {tab === 'data' && <div className="ds-data">
      {step.method === 'GET' && !step.body.trim() ? <p className="hint">A GET request sends no body. Values in the path, such as <code>{'${product_id}'}</code>, come from earlier replies or the data file.</p> : <>
        <div className="ds-data-grid">
          <label className="ds-field">Example JSON body <textarea value={step.body} aria-label="Example JSON body" onChange={event => set({ body: event.target.value })} />
            <span className="hint">{step.body.trim() && !body ? 'This is not a JSON object yet.' : 'Paste a new body and the fields update. Use safe test values.'}</span></label>
          <div><p className="ds-label">Which values change? PerfAgent suggested each one</p>
            <table className="ds-fields"><thead><tr><th scope="col">Field</th><th scope="col">Comes from</th><th scope="col">User 1 sends</th></tr></thead>
              <tbody>{fields.map(([path, value]) => {
                const source = sourceOf(path, value)
                const why = step.why[path] ?? suggestSource(path, value, step.method, earlierPaths, data)[1]
                const repeat = source.kind === 'keep' && step.method !== 'GET' && UNIQUE.test(path)
                return <tr key={path} className={repeat ? 'is-warn' : ''}>
                  <th scope="row"><code>{path}</code><details className="ds-why"><summary>Why this?</summary>{why}</details></th>
                  <td><SourcePicker path={path} source={source} data={data} onChange={next => setSource(path, next)} />
                    {repeat && <p className="ds-repeat">Every user sends the same value, and sites usually reject repeats. <button type="button" onClick={() => setSource(path, /email/i.test(path) ? { kind: 'gen', gen: 'randomEmail' } : { kind: 'gen', gen: 'uuid' })}>Generate it instead</button></p>}</td>
                  <td className="ds-prev">{preview(source, value, 1, data)}</td></tr>
              })}</tbody></table>
          </div>
        </div>
        {fields.length > 0 && <div className="ds-users"><p className="ds-label">What the first three virtual users send</p>
          <div className="table-scroll"><table><thead><tr><th scope="col">User</th>{fields.map(([p]) => <th key={p} scope="col"><code>{p}</code></th>)}</tr></thead>
            <tbody>{[1, 2, 3].map(row => <tr key={row}><th scope="row">User {row}</th>{fields.map(([p, v]) => <td key={p}>{preview(sourceOf(p, v), v, row, data)}</td>)}</tr>)}</tbody></table></div></div>}
      </>}
    </div>}

    {tab === 'checks' && <div className="ds-checks">
      <div><p className="ds-label">{sample ? `Reply from Try one request · HTTP ${sample.status} · ${sample.elapsed_ms} ms` : 'Reply'}</p>
        {sample?.response_preview != null ? <div className="ds-reply"><p className="hint">Click a field to check it exists. Values are masked.</p>
          <div className="btnrow">{sample.response_fields.map(field => <button key={field} type="button" className="ds-field-chip" aria-pressed={hasCheck({ kind: 'json_path', path: field, op: 'exists' })}
            onClick={() => toggleCheck({ kind: 'json_path', path: field, op: 'exists' })}>{field}</button>)}</div>
          <pre>{JSON.stringify(sample.response_preview, null, 2)}</pre></div>
          : <p className="hint">{sampleError || (canTry ? 'Try one request to see the reply here, then click its fields to add checks.' : 'Try one request covers GET and POST; Verify sends every request once.')}</p>}
        {sample && <div className="btnrow"><button type="button" className="btn ghost sm" disabled={busy} onClick={() => void suggest()}>{busy ? 'Asking AI…' : 'Suggest more checks with AI'}</button></div>}
        {aiChecks && <div className="btnrow" aria-label="Checks suggested by AI">{aiChecks.length ? aiChecks.map(field => <button key={field} type="button" className="ds-field-chip"
          aria-pressed={hasCheck({ kind: 'json_path', path: field, op: 'exists' })} onClick={() => toggleCheck({ kind: 'json_path', path: field, op: 'exists' })}>{field} <small>AI</small></button>) : <span className="hint">AI found nothing more to check.</span>}</div>}
      </div>
      <div><p className="ds-label">Checks on this request</p>
        <ul className="ds-check-list">{step.checks.map((check, i) => <li key={i}>{check.kind === 'status' ? `Status is ${check.value}` : `${check.path} exists`}
          <button type="button" aria-label="Remove this check" onClick={() => set({ checks: step.checks.filter((_, j) => j !== i) })}>×</button></li>)}
          {!step.checks.length && <li className="hint">No checks yet. {step.method === 'GET' ? '' : 'A write with no check still fails on an error status.'}</li>}</ul>
        <div className="btnrow">{sample && !hasCheck({ kind: 'status', value: String(sample.status) }) && <button type="button" className="btn ghost sm" onClick={() => toggleCheck({ kind: 'status', value: String(sample.status) })}>Expect HTTP {sample.status}</button>}
          <button type="button" className="btn ghost sm" onClick={() => toggleCheck({ kind: 'status', value: step.method === 'POST' ? '201' : '200' })}>Expect HTTP {step.method === 'POST' ? 201 : 200}</button></div>
        <p className="hint">AI only suggests. Pass or fail comes from these checks and your requirements.</p>
      </div>
    </div>}

    {tab === 'more' && <div className="ds-more">
      <p className="ds-label">Headers for this request</p>
      {step.headers.map(([name, value], i) => <div key={i} className="ds-header">
        <input aria-label="Header name" value={name} onChange={event => set({ headers: step.headers.map((h, j) => j === i ? [event.target.value, h[1]] : h) })} />
        <input aria-label="Header value" value={value} onChange={event => set({ headers: step.headers.map((h, j) => j === i ? [h[0], event.target.value] : h) })} />
        <button type="button" className="iconbtn" aria-label="Remove this header" onClick={() => set({ headers: step.headers.filter((_, j) => j !== i) })}>×</button></div>)}
      <div className="btnrow"><button type="button" className="btn ghost sm" onClick={() => set({ headers: [...step.headers, ['', '']] })}>+ Add a header</button></div>
      <p className="hint">The sign-in token is added to every request after sign-in automatically. Wait until ready, repeat, how often a request runs, body types (form, file upload, XML) and the pause after it are in Review's step editor.</p>
    </div>}

    <dialog ref={dialog} className="describe-confirm" aria-labelledby={'dsConfirm' + index}>
      <h3 id={'dsConfirm' + index}>Send one real request to your server?</h3>
      <p className="describe-confirm-hit" role="note"><strong>This reaches the real server at {hostOf(target)}.</strong> PerfAgent sends exactly one {step.method} request{step.method === 'GET' ? '' : ', which may create or change data there'}. Nothing else is sent.</p>
      <p className="sample-route"><span className="review-method">{step.method}</span> <code>{target.replace(/\/$/, '')}{step.path}</code></p>
      {fields.length > 0 && <table className="describe-confirm-fields"><thead><tr><th scope="col">Field</th><th scope="col">Value</th></tr></thead>
        <tbody>{fields.map(([path, value]) => { const s = sourceOf(path, value)
          return <tr key={path}><th scope="row"><code>{path}</code></th><td>{s.kind === 'gen' && TRY_GENERATORS[s.gen] ? GENS.find(g => g[0] === s.gen)![1] : 'Example value'} <span className="hint">(masked)</span></td></tr> })}</tbody></table>}
      <p className="hint">For this one try, data-file and earlier-reply values use the example value.</p>
      <div className="btnrow"><button type="button" className="btn ghost" autoFocus onClick={() => dialog.current?.close()}>Cancel</button>
        <button type="button" className="btn" onClick={() => void send()}>Send one request to {hostOf(target)}</button></div>
    </dialog>
  </div>
}

function SourcePicker({ path, source, data, onChange }: { path: string, source: Source, data: DataFile | null, onChange: (s: Source) => void }) {
  return <span className="ds-source">
    <select aria-label={'Where ' + path + ' comes from'} value={source.kind} onChange={event => {
      const kind = event.target.value as Source['kind']
      onChange(kind === 'data' ? { kind, column: data?.fields[0] ?? path.split('.').pop()! } : kind === 'gen' ? { kind, gen: 'uuid' }
        : kind === 'resp' ? { kind, name: path.split('.').pop()! } : { kind: 'keep' })
    }}>
      <option value="keep">Keep example</option><option value="data">Data file</option><option value="gen">Generate</option><option value="resp">Earlier reply</option>
    </select>
    {source.kind === 'data' && (data ? <select aria-label={'Column for ' + path} value={source.column} onChange={event => onChange({ kind: 'data', column: event.target.value })}>
      {data.fields.map(f => <option key={f}>{f}</option>)}</select>
      : <input aria-label={'Column for ' + path} value={source.column} onChange={event => onChange({ kind: 'data', column: event.target.value })} title="Attach the data file in Test data" />)}
    {source.kind === 'gen' && <select aria-label={'Generator for ' + path} value={source.gen} onChange={event => onChange({ kind: 'gen', gen: event.target.value as Gen })}>
      {GENS.map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select>}
    {source.kind === 'gen' && source.gen === 'randomInt' && <><input aria-label="From" className="ds-num" value={source.a ?? '1'} onChange={event => onChange({ ...source, a: event.target.value })} /> to
      <input aria-label="To" className="ds-num" value={source.b ?? '10'} onChange={event => onChange({ ...source, b: event.target.value })} /></>}
    {source.kind === 'gen' && source.gen === 'randomFrom' && <input aria-label="Values" value={source.a ?? 'a,b'} onChange={event => onChange({ ...source, a: event.target.value })} />}
    {source.kind === 'resp' && <input aria-label={'Saved value for ' + path} value={source.name} onChange={event => onChange({ kind: 'resp', name: event.target.value.replace(/\W/g, '') })} />}
  </span>
}
