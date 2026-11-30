import { useState } from 'react'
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
          {available.length > 0 && <select aria-label={'Link evidence for: ' + item.text} value=""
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

export function ApprovalSummary() {
  const { plan, requirements } = useReviewState()
  if (!plan) return null
  const rules = requirements.filter(rule => !rule.kind || rule.kind === 'threshold')
  const checks = plan.scenarios.flatMap(journey => journey.steps.flatMap(step =>
    (step.assertions || []).map(check => ({ step: step.name || step.path, label: checkChip(check) }))))
  return <section aria-label="Approval summary">
    <Criteria />
    <h4>Pass rules</h4>
    <div className="table-scroll"><table><thead><tr><th>Applies to</th><th>Measure</th><th>Pass rule</th></tr></thead>
      <tbody>{rules.map((rule, index) => {
        const percent = ['error_rate', 'checks_rate'].includes(rule.metric)
        const unit = percent ? '%' : rule.metric.endsWith('_ms') ? ' ms' : ''
        return <tr key={rule.id + index} data-requirement={rule.id}><td>{rule.step ? 'Request · ' + rule.step : rule.journey ? 'Journey · ' + rule.journey : 'Whole test'}</td>
          <td>{rule.metric.replace(/_ms$/, '').replaceAll('_', ' ')}</td>
          <td>{rule.op} {Number(((rule.target ?? 0) * (percent ? 100 : 1)).toPrecision(8))}{unit}</td></tr>
      })}</tbody></table></div>
    {!rules.length && <p className="hint">Validated pass rules appear here when available.</p>}
    <details><summary>Response expectations ({checks.length})</summary>
      {checks.length ? <ul>{checks.map((item, index) => <li key={index}><strong>{item.step}</strong> · {item.label}</li>)}</ul>
        : <p>Only default HTTP checks are configured. Add a response expectation if success depends on returned data.</p>}
    </details>
  </section>
}
