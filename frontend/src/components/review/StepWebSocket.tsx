import { editPlan } from '../../workspace/planStore'
import type { Plan, PlanStep, WsSettings } from '../../workspace/reviewModel'
import { DraftInput } from './DraftInput'

type Rule = { metric: string, op: string, value: number, step?: string }

const LIMITS: [metric: string, label: string, unit: 'ms' | '%'][] = [
  ['ws_connect_p95_ms', 'Connect p95 under', 'ms'],
  ['ws_reply_p95_ms', 'Reply p95 under', 'ms'],
  ['ws_session_error_rate', 'Failed sessions under', '%'],
]

/** A WebSocket session: messages to send, the reply to wait for, how long to stay connected, and its limits. */
export function StepWebSocket({ plan, step, si, sti }: { plan: Plan, step: PlanStep, si: number, sti: number }) {
  const ws: WsSettings = step.ws || { messages: [] }
  const name = step.name || ''
  const editWs = (mutate: (ws: WsSettings) => void) => editPlan(current => {
    const target = current.scenarios[si].steps[sti]
    target.ws = target.ws || { messages: [] }
    mutate(target.ws)
  })
  const rules = (plan.thresholds || []) as Rule[]
  const limit = (metric: string) => rules.find(rule => rule.metric === metric && rule.step === name)
  const number = (text: string, min: number, max: number) => {
    const value = Number(text)
    return text.trim() && Number.isInteger(value) && value >= min && value <= max ? value : null
  }
  const expect = ws.expect

  return <div className="review-step-part review-websocket">
    <h5 id="reviewStepSends">WebSocket session</h5>
    <p className="hint">Connects to the path above (ws:// or wss:// on the same site), sends the messages, waits for the reply, keeps the connection open, then closes. Each session counts once in the error rate.</p>
    <label>Messages to send, one per line (use <code>{'${name}'}</code> for saved values or data columns)
      <textarea className="review-json" aria-label="WebSocket messages" rows={3}
        defaultValue={(ws.messages || []).map(message => message.text).join('\n')}
        key={JSON.stringify(ws.messages || [])}
        onBlur={event => {
          const lines = event.currentTarget.value.split('\n').map(line => line.trim()).filter(Boolean).slice(0, 10)
          editWs(current => { current.messages = lines.map(text => ({ text })) })
        }} />
    </label>
    {(ws.messages || []).length > 1 && <label>Pause between messages (ms)
      <DraftInput type="number" min="0" max="10000" value={String(ws.send_interval_ms ?? 0)} onCommit={text => {
        const value = number(text, 0, 10_000)
        if (value != null) editWs(current => { if (value) current.send_interval_ms = value; else delete current.send_interval_ms })
      }} />
    </label>}
    <div className="review-ws-expect" role="group" aria-label="Reply to wait for">
      <label>Wait for a reply
        <select value={expect ? expect.kind : ''} onChange={event => editWs(current => {
          const kind = event.target.value
          if (!kind) delete current.expect
          else current.expect = { kind: kind as 'contains' | 'json_field', value: current.expect?.value || 'ok', ...(kind === 'json_field' ? { path: current.expect?.path || 'type' } : {}) }
        })}>
          <option value="">Don't wait for a reply</option>
          <option value="contains">Reply contains text</option>
          <option value="json_field">Reply JSON field equals</option>
        </select>
      </label>
      {expect?.kind === 'json_field' && <label>Field
        <DraftInput value={expect.path || ''} placeholder="type" onCommit={text => editWs(current => { if (current.expect) current.expect.path = text.trim() })} />
      </label>}
      {expect && <label>{expect.kind === 'json_field' ? 'Equals' : 'Text'}
        <DraftInput value={expect.value} onCommit={text => editWs(current => { if (current.expect && text.trim()) current.expect.value = text.trim() })} />
      </label>}
      {expect && <label>Reply timeout (s)
        <DraftInput type="number" min="1" max="30" value={String(ws.reply_timeout_seconds ?? 5)} onCommit={text => {
          const value = number(text, 1, 30)
          if (value != null) editWs(current => { if (value === 5) delete current.reply_timeout_seconds; else current.reply_timeout_seconds = value })
        }} />
      </label>}
      <label>Stay connected for (s)
        <DraftInput type="number" min="0" max="300" value={String(ws.hold_seconds ?? 5)} onCommit={text => {
          const value = number(text, 0, 300)
          if (value != null) editWs(current => { if (value === 5) delete current.hold_seconds; else current.hold_seconds = value })
        }} />
      </label>
    </div>
    <fieldset className="review-ws-limits">
      <legend>Pass rules for this WebSocket step</legend>
      {LIMITS.filter(([metric]) => metric !== 'ws_reply_p95_ms' || expect).map(([metric, label, unit]) => {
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
