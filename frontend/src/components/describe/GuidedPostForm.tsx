import { DialogClose } from '../DialogClose'
import { copy } from '../../copy'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { PlannedRateChart } from '../review/PlannedRateChart'
import { SampleExchange, type Sample } from './SampleExchange'
import { requestJson } from '../../api/client'
import { draftGuidedPost, sampleDescribeRequest } from '../../workspace/controller'
import { countOf } from '../../workspace/loadInput'

type Binding = { source: 'file_a' | 'file_b' | 'generated', value: string }
type ImportedRequest = { method: 'GET' | 'POST', path: string, body?: Record<string, unknown>, body_redacted?: boolean }
type Imported = { target: string, requests: ImportedRequest[], skipped: number }
type FileKey = 'file_a' | 'file_b'
type Dataset = { file?: File, filename: string, fields: string[], row_count: number }
type SavedDescribe = { name: string, files: Partial<Record<FileKey, Dataset>>, design: {
  target: string, notes?: string, path: string, method: 'GET' | 'POST', body?: Record<string, unknown>,
  bindings: (Binding & {path: Leaf['path']})[], expected_status: number, response_field: string,
  rate: number, ramp_up: number, hold: number, ramp_down: number, users: number, p95_ms: number,
  error_percent: number, response_minimum?: number, independent_files?: boolean,
} }
type Leaf = { path: (string | number)[], value: unknown }
const NOTE_SETTINGS = {
  rate: 'Requests per second', ramp_up: 'Ramp up (seconds)', hold: 'Hold (seconds)',
  ramp_down: 'Ramp down (seconds)', expected_status: 'HTTP status', response_field: 'Response field',
} as const
type NotesSuggestion = Partial<Record<keyof typeof NOTE_SETTINGS, string | number | null>> & { question?: string }

export function bodyFields(value: unknown, path: Leaf['path'] = []): Leaf[] {
  if (value && typeof value === 'object') {
    return Array.isArray(value)
      ? value.flatMap((item, index) => bodyFields(item, [...path, index]))
      : Object.entries(value).flatMap(([key, item]) => bodyFields(item, [...path, key]))
  }
  return [{ path, value }]
}

export function hostOf(target: string) {
  try { return new URL(target).host } catch { return target.replace(/^https?:\/\//, '').split('/')[0] || 'the target' }
}

export function fieldLabel(path: Leaf['path']) {
  return path.map((part, index) => typeof part === 'number' ? '[' + part + ']' : (index ? '.' : '') + part).join('')
}

export const GENERATOR_LABELS: Record<string, string> = {
  utcSeconds: 'UTC date and time, whole seconds',
  uuid: 'Unique identifier (UUID)',
  randomEmail: 'Random test email',
  timestamp: 'Unix time in milliseconds',
}

export function GuidedPostForm() {
  const [testName, setTestName] = useState('')
  const [target, setTarget] = useState('')
  const [notes, setNotes] = useState('')
  const [body, setBody] = useState('')
  const [method, setMethod] = useState<'GET' | 'POST'>('GET')
  const [path, setPath] = useState('/')
  const [imports, setImports] = useState<Imported | null>(null)
  const [importing, setImporting] = useState(false)
  const [sample, setSample] = useState<Sample | null>(null)
  const [sampleError, setSampleError] = useState('')
  const [probing, setProbing] = useState(false)
  const confirmation = useRef<HTMLDialogElement>(null)
  const pendingSample = useRef<FormData | null>(null)
  const formRef = useRef<HTMLFormElement>(null)
  const [bindings, setBindings] = useState<Record<string, Binding>>({})
  const [datasets, setDatasets] = useState<Partial<Record<FileKey, Dataset>>>({})
  const [independent, setIndependent] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [responseDraft, setResponseDraft] = useState('')
  const [responseField, setResponseField] = useState('')
  const [suggested, setSuggested] = useState<string[]>([])
  const [suggesting, setSuggesting] = useState(false)
  const [readingNotes, setReadingNotes] = useState(false)
  const noteRequest = useRef(0)
  const [fromNotes, setFromNotes] = useState<NotesSuggestion | null>(null)
  const statusEdited = useRef(false)
  const [traffic, setTraffic] = useState({ rate: '1', ramp_up: '5', hold: '10', ramp_down: '5', expected_status: '200' })
  useEffect(() => {
    const reset = (event: Event) => {
      const { name, target, notes } = (event as CustomEvent<{ name: string, target: string, notes: string }>).detail
      setTestName(name)
      try {
        const url = new URL(target)
        setTarget(url.origin)
        setPath(url.pathname)
      } catch { setTarget(''); setPath('/') }
      setMethod('GET')
      setImports(null)
      setSample(null)
      setSampleError('')
      pendingSample.current = null
      confirmation.current?.close()
      setNotes(notes)
      setBody('')
      setBindings({})
      setDatasets({})
      setIndependent(false)
      setError('')
      setResponseDraft('')
      setResponseField('')
      setSuggested([])
      noteRequest.current++
      setReadingNotes(false)
      setFromNotes(null)
      statusEdited.current = false
      setTraffic({ rate: '1', ramp_up: '5', hold: '10', ramp_down: '5', expected_status: '200' })
      formRef.current?.reset()
      if (formRef.current) delete formRef.current.dataset.edited
    }
    const restore = (event: Event) => {
      const { name, files, design } = (event as CustomEvent<SavedDescribe>).detail
      reset(new CustomEvent('reset', { detail: { name, target: design.target, notes: design.notes || '' } }))
      setMethod(design.method)
      setPath(design.path)
      setBody(design.method === 'POST' ? JSON.stringify(design.body ?? {}, null, 2) : '')
      setBindings(Object.fromEntries((design.bindings || []).map(({path, ...binding}) => [JSON.stringify(path), binding])))
      setDatasets(files)
      setIndependent(Boolean(design.independent_files))
      setResponseField(design.response_field || '')
      statusEdited.current = true
      setTraffic({
        rate: String(design.rate), ramp_up: String(design.ramp_up), hold: String(design.hold),
        ramp_down: String(design.ramp_down), expected_status: String(design.expected_status),
      })
      for (const [field, value] of Object.entries({
        users: design.users, p95: design.p95_ms, errors: design.error_percent, minimum: design.response_minimum ?? '',
      })) {
        const control = formRef.current?.elements.namedItem(field)
        if (control instanceof HTMLInputElement) control.value = String(value)
      }
    }
    const syncName = (event: Event) => setTestName((event as CustomEvent<string>).detail)
    window.addEventListener('perfagent:describe-name', syncName)
    window.addEventListener('perfagent:reset-guided-post', reset)
    window.addEventListener('perfagent:restore-guided-post', restore)
    return () => {
      window.removeEventListener('perfagent:describe-name', syncName)
      window.removeEventListener('perfagent:reset-guided-post', reset)
      window.removeEventListener('perfagent:restore-guided-post', restore)
    }
  }, [])

  let parsed: Record<string, unknown> | null = null
  try {
    const value = JSON.parse(body)
    if (value && typeof value === 'object' && !Array.isArray(value)) parsed = value
  } catch { /* Show the inline hint until the JSON is complete. */ }
  const fields = parsed && method === 'POST' ? bodyFields(parsed) : []
  const bothFiles = ['file_a', 'file_b'].every(source => fields.some(({ path }) => bindings[JSON.stringify(path)]?.source === source))

  async function inspect(file: File | undefined, key: FileKey) {
    setSample(null)
    setDatasets(current => ({ ...current, [key]: undefined }))
    setBindings(current => Object.fromEntries(Object.entries(current).map(([path, binding]) =>
      [path, binding.source === key ? { ...binding, value: '' } : binding])))
    setError('')
    if (!file) return
    if (file.size > 5 * 1024 * 1024) { setError('Choose a data file no larger than 5 MiB.'); return }
    setUploading(true)
    try {
      const data = new FormData()
      data.set('file', file)
      const schema = await requestJson<Omit<Dataset, 'file' | 'filename'>>('/api/guided-post/columns', { method: 'POST', body: data })
      setDatasets(current => ({ ...current, [key]: { ...schema, file, filename: file.name } }))
    } catch (reason) {
      setError((reason as Error).message)
    } finally { setUploading(false) }
  }

  function markEdited() {
    if (formRef.current) formRef.current.dataset.edited = 'true'
  }

  function selectRequest(request: ImportedRequest, origin: string) {
    markEdited()
    if (origin) setTarget(origin)
    setMethod(request.method)
    setPath(request.path)
    setBody(request.method === 'POST' ? JSON.stringify(request.body ?? {}, null, 2) : '')
    setBindings({})
    setSample(null)
    setError(request.body_redacted ? 'Review the masked values in the imported body. Insert safe test values before continuing.' : '')
  }

  async function readImport(file: File) {
    setImporting(true)
    setImports(null)
    setError('')
    try {
      const upload = new FormData()
      upload.set('file', file)
      const result = await requestJson<Imported>('/api/describe/import', { method: 'POST', body: upload })
      setImports(result)
      if (result.requests.length === 1) selectRequest(result.requests[0], result.target)
    } catch (reason) { setError((reason as Error).message) }
    finally { setImporting(false) }
  }

  function readInput() {
    const value = notes.trim()
    if (/^(?:\$\s*)?curl(?:\.exe)?\s/.test(value)) {
      void readImport(new File([value], 'request.curl', { type: 'text/plain' }))
      return
    }
    if (/^https?:\/\/\S+$/.test(value)) {
      try {
        const url = new URL(value)
        if (url.username || url.password || url.search || url.hash) throw new Error()
        selectRequest({ method: 'GET', path: url.pathname }, url.origin)
      } catch { setError('Use an HTTP or HTTPS URL without credentials, a query string or a fragment.') }
      return
    }
    const urls = value.match(/https?:\/\/[^\s,]+/g) || []
    if (urls.length === 1) {
      try {
        const url = new URL(urls[0])
        if (!url.username && !url.password && !url.search && !url.hash) {
          setTarget(url.origin)
          setPath(url.pathname)
          const specified = /\b(GET|POST)\s+https?:/i.exec(value)?.[1].toUpperCase()
          if (specified === 'GET' || specified === 'POST') setMethod(specified)
        }
      } catch { /* Keep the typed request fields. */ }
    }
    void readNotes()
  }

  async function readNotes() {
    const request = ++noteRequest.current
    setError('')
    setFromNotes(null)
    setReadingNotes(true)
    try {
      const suggestion = await requestJson<NotesSuggestion>('/api/guided-post/notes', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ notes: notes.slice(0, 4000) }),
      })
      if (request === noteRequest.current) setFromNotes(suggestion)
    } catch (reason) {
      if (request === noteRequest.current) setError((reason as Error).message)
    } finally {
      if (request === noteRequest.current) setReadingNotes(false)
    }
  }

  async function suggestChecks() {
    setError('')
    setSuggested([])
    setSuggesting(true)
    try {
      const result = await requestJson<{ checks: { kind: string, path?: string }[] }>('/api/suggest-checks', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ sample_response: responseDraft }),
      })
      setSuggested([...new Set(result.checks.filter(check => check.kind === 'json_path' && check.path).map(check => check.path!))])
      if (!result.checks.some(check => check.kind === 'json_path' && check.path)) setError('No JSON fields were suggested. Enter a field directly below.')
    } catch (reason) { setError((reason as Error).message) }
    finally { setSuggesting(false) }
  }

  const [aiChecks, setAiChecks] = useState<string[] | null>(null)
  async function suggestFromSample() {
    if (!sample?.response_preview) return
    setSampleError('')
    setSuggesting(true)
    try {
      const result = await requestJson<{ checks: { kind: string, path?: string }[] }>('/api/suggest-checks', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ sample_response: JSON.stringify(sample.response_preview) }),
      })
      setAiChecks([...new Set(result.checks.filter(check => check.kind === 'json_path' && check.path).map(check => check.path!))])
    } catch (reason) { setSampleError((reason as Error).message) }
    finally { setSuggesting(false) }
  }

  function requestData(formElement: HTMLFormElement) {
    if (method === 'POST' && !parsed) throw new Error('Enter a JSON object for the request body.')
    const form = new FormData(formElement)
    const read = (name: string) => String(form.get(name) ?? '')
    const mapped = fields.flatMap(({ path }) => {
      const binding = bindings[JSON.stringify(path)]
      return binding ? [{ ...binding, path }] : []
    })
    if (mapped.some(binding => !binding.value)) throw new Error('Choose a value source for each changing field.')
    const payload = new FormData()
    for (const key of ['file_a', 'file_b'] as const) {
      const file = datasets[key]?.file
      if (file && mapped.some(binding => binding.source === key)) payload.set(key, file)
    }
    const intent = notes.trim()
    payload.set('design', JSON.stringify({
      method, target: target.trim(), notes: /^(?:(?:\$\s*)?curl(?:\.exe)?\s|https?:\/\/)/.test(intent) ? '' : intent.slice(0, 4000),
      path: path.trim(), body: method === 'POST' ? parsed : {}, bindings: mapped,
      response_field: responseField.trim(), response_minimum: read('minimum') === '' ? null : Number(read('minimum')),
      independent_files: form.has('independent'), expected_status: Number(read('status')),
      rate: Number(read('rate')), ramp_up: Number(read('ramp')), hold: Number(read('hold')), ramp_down: Number(read('down')),
      users: Number(read('users')), p95_ms: Number(read('p95')), error_percent: Number(read('errors')),
    }))
    payload.set('test_name', testName.trim())
    return payload
  }

  function prepareSample() {
    setSampleError('')
    if (!formRef.current?.reportValidity()) return
    try {
      pendingSample.current = requestData(formRef.current)
      confirmation.current?.showModal()
    } catch (reason) { setSampleError((reason as Error).message) }
  }

  async function sendSample() {
    const payload = pendingSample.current
    pendingSample.current = null
    confirmation.current?.close()
    if (!payload || probing) return
    payload.set('confirmed', 'true')
    setSample(null)
    setAiChecks(null)
    setError('')
    setProbing(true)
    try {
      const result = await sampleDescribeRequest(payload) as Sample
      setSample(result)
      if (result.status >= 200 && result.status < 300 && !statusEdited.current) {
        markEdited()
        setTraffic(current => ({ ...current, expected_status: String(result.status) }))
      }
    }
    catch (reason) { setSampleError((reason as Error).message) }
    finally { setProbing(false) }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy || uploading || probing || importing) return
    let payload: FormData
    try { payload = requestData(event.currentTarget) }
    catch (reason) { setError((reason as Error).message); return }
    setBusy(true)
    setError('')
    try { await draftGuidedPost(payload); if (formRef.current) delete formRef.current.dataset.edited }
    catch (reason) { setError((reason as Error).message) }
    finally { setBusy(false) }
  }

  return <form ref={formRef} className="guided-post" onInput={markEdited} onSubmit={submit}>
    <fieldset disabled={busy || uploading || probing || importing}>
      <legend>Start with what you have</legend>
      <label>Test name<input name="testName" value={testName} maxLength={120} required onChange={event => {
        setTestName(event.target.value)
        setError('')
      }} /></label>
      <label>URL, cURL command or test notes<textarea value={notes} onChange={event => { setNotes(event.target.value); noteRequest.current++; setReadingNotes(false); setFromNotes(null) }} maxLength={12000} rows={3} placeholder="e.g. Reach 50 requests/s over 20 seconds, hold for 60 seconds, and check that order.id exists" /></label>
      <div className="btnrow">
        <button type="button" className="btn ghost sm" disabled={!notes.trim() || readingNotes} onClick={readInput}>{readingNotes || importing ? 'Reading…' : 'Read input'}</button>
        <label className="btn ghost sm describe-attachment">Attach OpenAPI
          <input type="file" className="sr-only" accept=".json,.yaml,.yml" onChange={event => {
            const file = event.target.files?.[0]
            if (file) void readImport(file)
          }} />
        </label>
        <span className="hint">Notes use your AI provider. URLs and imports are parsed locally.</span>
      </div>
      {fromNotes && <div className="guided-note-suggestions">
        {fromNotes.question && <p role="status">{fromNotes.question}</p>}
        <div className="btnrow">{(Object.keys(NOTE_SETTINGS) as (keyof typeof NOTE_SETTINGS)[]).map(key => {
          const value = fromNotes[key]
          return value == null ? null : <button type="button" key={key} className="btn ghost sm" onClick={() => {
            markEdited()
            if (key === 'response_field') setResponseField(String(value))
            else setTraffic(current => ({ ...current, [key]: String(value) }))
            setFromNotes(current => current && ({ ...current, [key]: null }))
          }}>Use {NOTE_SETTINGS[key]} · {value}</button>
        })}</div>
        {!Object.keys(NOTE_SETTINGS).some(key => fromNotes[key as keyof typeof NOTE_SETTINGS] != null) && !fromNotes.question
          && <p className="hint">No other settings to apply. Confirm the fields below.</p>}
      </div>}
      {imports && imports.requests.length > 1 && <label>Request from the import
        <select defaultValue="" onChange={event => {
          const selected = imports.requests[Number(event.target.value)]
          if (event.target.value && selected) selectRequest(selected, imports.target)
        }}>
          <option value="">Choose a request</option>
          {imports.requests.map((request, index) => <option value={index} key={index}>{request.method} {request.path}</option>)}
        </select>
      </label>}
      {imports && imports.skipped > 0 && <p className="hint">To add the other requests in this file, use Import requests or a test, below.</p>}
      <div className="describe-request-fields">
        <label>Method<select value={method} onChange={event => { setMethod(event.target.value as 'GET' | 'POST'); setSample(null) }}>
          <option>GET</option><option>POST</option>
        </select></label>
        <label>Target origin<input id="guidedPostTarget" type="url" required value={target} onChange={event => { setTarget(event.target.value); setSample(null) }} placeholder="http://127.0.0.1:8010" /></label>
        <label>Endpoint path<input name="path" required value={path} onChange={event => { setPath(event.target.value); setSample(null) }} placeholder="/orders" /></label>
      </div>
      {method === 'POST' && <><label>Example JSON body<textarea className="guided-code" required value={body} onChange={event => { setBody(event.target.value); setSample(null) }} maxLength={90000} rows={5} placeholder={'{\n  "reference": "",\n  "requestedAt": ""\n}'} /></label>
      {body && !parsed && <p className="hint">Enter a JSON object to see its fields.</p>}
      <p className="hint">Use a sanitized example. Field sources preserve the type of the example value. Add authentication in Review.</p></>}
    </fieldset>

    {method === 'POST' && <fieldset disabled={busy || uploading || probing || importing}>
      <legend>Which values change?</legend>
      <details><summary>Attach test data</summary>
        <p className="hint">Pick columns for changing fields. Fields from the same file use the same row.</p>
        <div className="grid2">{(['file_a', 'file_b'] as const).map((key, index) =>
          <label key={key}>Data file {index + 1}
            <input type="file" accept=".csv,.tsv,.txt,.json,.jsonl,.ndjson" onChange={event => void inspect(event.target.files?.[0], key)} />
            {datasets[key] && <small>{datasets[key].filename} · {countOf(datasets[key].row_count, 'row')} · {countOf(datasets[key].fields.length, 'column')}</small>}
          </label>)}</div>
      </details>
      {fields.map(({ path }) => {
        const key = JSON.stringify(path)
        const binding = bindings[key]
        const title = fieldLabel(path)
        return <div className="guided-binding" key={key}>
          <code>{title}</code>
          <select aria-label={'Source for ' + title} value={binding?.source ?? ''} onChange={event => {
            setSample(null)
            const source = event.target.value as Binding['source'] | ''
            setBindings(current => {
              const next = { ...current }
              if (source) next[key] = { source, value: '' }
              else delete next[key]
              return next
            })
          }}>
            <option value="">Keep example value</option>
            <option value="generated">Generate a value</option>
            {(['file_a', 'file_b'] as const).map(file => datasets[file] && <option key={file} value={file}>{datasets[file].filename}</option>)}
          </select>
          {binding && <select aria-label={'Value for ' + title} value={binding.value} required onChange={event => {
            setSample(null)
            const value = event.target.value
            setBindings(current => ({ ...current, [key]: { ...binding, value } }))
          }}>
            <option value="">Choose a value</option>
            {binding.source === 'generated'
              ? Object.entries(GENERATOR_LABELS).map(([id, name]) => <option key={id} value={id}>{name}</option>)
              : datasets[binding.source]?.fields.map(column => <option key={column}>{column}</option>)}
          </select>}
        </div>
      })}
      {bothFiles && <label className="guided-checkbox"><input type="checkbox" name="independent" required checked={independent} onChange={event => setIndependent(event.target.checked)} /> Either file can use any row from the other file. If valid rows depend on each other, use one file with the approved mapping.</label>}
    </fieldset>}

    <SampleExchange sample={sample} error={sampleError} method={method} path={path} probing={probing}
      expectedStatus={traffic.expected_status} responseField={responseField}
      disabled={busy || uploading || probing || importing} onTry={prepareSample}
      onStatus={status => { statusEdited.current = true; markEdited(); setTraffic(current => ({ ...current, expected_status: String(status) })) }}
      onField={field => { markEdited(); setResponseField(field) }}
      onSuggest={() => void suggestFromSample()} suggesting={suggesting} aiChecks={aiChecks} host={hostOf(target)} />

    <fieldset disabled={busy || probing}>
      <legend>What should pass?</legend>
      <div className="grid2">
        <label>Expected HTTP status<input name="status" type="number" min={200} max={299} value={traffic.expected_status} onChange={event => { statusEdited.current = true; markEdited(); setTraffic({ ...traffic, expected_status: event.target.value }) }} required /></label>
        <label>JSON response field <span className="muted">Optional</span><input value={responseField} onChange={event => setResponseField(event.target.value)} placeholder="e.g. order.id" /></label>
        <label>Field must be greater than <span className="muted">Optional</span><input name="minimum" type="number" step="any" placeholder="e.g. 0" /></label>
        <label>p95 latency limit (ms)<input name="p95" type="number" min={1} max={600000} defaultValue={500} required /></label>
        <label>Error budget (%)<input name="errors" type="number" min={0} max={100} step="0.01" defaultValue={1} required /></label>
      </div>
      <p className="hint">Set the error budget to zero to require zero failures. Failed response checks count toward this budget.</p>
      <details>
        <summary>{copy.askAi}</summary>
        <label>Sanitized example response<textarea value={responseDraft} maxLength={12000} rows={3} onChange={event => { setResponseDraft(event.target.value); setSuggested([]) }} /></label>
        <p className="hint">This sends the example response through the redaction filter to your configured AI provider.</p>
        <button type="button" className="btn ghost sm" disabled={!responseDraft.trim() || suggesting} onClick={() => void suggestChecks()}>{suggesting ? 'Looking for fields…' : copy.askAiChecks}</button>
        {suggested.length > 0 && <div className="btnrow">{suggested.map(path => <button key={path} type="button" className="btn ghost sm" onClick={() => { markEdited(); setResponseField(path) }}>Use {path}</button>)}</div>}
      </details>
    </fieldset>

    <fieldset disabled={busy}>
      <legend>How much traffic?</legend>
      <div className="describe-traffic-grid">
      <div className="grid2">
        <label>Target requests per second<input name="rate" type="number" min={1} max={10000} value={traffic.rate} onChange={event => setTraffic({ ...traffic, rate: event.target.value })} required /></label>
        <label>Allocated virtual users<input name="users" type="number" min={1} max={10000} defaultValue={5} required /></label>
        <label>Ramp up (seconds)<input name="ramp" type="number" min={1} max={86400} value={traffic.ramp_up} onChange={event => setTraffic({ ...traffic, ramp_up: event.target.value })} required /></label>
        <label>Hold (seconds)<input name="hold" type="number" min={1} max={86400} value={traffic.hold} onChange={event => setTraffic({ ...traffic, hold: event.target.value })} required /></label>
        <label>Ramp down (seconds)<input name="down" type="number" min={1} max={86400} value={traffic.ramp_down} onChange={event => setTraffic({ ...traffic, ramp_down: event.target.value })} required /></label>
      </div>
      {([traffic.rate, traffic.ramp_up, traffic.hold, traffic.ramp_down].every(value => Number.isInteger(Number(value)) && Number(value) > 0)) && (
        <PlannedRateChart stages={[
          { duration_seconds: Number(traffic.ramp_up), target_rate: Number(traffic.rate) },
          { duration_seconds: Number(traffic.hold), target_rate: Number(traffic.rate) },
          { duration_seconds: Number(traffic.ramp_down), target_rate: 0 },
        ]} />
      )}
      </div>
      <p className="hint">The report compares achieved traffic with the target. Latency and error limits apply to the whole run.</p>
    </fieldset>
    {error && <p className="note err" role="alert">{error}</p>}
    <dialog ref={confirmation} className="describe-confirm" aria-labelledby="describeSampleTitle"
      onCancel={() => { pendingSample.current = null }}>
      <DialogClose onClose={() => { pendingSample.current = null; confirmation.current?.close() }} />
      <h3 id="describeSampleTitle">Send one real request to your server?</h3>
      <p className="describe-confirm-hit" role="note"><strong>This reaches the real server at {hostOf(target)}.</strong>{' '}
        PerfAgent sends exactly one {method} request{method === 'GET' ? '' : ', which may create or change data there'}. Nothing else is sent.</p>
      <p className="sample-route"><span className="review-method">{method}</span> <code>{target.replace(/\/$/, '')}{path}</code></p>
      {method !== 'GET' && fields.length > 0 && <>
        <h4>What will be sent</h4>
        <table className="describe-confirm-fields"><thead><tr><th scope="col">Field</th><th scope="col">Value</th></tr></thead>
          <tbody>{fields.map(({ path }) => {
            const binding = bindings[JSON.stringify(path)]
            const source = !binding ? 'Example value' : binding.source === 'generated'
              ? GENERATOR_LABELS[binding.value as keyof typeof GENERATOR_LABELS] || 'Generated value'
              : (datasets[binding.source]?.filename || 'Data file') + ': ' + binding.value
            return <tr key={JSON.stringify(path)}><th scope="row"><code>{fieldLabel(path)}</code></th><td>{source} <span className="hint">(masked)</span></td></tr>
          })}</tbody></table>
      </>}
      <p className="hint">Values stay masked here and in the reply.</p>
      <div className="btnrow">
        <button type="button" className="btn ghost" autoFocus onClick={() => { pendingSample.current = null; confirmation.current?.close() }}>Cancel</button>
        <button type="button" className="btn" onClick={() => void sendSample()}>Send one request to {hostOf(target)}</button>
      </div>
    </dialog>
    <div className="btnrow"><button type="submit" className="btn" disabled={busy || uploading || probing || importing}>{busy ? 'Checking inputs…' : 'Review test plan'}</button></div>
    <p className="hint">Review sends no traffic.</p>
  </form>
}
