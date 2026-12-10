import { CHECK_OPS, CHECK_TYPES, type PlanStep, type WaitUntil } from '../../workspace/reviewModel'
import { DraftInput } from './DraftInput'

/** Conditions a step can wait for: every check kind except response time. */
const WAIT_TYPES = CHECK_TYPES.filter(item => item.kind !== 'response_time')
const DEFAULT_WAIT: WaitUntil = { kind: 'json_path', op: 'eq', path: 'status', value: 'completed', max_attempts: 10, interval_seconds: 1 }

type Props = { step: PlanStep, id: string, editStep: (mutate: (step: PlanStep) => void) => void }

/** Send a step once, a set number of times in a row, or again until its response shows a result. */
export function StepRepeat({ step, id, editStep }: Props) {
  const wait = step.wait_until
  const mode = wait ? 'wait' : (step.repeat ?? 1) > 1 ? 'repeat' : 'once'
  const type = WAIT_TYPES.find(item => item.kind === wait?.kind) || WAIT_TYPES[0]
  const editWait = (mutate: (wait: WaitUntil) => void) => editStep(current => { if (current.wait_until) mutate(current.wait_until) })
  return <div className="review-step-part review-step-repeat">
    <h5>Repeat or wait</h5>
    <label htmlFor={id + '-mode'}>How many times it is sent</label>
    <select id={id + '-mode'} value={mode} aria-describedby={id + '-help'} onChange={event => editStep(current => {
      delete current.wait_until; delete current.repeat
      if (event.target.value === 'repeat') current.repeat = 2
      if (event.target.value === 'wait') current.wait_until = { ...DEFAULT_WAIT }
    })}>
      <option value="once">Once</option>
      <option value="repeat">Several times in a row</option>
      <option value="wait">Again until the response shows a result</option>
    </select>
    <small className="hint" id={id + '-help'}>{mode === 'wait'
      ? 'For work that finishes in the background, such as an order that moves to completed. Every try is a real request; the step fails if the result never shows.'
      : mode === 'repeat' ? 'Sends this request, its checks and saved values, this many times before the next step.'
        : 'Sent once on each pass through the journey.'}</small>
    {mode === 'repeat' && <label className="review-inline">Times in a row
      <DraftInput type="number" min="2" max="100" step="1" aria-label="Times in a row" value={String(step.repeat ?? 2)}
        onCommit={text => { const value = Number(text); if (Number.isInteger(value) && value >= 2 && value <= 100) editStep(current => { current.repeat = value }) }} />
    </label>}
    {wait && <>
      <div className="review-edit-row" role="group" aria-label="Result to wait for">
        <span className="muted">Until</span>
        <select aria-label="Kind of result" value={wait.kind} onChange={event => editWait(current => {
          current.kind = event.target.value
          current.op = 'eq'
          current.value = current.kind === 'status' ? '200' : ''
        })}>
          {WAIT_TYPES.map(item => <option key={item.kind} value={item.kind}>{item.label}</option>)}
        </select>
        {type.path && <>
          <input aria-label="JSON field to wait for" placeholder="e.g. status" value={wait.path || ''} onChange={event => editWait(current => { current.path = event.target.value })} />
          <select aria-label="Comparison" value={wait.op || 'eq'} onChange={event => editWait(current => { current.op = event.target.value })}>
            {CHECK_OPS.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
          </select>
        </>}
        {!(type.path && wait.op === 'exists') && <input aria-label="Value to wait for" placeholder={type.kind === 'json_path' ? 'e.g. completed' : type.placeholder}
          value={wait.value || ''} onChange={event => editWait(current => { current.value = event.target.value })} />}
      </div>
      <div className="review-inline">
        <label className="review-inline">Up to
          <DraftInput type="number" min="2" max="100" step="1" aria-label="Most tries" value={String(wait.max_attempts ?? 10)}
            onCommit={text => { const value = Number(text); if (Number.isInteger(value) && value >= 2 && value <= 100) editWait(current => { current.max_attempts = value }) }} />
          <span className="muted">tries,</span>
        </label>
        <label className="review-inline">
          <DraftInput type="number" min="0" max="60" step="0.5" aria-label="Pause between tries (seconds)" value={String(wait.interval_seconds ?? 1)}
            onCommit={text => { const value = Number(text); if (text.trim() && Number.isFinite(value) && value >= 0 && value <= 60) editWait(current => { current.interval_seconds = value }) }} />
          <span className="muted">seconds apart</span>
        </label>
      </div>
    </>}
  </div>
}
