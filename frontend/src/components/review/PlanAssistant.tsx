import { copy } from '../../copy'
import { useEffect, useId, useRef, useState } from 'react'
import { requestJson } from '../../api/client'
import { editPlan, getReviewState, useReviewState } from '../../workspace/planStore'
import type { Plan } from '../../workspace/reviewModel'

/** Event (detail: the instruction) that fills the Review assistant from elsewhere. */
export const REVIEW_ASK_EVENT = 'perfagent:review-ask'

type Proposal = { proposed: Plan, changes: { label: string }[], explanation: string }
/** Ask PerfAgent to change the plan. `bar`: always open as one line (the Review summary). */
export function PlanAssistant({ bar = false }: { bar?: boolean } = {}) {
  const { planId, plan, draftEvidence } = useReviewState()
  return planId && plan ? <div key={planId}>
    {!!draftEvidence?.assumptions.length && <details><summary>Draft assumptions</summary><ul>{draftEvidence.assumptions.map((item,i)=><li key={i}><strong>{item.source}</strong> · {item.text}</li>)}</ul></details>}
    <ProposalEditor id={planId} plan={plan} originalDraft={draftEvidence?.original} bar={bar} />
  </div> : null
}

function ProposalEditor({ id, plan, originalDraft, bar }: { id: string, plan: Plan, originalDraft?: Plan, bar?: boolean }) {
  const [instruction, setInstruction] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [proposal, setProposal] = useState<Proposal | null>(null)
  const [original, setOriginal] = useState('')
  const askId = useId()
  const inFlight = useRef(false)   // a double click must not start a second paid AI call
  const field = useRef<HTMLTextAreaElement>(null)
  // Verify's "Open in Review" hands over the change the AI suggested, to preview here.
  useEffect(() => {
    if (!bar) return
    const take = (event: Event) => {
      const text = (event as CustomEvent<string>).detail
      if (typeof text !== 'string' || !text.trim()) return
      setInstruction(text.slice(0, 2000)); setProposal(null); setMessage('')
      requestAnimationFrame(() => field.current?.focus())
    }
    window.addEventListener(REVIEW_ASK_EVENT, take)
    return () => window.removeEventListener(REVIEW_ASK_EVENT, take)
  }, [bar])
  async function propose() {
    if (inFlight.current) return
    inFlight.current = true
    setBusy(true)
    setProposal(null)
    setMessage('')
    setOriginal(JSON.stringify(plan))
    try {
      const result = await requestJson<Proposal>('/api/plan/' + encodeURIComponent(id) + '/refine', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ instruction, load_model: plan }),
      })
      setMessage(result.explanation)
      if (result.changes.length) setProposal(result)
    } catch (error) { setMessage(error instanceof Error ? error.message : String(error)) }
    finally { setBusy(false); inFlight.current = false }
  }
  async function compareDraft() {
    setBusy(true)
    try {
      const result = await requestJson<Pick<Proposal,'changes'>>('/api/plan-diff', {
        method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({before:originalDraft,after:plan}),
      })
      setMessage(result.changes.map(change=>change.label).join(' · ') || 'The plan matches the AI draft.')
    } catch(error) { setMessage(String(error)) }
    finally { setBusy(false) }
  }
  function accept() {
    if (!proposal) return
    if (getReviewState().planId !== id || JSON.stringify(getReviewState().plan) !== original) {
      setMessage('Your draft changed. Request a fresh proposal.')
    } else {
      editPlan(draft => Object.assign(draft, proposal.proposed), { form: true })
      setMessage('Changes applied. Review the updated plan before approval.')
    }
    setProposal(null)
  }
  const result = <>
    <p role="status">{message}</p>
    {proposal && <><ul>{proposal.changes.map((change,i) => <li key={i}>{change.label}</li>)}</ul>
      <div className="btnrow"><button className="btn" onClick={accept}>Accept changes</button><button className="btn ghost" onClick={() => {setProposal(null);setMessage('Proposal discarded.')}}>Reject changes</button></div></>}
  </>
  if (bar) return <div className="plan-assistant-bar">
    <form onSubmit={event => { event.preventDefault(); if (instruction.trim() && !busy) void propose() }}>
      <label className="sr-only" htmlFor={askId}>Requested change</label>
      <textarea ref={field} id={askId} rows={1} maxLength={2000} value={instruction} onChange={e => setInstruction(e.target.value)}
        onKeyDown={event => { if (event.key === 'Enter' && (event.metaKey || event.ctrlKey || !event.shiftKey)) { event.preventDefault(); if (instruction.trim() && !busy) void propose() } }}
        placeholder="For example: run 100 requests per second for 10 minutes, or check order_id after checkout" />
      <button type="submit" className="btn" disabled={busy || !instruction.trim()}>{busy ? 'Preparing…' : copy.askAiChange}</button>
    </form>
    {result}
  </div>
  return <details className="card"><summary>{copy.askAi}</summary>
    <label className="field">Requested change<textarea maxLength={2000} value={instruction} onChange={e => setInstruction(e.target.value)} placeholder="Add a check for order_id after checkout" /></label>
    <button type="button" className="btn ghost" disabled={busy || !instruction.trim()} onClick={propose}>{busy ? 'Preparing proposal…' : copy.askAiChange}</button>
    {originalDraft && <button className="btn ghost" disabled={busy} onClick={compareDraft}>Changes from the AI draft</button>}
    <p role="status">{message}</p>
    {proposal && <><ul>{proposal.changes.map((change,i) => <li key={i}>{change.label}</li>)}</ul>
      <div className="btnrow"><button className="btn" onClick={accept}>Accept changes</button><button className="btn ghost" onClick={() => {setProposal(null);setMessage('Proposal discarded.')}}>Reject changes</button></div></>}
  </details>
}
