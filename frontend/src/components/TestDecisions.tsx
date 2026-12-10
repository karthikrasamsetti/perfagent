import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router'
import { requestJson } from '../api/client'
import { resolveRoute } from '../routing/routes'
import { followWorkspaceUpdates } from '../workspace/updates'

type Plan = {
  plan_id: string; test_name: string; target: string
  latest_report: { run_id: string; verdict: string; release_status: 'ready' | 'blocked' | 'needs_evidence' | null } | null
}

const release = {
  ready: ['pass', 'Ready'], blocked: ['fail', 'Blocked'], needs_evidence: ['na', 'Needs evidence'],
} as const

/** One release decision per test, so a stakeholder sees which test blocks the release. */
export function TestDecisions() {
  const route = resolveRoute(useLocation().pathname)
  const projectId = route.kind === 'dashboard' ? route.projectId : undefined
  const [plans, setPlans] = useState<Plan[] | null>(null)
  useEffect(() => {
    setPlans(null)
    if (!projectId) return
    const controller = new AbortController()
    const updates = followWorkspaceUpdates({
      async refresh() {
        const result = await requestJson<{ plans: Plan[] }>(
          '/api/plans?project_id=' + encodeURIComponent(projectId), { signal: controller.signal },
        )
        if (!controller.signal.aborted) setPlans(Array.isArray(result.plans) ? result.plans : [])
      },
      enabled: () => true,
      accepts: update => update.kind === 'runs' && (!update.projectId || update.projectId === projectId),
    })
    updates.refresh()
    return () => { controller.abort(); updates.dispose() }
  }, [projectId])
  if (!projectId || !plans?.length) return null
  const order = { blocked: 0, needs_evidence: 1, ready: 2 }
  const rows = [...plans].sort((a, b) =>
    (order[a.latest_report?.release_status ?? 'needs_evidence'] ?? 1) - (order[b.latest_report?.release_status ?? 'needs_evidence'] ?? 1))
  return <section className="card test-decisions" aria-labelledby="testDecisionsTitle">
    <header className="section-header"><div>
      <h3 id="testDecisionsTitle">Release decision by test</h3>
      <p className="hint">Each test’s latest run, judged against that test’s approved baseline and budgets.</p>
    </div></header>
    <div className="table-scroll"><table>
      <thead><tr><th scope="col">Test</th><th scope="col">Release</th><th scope="col">k6 thresholds</th><th scope="col">Next step</th></tr></thead>
      <tbody>{rows.map(plan => {
        const latest = plan.latest_report
        const state = latest?.release_status ? release[latest.release_status] : null
        const reportHref = latest ? `/projects/${encodeURIComponent(projectId)}/runs/${encodeURIComponent(latest.run_id)}` : ''
        return <tr key={plan.plan_id}>
          <th scope="row">{plan.test_name}<small>{plan.target}</small></th>
          <td>{state ? <span className={'status-chip ' + state[0]}>{state[1]}</span>
            : <span className="status-chip na">{latest ? 'No baseline' : 'Not run'}</span>}</td>
          <td>{latest ? ({ pass: 'Passed', fail: 'Failed' } as Record<string, string>)[latest.verdict] || 'Inconclusive' : '—'}</td>
          <td>{!latest ? <Link to={`/projects/${encodeURIComponent(projectId)}/tests/${encodeURIComponent(plan.plan_id)}?step=3`}>Verify and run</Link>
            : !latest.release_status ? <Link to={reportHref}>Open report to set a baseline</Link>
            : <Link to={reportHref}>Open report</Link>}</td>
        </tr>
      })}</tbody>
    </table></div>
  </section>
}
