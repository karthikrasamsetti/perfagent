import { copy } from '../../copy'
import { useRef, useState } from 'react'
import { requestJson } from '../../api/client'
import { editPlan, getReviewState, useReviewState } from '../../workspace/planStore'
import type { Plan } from '../../workspace/reviewModel'

type Change = { label: string }
type Suggestion = {
  id: string, source: 'rules' | 'ai', kind: string, title: string, why: string,
  changes?: Change[], proposed?: Plan, instruction?: string,
}
type Preview = { proposed: Plan, changes: Change[], explanation: string }
type State = { status: 'open' | 'accepted' | 'rejected', preview?: Preview, note?: string }

/** Improvements to the generated plan: fixed rules first, then an optional AI pass.
 *  Each shows its change; nothing is applied until the tester accepts it. */
export function PlanImprovements() {
  const { planId, plan } = useReviewState()
  const [items, setItems] = useState<Suggestion[] | null>(null)
  const [states, setStates] = useState<Record<string, State>>({})
  const [busy, setBusy] = useState('')
  const [message, setMessage] = useState('')
  const basis = useRef('')
  if (!planId || !plan) return null
  const id = planId

  async function load(ai: boolean) {
    if (busy) return
    setBusy(ai ? 'ai' : 'rules'); setMessage('')
    basis.current = JSON.stringify(getReviewState().plan)
    try {
      const result = await requestJson<{ suggestions: Suggestion[] }>(
        `/api/plans/${encodeURIComponent(id)}/improvements${ai ? '/ai' : ''}`,
        { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ load_model: getReviewState().plan }) })
      setItems(current => ai ? [...(current ?? []).filter(item => item.source !== 'ai'), ...result.suggestions] : result.suggestions)
      if (!ai) setStates({})
      if (!result.suggestions.length) setMessage(ai ? 'The AI has nothing further to suggest.' : 'No improvements found by the fixed rules.')
    } catch (error) {
      setMessage(error instanceof Error ? error.message : String(error))
    } finally { setBusy('') }
  }

  async function preview(item: Suggestion) {
    if (busy || !item.instruction) return
    setBusy(item.id)
    try {
      const result = await requestJson<Preview>(`/api/plan/${encodeURIComponent(id)}/refine`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ instruction: item.instruction, load_model: getReviewState().plan }),
      })
      basis.current = JSON.stringify(getReviewState().plan)
      setStates(current => ({ ...current, [item.id]: { status: 'open', preview: result,
        note: result.changes.length ? '' : result.explanation || 'No change was needed.' } }))
    } catch (error) {
      setStates(current => ({ ...current, [item.id]: { status: 'open', note: error instanceof Error ? error.message : String(error) } }))
    } finally { setBusy('') }
  }

  function accept(item: Suggestion) {
    const proposed = states[item.id]?.preview?.proposed ?? item.proposed
    if (!proposed) return
    if (JSON.stringify(getReviewState().plan) !== basis.current) {
      setStates(current => ({ ...current, [item.id]: { status: 'open', note: 'The plan changed since this was suggested. Check again for improvements.' } }))
      return
    }
    editPlan(draft => Object.assign(draft, proposed), { form: true })
    basis.current = JSON.stringify(getReviewState().plan)
    // Other rule suggestions were computed against the old plan, so they are asked again.
    setItems(current => (current ?? []).filter(other => other.id === item.id || other.source === 'ai'))
    setStates(current => ({ ...current, [item.id]: { status: 'accepted' } }))
  }

  function reject(item: Suggestion) {
    setStates(current => ({ ...current, [item.id]: { status: 'rejected' } }))
  }

  return <section className="plan-improvements" aria-labelledby="planImprovementsTitle">
    <div className="plan-improvements-head">
      <div>
        <h3 id="planImprovementsTitle">Improve this test</h3>
        <p className="hint">Checks the generated test for shared sign-in, missing checks, fixed test data, values to save and realistic pauses. Nothing changes until you accept it.</p>
      </div>
      <div className="btnrow">
        <button type="button" className="btn ghost sm" disabled={!!busy} onClick={() => void load(false)}>{busy === 'rules' ? 'Checking…' : 'Check for improvements'}</button>
        <button type="button" className="btn ghost sm" disabled={!!busy} onClick={() => void load(true)}>{busy === 'ai' ? 'Asking AI…' : copy.askAiImprove}</button>
      </div>
    </div>
    {message && <p role="status" className="hint">{message}</p>}
    {!!items?.length && <ul className="plan-improvements-list">
      {items.map(item => {
        const state = states[item.id] ?? { status: 'open' }
        const changes = state.preview?.changes ?? item.changes ?? []
        const ready = !!(state.preview?.changes.length || item.proposed)
        return <li key={item.id} className={`plan-improvement ${state.status}`}>
          <p className="plan-improvement-title"><strong>{item.title}</strong>{item.source === 'ai' && <span className="rv-chip">AI suggestion</span>}</p>
          <p className="plan-improvement-why">{item.why}</p>
          {changes.length > 0 && <ul className="plan-improvement-changes" aria-label="Changes">{changes.map((change, index) => <li key={index}>{change.label}</li>)}</ul>}
          {state.note && <p className="hint" role="status">{state.note}</p>}
          {state.status === 'accepted' && <p className="plan-improvement-done">Accepted. Review the updated plan before approval.</p>}
          {state.status === 'rejected' && <p className="plan-improvement-done">Rejected. The plan was not changed.</p>}
          {state.status === 'open' && <div className="btnrow">
            {item.source === 'ai' && !state.preview && <button type="button" className="btn ghost sm" disabled={!!busy} onClick={() => void preview(item)}>{busy === item.id ? 'Preparing…' : 'Preview change'}</button>}
            {ready && <button type="button" className="btn sm" onClick={() => accept(item)}>Accept</button>}
            <button type="button" className="btn ghost sm" onClick={() => reject(item)}>Reject</button>
          </div>}
        </li>
      })}
    </ul>}
  </section>
}
