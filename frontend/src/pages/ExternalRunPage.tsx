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
  queued:'Queued', in_progress:'In progress', dispatching:'Dispatch requested', accepted:'Accepted by CI',
  importing:'Importing report', report_ready:'Report ready', tracking_failed:'Tracking needs attention',
  import_failed:'Report import needs attention', dispatch_error:'Dispatch needs attention',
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
        <p>{job.detail || (job.report_id ? 'The imported report is available below.' : 'PerfAgent tracks this run on the server. You can return from Activity.')}</p>
        <div className="btnrow">
          {job.report_id && <Link className="btn" to={`/projects/${job.project_id}/runs/${job.report_id}`}>Open report</Link>}
          {job.url && <a className="btn ghost" href={job.url} target="_blank" rel="noopener noreferrer">Open pipeline run</a>}
          {['tracking_failed','import_failed'].includes(job.status) && <button className="btn ghost" disabled={busy} onClick={() => void retry()}>Retry tracking or import</button>}
        </div></header>
      <section className="card"><h3>Execution details</h3><dl className="verify-execution-summary">
        {Object.entries({'Runner':job.configuration.runner || job.provider,'Target':job.configuration.target,
          'Release':job.release || 'Unlabeled','Requested':new Date(job.created_at).toLocaleString(),
          'CI outcome':job.conclusion || 'Pending','Report import':job.report_id ? 'Ready' : job.status==='import_failed' ? 'Failed' : job.status==='importing' ? 'In progress' : 'Pending',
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
