import { PlannedRateChart, type RateStage } from './PlannedRateChart'
import { Icon } from '../Icon'
import { useState } from 'react'
import { requestJson } from '../../api/client'
import { useReviewState } from '../../workspace/planStore'
import { bodyFields, fieldLabel, GENERATOR_LABELS } from '../describe/GuidedPostForm'

type Preview = { steps: { requests: { method: string, url: string, body: unknown }[] }[] }
type Profile = { target_request_rate?: number, pre_allocated_vus?: number,
  executor_options?: { rate_stages: RateStage[], start_rate?: number } }
type Rule = { metric: string, op: string, value: number }

export function GuidedPostReview() {
  const { plan, planId } = useReviewState()
  const [samples, setSamples] = useState<{ key: string, values: Preview['steps'][number]['requests'] } | null>(null)
  const [error, setError] = useState('')
  const [working, setWorking] = useState(false)
  const [fullPlan, setFullPlan] = useState<string | null>(null)
  const step = plan?.scenarios[0]?.steps[0]
  const profile = plan?.load_profile as Profile | undefined
  if (plan?.guided_post_bindings == null || !['GET', 'POST'].includes(step?.method || '') || plan.scenarios.length !== 1
      || plan.scenarios[0].steps.length !== 1 || profile?.executor_options?.rate_stages.length !== 3) return null
  const compact = fullPlan !== planId
  const previewKey = JSON.stringify([planId, plan])
  const values = samples?.key === previewKey ? samples.values : []
  async function preview() {
    setWorking(true)
    setError('')
    try {
      const result = await requestJson<Preview>('/api/request-preview', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ load_model: plan, samples: 2 }),
      })
      setSamples({ key: previewKey, values: result.steps[0]?.requests ?? [] })
    } catch (reason) { setError((reason as Error).message) }
    finally { setWorking(false) }
  }
  return <section className="guided-review" aria-label="Test plan summary" data-compact={compact}>
    <div className="section-header guided-review-heading">
      <div><p className="sample-route"><span className="review-method">{step?.method}</span> <strong>{step?.path}</strong></p>
        <p className="hint">{plan.target_base_url}</p></div>
      <button type="button" className="btn ghost sm" onClick={() => setFullPlan(compact ? planId : null)}>{compact ? 'Edit full plan' : 'Show guided summary'}</button>
    </div>
    {compact && <div className="guided-review-grid">
      <section className="guided-review-card guided-review-request">
        <h3><Icon name="runs" /> What we send</h3>
        {step?.body && <div className="guided-table"><table>
          <thead><tr><th scope="col">JSON field</th><th scope="col">Source</th></tr></thead>
          <tbody>{bodyFields(step.body).map(({ path, value }) => {
            const token = typeof value === 'string' ? /^\$\{([^}]+)\}$/.exec(value)?.[1] : undefined
            const file = token && plan.data_file?.fields?.includes(token) && plan.guided_post_bindings?.[token]
            const source = file ? file.filename + ' → ' + file.column
              : token ? GENERATOR_LABELS[token] || token : 'Fixed value'
            return <tr key={JSON.stringify(path)}><th scope="row"><code>{fieldLabel(path)}</code></th><td>{source}</td></tr>
          })}</tbody>
        </table></div>}
        {!step?.body && <p className="hint">This request has no body.</p>}
        <div className="btnrow">
          <button type="button" className="btn ghost sm" onClick={() => void preview()} disabled={working}>{working ? 'Building preview…' : 'Preview two requests'}</button>
          <span className="hint">Uses masked data. Sends no traffic.</span>
        </div>
        {error && <p className="note err" role="alert">{error}</p>}
        {values.length > 0 && <div className="guided-previews">{values.map(({ method, url, body }, index) =>
          <div key={index}><strong>Sample {index + 1}</strong><p>{method} {url}</p><pre>{JSON.stringify(body, null, 2)}</pre></div>)}</div>}
      </section>
      <section className="guided-review-card guided-review-workload">
        <h3><Icon name="pulse" /> How we apply load</h3>
        <p className="hint">Report question · Did this request sustain the target rate during the hold?</p>
        <p className="guided-run-totals"><strong>{profile?.target_request_rate ?? '—'}</strong> req/s planned
          <span> · {profile?.pre_allocated_vus ?? '—'} virtual users allocated</span></p>
        <PlannedRateChart stages={profile.executor_options.rate_stages} startRate={profile.executor_options.start_rate} />
        <ol className="guided-stages">{profile?.executor_options?.rate_stages?.map((stage, index) =>
          <li key={index}><span>{['Ramp up', 'Hold', 'Ramp down'][index] ?? 'Next stage'}</span><strong>{stage.duration_seconds}s · {stage.target_rate} req/s at end</strong></li>)}</ol>
      </section>
      <section className="guided-review-card guided-review-outcome">
        <h3><Icon name="shield" /> How the test passes</h3>
        <ul className="guided-pass-rules">{step?.assertions?.map((check, index) => <li key={index}>
          {check.kind === 'status' ? 'HTTP status is ' + check.value
            : check.kind === 'json_path' ? check.path + (check.op === 'exists' ? ' exists' : ' ' + (check.op === 'gt' ? 'is greater than' : check.op) + ' ' + check.value)
            : check.kind.replaceAll('_', ' ')}
        </li>)}
        {(plan.thresholds as Rule[] | undefined)?.map((rule, index) => <li key={'rule-' + index}>
          {rule.metric === 'error_rate' ? 'Error rate ' + rule.op + ' ' + (rule.value * 100) + '%'
            : rule.metric === 'p95_ms' ? 'p95 latency ' + rule.op + ' ' + rule.value + ' ms'
            : rule.metric + ' ' + rule.op + ' ' + rule.value}
        </li>)}</ul>
      </section>
    </div>}
  </section>
}
