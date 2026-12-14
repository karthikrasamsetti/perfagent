import { copy } from '../../copy'
/* Review opens as a short summary for every plan (Describe redesign, P3): the test sentence,
 * a "Before you approve" checklist with fixes in place, what we send and how load is applied,
 * and Ask PerfAgent. "Summary | Full plan" switches to the full editor and is remembered in this
 * browser. Plans built by the single-request form keep their own summary (GuidedPostReview).
 * The summary reuses the .guided-review[data-compact] rule that hides the full editor. */
import { useState } from 'react'
import { Icon } from '../Icon'
import { selectStep, useReviewState } from '../../workspace/planStore'
import { criterionStatus, type Finding, type Plan } from '../../workspace/reviewModel'
import { testSentence, type SentenceInput } from '../../workspace/testSentence'
import { Bench } from '../describe/Bench'
import { PlanAssistant } from './PlanAssistant'
import { revealStepEditor } from './ReviewJourneys'
import { planLoadShape } from '../../workspace/plannedLoad'
import '../describe/describeStart.css'

const FULL_KEY = 'perfagent:review-full'
type Profile = { stages?: { duration_seconds: number, target_users: number }[], arrival_rate?: number,
  target_request_rate?: number, pre_allocated_vus?: number,
  executor_options?: { executor?: string, rate_stages?: { duration_seconds: number, target_rate: number }[] } }
type Rule = { metric: string, op: string, value: number }

const SEVERITY: Record<string, number> = { error: 0, warning: 1, info: 2 }
/** Where each value in the sentence is edited in the full plan. */
const SECTION = { requests: 'reviewRequestsTitle', traffic: 'reviewWorkloadTitle', must: 'reviewWorkloadTitle', target: 'reviewTargetTitle' } as const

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

type Verdict = 'breach' | 'caution' | 'pass'
type Row = { key: string, verdict: Verdict, title: string, text: string, actions: { label: string, run: () => void }[] }

/** The plan as the Describe sentence, so both pages read the same way. */
function planSentence(plan: Plan) {
  const profile = (plan.load_profile ?? {}) as Profile
  const options = profile.executor_options ?? {}
  const stages = profile.stages ?? []
  const rateStages = options.rate_stages ?? []
  const seconds = (rateStages.length ? rateStages : stages).reduce((sum, s) => sum + s.duration_seconds, 0)
    || Number((options as { duration_seconds?: number }).duration_seconds ?? 0)
  const rate = profile.target_request_rate || profile.arrival_rate || 0
  const users = Math.max(0, ...stages.map(s => s.target_users))
  const steps = plan.scenarios.flatMap(journey => journey.steps.map(step => ({ method: step.method ?? 'GET', path: step.path ?? '' })))
  const kind: SentenceInput['kind'] = profile.target_request_rate ? 'rate' : rateStages.length ? 'arrival-steps' : rate ? 'rate' : 'preset'
  const parts = testSentence({ kind, rate, users, seconds, steps, target: plan.target_base_url ?? '',
    peakStartsPerSecond: Math.max(0, ...rateStages.map(s => s.target_rate)), rules: (plan.thresholds ?? []) as Rule[] })
  const levels = rateStages.length ? rateStages.map(s => s.target_rate) : stages.length ? stages.map(s => s.target_users) : [rate, rate]
  const shape = [rateStages.length || stages.length ? 0 : rate, ...levels]
  const tag = profile.target_request_rate ? `${profile.target_request_rate} req/s` : rateStages.length || profile.arrival_rate
    ? `${Math.max(profile.arrival_rate ?? 0, ...rateStages.map(s => s.target_rate))} journeys/s` : `${users} users`
  return { parts, shape, tag }
}

function host(url?: string) { try { return url ? new URL(url).host : '' } catch { return '' } }

export function PlanSummary() {
  const { plan, findings, blocking, catalog } = useReviewState()
  const [full, setFull] = useState(alwaysFull)
  // Not memoised: the controller edits the plan in place, so the object reference can stay the same.
  const sentence = plan ? planSentence(plan) : null
  if (!plan || plan.guided_post_bindings != null || !sentence) return null
  const compact = !full
  function show(value: boolean) {
    setFull(value)
    try { if (value) localStorage.setItem(FULL_KEY, '1'); else localStorage.removeItem(FULL_KEY) } catch { /* private window */ }
  }
  /** Open the full plan on the step the issue is about. */
  function goTo(item: Finding, field?: string) {
    show(true)
    setTimeout(() => { selectStep(item.scenario!, item.step ?? 0); revealStepEditor(field) }, 0)
  }
  const issues: Row[] = [...findings].sort((a, b) => SEVERITY[a.severity] - SEVERITY[b.severity]).map((item, i) => {
    const step = item.scenario != null && item.step != null ? plan.scenarios[item.scenario]?.steps[item.step] : null
    const actions: Row['actions'] = []
    if (item.code === 'unresolved_value' && !plan.data_file) actions.push({ label: 'Attach test data', run: () => document.getElementById('dataFile')?.click() })
    if (item.scenario != null) actions.push({ label: step ? `Open step ${item.step! + 1}` : 'Open the journey',
      run: () => goTo(item, step ? (item.field === 'path' ? 'reviewStepPath' : undefined) : 'reviewJourneyName') })
    return { key: 'issue' + i, verdict: item.severity === 'error' ? 'breach' : item.severity === 'warning' ? 'caution' : 'pass',
      title: step ? `Step ${item.step! + 1} · ${item.label || step.name || step.path}` : item.severity === 'error' ? 'Must fix' : 'Check',
      text: item.message, actions: actions.slice(0, 2) }
  })
  const criteria = plan.success_criteria ?? []
  const measured = criteria.filter(c => criterionStatus(c, catalog) === 'covered').length
  const rules = (plan.thresholds ?? []).length
  const site = host(plan.target_base_url)
  const ready: Row[] = [
    { key: 'target', verdict: site ? 'pass' : 'breach', title: 'Target', text: site ? site + (plan.target_base_url?.startsWith('https:') ? '' : ' (not HTTPS)') : 'No target address', actions: [] },
    { key: 'load', verdict: 'pass', title: 'Load', text: loadLine(plan.load_profile as Profile), actions: [] },
    { key: 'must', verdict: !rules ? 'caution' : measured < criteria.length ? 'caution' : 'pass', title: 'Must pass',
      text: (rules ? `${rules} pass rule${rules === 1 ? '' : 's'}` : 'No pass rules, so the run cannot fail')
        + (criteria.length ? ` · ${measured} of ${criteria.length} requirement${criteria.length === 1 ? '' : 's'} measured` : ''), actions: [] },
    { key: 'data', verdict: 'pass', title: 'Test data', text: plan.data_file ? plan.data_file.filename || 'Attached' : 'None attached', actions: [] },
  ]
  const verdict: Verdict = blocking ? 'breach' : issues.some(r => r.verdict === 'caution') || ready.some(r => r.verdict !== 'pass') ? 'caution' : 'pass'
  const totalWeight = plan.scenarios.reduce((sum, j) => sum + (j.weight ?? 0), 0) || 1
  return <section className="guided-review plan-summary" aria-label="Test plan summary" data-compact={compact}>
    <div className="plan-summary-bar">
      <p className="plan-summary-name"><strong>{plan.test_name || 'Test plan'}</strong></p>
      <div className="plan-summary-view" role="group" aria-label="How to show the plan">
        <button type="button" id="planSummaryShow" aria-pressed={compact} onClick={() => show(false)}>Summary</button>
        <button type="button" id="planSummaryToggle" aria-pressed={!compact} onClick={() => show(true)}>Full plan</button>
      </div>
    </div>
    {compact && <>
      <div className="plan-summary-bench" data-verdict={verdict}>
        <Bench parts={sentence.parts} shape={sentence.shape} target={sentence.tag} onPart={part => {
          show(true)
          setTimeout(() => {
            // Open the section's editor too: clicking "50 requests/s" means "change the load".
            const heading = document.getElementById(SECTION[part])
            const editor = part === 'requests' ? null : heading?.closest('section')?.querySelector<HTMLDetailsElement>('details.review-editor')
            if (editor) editor.open = true
            heading?.scrollIntoView({ block: 'start', behavior: 'smooth' })
          }, 0)
        }} />
      </div>
      <section className="plan-checklist" aria-labelledby="planChecklistTitle">
        <h3 id="planChecklistTitle">Before you approve</h3>
        <p className="hint">{blocking ? `${blocking} to fix before you can approve.` : issues.length ? `${issues.length} to look at. You can approve without changing them.` : 'Nothing to fix. Check the rows below, then approve.'}</p>
        <ul>{[...issues.slice(0, 6), ...ready].map(row => <li key={row.key} className="plan-check" data-verdict={row.verdict}>
          <span className="plan-check-dot" aria-hidden="true" />
          <span className="plan-check-text"><strong>{row.title}</strong> <span>{row.text}</span></span>
          {row.actions.length > 0 && <span className="plan-check-actions">{row.actions.map(a =>
            <button key={a.label} type="button" className="btn ghost sm" onClick={a.run}>{a.label}</button>)}</span>}
        </li>)}</ul>
        {issues.length > 6 && <button type="button" className="btn ghost sm" onClick={() => show(true)}>{issues.length - 6} more in the full plan</button>}
      </section>
      <div className="guided-review-grid plan-summary-grid">
        <section className="guided-review-card">
          <h3><Icon name="runs" /> What we send</h3>
          {plan.scenarios.map((journey, index) => <div key={index} className="plan-summary-journey">
            <p className="hint">{journey.name}{plan.scenarios.length > 1 ? ` · ${Math.round(100 * (journey.weight ?? 0) / totalWeight)}% of traffic` : ''}</p>
            <ol>{journey.steps.map((step, i) => <li key={i}><code>{step.kind === 'websocket' ? 'WS' : step.kind === 'grpc' ? 'gRPC' : step.method}</code> {step.path}
              <span className="hint">{[step.assertions?.length ? `${step.assertions.length} check${step.assertions.length === 1 ? '' : 's'}` : 'no checks',
                ...(step.extract ?? []).map(e => 'saves ' + e.var + (e.inferred ? ' (guess)' : ''))].join(' · ')}</span></li>)}</ol>
          </div>)}
        </section>
        <section className="guided-review-card">
          <h3><Icon name="pulse" /> How we apply load</h3>
          <p className="guided-run-totals"><strong>{loadLine(plan.load_profile as Profile)}</strong></p>
          <PlanLoadShape profile={plan.load_profile as Parameters<typeof planLoadShape>[0]} />
          <h3 className="plan-summary-sub"><Icon name="shield" /> How the test passes</h3>
          <ul className="guided-pass-rules">{((plan.thresholds ?? []) as Rule[]).map((rule, i) => <li key={i}>{ruleLine(rule)}</li>)}</ul>
          {!rules && <p className="hint">No pass rules yet.</p>}
        </section>
      </div>
      <section className="plan-summary-ask" aria-label={copy.askAi}>
        <h3>{copy.askAi}</h3>
        <PlanAssistant bar />
      </section>
    </>}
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
