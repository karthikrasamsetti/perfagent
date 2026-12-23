import { useState } from 'react'
import { copy } from '../../copy'
import { openSuggestChecks, delScenario, delStep } from '../../workspace/controller'
import { editPlan, selectStep, type ReviewState } from '../../workspace/planStore'
import {
  CAPTURE_SOURCES, CHECK_OPS, setStepKind, CHECK_TYPES, FINDING_LABEL, STATUS_LABEL, captureChip, checkChip, provenance, renameStepReferences, stepStatus, valueUseChip,
  type Assertion, type Capture, type Journey, type PlanStep, type StepInsight,
} from '../../workspace/reviewModel'
import { DraftInput } from './DraftInput'
import { InsertSecret } from './InsertSecret'
import { secretReference, wholeReference } from '../../workspace/secretStore'
import { thinkTimeEdit } from './thinkTime'
import { BodyType, setBodyFormat } from './BodyType'
import { RequestData } from './RequestData'
import { StepRepeat } from './StepRepeat'
import { StepWebSocket } from './StepWebSocket'
import { StepGrpc } from './StepGrpc'

const METHODS = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS']
const secretHeader = (key: string) => /(?:token|secret|api[-_]?key|session|password|auth)|^cookie$/i.test(key)
const validName = (name: string) => /^[A-Za-z_][A-Za-z0-9_]*$/.test(name)

export function openConnectionOptions() {
  const connection = document.getElementById('connDetails') as HTMLDetailsElement | null
  if (!connection) return
  const editor = connection.closest('.review-editor') as HTMLDetailsElement | null
  if (editor) editor.open = true
  connection.open = true
  connection.scrollIntoView({ block: 'center' })
  connection.querySelector('summary')?.focus()
}

type Props = { state: ReviewState, si: number, sti: number, insight: StepInsight | undefined }

/** Everything about one step, always visible beside the outline. */
export function StepEditor({ state, si, sti, insight }: Props) {
  const plan = state.plan!
  const journey = plan.scenarios[si]
  const step = journey?.steps[sti]
  const [thinkError, setThinkError] = useState<{ field: 'min' | 'max', text: string } | null>(null)
  if (!journey || !step) return null
  const status = stepStatus(state.findings, si, sti)
  const own = state.findings.filter(item => item.scenario === si && item.step === sti)
  const journeyFindings = state.findings.filter(item => item.scenario === si && item.step == null)
  const editStep = (mutate: (step: PlanStep) => void, form = false) => editPlan(current => mutate(current.scenarios[si].steps[sti]), { form })
  const editJourney = (mutate: (journey: Journey) => void) => editPlan(current => mutate(current.scenarios[si]))
  const original = state.sources?.snapshot.scenarios?.[si]?.steps?.[sti]
  const labels = state.sources?.sources.journeys?.[si]?.steps?.[sti]
  const origin = {
    endpoint: provenance(labels?.endpoint, original && [original.method || 'GET', original.path], [step.method || 'GET', step.path]),
    body: provenance(labels?.body, original?.body ?? null, step.body ?? null),
    checks: provenance(labels?.checks, original?.assertions || [], step.assertions || []),
  }
  const headers = Object.keys(state.headers)
  const requestHeaders = Object.fromEntries(Object.entries(step.headers || {}).filter(([name]) => !secretHeader(name)))
  const protectedHeaders = Object.entries(step.headers || {}).filter(([name]) => secretHeader(name))
  const requestOptions = { headers: requestHeaders, query_params: step.query_params || {} }
  const sendsBody = !['GET', 'DELETE', 'HEAD', 'OPTIONS'].includes(step.method || 'GET')
  const think = journey.think_time || { min_seconds: 1, max_seconds: 3 }
  // A typed pause that cannot be kept is said beside the fields, never kept as something else (QA B-13).
  const editThink = (field: 'min' | 'max', text: string) => {
    const result = thinkTimeEdit(think, field, text)
    if ('error' in result) { setThinkError({ field, text: result.error }); return }
    setThinkError(null)
    editJourney(current => { current.think_time = result.value })
  }
  const totalWeight = plan.scenarios.reduce((sum, item) => sum + (item.weight || 0), 0) || 1
  const socket = step.kind === 'websocket'
  const call = step.kind === 'grpc'

  // A WebSocket or gRPC reply has no headers or cookies: save a JSON field or a text pattern.
  const reply = socket || call
  const waitsForReply = !socket || Boolean(step.ws?.expect)
  const saves = <div className="review-step-part">
      <h5 id="reviewStepSaves">Values saved for later steps</h5>
      {insight && insight.captures.length > 0 && <ul className="plan-chips" aria-label="Saved values">
        {insight.captures.map(capture => <li key={capture.name} className="plan-chip" data-kind="saves">{captureChip(capture)}</li>)}
      </ul>}
      {!(step.extract || []).length && <p className="hint">{socket
        ? <>Save a value from the reply this step waits for, to use it in a later step as <code>{'${name}'}</code>.</>
        : call
          ? <>Save a value from this call's reply, to use it in a later step as <code>{'${name}'}</code>.</>
          : <>Save a value from this response (an ID or a token) to use it in a later step as <code>{'${name}'}</code>.</>}</p>}
      {!waitsForReply && <p className="hint">Set the reply to wait for above first: PerfAgent reads saved values from that message.</p>}
      {(step.extract || []).map((capture, index) => <CaptureRow key={index} capture={capture} reply={reply}
        onChange={mutate => editStep(current => mutate(current.extract![index]))}
        onRemove={() => editStep(current => { current.extract!.splice(index, 1) })} />)}
      <button type="button" className="btn ghost sm" disabled={!waitsForReply} onClick={() => editStep(current => {
        const taken = new Set((current.extract || []).map(item => item.var))
        let name = 'value', n = 1
        while (taken.has(name)) name = 'value' + ++n
        current.extract = [...(current.extract || []), { var: name, source: 'json', path: '' }]
      })}>{reply ? '+ Save a value from the reply' : '+ Save a value from this response'}</button>
    </div>

  return <section className="review-step-editor" aria-labelledby="reviewStepEditorTitle" data-status={status}>
    <header className="review-step-editor-head">
      <div>
        <p className="review-step-kicker">{journey.name || 'Journey'} · step {sti + 1} of {journey.steps.length}</p>
        <h4 id="reviewStepEditorTitle" tabIndex={-1}>
          {(() => { const badge = socket ? 'WS' : call ? 'gRPC' : step.method || 'GET'; return <span className={'review-method-badge ' + badge}>{badge}</span> })()} {step.name || step.path || 'Request'}
        </h4>
      </div>
      <span className="review-step-state" data-status={status}><span className="status-dot" data-status={status} aria-hidden="true" />{STATUS_LABEL[status]}</span>
    </header>
    <nav className="review-step-jump" aria-label="Parts of this step">
      {([['reviewStepName', 'Request'], ['reviewStepSends', 'What it sends'], ['reviewStepChecks', `Checks (${(step.assertions || []).length})`],
        ['reviewStepSaves', `Saved values (${(step.extract || []).length})`], ['reviewStepJourney', 'Journey']] as const).map(([id, label]) =>
        <button key={id} type="button" onClick={() => {
          const target = document.getElementById(id)
          target?.closest('.review-step-part, .review-step-grid, fieldset')?.scrollIntoView({ block: 'start', behavior: 'smooth' })
          if (target instanceof HTMLElement && target.matches('input, select, textarea')) target.focus({ preventScroll: true })
        }}>{label}</button>)}
    </nav>
    {own.length > 0 && <ul className="review-step-findings">
      {own.map((item, index) => <li key={index} className="review-finding" data-severity={item.severity}>
        <span className="finding-badge">{FINDING_LABEL[item.severity] || item.severity}</span> <span>{item.message}</span>
      </li>)}
    </ul>}

    <div className="review-step-grid">
      <div className="field">
        <label htmlFor="reviewStepName">Step name</label>
        <input id="reviewStepName" value={step.name || ''} placeholder="e.g. Create order" maxLength={120}
          onChange={event => {
            const previous = step.name || ''
            const next = event.target.value
            editPlan(current => {
              renameStepReferences(current, previous, next)
              current.scenarios[si].steps[sti].name = next
            })
          }} />
      </div>
      <div className="field review-step-request">
        <label htmlFor="reviewStepPath">{socket ? 'WebSocket path' : call ? 'gRPC method' : 'Request'}</label>
        <div>
          <select id="reviewStepKind" aria-label="Kind of step" value={step.kind || 'http'}
            onChange={event => editStep(current => setStepKind(current, event.target.value as 'http' | 'websocket' | 'grpc'))}>
            <option value="http">HTTP</option>
            <option value="websocket">WebSocket</option>
            <option value="grpc">gRPC</option>
          </select>
          {!socket && !call && <select id="reviewStepMethod" aria-label="Method" value={step.method || 'GET'} onChange={event => editStep(current => { current.method = event.target.value })}>
            {METHODS.map(method => <option key={method}>{method}</option>)}
          </select>}
          <input id="reviewStepPath" value={step.path || ''} placeholder={call ? '/package.Service/Method' : '/orders/${order_id}'} aria-describedby="reviewStepPathHint"
            onChange={event => editStep(current => { current.path = event.target.value })} />
        </div>
        <p className="hint" id="reviewStepPathHint">{call
          ? <>The full method name, for example <code>/shop.v1.Orders/GetOrder</code>. The call goes to the target's host.</>
          : <>Relative to the target. Use <code>{'${name}'}</code> for a value saved earlier or a data-file column.</>}</p>
        {origin.endpoint && <small className="review-source">Endpoint · {origin.endpoint}</small>}
      </div>
    </div>

    {insight && (insight.uses.length > 0 || insight.captures.length > 0) && <div className="review-step-flow">
      <h5>Data flow</h5>
      <ul className="plan-chips" aria-label="Where this step's values come from and go">
        {insight.uses.map((use, index) => <li key={'u' + index} className="plan-chip" data-kind={use.kind} title={use.destination}>{valueUseChip(use)}</li>)}
        {insight.captures.map(capture => <li key={'c' + capture.name} className="plan-chip" data-kind="saves">{captureChip(capture)}</li>)}
      </ul>
    </div>}

    {reply ? <>
      {socket ? <StepWebSocket plan={plan} step={step} si={si} sti={sti} /> : <StepGrpc plan={plan} step={step} si={si} sti={sti} />}
      {saves}
    </> : <>
    <div className="review-step-part">
      <h5 id="reviewStepSends">What it sends</h5>
      <details><summary>Request execution options</summary>
        {(['query_params','headers'] as const).map(field=><label key={field}>{field==='headers'?'Request headers':'Query parameters'} (JSON object)
          <textarea key={JSON.stringify(requestOptions[field])} defaultValue={JSON.stringify(requestOptions[field])} onBlur={event=>{
            try {
              const fields=JSON.parse(event.currentTarget.value||'{}')
              if(!fields||Array.isArray(fields)||typeof fields!=='object'||Object.values(fields).some(v=>typeof v!=='string'))throw Error()
              event.currentTarget.setCustomValidity('')
              editStep(current=>{
                if(field==='headers'){
                  const names=new Set(Object.keys(fields).map(name=>name.toLowerCase()))
                  const protectedEntries=Object.entries(current.headers || {}).filter(([name])=>secretHeader(name)&&!names.has(name.toLowerCase()))
                  current.headers={...Object.fromEntries(protectedEntries),...fields}
                }else current[field]=fields
              })
            } catch {event.currentTarget.setCustomValidity('Enter a JSON object with text values.');event.currentTarget.reportValidity()}
          }}/></label>)}
        <label>Pause after this step (seconds, overrides journey pause)<DraftInput type="number" min="0" step="any" value={String(step.think_time?.min_seconds??'')} onCommit={text=>editStep(current=>{
          if(!text.trim())delete current.think_time
          else if(Number.isFinite(Number(text))&&Number(text)>=0)current.think_time={min_seconds:Number(text),max_seconds:Number(text)}
        })}/></label>
        <label>Tags for pass rules (comma-separated, e.g. writes)<DraftInput value={(step.tags||[]).join(', ')} onCommit={text=>editStep(current=>{
          const tags=[...new Set(text.split(',').map(tag=>tag.trim()).filter(Boolean))].slice(0,5)
          if(tags.length)current.tags=tags
          else delete current.tags
        })}/></label>
        {protectedHeaders.map(([name]) => <label key={name}>{name} (saved value hidden)
          <input type="password" autoComplete="off" placeholder="Enter a replacement value" onBlur={event => {
            const value = event.currentTarget.value
            event.currentTarget.value = ''
            if (value) editStep(current => { current.headers = { ...current.headers, [name]: value } })
          }} />
          <InsertSecret label={'Insert secret as ' + name} onPick={secret => editStep(current => { current.headers = { ...current.headers, [name]: secretReference(secret) } })} />
          {wholeReference(step.headers?.[name]) && <small className="hint">Sends {step.headers?.[name]} at run time.</small>}
          <button type="button" className="btn ghost sm" onClick={() => editStep(current => { delete current.headers?.[name] })}>Remove {name}</button>
        </label>)}
        <label>How often this request runs<select value={step.run_once ? 'test' : step.once_per_user ? 'user' : 'every'}
          aria-describedby={`stepRepeatHelp-${si}-${sti}`}
          onChange={event=>editStep(current=>{
            const choice = event.target.value
            delete current.run_once; delete current.once_per_user
            if (choice === 'test') current.run_once = true
            if (choice === 'user') current.once_per_user = true
          })}>
          <option value="every">Every iteration</option>
          <option value="user">Once per virtual user (for example, sign in)</option>
          <option value="test">Once for the whole test, shared by every user</option>
        </select></label>
        <small className="hint" id={`stepRepeatHelp-${si}-${sti}`}>{step.run_once
          ? 'Every virtual user reuses what this request captures, as one account.'
          : step.once_per_user
            ? 'Each virtual user sends this once, with its own data row, and keeps what it captures.'
            : 'Sent on every pass through the journey.'}</small>
        <label>Request timeout for this test (seconds)<DraftInput type="number" min="1" max="600" value={String(plan.request_timeout_seconds??'')} onCommit={text=>editPlan(model=>{
          if(!text.trim())delete model.request_timeout_seconds
          else if(Number.isInteger(Number(text)) && Number(text)>=1 && Number(text)<=600) model.request_timeout_seconds=Number(text)
        })}/></label>
      </details>
      {sendsBody && <BodyType key={'body:' + si + ':' + sti} si={si} sti={sti} step={step} />}
      {step.body_format !== 'raw' && <RequestData key={'data:' + si + ':' + sti} plan={plan} si={si} sti={sti} dataColumns={state.dataColumns} dataFileId={state.dataFileId} />}
      {origin.body && <small className="review-source">Request body · {origin.body}</small>}
    </div>

    <StepRepeat step={step} id={`stepRepeat-${si}-${sti}`} editStep={editStep} />

    <div className="review-step-part">
      <h5>Headers</h5>
      <p className="hint">{headers.length ? 'Sent with every request in this test: ' : 'No custom headers. '}
        {headers.map((name, index) => <code key={name}>{name}{index < headers.length - 1 ? ', ' : ''}</code>)}
        {headers.length ? ' (values hidden).' : ''}</p>
      <button type="button" className="btn ghost sm" onClick={openConnectionOptions}>{headers.length ? 'Edit headers' : 'Add a header'}</button>
    </div>

    <div className="review-step-part">
      <h5 id="reviewStepChecks">Checks on the response</h5>
      <ul className="plan-chips" aria-label="Checks">
        {(step.assertions || []).length
          ? (step.assertions || []).map((check, index) => <li key={index} className="plan-chip" data-kind="check">{checkChip(check)}</li>)
          : <li className="plan-chip" data-kind="default">Default status check only</li>}
      </ul>
      {(step.assertions || []).map((check, index) => <CheckRow key={index} check={check}
        onChange={mutate => editStep(current => mutate(current.assertions![index]))}
        onRemove={() => editStep(current => { current.assertions!.splice(index, 1) })} />)}
      <div className="btnrow">
        <button type="button" className="btn ghost sm" onClick={() => editStep(current => {
          current.assertions = [...(current.assertions || []), { kind: 'status', op: 'eq', path: '', value: '200' }]
        })}>+ Add check</button>
        <button type="button" className="btn ghost sm" onClick={() => openSuggestChecks(si, sti)}>{copy.askAiChecks}</button>
      </div>
      {origin.checks && <small className="review-source">Checks · {origin.checks}</small>}
    </div>

    {saves}

    <details className="review-step-part review-graphql" open={Boolean(step.graphql_query) || undefined}>
      <summary>GraphQL</summary>
      {step.graphql_query ? <>
        <p className="hint">This step sends <code>{'{query, variables}'}</code>. The body fields above become the variables.</p>
        <textarea className="review-json" aria-label="GraphQL query" value={step.graphql_query} onChange={event => editStep(current => { current.graphql_query = event.target.value })} />
        <button type="button" className="btn ghost sm" onClick={() => editStep(current => { current.graphql_query = '' })}>Stop sending as GraphQL</button>
      </> : <button type="button" className="btn ghost sm" onClick={() => editStep(current => {
        setBodyFormat(current, 'json')
        current.graphql_query = 'query {\n  \n}'
        if ((current.method || 'GET') === 'GET') current.method = 'POST'
      })}>Send this step as a GraphQL query</button>}
    </details>
    </>}

    <div className="review-step-actions">
      <button type="button" className="btn ghost sm" disabled={journey.steps.length <= 1}
        title={journey.steps.length <= 1 ? 'A journey needs at least one step' : undefined}
        onClick={() => { if (delStep(si, sti)) selectStep(si, Math.max(0, sti - 1)) }}>Remove this step</button>
    </div>

    <fieldset className="review-journey-settings" id="reviewStepJourney">
      <legend>Journey “{journey.name || 'Journey'}” · applies to all its steps</legend>
      {journeyFindings.map((item, index) => <p key={index} className="review-finding" data-severity={item.severity}>
        <span className="finding-badge">{FINDING_LABEL[item.severity] || item.severity}</span> <span>{item.message}</span></p>)}
      <div className="review-step-grid">
        <div className="field">
          <label htmlFor="reviewJourneyName">Journey name</label>
          <input id="reviewJourneyName" value={journey.name || ''} onChange={event => editJourney(current => { current.name = event.target.value })} />
        </div>
        {plan.scenarios.length > 1 && Boolean((plan.load_profile as {target_request_rate?:number})?.target_request_rate) && <div className="field">
          <label htmlFor="journeyRequestRate">Journey HTTP requests/s</label>
          <DraftInput id="journeyRequestRate" type="number" min="1" step="1" value={String(journey.target_request_rate ?? '')}
            onCommit={text => editJourney(current => {
              if (!text.trim()) delete current.target_request_rate
              else if (Number.isSafeInteger(Number(text)) && Number(text) > 0) current.target_request_rate = Number(text)
            })} />
          <small>Split the workload target across journeys. Requests within each journey run in order.</small>
        </div>}
        <div className="field">
          <label htmlFor="reviewJourneyWeight">Traffic share</label>
          {plan.scenarios.length > 1 ? <div className="review-inline">
            <DraftInput id="reviewJourneyWeight" type="number" min="0.01" step="any" value={String(journey.weight ?? 1)} aria-describedby="reviewJourneyWeightHint"
              onCommit={text => { const weight = Number(text); if (Number.isFinite(weight) && weight > 0 && weight <= 1_000_000) editJourney(current => { current.weight = weight }) }} />
            <span id="reviewJourneyWeightHint" className="muted">relative weight = {Math.round((journey.weight || 0) / totalWeight * 100)}% of journeys. Use a number above 0; to stop a journey, remove it.</span>
          </div> : <p className="hint" id="reviewJourneyWeight">100%: this is the only journey.</p>}
        </div>
      </div>
      <div className="field">
        <span className="review-label" id="reviewThinkLabel">Pause after each step (think time)</span>
        <div className="review-inline" role="group" aria-labelledby="reviewThinkLabel">
          <DraftInput type="number" min="0" step="0.5" aria-label="Shortest pause (seconds)" value={String(think.min_seconds)}
            aria-invalid={thinkError?.field === 'min' || undefined} aria-errormessage={thinkError?.field === 'min' ? 'reviewThinkError' : undefined}
            onCommit={text => editThink('min', text)} />
          <span className="muted">to</span>
          <DraftInput type="number" min="0" step="0.5" aria-label="Longest pause (seconds)" value={String(think.max_seconds)}
            aria-invalid={thinkError?.field === 'max' || undefined} aria-errormessage={thinkError?.field === 'max' ? 'reviewThinkError' : undefined}
            onCommit={text => editThink('max', text)} />
          <span className="muted">seconds, chosen at random, like a real user reading the page.</span>
        </div>
        {thinkError && <p className="note err" role="alert" id="reviewThinkError">{thinkError.text} The plan keeps {think.min_seconds} to {think.max_seconds} seconds.</p>}
      </div>
      <button type="button" className="btn ghost sm" disabled={plan.scenarios.length <= 1}
        title={plan.scenarios.length <= 1 ? 'A plan needs at least one journey' : undefined}
        onClick={() => { if (delScenario(si)) selectStep(Math.max(0, si - 1), 0) }}>Remove this journey</button>
    </fieldset>
  </section>
}

function CheckRow({ check, onChange, onRemove }: { check: Assertion, onChange: (mutate: (check: Assertion) => void) => void, onRemove: () => void }) {
  if (check.kind === 'json_shape') {
    let schema = check.value
    try { schema = JSON.stringify(JSON.parse(check.value || ''), null, 2) } catch { /* Keep the original value visible. */ }
    return <div className="review-edit-row">
      <details>
        <summary>Imported JSON response shape</summary>
        <p className="hint">k6 checks required fields, value types, and array items. Extra fields are allowed.</p>
        <pre className="review-json" tabIndex={0} aria-label="Imported response shape">{schema}</pre>
      </details>
      <button type="button" className="iconbtn" aria-label="Remove imported response shape check" onClick={onRemove}>×</button>
    </div>
  }
  const type = CHECK_TYPES.find(item => item.kind === check.kind) || CHECK_TYPES[0]
  return <div className="review-edit-row review-check-row">
    <select aria-label="Kind of check" value={check.kind} onChange={event => onChange(current => {
      current.kind = event.target.value
      if (current.kind === 'json_path' && !current.op) current.op = 'exists'
      if (current.kind !== 'json_path') current.op = 'eq'
    })}>
      {CHECK_TYPES.map(item => <option key={item.kind} value={item.kind}>{item.label}</option>)}
      {!CHECK_TYPES.some(item => item.kind === check.kind) && <option value={check.kind}>{check.kind}</option>}
    </select>
    {type.path && <>
      <input aria-label="JSON field" placeholder="e.g. order.id" value={check.path || ''} onChange={event => onChange(current => { current.path = event.target.value })} />
      <select aria-label="Comparison" value={check.op || 'eq'} onChange={event => onChange(current => { current.op = event.target.value })}>
        {CHECK_OPS.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
      </select>
    </>}
    {!(type.path && check.op === 'exists') && <input aria-label="Expected value" placeholder={type.placeholder} value={check.value || ''}
      onChange={event => onChange(current => { current.value = event.target.value })} />}
    <button type="button" className="iconbtn" aria-label="Remove this check" onClick={onRemove}>×</button>
  </div>
}

function CaptureRow({ capture, reply = false, onChange: change, onRemove }: { capture: Capture, reply?: boolean, onChange: (mutate: (capture: Capture) => void) => void, onRemove: () => void }) {
  const sources = reply ? CAPTURE_SOURCES.filter(([value]) => value === 'json' || value === 'regex') : CAPTURE_SOURCES
  const source = CAPTURE_SOURCES.find(item => item[0] === (capture.source || 'json')) || CAPTURE_SOURCES[0]
  // Any edit by the tester confirms a capture PerfAgent guessed from names.
  const onChange = (mutate: (capture: Capture) => void) => change(current => { mutate(current); delete current.inferred })
  return <div className={'review-edit-row' + (capture.inferred ? ' is-guess' : '')}>
    {capture.inferred && <button type="button" className="review-guess" onClick={() => onChange(() => {})}
      title="PerfAgent guessed this field from the names. Confirm it if it is right, or correct it.">Guessed: confirm</button>}
    <span className="muted">Save</span>
    <input aria-label="Saved value name" placeholder="order_id" value={capture.var} aria-invalid={!validName(capture.var) || undefined}
      onChange={event => onChange(current => { current.var = event.target.value.trim() })} />
    <span className="muted">from the</span>
    <select aria-label="Where to read it" value={capture.source || 'json'} onChange={event => onChange(current => {
      current.source = event.target.value
      if (current.source !== 'json') { delete current.pick; delete current.item_field }
    })}>
      {sources.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
    </select>
    {(capture.source || 'json') === 'json' && <select aria-label="Which value" value={capture.pick || 'value'}
      onChange={event => onChange(current => {
        if (event.target.value === 'random') current.pick = 'random'
        else { delete current.pick; delete current.item_field }
      })}>
      <option value="value">the field</option>
      <option value="random">a random item from the list</option>
    </select>}
    <input aria-label={capture.pick === 'random' ? 'List in the response' : reply ? 'Field or pattern' : 'Field, header, cookie or pattern'}
      placeholder={capture.pick === 'random' ? 'e.g. items (empty: the whole response)' : source[2]} value={capture.path || ''}
      onChange={event => onChange(current => { current.path = event.target.value })} />
    {capture.pick === 'random' && <input aria-label="Field of the item" placeholder="field of the item, e.g. id" value={capture.item_field || ''}
      onChange={event => onChange(current => { current.item_field = event.target.value })} />}
    <button type="button" className="iconbtn" aria-label={'Stop saving ' + (capture.var || 'this value')} onClick={onRemove}>×</button>
    {!validName(capture.var) && <p className="review-row-error">Use letters, digits and _ only, starting with a letter, e.g. <code>order_id</code>.</p>}
  </div>
}
