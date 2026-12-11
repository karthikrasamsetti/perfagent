import { editPlan } from '../../workspace/planStore'
import { useState } from 'react'
import { GRPC_CALL_TYPES, MAX_PROTO_BYTES, grpcService, parseMessageList, parseObject, protoSummary, setGrpcStreaming, type GrpcSettings, type GrpcStreaming, type Plan, type PlanStep } from '../../workspace/reviewModel'
import { DraftInput } from './DraftInput'

type Rule = { metric: string, op: string, value: number, step?: string }

const LIMITS: [metric: string, label: string, unit: 'ms' | '%'][] = [
  ['grpc_p95_ms', 'Call p95 under', 'ms'],
  ['grpc_p99_ms', 'Call p99 under', 'ms'],
  ['grpc_error_rate', 'Failed calls under', '%'],
]
export const GRPC_STATUSES = ['OK', 'CANCELLED', 'UNKNOWN', 'INVALID_ARGUMENT', 'DEADLINE_EXCEEDED', 'NOT_FOUND', 'ALREADY_EXISTS',
  'PERMISSION_DENIED', 'RESOURCE_EXHAUSTED', 'FAILED_PRECONDITION', 'ABORTED', 'OUT_OF_RANGE', 'UNIMPLEMENTED', 'INTERNAL',
  'UNAVAILABLE', 'DATA_LOSS', 'UNAUTHENTICATED']

/** A unary gRPC call: the message, metadata, port, the status and reply field expected, and its limits. */
export function StepGrpc({ plan, step, si, sti }: { plan: Plan, step: PlanStep, si: number, sti: number }) {
  const grpc: GrpcSettings = step.grpc || {}
  const name = step.name || ''
  const editGrpc = (mutate: (grpc: GrpcSettings) => void) => editPlan(current => {
    const target = current.scenarios[si].steps[sti]
    target.grpc = target.grpc || {}
    mutate(target.grpc)
  })
  const rules = (plan.thresholds || []) as Rule[]
  const limit = (metric: string) => rules.find(rule => rule.metric === metric && rule.step === name)
  const number = (text: string, min: number, max: number) => {
    const value = Number(text)
    return text.trim() && Number.isInteger(value) && value >= min && value <= max ? value : null
  }
  const jsonBox = (label: string, field: 'message' | 'metadata', stringsOnly: boolean, hint: string) =>
    <label>{label}
      <textarea className="review-json" aria-label={label} rows={3} key={JSON.stringify(grpc[field] || {})}
        defaultValue={JSON.stringify(grpc[field] || {}, null, 2)}
        onBlur={event => {
          const value = parseObject(event.currentTarget.value, stringsOnly)
          event.currentTarget.setCustomValidity(value ? '' : hint)
          event.currentTarget.reportValidity()
          if (!value) return
          editGrpc(current => {
            if (Object.keys(value).length) current[field] = value as never
            else delete current[field]
          })
        }} />
    </label>
  const expect = grpc.expect
  const streaming = grpc.streaming || 'none'
  const sendsMany = streaming === 'client' || streaming === 'both'
  const repliesMany = streaming === 'server' || streaming === 'both'
  // A step that listens for a set time has no call time to limit (k6 records none).
  const limits = LIMITS.filter(([metric]) => !(grpc.listen_seconds && metric !== 'grpc_error_rate'))
  const dropTimeRules = (current: Plan) => {
    current.thresholds = ((current.thresholds || []) as Rule[])
      .filter(rule => !(rule.step === name && (rule.metric === 'grpc_p95_ms' || rule.metric === 'grpc_p99_ms')))
  }

  return <div className="review-step-part review-grpc">
    <h5 id="reviewStepSends">gRPC call</h5>
    <p className="hint">{{
      none: 'One request and one reply, on the target\'s host.',
      server: 'One request, then the service sends replies until it ends the stream (or until the listening time is over).',
      client: 'The messages below are sent in order, then the service sends one reply.',
      both: 'The messages below are sent in order while the service replies.',
    }[streaming]} Each call counts once in the error rate.</p>
    <label>Call type
      <select value={streaming} onChange={event => editGrpc(current => setGrpcStreaming(current, event.target.value as GrpcStreaming))}>
        {GRPC_CALL_TYPES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
      </select>
    </label>
    <ProtoFile plan={plan} step={step} si={si} sti={sti} />
    {sendsMany
      ? <label>Messages to send (JSON list, in order)
        <textarea className="review-json" aria-label="Messages to send (JSON list, in order)" rows={4} key={JSON.stringify(grpc.messages || [])}
          defaultValue={JSON.stringify(grpc.messages || [{}], null, 2)}
          onBlur={event => {
            const value = parseMessageList(event.currentTarget.value)
            event.currentTarget.setCustomValidity(value ? '' : 'Write a list of 1 to 50 JSON objects, for example [{"symbol": "AAA"}, {"symbol": "BBB"}].')
            event.currentTarget.reportValidity()
            if (value) editGrpc(current => { current.messages = value })
          }} />
      </label>
      : jsonBox('Request message (JSON)', 'message', false, 'Write a JSON object, for example {"symbol": "AAA"}.')}
    {jsonBox('Metadata (JSON, lowercase names)', 'metadata', true, 'Write a JSON object of text values, for example {"x-team": "qa"}.')}
    <div className="review-ws-expect" role="group" aria-label="gRPC connection and reply">
      <label>Port
        <DraftInput type="number" min="1" max="65535" placeholder="Target's port" value={grpc.port ? String(grpc.port) : ''} onCommit={text => {
          if (!text.trim()) { editGrpc(current => { delete current.port }); return }
          const value = number(text, 1, 65535)
          if (value != null) editGrpc(current => { current.port = value })
        }} />
      </label>
      {repliesMany && <label>Stop listening after (s)
        <DraftInput type="number" min="1" max="300" placeholder="When the stream ends" value={grpc.listen_seconds ? String(grpc.listen_seconds) : ''} onCommit={text => {
          if (!text.trim()) { editGrpc(current => { delete current.listen_seconds }); return }
          const value = number(text, 1, 300)
          if (value != null) editPlan(current => {
            const target = current.scenarios[si].steps[sti]
            target.grpc = { ...(target.grpc || {}), listen_seconds: value }
            dropTimeRules(current)
          })
        }} />
      </label>}
      {repliesMany && <label>At least this many replies
        <DraftInput type="number" min="1" max="10000" placeholder="Any number" value={grpc.min_replies ? String(grpc.min_replies) : ''} onCommit={text => {
          if (!text.trim()) { editGrpc(current => { delete current.min_replies }); return }
          const value = number(text, 1, 10000)
          if (value != null) editGrpc(current => { current.min_replies = value })
        }} />
      </label>}
      {/* While listening, the listening time ends the call instead. */}
      {!grpc.listen_seconds && <label>Timeout (s)
        <DraftInput type="number" min="1" max="60" value={String(grpc.timeout_seconds ?? 10)} onCommit={text => {
          const value = number(text, 1, 60)
          if (value != null) editGrpc(current => { if (value === 10) delete current.timeout_seconds; else current.timeout_seconds = value })
        }} />
      </label>}
      <label>Expected status
        <select value={grpc.expect_status || 'OK'} onChange={event => editGrpc(current => {
          if (event.target.value === 'OK') delete current.expect_status
          else current.expect_status = event.target.value
        })}>
          {GRPC_STATUSES.map(status => <option key={status}>{status}</option>)}
        </select>
      </label>
      <label>{repliesMany ? 'Some reply field must equal' : 'Reply field must equal'}
        <select value={expect ? 'json_field' : ''} onChange={event => editGrpc(current => {
          if (event.target.value) current.expect = { kind: 'json_field', path: current.expect?.path || 'id', value: current.expect?.value || '1' }
          else delete current.expect
        })}>
          <option value="">No reply check</option>
          <option value="json_field">Check a reply field</option>
        </select>
      </label>
      {expect && <label>Field
        <DraftInput value={expect.path} placeholder="symbol" onCommit={text => editGrpc(current => { if (current.expect && text.trim()) current.expect.path = text.trim() })} />
      </label>}
      {expect && <label>Equals
        <DraftInput value={expect.value} onCommit={text => editGrpc(current => { if (current.expect && text.trim()) current.expect.value = text.trim() })} />
      </label>}
    </div>
    <fieldset className="review-ws-limits">
      <legend>Pass rules for this gRPC step</legend>
      {grpc.listen_seconds ? <p className="hint">This step listens for a set time, so it has no call time to limit. Limit failed calls, or ask for a number of replies above.</p> : null}
      {limits.map(([metric, label, unit]) => {
        const rule = limit(metric)
        const shown = rule ? +(rule.value * (unit === '%' ? 100 : 1)).toFixed(4) : ''
        return <label key={metric}>{label} ({unit})
          <DraftInput type="number" min="0" step="any" placeholder="No limit" value={String(shown)} onCommit={text => editPlan(current => {
            const value = Number(text)
            const kept = ((current.thresholds || []) as Rule[]).filter(item => !(item.metric === metric && item.step === name))
            if (text.trim() && Number.isFinite(value) && value > 0) kept.push({ metric, op: '<', value: unit === '%' ? value / 100 : value, step: name })
            current.thresholds = kept
          })} />
        </label>
      })}
    </fieldset>
    <label>Tags for pass rules (comma-separated)<DraftInput value={(step.tags || []).join(', ')} onCommit={text => editPlan(current => {
      const target = current.scenarios[si].steps[sti]
      const tags = [...new Set(text.split(',').map(tag => tag.trim()).filter(Boolean))].slice(0, 5)
      if (tags.length) target.tags = tags
      else delete target.tags
    })} /></label>
  </div>
}

/** How k6 finds the method: server reflection, or the service's .proto file carried with the test. */
function ProtoFile({ plan, step, si, sti }: { plan: Plan, step: PlanStep, si: number, sti: number }) {
  const [error, setError] = useState('')
  const proto = step.grpc?.proto || ''
  const service = grpcService(step.path)
  const summary = protoSummary(proto)
  const others = plan.scenarios.flatMap((journey, a) => journey.steps.map((other, b) => ({ other, a, b })))
    .filter(({ other, a, b }) => other.kind === 'grpc' && !(a === si && b === sti) && service && grpcService(other.path) === service
      && (other.grpc?.proto || '') !== proto)
  const setProto = (text: string, where: { a: number, b: number }[] = [{ a: si, b: sti }]) => editPlan(current => {
    for (const { a, b } of where) {
      const target = current.scenarios[a].steps[b]
      target.grpc = target.grpc || {}
      if (text) target.grpc.proto = text
      else delete target.grpc.proto
    }
  })
  const read = async (file: File | undefined) => {
    setError('')
    if (!file) return
    if (file.size > MAX_PROTO_BYTES) { setError(`${file.name} is larger than 256 KB. Add only the file that declares this service.`); return }
    const text = await file.text()
    if (!/\b(service|message)\b/.test(text)) { setError(`${file.name} does not look like a .proto file: it has no service or message.`); return }
    setProto(text)
  }
  const picker = (label: string) => <label className="btn ghost sm">
    {label}
    <input type="file" className="sr-only" accept=".proto,text/plain" aria-label={label + ' for ' + (step.name || 'this step')}
      onChange={event => { void read(event.target.files?.[0]); event.target.value = '' }} />
  </label>

  return <div className="review-grpc-proto" role="group" aria-label="How the test finds the method">
    {proto ? <>
      <p><strong>Uses the service's .proto file</strong>{summary.package && <> · package <code>{summary.package}</code></>}
        {summary.services.length > 0 && <> · {summary.services.length === 1 ? 'service' : 'services'} <code>{summary.services.join(', ')}</code></>}
        {' · '}{Math.max(1, Math.round(new Blob([proto]).size / 1024))} KB. Server reflection is not needed.</p>
      <div className="review-inline">
        {picker('Replace .proto file')}
        <button type="button" className="btn ghost sm" onClick={() => setProto('')}>Use server reflection instead</button>
        {others.length > 0 && <button type="button" className="btn ghost sm" onClick={() => setProto(proto, others)}>
          Use this file for {others.length} other {others.length === 1 ? 'step' : 'steps'} calling {service}</button>}
      </div>
      <details><summary>Show the file</summary><pre className="review-json" tabIndex={0} aria-label=".proto file">{proto}</pre></details>
    </> : <>
      <p><strong>Uses server reflection:</strong> the service describes its methods, so no file is needed. If reflection is off,
        add the service's .proto file (one file; it may import Google's standard types).</p>
      <div className="review-inline">{picker('Add .proto file')}</div>
    </>}
    {error && <p className="review-row-error" role="alert">{error}</p>}
  </div>
}
