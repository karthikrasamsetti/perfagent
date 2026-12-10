import { editPlan } from '../../workspace/planStore'
import { parseObject, type GrpcSettings, type Plan, type PlanStep } from '../../workspace/reviewModel'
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

  return <div className="review-step-part review-grpc">
    <h5 id="reviewStepSends">gRPC call</h5>
    <p className="hint">One call to the method above, on the target's host. The service must have server reflection on; that is how the test finds the method without a .proto file. Each call counts once in the error rate.</p>
    {jsonBox('Request message (JSON)', 'message', false, 'Write a JSON object, for example {"symbol": "AAA"}.')}
    {jsonBox('Metadata (JSON, lowercase names)', 'metadata', true, 'Write a JSON object of text values, for example {"x-team": "qa"}.')}
    <div className="review-ws-expect" role="group" aria-label="gRPC connection and reply">
      <label>Port
        <DraftInput type="number" min="1" max="65535" placeholder="Target's port" value={grpc.port ? String(grpc.port) : ''} onCommit={text => {
          if (!text.trim()) { editGrpc(current => { delete current.port }); return }
          const value = number(text, 1, 65535)
          if (value != null) editGrpc(current => { current.port = value })
        }} />
      </label>
      <label>Timeout (s)
        <DraftInput type="number" min="1" max="60" value={String(grpc.timeout_seconds ?? 10)} onCommit={text => {
          const value = number(text, 1, 60)
          if (value != null) editGrpc(current => { if (value === 10) delete current.timeout_seconds; else current.timeout_seconds = value })
        }} />
      </label>
      <label>Expected status
        <select value={grpc.expect_status || 'OK'} onChange={event => editGrpc(current => {
          if (event.target.value === 'OK') delete current.expect_status
          else current.expect_status = event.target.value
        })}>
          {GRPC_STATUSES.map(status => <option key={status}>{status}</option>)}
        </select>
      </label>
      <label>Reply field must equal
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
      {LIMITS.map(([metric, label, unit]) => {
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
