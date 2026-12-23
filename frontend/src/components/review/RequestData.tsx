import { copy } from '../../copy'
import { useState } from 'react'
import { requestJson } from '../../api/client'
import { openReviewEditor, refreshUsage } from '../../workspace/controller'
import { editPlan } from '../../workspace/planStore'
import {
  GEN_DEFAULT_ARGS, GEN_KINDS, capturedNames, classifyValue, deleteAt, earlierCaptures, flattenBody, getAt,
  pathLabel, setAt, type BodyField, type Json, type Plan, type ValueSource,
} from '../../workspace/reviewModel'
import { DraftInput } from './DraftInput'
import { InsertSecret } from './InsertSecret'
import { currentProjectId } from '../../workspace/controller'
import { secretReference, useSecretNames } from '../../workspace/secretStore'

type Body = Record<string, Json>
type Props = { plan: Plan, si: number, sti: number, dataColumns: string[], dataFileId: string | null }

const SOURCE_LABEL: Record<ValueSource['source'], string> = {
  fixed: 'Fixed value', file: 'From data file', generated: 'Generated', captured: 'From an earlier response', mixed: 'Text with values in it',
  secret: 'From the secret store',
}
type FixedKind = 'text' | 'number' | 'bool' | 'null' | 'json'
const fixedKind = (value: Json): FixedKind => value === null ? 'null' : typeof value === 'boolean' ? 'bool' :
  typeof value === 'number' ? 'number' : typeof value === 'object' ? 'json' : 'text'

/** What the step sends: one row per body field, each with where its value comes from. */
export function RequestData({ plan, si, sti, dataColumns, dataFileId }: Props) {
  const step = plan.scenarios[si].steps[sti]
  const [jsonText, setJsonText] = useState<string | null>(null)
  const [jsonStatus, setJsonStatus] = useState<{ ok: boolean, text: string } | null>(null)
  const [newField, setNewField] = useState('')
  const [aiNote, setAiNote] = useState<{ kind: 'info' | 'err', text: string } | null>(null)
  const [undo, setUndo] = useState<Body | null>(null)
  const secretNames = useSecretNames(currentProjectId()).names
  const captured = capturedNames(plan)
  const earlier = earlierCaptures(plan, si, sti)
  const editStep = (mutate: (body: Body) => void, form = false) =>
    editPlan(current => mutate(current.scenarios[si].steps[sti].body as Body), { form })
  const setField = (path: BodyField['path'], value: Json) => editStep(body => setAt(body, path, value))

  if (!step.body) {
    return <>
      <p className="review-empty">This request sends no body.</p>
      <button type="button" className="btn ghost sm" onClick={() => editPlan(current => { current.scenarios[si].steps[sti].body = {} })}>+ Add a body</button>
    </>
  }

  if (jsonText !== null) {
    return <>
      <textarea className="review-json" aria-label="Request body as JSON" value={jsonText} onChange={event => {
        const text = event.target.value
        setJsonText(text)
        try {
          const value = text.trim() ? JSON.parse(text) : null
          if (value !== null && (typeof value !== 'object' || Array.isArray(value))) throw new Error('the body must be a JSON object { … }')
          editPlan(current => { current.scenarios[si].steps[sti].body = value })
          setJsonStatus({ ok: true, text: 'Valid JSON, saved to the plan.' })
        } catch (error) {
          setJsonStatus({ ok: false, text: 'Not saved yet: ' + (error instanceof Error ? error.message : 'invalid JSON') })
        }
      }} />
      <p className={'statusline ' + (jsonStatus?.ok === false ? 'err' : 'ok')} role="status">{jsonStatus?.text}</p>
      <button type="button" className="btn ghost sm" onClick={() => { setJsonText(null); setJsonStatus(null) }}>← Back to the field list</button>
    </>
  }

  function chooseSource(field: BodyField, source: string) {
    const current = getAt(step.body as Json, field.path)
    if (source === 'fixed') return setField(field.path, typeof current === 'string' && /\$\{/.test(current) ? '' : current ?? '')
    if (source === 'generated') return setField(field.path, '${uuid}')
    if (source === 'secret') return secretNames[0] ? setField(field.path, secretReference(secretNames[0])) : setAiNote({ kind: 'err', text: 'This project has no secrets yet. Add one in Project settings, Environments and secrets.' })
    if (source === 'captured' && earlier.length) return setField(field.path, '${' + earlier[0] + '}')
    if (source === 'file') {
      if (!dataColumns.length) {
        setAiNote({ kind: 'err', text: 'Upload a data file under Test data first. Then choose one of its columns for this field.' })
        openReviewEditor('dataFile', 'dz')
        return
      }
      const name = String(field.path[field.path.length - 1]).toLowerCase()
      return setField(field.path, '${' + (dataColumns.find(column => column.toLowerCase() === name) || dataColumns[0]) + '}')
    }
  }

  function addField() {
    const parts = newField.split('.').map(part => part.trim()).filter(Boolean)
    if (!parts.length) return
    editStep(body => {
      let node = body
      parts.slice(0, -1).forEach(part => {
        if (!node[part] || typeof node[part] !== 'object' || Array.isArray(node[part])) node[part] = {}
        node = node[part] as Body
      })
      node[parts[parts.length - 1]] = ''
    })
    setNewField('')
  }

  async function suggest() {
    setAiNote({ kind: 'info', text: 'The AI is choosing a source for each field…' })
    try {
      const payload: Record<string, unknown> = { body: step.body }
      if (dataFileId) payload.data_file_id = dataFileId
      const result = await requestJson<{ body: Body }>('/api/dynamize', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) })
      setUndo(structuredClone(step.body as Body))
      editPlan(current => { current.scenarios[si].steps[sti].body = result.body })
      setAiNote(null)
      void refreshUsage()
    } catch (error) {
      setAiNote({ kind: 'err', text: 'Could not get a suggestion: ' + (error instanceof Error ? error.message : 'unknown error') })
    }
  }

  const fields = flattenBody(step.body as Json)
  return <>
    {fields.length ? <div className="review-fields" role="table" aria-label="Request body fields">
      <div className="review-field review-field-head" role="row">
        <span role="columnheader">Field</span><span role="columnheader">Comes from</span><span role="columnheader">Value</span><span />
      </div>
      {fields.map(field => {
        const label = pathLabel(field.path)
        const source = classifyValue(field.value, captured, dataColumns)
        const options: [string, string][] = [['fixed', SOURCE_LABEL.fixed], ['file', SOURCE_LABEL.file], ['generated', SOURCE_LABEL.generated]]
        if (earlier.length || source.source === 'captured') options.push(['captured', SOURCE_LABEL.captured])
        if (source.source === 'mixed') options.push(['mixed', SOURCE_LABEL.mixed])
        options.push(['secret', SOURCE_LABEL.secret])
        return <div className="review-field" role="row" data-source={source.source} key={label}>
          <code role="cell" title={label}>{label}</code>
          <span role="cell">
            <select aria-label={'Where ' + label + ' comes from'} value={source.source} onChange={event => chooseSource(field, event.target.value)}>
              {options.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
            </select>
          </span>
          <span role="cell" className="review-field-value">
            <ValueEditor field={field} source={source} earlier={earlier} dataColumns={dataColumns} secretNames={secretNames} onSet={value => setField(field.path, value)} />
          </span>
          <span role="cell">
            <button type="button" className="iconbtn" aria-label={'Remove field ' + label} title="Remove this field"
              onClick={() => editStep(body => deleteAt(body, field.path))}>×</button>
          </span>
        </div>
      })}
    </div> : <p className="review-empty">The body is empty. Add a field.</p>}
    <div className="btnrow review-field-actions">
      <input aria-label="New field name" placeholder="new field name, e.g. address.city" value={newField}
        onChange={event => setNewField(event.target.value)}
        onKeyDown={event => { if (event.key === 'Enter') { event.preventDefault(); addField() } }} />
      <button type="button" className="btn ghost sm" onClick={addField}>+ Add field</button>
      <span className="spacer" />
      <button type="button" className="btn ghost sm" onClick={() => void suggest()} disabled={aiNote?.kind === 'info'}>{copy.askAiData}</button>
      <button type="button" className="btn ghost sm" onClick={() => setJsonText(JSON.stringify(step.body, null, 2))}>Edit as JSON</button>
    </div>
    {aiNote && <p className={'note ' + aiNote.kind} role="status">{aiNote.text}</p>}
    {undo && <div className="note ok review-ai-applied">
      <span>The AI filled in the sources above. Check them. Nothing is final until you approve.</span>
      <button type="button" className="btn ghost sm" onClick={() => { editPlan(current => { current.scenarios[si].steps[sti].body = undo }); setUndo(null) }}>Undo</button>
    </div>}
  </>
}

function ValueEditor({ field, source, earlier, dataColumns, secretNames, onSet }: {
  field: BodyField, source: ValueSource, earlier: string[], dataColumns: string[], secretNames: string[], onSet: (value: Json) => void,
}) {
  const label = pathLabel(field.path)
  if (source.source === 'secret') {
    return <select aria-label={'Secret for ' + label} value={source.token} onChange={event => onSet(secretReference(event.target.value))}>
      {!secretNames.includes(source.token) && <option value={source.token}>{source.token} (not in the store)</option>}
      {secretNames.map(name => <option key={name} value={name}>{name}</option>)}
    </select>
  }
  if (source.source === 'fixed') {
    const kind = fixedKind(field.value)
    const shown = kind === 'text' ? String(field.value) : kind === 'null' ? '' : JSON.stringify(field.value)
    const commit = (text: string) => {
      if (kind === 'number') { const number = Number(text); if (text.trim() !== '' && !Number.isNaN(number)) onSet(number); return }
      if (kind === 'bool') return onSet(/^(true|yes|1)$/i.test(text.trim()))
      if (kind === 'json') { try { onSet(JSON.parse(text)) } catch { /* keep the last valid value */ } return }
      onSet(text)
    }
    const changeKind = (next: string) => {
      const text = field.value === null ? '' : typeof field.value === 'object' ? JSON.stringify(field.value) : String(field.value)
      if (next === 'number') { const number = Number(text); onSet(Number.isNaN(number) || !text.trim() ? 0 : number) }
      else if (next === 'bool') onSet(/^(true|yes|1)$/i.test(text.trim()))
      else if (next === 'null') onSet(null)
      else onSet(text)
    }
    return <>
      <DraftInput aria-label={'Value of ' + label} value={shown} disabled={kind === 'null'} placeholder={kind === 'null' ? '(empty)' : ''} onCommit={commit} />
      <select className="sm" aria-label={'Kind of value for ' + label} value={kind} onChange={event => changeKind(event.target.value)}>
        <option value="text">text</option><option value="number">number</option><option value="bool">true / false</option>
        <option value="null">empty (null)</option>{kind === 'json' && <option value="json">list / object</option>}
      </select>
    </>
  }
  if (source.source === 'file') {
    return <select aria-label={'Column for ' + label} value={source.token} onChange={event => onSet('${' + event.target.value + '}')}>
      {dataColumns.map(column => <option key={column} value={column}>column: {column}</option>)}
    </select>
  }
  if (source.source === 'generated') {
    const base = source.base || ''
    const args = (source.args || '').split(',').map(part => part.trim())
    const withArgs = (value: string) => onSet('${' + base + '(' + value + ')}')
    return <>
      <select aria-label={'What to generate for ' + label} value={base} onChange={event => {
        const next = event.target.value
        onSet('${' + next + (GEN_DEFAULT_ARGS[next] ? '(' + GEN_DEFAULT_ARGS[next] + ')' : '') + '}')
      }}>
        {GEN_KINDS.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
        {!GEN_KINDS.some(([value]) => value === base) && <option value={base}>{source.token}</option>}
      </select>
      {base === 'randomInt' && <>
        <DraftInput className="sm" type="number" aria-label="From" value={args[0] || '1'} onCommit={text => withArgs(text + ',' + (args[1] || '100'))} />
        <span className="muted">to</span>
        <DraftInput className="sm" type="number" aria-label="To" value={args[1] || '100'} onCommit={text => withArgs((args[0] || '1') + ',' + text)} />
      </>}
      {base === 'randomString' && <><DraftInput className="sm" type="number" min="1" aria-label="Length" value={args[0] || '8'} onCommit={withArgs} /><span className="muted">characters</span></>}
      {base === 'randomFrom' && <DraftInput aria-label="Choices, comma-separated" placeholder="a, b, c" value={source.args || ''} onCommit={withArgs} />}
      {base === 'dateOffset' && <><DraftInput className="sm" type="number" aria-label="How many days" value={args[0] || '3'} onCommit={text => withArgs(text + ",'days'")} /><span className="muted">days from now</span></>}
    </>
  }
  if (source.source === 'captured') {
    const available = earlier.includes(source.token)
    return <select aria-label="Captured response value" value={available ? source.token : ''} onChange={event => onSet('${' + event.target.value + '}')}>
      {!available && <option value="" disabled>{source.token} (not saved before this step)</option>}
      {earlier.map(name => <option key={name} value={name}>{name}</option>)}
    </select>
  }
  return <>
    <DraftInput aria-label={'Text of ' + label} value={String(field.value)} onCommit={onSet} />
    <InsertSecret label={'Insert secret into ' + label} onPick={name => onSet(String(field.value) + secretReference(name))} />
  </>
}
