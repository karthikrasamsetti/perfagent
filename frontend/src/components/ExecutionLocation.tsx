import { DialogClose } from './DialogClose'
import { notify } from './Toasts'
import { useEffect, useRef, useState, useSyncExternalStore, type ReactNode } from 'react'
import { AzureRun, RegressionSchedule } from './PipelineAutomation'
import { GitHubWorkflow } from './GitHubWorkflow'
import { MachineCount } from './MachineCount'
import { Link, useNavigate } from 'react-router'
import { Icon } from './Icon'
import { createPortal } from 'react-dom'
import { requestJson } from '../api/client'
import { publishWorkspaceUpdate } from '../workspace/updates'
import { azureRunnerAvailable, githubRepository, runnerProject, preferredProjectRunner, setGithubRunnerAvailability, verifyScriptId, verifyExecutionPlanId, checkCurrentApproval } from '../workspace/controller'

type Configuration = Record<'repository' | 'workflow' | 'ref' | 'test' | 'environment' | 'target' | 'runner' | 'workload' | 'artifact', string>
type CommittedWorkload = {
  commit: string; script_id: string | null; script_identity: 'matched' | 'different' | 'unavailable'; ready: boolean; pins_commit?: boolean; splits?: boolean
  files: { label: string; path: string; present: boolean }[]; problems: string[]
}
type Job = { tracking_id?: string; run_id: number | null; url: string; status: string; conclusion?: string; receipt?: string }
type Report = { run_id: string; project_id: string }

function subscribe(update: () => void) {
  window.addEventListener('perfagent:verify-execution', update)
  return () => window.removeEventListener('perfagent:verify-execution', update)
}

export function subscribeConnections(update: () => void) {
  window.addEventListener('perfagent:runner-connections', update)
  return () => window.removeEventListener('perfagent:runner-connections', update)
}

export function ExecutionLocation({ children }: { children: ReactNode }) {
  const planId = useSyncExternalStore(subscribe, verifyExecutionPlanId)
  const local = document.documentElement.dataset.demo !== 'true' &&
    document.querySelector('meta[name="perfagent-access-mode"]')?.getAttribute('content') !== 'managed'
  return (
    <section className="execution-location">
      <div className="local-execution">{children}</div>
      {local && planId && <RunOptions key={planId} planId={planId} />}
    </section>
  )
}

function RunOptions({ planId }: { planId: string }) {
  const navigate = useNavigate()
  const repository = useSyncExternalStore(subscribeConnections, githubRepository)
  const azureAvailable = useSyncExternalStore(subscribeConnections, azureRunnerAvailable)
  const project = runnerProject()
  const statusSlot = document.getElementById('verifyGitHubProgress')
  const endpoint = '/api/plans/' + encodeURIComponent(planId) + '/github-actions'
  const dialog = useRef<HTMLDialogElement>(null)
  const openedReport = useRef<string | null>(null)
  const allowLocal = useRef(false)
  const [destination, setDestination] = useState('local')
  const [configuration, setConfiguration] = useState<Configuration | null>(null)
  const [review, setReview] = useState<CommittedWorkload | null>(null)
  const [reviewError, setReviewError] = useState('')
  const [reviewAttempt, setReviewAttempt] = useState(0)
  const recheck = useRef(false)
  const scriptId = useSyncExternalStore(subscribe, verifyScriptId)
  const [editWorkflow, setEditWorkflow] = useState(false)
  const githubAvailable = Boolean(configuration || repository)
  const [access, setAccess] = useState('')
  const [job, setJob] = useState<Job | null>(null)
  const [release, setRelease] = useState('')
  const [parts, setParts] = useState(1)
  const [status, setStatus] = useState('')
  const [report, setReport] = useState<Report | null>(null)
  const [busy, setBusy] = useState(false)
  const [retry, setRetry] = useState(0)
  const completed = job?.status === 'completed'
  const failed = completed && job?.conclusion !== 'success'
  const runPhase = completed ? 'Completed' : job?.status === 'in_progress' ? 'In progress' : 'Queued'
  const [importFailed, setImportFailed] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    requestJson<{ configuration: Configuration | null }>(endpoint, { signal: controller.signal })
      .then(result => {
        if (controller.signal.aborted) return
        setConfiguration(result.configuration)
        setGithubRunnerAvailability(planId, Boolean(result.configuration))
        if (result.configuration) setAccess('GitHub repository and workflow are accessible.')
      })
      .catch(() => {
        if (!controller.signal.aborted) setAccess('Could not verify the GitHub connection. You can continue locally or check Integrations.')
      })
    return () => { controller.abort(); setGithubRunnerAvailability(planId, false) }
  }, [endpoint, planId])

  useEffect(() => {
    setReview(null)
    setReviewError('')
    if (destination !== 'github' || !configuration || editWorkflow || !dialog.current?.open) return
    const controller = new AbortController()
    const query = scriptId ? '?script_id=' + encodeURIComponent(scriptId) : ''
    requestJson<CommittedWorkload>(endpoint + '/prelaunch' + query, { signal: controller.signal })
      .then(result => {
        if (controller.signal.aborted) return
        setReview(result)
        if (recheck.current && dialog.current?.open) {
          const missing = result.files.find(file => !file.present)
          const script = result.files.find(file => file.label === 'Script')
          const matches = result.ready && result.script_identity === 'matched'
          const text = matches ? 'Files match. Ready to run'
            : missing ? missing.path + ' is missing. Commit it, then recheck files.'
            : result.script_identity === 'different' && script ? script.path + ' differs from the saved script. Save to Git, then recheck files.'
            : result.problems[0] || 'The saved script could not be compared with the Git files.'
          notify({ kind: matches ? 'success' : 'error', text })
        }
      })
      .catch(error => {
        if (controller.signal.aborted) return
        setReviewError(error.message)
        if (recheck.current && dialog.current?.open) notify({ kind: 'error', text: error.message })
      })
      .finally(() => { if (!controller.signal.aborted) recheck.current = false })
    return () => controller.abort()
  }, [destination, configuration, endpoint, editWorkflow, reviewAttempt, scriptId])

  useEffect(() => {
    function choose(event: MouseEvent) {
      if (allowLocal.current) return
      event.preventDefault()
      event.stopImmediatePropagation()
      if (dialog.current?.open) return
      recheck.current = false
      setReview(null)
      setReviewAttempt(n => n + 1)
      setDestination(preferredProjectRunner())
      dialog.current?.showModal()
    }
    const button = document.getElementById('runBtn')
    button?.addEventListener('click', choose, true)
    return () => button?.removeEventListener('click', choose, true)
  }, [])

  useEffect(() => {
    if (!job?.run_id || report) return
    const controller = new AbortController()
    const path = endpoint + '/' + job.run_id
    if (job.status === 'completed') {
      if (!job.receipt) return
      setImportFailed(false)
      setStatus('Importing the GitHub k6 summary…')
      requestJson<Report>(path + '/import', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ release, receipt: job.receipt }), signal: controller.signal,
      }).then(result => {
        if (controller.signal.aborted) return
        setReport(result)
        setStatus('GitHub result imported.')
        publishWorkspaceUpdate({kind:'runs',projectId:result.project_id})
      })
        .catch(error => {
          if (!controller.signal.aborted) {
            setImportFailed(true)
            setStatus(error.message)
          }
        })
      return () => controller.abort()
    }
    const timer = window.setTimeout(() => {
      requestJson<Job>(path, { signal: controller.signal }).then(result => setJob({ ...job, ...result }))
        .catch(error => { if (!controller.signal.aborted) setStatus(error.message) })
    }, 5000)
    return () => { window.clearTimeout(timer); controller.abort() }
  }, [endpoint, job, release, report, retry])

  useEffect(() => {
    if (report && openedReport.current !== report.run_id &&
        document.visibilityState === 'visible' && verifyExecutionPlanId() === planId) {
      openedReport.current = report.run_id
      void navigate(`/projects/${report.project_id}/runs/${report.run_id}`)
    }
  }, [report, navigate, planId])

  async function launch() {
    if (!configuration || !review?.ready || busy || job) return
    const label = ((document.getElementById('releaseLabel') as HTMLInputElement | null)?.value || '').trim()
    setBusy(true)
    setStatus('Requesting GitHub Actions run…')
    try {
      await checkCurrentApproval()
      const result = await requestJson<Job>(endpoint, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ release: label, expected_commit: review.commit, script_id: review.script_id, parts }),
      })
      publishWorkspaceUpdate({kind:'runs',projectId:project?.project_id})
      if (result.tracking_id && project) {
        dialog.current?.close()
        const path = `/projects/${project.project_id}/external-runs/${result.tracking_id}`
        notify({ kind: 'success', text: 'Run started' })   // the run page opens next
        void navigate(path)
        return
      }
      setRelease(label)
      setJob(result)
      notify({ kind: 'success', text: 'Run started', action: { label: 'Watch', onClick: () => document.getElementById('verifyGitHubProgress')?.scrollIntoView() } })
      setStatus('')
      dialog.current?.close()
    } catch (error) { setStatus((error as Error).message) }
    finally { setBusy(false) }
  }

  function startLocal() {
    dialog.current?.close()
    allowLocal.current = true
    try { document.getElementById('runBtn')?.click() }
    finally { allowLocal.current = false }
  }

  return (
    <>
      <dialog ref={dialog} className="card execution-dialog" aria-labelledby="executionDialogTitle">
        <DialogClose onClose={() => dialog.current?.close()} disabled={busy} />
        <header className="launch-heading"><Icon name="pulse" /><h2 id="executionDialogTitle">{githubAvailable || azureAvailable ? 'Where should k6 run?' : 'Start local load test?'}</h2></header>
        {(githubAvailable || azureAvailable) && <div className="field execution-picker">
          <label htmlFor="executionLocation">Run on</label>
          <select id="executionLocation" value={destination} onChange={event => {
            setDestination(event.target.value)
          }}>
            <option value="local">Local · PerfAgent backend</option>
            {githubAvailable && <option value="github">GitHub Actions</option>}
            {azureAvailable && <option value="azure">Azure Pipelines</option>}
          </select>
        </div>}
        {destination === 'azure' && project ? <AzureRun projectId={project.project_id} planId={planId} scriptId={scriptId} /> : destination === 'local' ? (
          <>
            <p className="hint">Uses the workload and release shown on Verify. k6 runs on the machine hosting PerfAgent.</p>
            {!configuration && access && <p role="status" className="hint">{access}</p>}
          </>
        ) : (
          <>
            <p role="status" className="hint">{access}</p>
            {(!configuration || editWorkflow) && project && repository && <section className="workflow-setup">
              <strong className="connected-repository">Connected · {repository}</strong>
              <h3>Choose a workflow for this test</h3>
              <p className="hint">Save the test script to Git first. Select its workflow and folder to run that committed script.</p>
              <GitHubWorkflow project={project} repository={repository} testId={planId} initial={configuration || undefined} onSaved={result => {
                setEditWorkflow(false)
                setConfiguration(result as Configuration)
                setGithubRunnerAvailability(planId, true)
                setAccess('Workflow ready. Review the committed workload below.')
              }} />
            </section>}
            {configuration && !editWorkflow && <div className="github-execution">
              {repository && <button type="button" className="btn ghost sm" onClick={() => setEditWorkflow(true)}>Edit workflow</button>}
              <p className="hint">Runs the workload committed to the configured Git ref.</p>
              <dl className="verify-execution-summary">
                {Object.entries(configuration).map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
              </dl>
              <section aria-labelledby="githubCommitTitle" className="github-commit-check">
                <h3 id="githubCommitTitle">Committed workload</h3>
                <p role="status">{reviewError || (review ? 'Checked commit ' + review.commit.slice(0, 12) : 'Checking files at the selected Git ref…')}</p>
                {review && <>
                  <ul>{review.files.map(file => <li key={file.label}>{file.label} · <code>{file.path}</code> · {file.present ? 'Found' : 'Missing'}</li>)}</ul>
                  <p>Saved script comparison · {review.script_identity === 'matched' ? 'Matches' : review.script_identity === 'different' ? 'Differs' : 'Unavailable'}</p>
                  <p className="hint">{review.pins_commit
                    ? 'GitHub will run exactly commit ' + review.commit.slice(0, 12) + ', even if the branch moves.'
                    : 'GitHub will run the newest commit on the branch. Re-export the framework to pin runs to the reviewed commit.'}</p>
                  {review.problems.map(problem => <p className="note err" key={problem}>{problem}</p>)}
                </>}
                <button type="button" className="btn ghost sm" onClick={() => { recheck.current = true; setReview(null); setReviewAttempt(n => n + 1) }}>Recheck files</button>
              </section>
              {project && <RegressionSchedule projectId={project.project_id} planId={planId} commit={review?.ready && review.script_identity === 'matched' ? review.commit : undefined} scriptId={scriptId} />}
              <MachineCount id="githubParts" value={parts} onChange={setParts} disabled={review ? !review.splits : false}
                regions={(project as { load_regions?: { name: string; machines: number }[] } | null)?.load_regions}
                note={review && !review.splits ? 'This workflow runs on one machine. Export the framework again to split the load.' : undefined} />
              <p className="hint">Release label: uses the value entered on Verify.</p>
              <p role="status">{status}</p>
            </div>}
          </>
        )}
        <div className="btnrow">
          <button type="button" className="btn ghost" disabled={busy} onClick={() => dialog.current?.close()}>Cancel</button>
          {destination === 'local'
            ? <button type="button" className="btn" autoFocus onClick={startLocal}>Start locally</button>
            : destination !== 'azure' && <button type="button" className="btn" disabled={busy || !!job || !configuration || !review?.ready || editWorkflow} onClick={() => void launch()}>Start on GitHub Actions</button>}
        </div>
        {!githubAvailable && !azureAvailable && project && <p className="hint execution-runner-hint">To run on GitHub Actions or Azure Pipelines instead, <Link to={'/projects/'+encodeURIComponent(project.project_id)+'/integrations?setup=github'} onClick={() => dialog.current?.close()}>connect a runner</Link>.</p>}
      </dialog>
      {job && statusSlot && createPortal(<section className="card github-job" aria-labelledby="githubRunStatus">
        <div>
          <h3 id="githubRunStatus">GitHub Actions run</h3>
          <ol className="github-run-phases" aria-label="Run progress">
            {['Queued', 'In progress', 'Completed'].map(phase => (
              <li key={phase} aria-current={runPhase === phase ? 'step' : undefined}>{phase}</li>
            ))}
          </ol>
          <p role="status"><strong>{runPhase}{completed && job.conclusion ? ` · ${failed ? job.conclusion.replaceAll('_', ' ') : 'Succeeded'}` : ''}</strong>
            {failed && ' Open the GitHub run to see which step failed.'}
            {!job.run_id && ' GitHub accepted the request without returning a run ID.'}
          </p>
          {status && <p className={importFailed ? 'note err' : 'hint'} role={importFailed ? 'alert' : 'status'}>
            {importFailed ? 'Report import failed. ' : ''}{status}
          </p>}
          {!completed && job.run_id && <p className="hint">GitHub streams job logs in the run page. PerfAgent keeps tracking it and imports the k6 measurements after completion, even if you close this page.</p>}
          <div className="btnrow">
            <a className="btn ghost sm" href={job.url} target="_blank" rel="noopener noreferrer">{job.run_id ? 'Open GitHub run' : 'Open GitHub Actions'}</a>
            {report && <Link className="btn ghost sm" to={`/projects/${report.project_id}/runs/${report.run_id}`}>Open report</Link>}
            {!report && job.run_id && <button type="button" className="btn ghost sm" onClick={() => setRetry(attempt => attempt + 1)}>Retry status or import</button>}
            {(report || job.status === 'accepted' || job.status === 'completed') &&
              <button type="button" className="btn ghost sm" onClick={() => { setJob(null); setReport(null); setStatus('') }}>Prepare next run</button>}
          </div>
        </div>
      </section>, statusSlot)}
    </>
  )
}
