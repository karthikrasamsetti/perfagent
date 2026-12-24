import { useEffect, useState, useSyncExternalStore } from 'react'
import { requestJson } from '../api/client'
import { verifyEnvironment, verifyExecutionPlanId } from '../workspace/controller'
import { type Budgets, budgetSummary } from './releaseBudgets'

type Policy = {
  environment: string; baseline_id: string; baseline_release: string | null; baseline_created_at: string | null
  baseline_p95_ms: number | null; approved_at: string; budgets: Budgets
}

function subscribe(update: () => void) {
  window.addEventListener('perfagent:verify-execution', update)
  return () => window.removeEventListener('perfagent:verify-execution', update)
}

/** Tells the user, before they start, what this run will be judged against. */
export function ReleaseContext() {
  const planId = useSyncExternalStore(subscribe, verifyExecutionPlanId)
  const environment = useSyncExternalStore(subscribe, verifyEnvironment)
  const [policies, setPolicies] = useState<Policy[] | null>(null)
  useEffect(() => {
    setPolicies(null)
    if (!planId) return
    const controller = new AbortController()
    requestJson<{ policies: Policy[] }>('/api/plans/' + encodeURIComponent(planId) + '/release-policies', { signal: controller.signal })
      .then(result => setPolicies(Array.isArray(result.policies) ? result.policies : []))
      .catch(() => { if (!controller.signal.aborted) setPolicies([]) })
    return () => controller.abort()
  }, [planId])
  if (!planId || policies === null) return null
  const policy = policies.find(item => item.environment === environment)
  const label = environment || 'Unlabeled'
  return <section className={'release-context' + (policy ? ' has-baseline' : '')} aria-labelledby="releaseContextTitle">
    <h3 id="releaseContextTitle">Release decision</h3>
    {policy ? <>
      <p>This run will be judged against baseline <strong>{policy.baseline_release || policy.baseline_id.slice(0, 8)}</strong>
        {policy.baseline_p95_ms != null && <> (p95 {Number(policy.baseline_p95_ms.toPrecision(4))} ms)</>} in environment <strong>{label}</strong>.</p>
      <p className="hint">Budgets: {budgetSummary(policy.budgets)}. Approved {new Date(policy.approved_at).toLocaleDateString()}.</p>
    </> : <>
      <p>No baseline yet for environment <strong>{label}</strong>, so this run’s release decision will be <strong>Needs evidence</strong>.</p>
      <p className="hint">If this full run passes its k6 thresholds, open its report and choose <strong>Make this run the baseline</strong> to set release budgets. Later runs are then judged Ready or Blocked.</p>
    </>}
    {policies.length > (policy ? 1 : 0) && <p className="hint">Other environments with a baseline: {policies.filter(item => item !== policy).map(item => item.environment || 'Unlabeled').join(', ')}.</p>}
  </section>
}
