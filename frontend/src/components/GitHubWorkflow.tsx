import { useEffect, useState, type FormEvent } from 'react'
import { requestJson, type Project } from '../api/client'

export function GitHubWorkflow({ project, repository, testId, initial, onSaved }: {
  project: Project; repository: string; testId: string; initial?: Record<string,string>; onSaved: (config: Record<string,string>) => void
}) {
  const projectPath = '/projects/' + encodeURIComponent(project.project_id)
  const framework = project.framework_name
  const [busy, setBusy] = useState(false)
  const [status, setStatus] = useState('')
  const [workflowChoices, setWorkflowChoices] = useState<{ name: string; file: string }[]>([])
  useEffect(() => {
    const controller = new AbortController()
    requestJson<{ workflows: {name:string; file:string}[] }>('/api' + projectPath + '/github-connection/workflows', {signal: controller.signal})
      .then(result => setWorkflowChoices(result.workflows))
      .catch(() => { if (!controller.signal.aborted) setStatus('Enter the workflow filename from your repository.') })
    return () => controller.abort()
  }, [projectPath])
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const data = new FormData(event.currentTarget)
    setBusy(true)
    setStatus('Checking GitHub repository and workflow access…')
    try {
      const result = await requestJson<{ configuration: Record<string,string> }>('/api' + projectPath + '/github-workflows/' + encodeURIComponent(testId), {
        method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(Object.fromEntries(data)),
      })
      onSaved(result.configuration)
    } catch (error) { setStatus((error as Error).message) }
    finally { setBusy(false) }
  }

  return <>
        <form className="integration-github-form" onSubmit={save}>
          <div className="grid2">
            <div className="field"><label htmlFor="githubConnectRepo">GitHub repository (owner/name)</label><input id="githubConnectRepo" name="repository" required maxLength={150} defaultValue={repository} readOnly={Boolean(repository)} placeholder="team/performance" /><small className="hint">Repository that contains the workflow.</small></div>
            <div className="field"><label htmlFor="githubConnectWorkflow">Workflow file</label><input id="githubConnectWorkflow" name="workflow" required maxLength={150} list="githubWorkflowChoices" defaultValue={initial?.workflow || (framework ? `perf-${framework}.yml` : '')} /><datalist id="githubWorkflowChoices">{workflowChoices.map(workflow => <option key={workflow.file} value={workflow.file}>{workflow.name}</option>)}</datalist><small className="hint">Choose a workflow from the suggestions or enter its exact filename under .github/workflows/.</small></div>
            <div className="field"><label htmlFor="githubConnectRef">Branch or tag</label><input id="githubConnectRef" name="ref" required maxLength={255} defaultValue={initial?.ref || project.branch || 'main'} /></div>
            <div className="field"><label htmlFor="githubConnectFolder">Test folder in Git</label><input id="githubConnectFolder" name="test" required maxLength={120} defaultValue={initial?.test} placeholder="checkout" /><small className="hint">Folder identifier expected by the workflow.</small></div>
            <div className="field"><label htmlFor="githubConnectEnvironment">Pipeline environment</label><input id="githubConnectEnvironment" name="environment" required maxLength={100} defaultValue={initial?.environment || project.environment} /></div>
            <div className="field"><label htmlFor="githubConnectTarget">Target URL used by the workflow</label><input id="githubConnectTarget" name="target" type="url" required maxLength={500} defaultValue={initial?.target || project.target_url} /><small className="hint">Application or API k6 will send requests to.</small></div>
          </div>
          <details onInvalidCapture={event => { event.currentTarget.open = true }}><summary>Advanced workflow details</summary>
            <p className="hint">Confirm where k6 will run and describe the workload already defined in Git. These details are shown before you launch.</p>
            <div className="grid2">
            <div className="field"><label htmlFor="githubConnectRunner">Expected runner</label><input id="githubConnectRunner" name="runner" required maxLength={120} defaultValue={initial?.runner || "GitHub-hosted Ubuntu"} /></div>
            <div className="field"><label htmlFor="githubConnectWorkload">Committed workload description</label><input id="githubConnectWorkload" name="workload" required maxLength={500} defaultValue={initial?.workload} placeholder="One checkout iteration" /></div>
            </div>
            <div className="field"><label htmlFor="githubScriptPath">Committed script path</label><input id="githubScriptPath" name="script_path" maxLength={500} defaultValue={initial?.script_path} placeholder="Inferred for exported PerfAgent workflows" /><small className="hint">For a custom workflow, enter the k6 script path from the repository root.</small></div>
            <div className="field"><label htmlFor="githubEnvironmentPath">Committed environment file (optional)</label><input id="githubEnvironmentPath" name="environment_path" maxLength={500} defaultValue={initial?.environment_path} placeholder="Inferred for exported PerfAgent workflows" /></div>
            <div className="field"><label htmlFor="githubConnectArtifact">Results artifact name</label><input id="githubConnectArtifact" name="artifact" maxLength={255} defaultValue={initial?.artifact} placeholder="Inferred for exported PerfAgent workflows" /></div>
          </details>
          <button className="btn sm" type="submit" disabled={busy}>Check access and save</button>
        </form>
    <p role="status">{status}</p>
  </>
}
