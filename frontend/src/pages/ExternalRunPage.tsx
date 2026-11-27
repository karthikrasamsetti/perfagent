import { useEffect, useState, type ComponentProps } from 'react'
import { Link, useLocation } from 'react-router'
import { ApiError, requestJson } from '../api/client'
import { ExternalTelemetry } from '../components/ExternalTelemetry'
import { resolveRoute } from '../routing/routes'

type Job = {
  id: string; project_id: string; plan_id: string; provider: string; status: string;
  configuration: Record<string,string>; created_at: string; release: string; url: string;
  report_id?: string; conclusion?: string; detail?: string;
  latest_telemetry: ComponentProps<typeof ExternalTelemetry>['sample']
}
const states: Record<string,string> = {
  dispatching:'Dispatch requested', requested:'Queued', queued:'Queued', pending:'Waiting for a runner',
  waiting:'Waiting for approval', in_progress:'Running', completed:'Collecting results', accepted:'Accepted by CI',
  importing:'Collecting results', report_ready:'Report ready', tracking_failed:'Tracking needs attention',
  import_failed:'Report import needs attention', dispatch_error:'Dispatch needs attention',
}
// One sentence telling the user what happens next, shown when the server has no specific detail.
const nextSteps: Record<string,string> = {
  dispatching:'PerfAgent is asking the CI provider to start the run.',
  requested:'The CI provider accepted the run and will start it when a runner is free.',
  queued:'The CI provider accepted the run and will start it when a runner is free.',
  pending:'The run is waiting for a runner or for another run in its concurrency group.',
  waiting:'The run is waiting for an environment approval in the CI provider. Open the pipeline run to approve it.',
  in_progress:'k6 is sending traffic. You can close this page; PerfAgent keeps tracking the run.',
  completed:'The pipeline finished. PerfAgent is collecting the k6 summary.',
  importing:'The pipeline finished. PerfAgent is collecting the k6 summary.',
  accepted:'The CI provider did not return a run ID. Open the pipeline to find the run before starting another.',
  report_ready:'The report is ready.',
  tracking_failed:'PerfAgent could not read the run status. Check the connection in Integrations, then retry.',
  import_failed:'The run finished but its k6 summary was not received. Check that the pipeline published the summary, then retry.',
  dispatch_error:'The CI provider did not start the run. Check the pipeline settings and start again from Verify.',
}
const conclusions: Record<string,string> = {
  success:'Succeeded', succeeded:'Succeeded', failure:'Failed', failed:'Failed', cancelled:'Cancelled', canceled:'Cancelled',
  timed_out:'Timed out', skipped:'Skipped', action_required:'Action required', neutral:'Neutral', partiallySucceeded:'Partially succeeded',
}
const stuckDispatchMs = 5 * 60 * 1000
function isSettled(job: Job) {
  if (job.report_id || ['accepted','tracking_failed','import_failed','dispatch_error','report_ready'].includes(job.status)) return true
  return job.status === 'dispatching' && Date.now() - new Date(job.created_at).getTime() > stuckDispatchMs
}
function jobPath(job: Job) { return `/projects/${job.project_id}/external-runs/${job.id}` }

export function ExternalRunActivity() {
  const location = useLocation()
  const [jobs, setJobs] = useState<Job[]>([])
  const [error, setError] = useState('')
  const local = document.documentElement.dataset.demo !== 'true' &&
    document.querySelector('meta[name="perfagent-access-mode"]')?.getAttribute('content') !== 'managed'
  useEffect(() => {
    if (location.pathname !== '/activity' || !local) return
    const controller = new AbortController()
    const load = () => requestJson<{runs:Job[]}>('/api/external-runs',{signal:controller.signal})
      .then(result => { if (!controller.signal.aborted) { setJobs(result.runs || []); setError('') } })
      .catch(() => { if (!controller.signal.aborted) setError('Pipeline history is temporarily unavailable.') })
    void load()
    const timer = window.setInterval(load,10000)
    return () => { controller.abort(); clearInterval(timer) }
  }, [location.pathname, local])
  if (!local || (!jobs.length && !error)) return null
  return <details className="card" open><summary>External runs ({jobs.length})</summary>
    {error && <p role="status">{error}</p>}
    <div className="table-scroll"><table><thead><tr><th>Test</th><th>Environment</th><th>Runner</th><th>Status</th><th>Release</th></tr></thead>
      <tbody>{jobs.map(job => <tr key={job.id}><td><Link to={jobPath(job)}>{job.configuration.test || job.plan_id}</Link></td>
        <td>{job.configuration.environment}</td><td>{job.provider}</td><td>{states[job.status] || job.status}</td><td>{job.release || 'Unlabeled'}</td></tr>)}</tbody></table></div>
  </details>
}

function RunDetail({endpoint}: {endpoint:string}) {
  const [job,setJob] = useState<Job | null>(null)
  const [error,setError] = useState('')
  const [revision,setRevision] = useState(0)
  const [busy,setBusy] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    let timer: number
    let delay = 4000
    async function refresh() {
      try {
        const next = await requestJson<Job>(endpoint,{signal:controller.signal})
        if(controller.signal.aborted) return
        setJob(next); setError(''); delay = 4000
        if(isSettled(next)) return
      } catch (cause) {
        if(controller.signal.aborted) return
        setError((cause as Error).message)
        if(cause instanceof ApiError && cause.status >= 400 && cause.status < 500) return
        delay = Math.min(delay * 2, 60000)
      }
      timer = window.setTimeout(refresh, delay)
    }
    void refresh()
    return () => { controller.abort(); clearTimeout(timer) }
  }, [endpoint,revision])
  async function retry() {
    setBusy(true)
    try { await requestJson(endpoint+'/retry',{method:'POST'}); setRevision(n => n+1) }
    catch (cause) { setError((cause as Error).message) }
    finally { setBusy(false) }
  }
  return <div className="viewwrap">
    {error && <p className="note err" role="alert">{error}</p>}
    {!job ? !error && <p role="status">Opening pipeline run…</p> : <>
      <header className="card"><p>{job.provider} · {job.configuration.environment}</p>
        <h2>{job.configuration.test || 'External load test'}</h2>
        <p role="status"><strong>{states[job.status] || job.status}</strong></p>
        <p>{job.detail || nextSteps[job.status] || 'PerfAgent tracks this run on the server. You can return to it from Activity.'}</p>
        <div className="btnrow">
          {job.report_id && <Link className="btn" to={`/projects/${job.project_id}/runs/${job.report_id}`}>Open report</Link>}
          {job.url && <a className="btn ghost" href={job.url} target="_blank" rel="noopener noreferrer">Open pipeline run</a>}
          {['tracking_failed','import_failed'].includes(job.status) && <button className="btn ghost" disabled={busy} onClick={() => void retry()}>Retry tracking or import</button>}
        </div></header>
      <section className="card"><h3>Execution details</h3><dl className="verify-execution-summary">
        {Object.entries({'Runner':job.configuration.runner || job.provider,'Target':job.configuration.target,
          'Release':job.release || 'Unlabeled','Requested':new Date(job.created_at).toLocaleString(),
          'CI outcome':job.conclusion ? conclusions[job.conclusion] || job.conclusion : 'Pending','Report import':job.report_id ? 'Ready' : job.status==='import_failed' ? 'Failed' : job.status==='importing' ? 'In progress' : 'Pending',
          'Reviewed commit':job.configuration.reviewed_commit}).filter(([,v])=>v).map(([k,v])=><div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}
      </dl></section><ExternalTelemetry sample={job.latest_telemetry} live={!isSettled(job) && job.status !== 'completed'} />
    </>}
  </div>
}

export function ExternalRunPage() {
  const route = resolveRoute(useLocation().pathname)
  return <section className="view" id="view-external-run">{route.kind==='external-run' &&
    <RunDetail key={route.runId} endpoint={`/api/projects/${route.projectId}/external-runs/${route.runId}`} />}</section>
}
