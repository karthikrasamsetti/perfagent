import { useRef, useState } from 'react'
import { editPlan } from '../../workspace/planStore'
import type { BodyFormat, FilePart, PlanStep } from '../../workspace/reviewModel'
import { DraftInput } from './DraftInput'
import { InsertSecret, withSecretAt } from './InsertSecret'

const BODY_FORMATS: [BodyFormat, string][] = [
  ['json', 'JSON'],
  ['form', 'Form fields (URL-encoded)'],
  ['multipart', 'File upload (multipart form)'],
  ['raw', 'Text or XML, sent as written'],
]
const RAW_TYPES = ['application/xml', 'text/xml', 'text/plain', 'application/soap+xml', 'text/csv', 'application/json']
const MAX_FILE_BYTES = 256 * 1024

/** Switch a step's body type, keeping the plan valid (each type uses its own fields). */
export function setBodyFormat(step: PlanStep, format: BodyFormat) {
  if (format === 'json') delete step.body_format
  else step.body_format = format
  if (format !== 'raw') { delete step.raw_body; delete step.content_type }
  if (format !== 'multipart') delete step.files
  if (format === 'raw') {
    if (!step.content_type) step.content_type = 'application/xml'
    if (!step.raw_body) step.raw_body = ''
  }
  if (format === 'multipart' && !(step.files || []).length) {
    step.files = [{ field: 'file', filename: 'sample.txt', content_type: 'text/plain', content: 'PerfAgent sample file\n' }]
  }
  if ((format === 'form' || format === 'multipart') && step.body) {
    // Form and upload fields are plain text values; nested objects would be rejected.
    for (const [key, value] of Object.entries(step.body)) {
      if (value !== null && typeof value === 'object') step.body[key] = JSON.stringify(value)
    }
  }
}

function fileSize(part: FilePart) {
  if (part.encoding === 'base64') return Math.floor(part.content.replace(/=+$/, '').length * 3 / 4)
  return new TextEncoder().encode(part.content).length
}

function readFile(file: File): Promise<FilePart> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onerror = () => reject(new Error('The file could not be read.'))
    reader.onload = () => {
      const url = String(reader.result)
      resolve({ field: 'file', filename: file.name.replace(/["\r\n]/g, '') || 'upload', content_type: file.type || 'application/octet-stream',
        content: url.slice(url.indexOf(',') + 1), encoding: 'base64' })
    }
    reader.readAsDataURL(file)
  })
}

type Props = { si: number, sti: number, step: PlanStep }

/** How the request body is sent, with the raw text or the files when they apply. */
export function BodyType({ si, sti, step: planStep }: Props) {
  const step = planStep
  const picker = useRef<HTMLInputElement>(null)
  const rawBody = useRef<HTMLTextAreaElement>(null)
  const [fileError, setFileError] = useState('')
  const format: BodyFormat = step.body_format || 'json'
  const edit = (mutate: (step: PlanStep) => void) => editPlan(current => mutate(current.scenarios[si].steps[sti]))
  const files = step.files || []
  const graphql = Boolean(step.graphql_query)
  return <div className="review-body-type">
    <label>How the body is sent
      <select id="reviewBodyFormat" value={format} disabled={graphql} aria-describedby="reviewBodyFormatHint"
        onChange={event => edit(current => setBodyFormat(current, event.target.value as BodyFormat))}>
        {BODY_FORMATS.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
      </select>
    </label>
    <small className="hint" id="reviewBodyFormatHint">{graphql ? 'GraphQL steps send JSON.'
      : format === 'multipart' ? 'The body fields below are sent as text parts, with the files listed here.'
      : format === 'raw' ? 'Sent exactly as written. Use ${name} for a saved value or a data-file column.'
      : format === 'form' ? 'Sent like a classic web form: name=value pairs.'
      : 'Sent as a JSON object.'}</small>

    {format === 'raw' && <div className="review-raw-body">
      <label>Content type
        <DraftInput id="reviewRawType" list="reviewRawTypes" value={step.content_type || ''} placeholder="application/xml"
          onCommit={text => edit(current => { current.content_type = text.trim().replace(/[\r\n]/g, '') })} />
        <datalist id="reviewRawTypes">{RAW_TYPES.map(type => <option key={type} value={type} />)}</datalist>
      </label>
      <label>Body text
        <textarea ref={rawBody} id="reviewRawBody" className="review-json" maxLength={200_000} spellCheck={false} value={step.raw_body || ''}
          placeholder={'<order>\n  <id>${order_id}</id>\n</order>'}
          onChange={event => edit(current => { current.raw_body = event.target.value })} />
      </label>
      <InsertSecret id="reviewRawBodySecret" onPick={name => {
        const next = withSecretAt(rawBody.current, step.raw_body || '', name)
        edit(current => { current.raw_body = next.text })
        requestAnimationFrame(() => { rawBody.current?.focus(); rawBody.current?.setSelectionRange(next.caret, next.caret) })
      }} />
    </div>}

    {format === 'multipart' && <fieldset className="review-files">
      <legend>Files sent with this request</legend>
      {files.map((part, index) => <div className="review-edit-row review-file-row" key={index}>
        <input aria-label="Form field name" placeholder="file" value={part.field}
          onChange={event => edit(current => { current.files![index].field = event.target.value.replace(/["\r\n]/g, '') })} />
        <input aria-label="File name" placeholder="receipt.png" value={part.filename}
          onChange={event => edit(current => { current.files![index].filename = event.target.value.replace(/["\r\n]/g, '') })} />
        <input aria-label="File content type" placeholder="image/png" value={part.content_type}
          onChange={event => edit(current => { current.files![index].content_type = event.target.value.replace(/[\r\n]/g, '') })} />
        <span className="muted review-file-size">{part.encoding === 'base64' ? `${Math.max(1, Math.round(fileSize(part) / 1024))} KB file` : 'text'}</span>
        <button type="button" className="iconbtn" aria-label={'Remove the file ' + (part.filename || '')} disabled={files.length <= 1}
          onClick={() => edit(current => { current.files!.splice(index, 1) })}>×</button>
        {part.encoding !== 'base64' && <textarea aria-label={'Content of ' + (part.filename || 'the file')} className="review-file-text" value={part.content}
          onChange={event => edit(current => { current.files![index].content = event.target.value })} />}
      </div>)}
      <div className="review-file-actions">
        <button type="button" className="btn ghost sm" disabled={files.length >= 10}
          onClick={() => picker.current?.click()}>Add a file from this computer</button>
        <input ref={picker} type="file" hidden onChange={async event => {
          const input = event.currentTarget
          const file = input.files?.[0]
          input.value = ''
          if (!file) return
          if (file.size > MAX_FILE_BYTES) { setFileError('Choose a file of 256 KB or less.'); return }
          setFileError('')
          const selectedFiles = step.files
          try {
            const part = await readFile(file)
            edit(current => {
              if (current.body_format === 'multipart' && current.files && current.files === selectedFiles && current.files.length < 10) {
                current.files = [...current.files, part]
              }
            })
          } catch (error) {
            setFileError(error instanceof Error ? error.message : 'The file could not be read.')
          }
        }} />
      </div>
      {fileError && <p className="review-row-error" role="alert">{fileError}</p>}
      <small className="hint">Files are stored in the plan, up to 256 KB each. Every request sends the same file.</small>
    </fieldset>}
  </div>
}
