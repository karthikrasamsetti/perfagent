/* One request in the new Describe page (P3): where each body value comes from (layout A
 * with the per-user preview of layout C), checks from a real reply (layout 2), and More.
 * Sources become plan tokens: ${column}, ${randomEmail}, ${uuid}, ${randomInt(a,b)},
 * or ${name} for a value from an earlier reply (the planner captures it). */
import { useRef, useState } from 'react'
import { hostOf } from './GuidedPostForm'
import { GENS, leaves, parseBody, SECRET, SIGN_IN_PATH, suggestSource, tryBody, UNIQUE, type Check, type DataFile, type Gen, type Source, type Step } from './requestSources'
import { TryExchange } from './TryExchange'
import { checkLabel, sameCheck, sendTry, TRY_METHODS, type TryResult } from './tryModel'
export * from './requestSources'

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
  const [tried, setTried] = useState<TryResult | null>(null)
  const [tryError, setTryError] = useState('')
  const [busy, setBusy] = useState(false)
  const dialog = useRef<HTMLDialogElement>(null)
  const body = parseBody(step.body)
  const fields = body ? leaves(body) : []
  const set = (patch: Partial<Step>) => onChange({ ...step, ...patch })
  const setSource = (path: string, source: Source) => set({ sources: { ...step.sources, [path]: source }, why: { ...step.why, [path]: 'Chosen by you.' } })
  const sourceOf = (path: string, value: unknown) => step.sources[path] ?? suggestSource(path, value, step.method, earlierPaths, data, step.path)[0]
  const hasCheck = (check: Check) => step.checks.some(c => sameCheck(c, check))
  const toggleCheck = (check: Check) => set({ checks: hasCheck(check) ? step.checks.filter(c => !sameCheck(c, check)) : [...step.checks, check] })
  const canTry = TRY_METHODS.has(step.method)
  const sendsBody = step.method === 'POST' || step.method === 'PUT' || step.method === 'PATCH'
  // Creating something usually answers 201; signing in, reading and most updates answer 200.
  const usualStatus = step.method === 'POST' && !SIGN_IN_PATH.test(step.path) ? '201' : '200'

  async function send() {
    dialog.current?.close()
    setBusy(true); setTryError(''); setTried(null)
    try {
      const firstRow = data?.sample_rows?.[0]
      const result = await sendTry({
        target, method: step.method, path: step.path,
        headers: Object.fromEntries(step.headers.filter(([name]) => name.trim())),
        body: sendsBody ? tryBody(step) ?? undefined : undefined,
        data_row: firstRow ? Object.fromEntries(Object.entries(firstRow).map(([key, value]) => [key, String(value ?? '')])) : null,
      })
      setTried(result)
    } catch (reason) { setTryError((reason as Error).message) }
    finally { setBusy(false); setTab('checks') }
  }

  return <div className="card ds-panel" aria-labelledby={'dsPanelTitle' + index}>
    <div className="ds-panel-head">
      <h3 id={'dsPanelTitle' + index}><code>{step.method}</code> {step.path}</h3>
      <div className="btnrow">
        <button type="button" className="btn ghost sm" disabled={!canTry || busy || !target} title={canTry ? (target ? '' : 'Add the site address first') : 'DELETE is sent only in the test. Verify sends every request once.'}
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
            <div className="table-scroll ds-field-scroll" role="region" aria-label="Request fields" tabIndex={0}>
              <table className="ds-fields"><thead><tr><th scope="col">Field</th><th scope="col">Comes from</th><th scope="col">User 1 sends</th></tr></thead>
                <tbody>{fields.map(([path, value]) => {
                  const source = sourceOf(path, value)
                  const why = step.why[path] ?? suggestSource(path, value, step.method, earlierPaths, data, step.path)[1]
                  const repeat = source.kind === 'keep' && step.method !== 'GET' && UNIQUE.test(path)
                  return <tr key={path} className={repeat ? 'is-warn' : ''}>
                    <th scope="row"><code>{path}</code><details className="ds-why"><summary>Why this?</summary>{why}</details></th>
                    <td><SourcePicker path={path} source={source} data={data} onChange={next => setSource(path, next)} />
                      {repeat && <p className="ds-repeat">Every user sends the same value, and sites usually reject repeats. <button type="button" onClick={() => setSource(path, /email/i.test(path) ? { kind: 'gen', gen: 'randomEmail' } : { kind: 'gen', gen: 'uuid' })}>Generate it instead</button></p>}</td>
                    <td className="ds-prev">{preview(source, value, 1, data)}</td></tr>
                })}</tbody></table>
            </div>
          </div>
        </div>
        {fields.length > 0 && <div className="ds-users"><p className="ds-label">What the first three virtual users send</p>
          <div className="table-scroll"><table><thead><tr><th scope="col">User</th>{fields.map(([p]) => <th key={p} scope="col"><code>{p}</code></th>)}</tr></thead>
            <tbody>{[1, 2, 3].map(row => <tr key={row}><th scope="row">User {row}</th>{fields.map(([p, v]) => <td key={p}>{preview(sourceOf(p, v), v, row, data)}</td>)}</tr>)}</tbody></table></div></div>}
      </>}
    </div>}

    {tab === 'checks' && <div className="ds-checks">
      <div>{tried ? <TryExchange result={tried} checks={step.checks} onAdd={check => !hasCheck(check) && set({ checks: [...step.checks.filter(current => check.kind !== 'status' || current.kind !== 'status'), check] })} />
        : <><p className="ds-label">Reply</p>
          {tryError ? <p className="note err" role="alert">{tryError}</p>
            : <p className="hint">{canTry ? 'Try one request to see what is sent and what the site replies, then add checks from the reply or ask the AI to suggest them.' : 'DELETE is sent only in the test. Verify sends every request once.'}</p>}
          {canTry && <div className="btnrow"><button type="button" className="btn sm" disabled={busy || !target} onClick={() => dialog.current?.showModal()}>{busy ? 'Sending…' : 'Try one request'}</button></div>}</>}
      </div>
      <div><p className="ds-label">Checks on this request</p>
        <ul className="ds-check-list">{step.checks.map((check, i) => <li key={i}>{checkLabel(check)}
          <button type="button" aria-label="Remove this check" onClick={() => set({ checks: step.checks.filter((_, j) => j !== i) })}>×</button></li>)}
          {!step.checks.length && <li className="hint">No checks yet. {step.method === 'GET' ? '' : 'A write with no check still fails on an error status.'}</li>}</ul>
        <div className="btnrow">{!tried && !hasCheck({ kind: 'status', value: usualStatus }) && <button type="button" className="btn ghost sm" onClick={() => toggleCheck({ kind: 'status', value: usualStatus })}>Expect HTTP {usualStatus}</button>}</div>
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

    <dialog ref={dialog} className="ds-confirm" aria-labelledby={'dsConfirm' + index}>
      <h3 id={'dsConfirm' + index}>Send one real request to your server?</h3>
      <p className="describe-confirm-hit" role="note"><strong>This reaches the real server at {hostOf(target)}.</strong> PerfAgent sends exactly one {step.method} request{sendsBody ? ', which may create or change data there' : ''}. Nothing else is sent.</p>
      <p className="sample-route"><span className="review-method">{step.method}</span> <code>{target.replace(/\/$/, '')}{step.path}</code></p>
      {fields.length > 0 && <table className="describe-confirm-fields"><thead><tr><th scope="col">Field</th><th scope="col">Value</th></tr></thead>
        <tbody>{fields.map(([path, value]) => { const s = sourceOf(path, value)
          return <tr key={path}><th scope="row"><code>{path}</code></th><td>{s.kind === 'gen' ? GENS.find(g => g[0] === s.gen)![1] : s.kind === 'data' ? (data?.sample_rows?.length ? 'Row 1 of ' + data.filename : 'Data file (no row yet)') : 'Example value'} <span className="hint">(masked)</span></td></tr> })}</tbody></table>}
      <p className="hint">For this one try, generated values are made fresh, data-file values come from its first row, and values from earlier replies use the example value.</p>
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
