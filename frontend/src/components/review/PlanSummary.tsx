/* Review opens as a short summary for every plan (Describe redesign, P2); "Edit full plan"
 * opens the full editor. Plans built by the single-request form keep their own summary
 * (GuidedPostReview). The summary reuses the .guided-review[data-compact] rule that hides
 * the full editor. "Always open the full plan" is remembered in this browser. */
import { useState } from 'react'
import { Icon } from '../Icon'
import { useReviewState } from '../../workspace/planStore'
import { PlanAssistant } from './PlanAssistant'
import { planLoadShape } from '../../workspace/plannedLoad'
import '../describe/describeStart.css'

const FULL_KEY = 'perfagent:review-full'
type Profile = { stages?: { duration_seconds: number, target_users: number }[], arrival_rate?: number,
  target_request_rate?: number, pre_allocated_vus?: number,
  executor_options?: { executor?: string, rate_stages?: { duration_seconds: number, target_rate: number }[] } }
type Rule = { metric: string, op: string, value: number }

function alwaysFull() { try { return localStorage.getItem(FULL_KEY) === '1' } catch { return false } }

export function loadLine(profile: Profile | undefined): string {
  if (!profile) return 'No load set'
  const stages = profile.stages ?? []
  const rateStages = profile.executor_options?.rate_stages ?? []
  const seconds = (rateStages.length ? rateStages : stages).reduce((sum, s) => sum + s.duration_seconds, 0)
    || Number((profile.executor_options as { duration_seconds?: number } | undefined)?.duration_seconds ?? 0)
  const length = seconds >= 120 ? Math.round(seconds / 60) + ' min' : seconds + ' s'
  if (profile.target_request_rate) return `${profile.target_request_rate} requests per second · ${length}`
  if (profile.arrival_rate) return `${profile.arrival_rate} journeys per second · ${length}`
  if (profile.executor_options?.rate_stages?.length) return `Up to ${Math.max(...profile.executor_options.rate_stages.map(s => s.target_rate))} journeys per second · ${length}`
  const peak = Math.max(0, ...stages.map(s => s.target_users))
  return `Up to ${peak} virtual user${peak === 1 ? '' : 's'} · ${length}`
}

export function ruleLine(rule: Rule): string {
  const op = rule.op === '<' ? 'below' : rule.op === '<=' ? 'at most' : rule.op === '>' ? 'above' : rule.op === '>=' ? 'at least' : rule.op
  if (rule.metric === 'error_rate') return `Error rate ${op} ${+(rule.value * 100).toPrecision(6)}%`
  const name = { p50_ms: 'p50', p90_ms: 'p90', p95_ms: 'p95', p99_ms: 'p99', avg_ms: 'Average response time' }[rule.metric] || rule.metric
  return `${name} ${op} ${rule.value} ms`
}

export function PlanSummary() {
  const { plan, planId, findings, blocking } = useReviewState()
  const [fullFor, setFullFor] = useState<string | null>(null)
  const [remember, setRemember] = useState(alwaysFull)
  if (!plan || plan.guided_post_bindings != null) return null
  const compact = !remember && fullFor !== planId
  const warnings = findings.filter(f => f.severity === 'warning').length
  function setAlways(value: boolean) {
    setRemember(value)
    try { if (value) localStorage.setItem(FULL_KEY, '1'); else localStorage.removeItem(FULL_KEY) } catch { /* private window */ }
  }
  return <section className="guided-review plan-summary" aria-label="Test plan summary" data-compact={compact}>
    <div className="section-header guided-review-heading">
      <div><p className="sample-route"><strong>{plan.test_name || 'Test plan'}</strong></p><p className="hint">{plan.target_base_url}</p></div>
      <button type="button" className="btn ghost sm" id="planSummaryToggle" onClick={() => setFullFor(compact ? planId : null)}>{compact ? 'Edit full plan' : 'Show the summary'}</button>
    </div>
    {compact && <div className="guided-review-grid">
      <section className="guided-review-card">
        <h3><Icon name="runs" /> What we send</h3>
        {plan.scenarios.map((journey, index) => <div key={index} className="plan-summary-journey">
          <p className="hint">{journey.name}{plan.scenarios.length > 1 ? ` · ${Math.round(100 * (journey.weight ?? 0) / (plan.scenarios.reduce((sum, j) => sum + (j.weight ?? 0), 0) || 1))}% of traffic` : ''}</p>
          <ol>{journey.steps.map((step, i) => <li key={i}><code>{step.method}</code> {step.path}
            <span className="hint">{[step.assertions?.length ? `${step.assertions.length} check${step.assertions.length === 1 ? '' : 's'}` : 'no checks',
              ...(step.extract ?? []).map(e => 'saves ' + e.var + (e.inferred ? ' (guess)' : ''))].join(' · ')}</span></li>)}</ol>
        </div>)}
      </section>
      <section className="guided-review-card">
        <h3><Icon name="pulse" /> How we apply load</h3>
        <p className="guided-run-totals"><strong>{loadLine(plan.load_profile as Profile)}</strong></p>
        <PlanLoadShape profile={plan.load_profile as Parameters<typeof planLoadShape>[0]} />
        {plan.data_file && <p className="hint">Test data: {plan.data_file.filename}</p>}
      </section>
      <section className="guided-review-card">
        <h3><Icon name="shield" /> How the test passes</h3>
        <ul className="guided-pass-rules">{((plan.thresholds ?? []) as Rule[]).map((rule, i) => <li key={i}>{ruleLine(rule)}</li>)}</ul>
        <p className={'plan-summary-findings' + (blocking ? ' is-blocking' : '')}>{blocking ? `${blocking} must fix before approval` : warnings ? `${warnings} to check before approval` : 'Nothing to fix'}
          {(blocking > 0 || warnings > 0) && <button type="button" className="btn ghost sm" onClick={() => setFullFor(planId)}>See them</button>}</p>
      </section>
    </div>}
    {compact && <section className="guided-review-card plan-summary-ask" aria-label="Ask PerfAgent to change it">
      <h3>Ask PerfAgent to change it</h3>
      <p className="hint">Describe a change in plain words. PerfAgent proposes it and shows what would change; nothing changes until you accept.</p>
      <PlanAssistant />
    </section>}
    <label className="plan-summary-always"><input type="checkbox" checked={remember} onChange={event => setAlways(event.target.checked)} /> Always open the full plan</label>
  </section>
}

/** The same planned-load diagram the full editor shows in "What will run". */
function PlanLoadShape({ profile }: { profile: Parameters<typeof planLoadShape>[0] }) {
  const shape = planLoadShape(profile)
  if (!shape) return null
  return <figure className="review-load-chart plan-summary-load" aria-label="Planned load over time">
    <div className="review-load-axis" aria-hidden="true"><span>{shape.maximum} {shape.unit}</span><span>0</span></div>
    <div className="review-load-plot" aria-hidden="true"><div style={{ clipPath: `polygon(${shape.polygon})` }} /></div>
    <figcaption><span>0 s</span><span>{shape.duration} s</span></figcaption>
  </figure>
}
