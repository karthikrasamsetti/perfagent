import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router'
import { requestJson } from '../api/client'
import { resolveRoute } from '../routing/routes'
import { pointText, whatIf, type Capacity } from './capacityModel'

type Test = { plan_id: string; test_name?: string; goal?: string }

const when = (iso: string) => new Date(iso.endsWith('Z') || iso.includes('+') ? iso : iso + 'Z')
  .toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })

/** "How much load can we take?" from a test's past full runs, with a what-if (SCR-5). */
export function CapacityPlanner() {
  const route = resolveRoute(useLocation().pathname)
  const projectId = route.kind === 'dashboard' ? route.projectId : undefined
  const [tests, setTests] = useState<Test[]>([])
  const [chosen, setChosen] = useState('')
  const [capacity, setCapacity] = useState<Capacity | null>(null)
  const [error, setError] = useState('')
  const [expected, setExpected] = useState('')

  useEffect(() => {
    if (!projectId) return
    const controller = new AbortController()
    requestJson<{ plans: Test[] }>('/api/plans?project_id=' + encodeURIComponent(projectId), { signal: controller.signal })
      .then(data => { if (!controller.signal.aborted) setTests(Array.isArray(data?.plans) ? data.plans : []) })
      .catch(() => { /* the panel stays hidden without tests */ })
    return () => controller.abort()
  }, [projectId])

  const planId = tests.some(test => test.plan_id === chosen) ? chosen : tests[0]?.plan_id || ''
  useEffect(() => {
    if (!planId) return
    const controller = new AbortController()
    requestJson<Capacity>('/api/plans/' + encodeURIComponent(planId) + '/capacity', { signal: controller.signal })
      .then(data => {
        if (controller.signal.aborted) return
        // A reply of another shape must never take the dashboard down with it.
        if (!data || !Array.isArray(data.points) || !Array.isArray(data.rules)) { setError('the server sent an unexpected reply'); return }
        setCapacity(data); setError('')
      })
      .catch(err => { if (!controller.signal.aborted) setError((err as Error).message) })
    return () => controller.abort()
  }, [planId])

  if (!projectId || !tests.length) return null
  const shown = capacity && capacity.plan_id === planId ? capacity : null
  const unit = shown?.unit || ''
  const answer = shown ? whatIf(shown, Number(expected)) : null
  const runLink = (runId: string) => '/projects/' + encodeURIComponent(projectId) + '/runs/' + encodeURIComponent(runId)
  return <section className="dashboard-panel capacity-planner" aria-labelledby="capacityPlannerTitle">
    <header className="section-header"><div>
      <h3 id="capacityPlannerTitle">Capacity planner</h3>
      <p>The load each test has handled within its p95 and error-rate rules, from its finished full runs. Nothing is extrapolated.</p>
    </div>
    <div className="capacity-planner-test">
      <label htmlFor="capacityTest">Test</label>
      <select id="capacityTest" value={planId} onChange={event => { setChosen(event.target.value); setExpected('') }}>
        {tests.map(test => <option key={test.plan_id} value={test.plan_id}>{test.test_name || test.goal || 'Saved test'}</option>)}
      </select>
    </div></header>
    {error && <p className="capacity-planner-note">Capacity could not be loaded: {error}</p>}
    {!error && !shown && <p className="capacity-planner-note">Reading past runs…</p>}
    {shown && !shown.points.length && <p className="capacity-planner-note">
      No finished full run of this test was judged by stage yet. Runs need whole-test p95 or error-rate rules and a load profile with stages.
    </p>}
    {shown && !!shown.points.length && <>
      <dl className="capacity-planner-facts">
        <div><dt>Proven within the rules</dt><dd>{shown.proven ? `${shown.proven.load.toLocaleString('en-US')} ${unit}` : 'No load yet'}</dd>
          {shown.proven && <small><Link to={runLink(shown.proven.run_id)}>{when(shown.proven.at)}</Link>: {pointText(shown.proven)}</small>}</div>
        <div><dt>Rules first broke at</dt><dd>{shown.first_break ? `${shown.first_break.load.toLocaleString('en-US')} ${unit}` : 'Not reached'}</dd>
          {shown.first_break && <small><Link to={runLink(shown.first_break.run_id)}>{when(shown.first_break.at)}</Link>: {shown.first_break.breaches.join('; ')}</small>}</div>
        <div><dt>Evidence</dt><dd>{shown.runs} {shown.runs === 1 ? 'run' : 'runs'}</dd><small>Judged on {shown.rules.join(', ')}</small></div>
      </dl>
      {shown.unstable && <p className="capacity-planner-warning">A lower load broke the rules in another run, so results vary between runs. Rerun before relying on the proven load.</p>}
      <form className="capacity-planner-whatif" onSubmit={event => event.preventDefault()}>
        <label htmlFor="capacityExpected">What if we expect</label>
        <input id="capacityExpected" type="number" min="0" step="any" inputMode="decimal" value={expected}
          onChange={event => setExpected(event.target.value)} placeholder="e.g. 250" />
        <span>{unit}</span>
      </form>
      {answer && <p className={'capacity-planner-answer ' + answer.tone} role="status">
        {answer.text}{answer.point && <> <Link to={runLink(answer.point.run_id)}>Open the run</Link></>}
      </p>}
      <details className="capacity-planner-points">
        <summary>Every measured load ({shown.points.length})</summary>
        <div className="table-scroll" role="region" aria-label="Measured loads" tabIndex={0}>
          <table>
            <thead><tr><th scope="col">Load ({unit})</th><th scope="col">Throughput</th><th scope="col">p95</th><th scope="col">Errors</th><th scope="col">Within rules</th><th scope="col">Run</th></tr></thead>
            <tbody>{shown.points.map((point, index) => <tr key={point.run_id + index}>
              <td>{point.load.toLocaleString('en-US')}</td>
              <td>{point.rps !== null ? point.rps.toLocaleString('en-US', { maximumFractionDigits: 1 }) + ' req/s' : 'Unavailable'}</td>
              <td>{point.p95_ms !== null ? point.p95_ms.toLocaleString('en-US', { maximumFractionDigits: 1 }) + ' ms' : 'Unavailable'}</td>
              <td>{point.error_rate !== null ? (point.error_rate * 100).toLocaleString('en-US', { maximumFractionDigits: 2 }) + '%' : 'Unavailable'}</td>
              <td className={point.within ? 'ok' : 'bad'}>{point.within ? 'Yes' : 'No'}</td>
              <td><Link to={runLink(point.run_id)}>{when(point.at)}</Link></td>
            </tr>)}</tbody>
          </table>
        </div>
      </details>
    </>}
  </section>
}
