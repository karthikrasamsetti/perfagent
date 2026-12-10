import { useState } from 'react'
import { requestJson } from '../../api/client'
import { suggestCriterionLinks } from '../../workspace/controller'
import { editPlan, useReviewState } from '../../workspace/planStore'
import { checkChip, criterionStatus, type CriterionStatus, type RequirementRef, type SuccessCriterion } from '../../workspace/reviewModel'

const STATUS_TEXT: Record<CriterionStatus, string> = {
  covered: 'Measured', uncovered: 'Not measured yet', broken: 'Link missing',
}
const STATUS_TONE: Record<CriterionStatus, string> = { covered: 'pass', uncovered: 'na', broken: 'fail' }
const KIND_TEXT: Record<RequirementRef['kind'], string> = {
  check: 'Response check', threshold: 'Pass rule', traffic: 'Traffic target',
}

function Criteria() {
  const { plan, catalog } = useReviewState()
  const [draft, setDraft] = useState('')
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState('')
  const [linking, setLinking] = useState<Set<number>>(new Set())
  if (!plan) return null
  const criteria = plan.success_criteria || []
  const labels = new Map(catalog.map(item => [item.ref, item]))
  const edit = (mutate: (list: SuccessCriterion[]) => void) =>
    editPlan(current => { current.success_criteria = current.success_criteria || []; mutate(current.success_criteria) })

  async function add(event: React.FormEvent) {
    event.preventDefault()
    const text = draft.replace(/\s+/g, ' ').trim()
    if (!text || !plan) return
    if (text.length > 300) { setNote('Keep each requirement under 300 characters.'); return }
    if (criteria.length >= 30) { setNote('A plan can hold up to 30 requirements.'); return }
    setBusy(true)
    let links: string[] = []
    try { links = await suggestCriterionLinks(text) } catch { links = [] }
    setBusy(false)
    edit(list => { list.push({ text, links }) })
    setDraft('')
    setNote(links.length
      ? `Linked to ${links.length} existing ${links.length === 1 ? 'item' : 'items'}. Check the links below.`
      : 'Nothing in the plan matches this yet. Link a check, pass rule or rate, or add one in the step editor.')
  }

  const covered = criteria.filter(item => criterionStatus(item, catalog) === 'covered').length
  return <div className="criteria" aria-labelledby="criteriaTitle">
    <div className="section-header">
      <h4 id="criteriaTitle">What must be true?</h4>
      {criteria.length > 0 && <span className={'pill ' + (covered === criteria.length ? 'pass' : 'na')}>
        {covered} of {criteria.length} measured</span>}
    </div>
    <p className="hint">Each requirement gets its own outcome in the report. A requirement with no linked check, pass rule or rate is reported as not measured.</p>
    {criteria.length > 0 && <ul className="criteria-list">
      {criteria.map((item, index) => {
        const status = criterionStatus(item, catalog)
        const available = catalog.filter(option => !item.links.includes(option.ref))
        return <li key={index} className={'criterion ' + status} data-criterion={index}>
          <div className="criterion-head">
            <span className={'pill ' + STATUS_TONE[status]}>{STATUS_TEXT[status]}</span>
            <span className="criterion-text">{item.text}</span>
            <button type="button" className="btn ghost sm" aria-label={'Remove requirement: ' + item.text}
              onClick={() => edit(list => { list.splice(index, 1) })}>Remove</button>
          </div>
          {item.links.length > 0 && <ul className="criterion-links" aria-label="Measured by">
            {item.links.map(link => {
              const known = labels.get(link)
              return <li key={link} className={known ? '' : 'missing'}>
                <span className="muted">{known ? KIND_TEXT[known.kind] : 'No longer in the plan'}</span>{' '}
                <span>{known ? known.label : link.replace(/^\w+:/, '')}</span>
                <button type="button" className="chip-remove" aria-label={'Unlink ' + (known?.label || link) + ' from ' + item.text}
                  onClick={() => edit(list => { list[index].links = list[index].links.filter(value => value !== link) })}>×</button>
              </li>
            })}
          </ul>}
          {available.length > 0 && status === 'covered' && !linking.has(index) && <button type="button" className="btn ghost sm criterion-more"
            onClick={() => setLinking(new Set(linking).add(index))}>Link another check or rule</button>}
          {available.length > 0 && (status !== 'covered' || linking.has(index)) && <select aria-label={'Link evidence for: ' + item.text} value=""
            onChange={event => {
              const ref = event.target.value
              if (ref) edit(list => { list[index].links = [...list[index].links, ref] })
            }}>
            <option value="">Link a check, pass rule or rate…</option>
            {(['check', 'threshold', 'traffic'] as const).map(kind => {
              const options = available.filter(option => option.kind === kind)
              return options.length ? <optgroup key={kind} label={KIND_TEXT[kind] + 's'}>
                {options.map(option => <option key={option.ref} value={option.ref}>{option.label}</option>)}
              </optgroup> : null
            })}
          </select>}
        </li>
      })}
    </ul>}
    <form className="criteria-add" onSubmit={event => void add(event)}>
      <label htmlFor="criterionDraft" className="sr-only">New requirement</label>
      <input id="criterionDraft" value={draft} maxLength={300} onChange={event => setDraft(event.target.value)}
        placeholder="e.g. Checkout returns an order ID" />
      <button type="submit" className="btn ghost sm" disabled={busy || !draft.trim()}>{busy ? 'Linking…' : 'Add requirement'}</button>
    </form>
    <p className="hint" role="status">{note}</p>
  </div>
}

/** One Must pass table: each pass rule, what it applies to, and the requirement it proves.
 *  The rules are edited in "Load & pass rules"; this is the read-out before approval. */
export function ApprovalSummary() {
  const { plan, requirements, planId } = useReviewState()
  if (!plan) return null
  const rules = requirements.filter(rule => !rule.kind || rule.kind === 'threshold')
  const criteria = plan.success_criteria || []
  const proves = (id: string) => criteria.filter(item => item.links.includes(id)).map(item => item.text)
  const checks = plan.scenarios.flatMap(journey => journey.steps.flatMap(step =>
    (step.assertions || []).map(check => ({ step: step.name || step.path, label: checkChip(check) }))))
  return <section aria-label="Approval summary">
    <Criteria />
    <div className="section-header must-pass-head">
      <h4>Pass rules</h4>
      <button type="button" className="btn ghost sm" onClick={() => {
        const panel = document.getElementById('reviewWorkloadTitle')?.closest('section')?.querySelector('details.review-editor') as HTMLDetailsElement | null
        if (panel) { panel.open = true; panel.scrollIntoView({ block: 'start', behavior: 'smooth' }) }
      }}>Edit pass rules</button>
    </div>
    <div className="table-scroll"><table className="must-pass"><thead><tr><th>Applies to</th><th>Measure</th><th>Pass rule</th><th>Proves</th></tr></thead>
      <tbody>{rules.map((rule, index) => {
        const percent = ['error_rate', 'checks_rate', 'page_error_rate', 'ws_session_error_rate', 'grpc_error_rate'].includes(rule.metric)
        const stepKind = rule.metric.startsWith('ws_') ? 'WebSocket step · ' : rule.metric.startsWith('grpc_') ? 'gRPC step · ' : 'Request · '
        const unit = percent ? '%' : rule.metric.endsWith('_ms') ? ' ms' : ''
        const what = proves(rule.ref ?? '')
        return <tr key={rule.id + index} data-requirement={rule.id}><td>{rule.step ? stepKind + rule.step : rule.journey ? 'Journey · ' + rule.journey : rule.tag ? 'Requests tagged · ' + rule.tag : rule.page ? 'Page · ' + rule.page : 'Whole test'}</td>
          <td>{rule.metric.replace(/_ms$/, '').replaceAll('_', ' ')}</td>
          <td>{rule.op} {Number(((rule.target ?? 0) * (percent ? 100 : 1)).toPrecision(8))}{unit}</td>
          <td className={what.length ? '' : 'muted'}>{what.length ? what.join('; ') : 'No requirement yet'}</td></tr>
      })}</tbody></table></div>
    {!rules.length && <p className="hint">Validated pass rules appear here when available.</p>}
    {planId && <RulesFromHistory key={planId} planId={planId} />}
    <details><summary>Response checks in this plan ({checks.length})</summary>
      {checks.length ? <ul>{checks.map((item, index) => <li key={index}><strong>{item.step}</strong> · {item.label}</li>)}</ul>
        : <p>Only default HTTP checks are configured. Add a response expectation if success depends on returned data.</p>}
    </details>
  </section>
}

type RuleSuggestion = { metric: string, op: string, value: number, label: string, current: number | null, why: string }
type RuleSuggestions = { runs: number, needed: number, suggestions: RuleSuggestion[], message: string }

/** Pass rules suggested from this test's own earlier full runs; one click adds or updates a whole-test rule. */
function RulesFromHistory({ planId }: { planId: string }) {
  const [result, setResult] = useState<RuleSuggestions | null>(null)
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState('')
  const show = (value: number, metric: string) => metric === 'error_rate' ? Number((value * 100).toPrecision(6)) + '%' : value + ' ms'
  async function load() {
    setBusy(true); setNote('')
    try { setResult(await requestJson<RuleSuggestions>(`/api/plans/${encodeURIComponent(planId)}/rule-suggestions`)) }
    catch (error) { setNote(error instanceof Error ? error.message : 'Suggestions could not be loaded.') }
    finally { setBusy(false) }
  }
  function use(item: RuleSuggestion) {
    editPlan(plan => {
      type Rule = { metric: string, op: string, value: number, step?: string, journey?: string, tag?: string }
      const rules = (plan.thresholds || (plan.thresholds = [])) as Rule[]
      const existing = rules.find(rule => rule.metric === item.metric && !rule.step && !rule.journey && !rule.tag && ['<', '<='].includes(rule.op))
      if (existing) { existing.op = item.op; existing.value = item.value }
      else rules.push({ metric: item.metric, op: item.op, value: item.value })
    }, { form: true })
    setNote(`Pass rule set: ${item.label} ${item.op} ${show(item.value, item.metric)}. Approve the plan to keep it.`)
  }
  return <div className="rules-history">
    {!result && <button type="button" className="btn ghost sm" disabled={busy} onClick={() => void load()}>{busy ? 'Looking at earlier runs…' : 'Suggest from earlier runs'}</button>}
    {result && <div className="rules-history-body">
      <p className="hint">{result.message}</p>
      {result.suggestions.length > 0 && <ul>{result.suggestions.map(item => {
        const same = item.current === item.value
        return <li key={item.metric}>
          <div><strong>{item.label} {item.op} {show(item.value, item.metric)}</strong>
            {item.current != null && <span className="muted"> · now {show(item.current, item.metric)}</span>}
            <p className="hint">{item.why}</p></div>
          <button type="button" className="btn ghost sm" disabled={same} onClick={() => use(item)}>{same ? 'Already set' : item.current != null ? 'Use this limit' : 'Add this rule'}</button>
        </li>
      })}</ul>}
    </div>}
    {note && <p className="hint" role="status">{note}</p>}
  </div>
}
