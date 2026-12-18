import { notify } from '../components/Toasts'
import { useEffect, useState, useSyncExternalStore, type FormEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router'
import { api, requestJson, type Project } from '../api/client'
import { resolveRoute } from '../routing/routes'
import { AzureConnection } from '../components/PipelineAutomation'
import { Icon } from '../components/Icon'
import { githubRepository, monLoad } from '../workspace/controller'
import { subscribeConnections } from '../components/ExecutionLocation'
import { PipelineDemo } from '../components/PipelineDemo'
import { ServerMetricsConnection, type ServerMetricsStatus } from '../components/ServerMetrics'
import { pushAccessPath, pushAccessSentence, type PushAccess } from '../components/ProjectPushAccess'

const providers = { azure: 'Azure DevOps', github: 'GitHub Actions', gitlab: 'GitLab CI', jenkins: 'Jenkins', custom: 'Custom CI' } as const
type Publisher = { id: string; name: string; provider: keyof typeof providers; plan_id: string; target: string; environment: string; last_run_id: string | null }
type Test = { plan_id: string; test_name?: string; goal?: string }

type RunPath = 'local' | 'github' | 'results' | 'vm' | 'repository' | 'monitoring' | 'boards'
const runPaths: { value: RunPath; title: string; description: string; capability: string; provider?: keyof typeof providers }[] = [
  { value: 'repository', title: 'Git repositories', description: 'Browse or import scripts from GitHub, Azure Repos, or another Git host.', capability: 'Source control' },
  { value: 'github', title: 'GitHub Actions', description: 'Authorize a repository, link a workflow, and launch from Verify.', capability: 'Launch and import' },
  { value: 'results', provider: 'azure', title: 'Azure Pipelines', description: 'Launch a pipeline on an agent pool and receive k6 results.', capability: 'Launch and import' },
  { value: 'results', provider: 'gitlab', title: 'GitLab CI', description: 'Send k6 results from a GitLab pipeline.', capability: 'Result publishing' },
  { value: 'results', provider: 'jenkins', title: 'Jenkins', description: 'Send results from an existing Jenkins job.', capability: 'Result publishing' },
  { value: 'results', provider: 'custom', title: 'Custom CI', description: 'Publish results from another CI system.', capability: 'Result publishing' },
  { value: 'vm', title: 'VM or self-hosted runner', description: 'Run k6 on your infrastructure and send the report here.', capability: 'Result publishing' },
  { value: 'monitoring', title: 'Server metrics', description: "Compare each test with the server's own response time, CPU and database time.", capability: 'Monitoring' },
  { value: 'boards', title: 'Azure Boards and Jira', description: 'See the status of issue-tracker integrations.', capability: 'Planned' },
  { value: 'local', title: 'Local k6', description: 'Run on the machine hosting PerfAgent.', capability: 'Ready to use' },
]

/* The catalog as a grouped list: where k6 runs first, then how results arrive. */
const INTEGRATION_GROUPS: [string, string][] = [
  ['Ready to use', 'On this machine'], ['Launch and import', 'Run in your CI'], ['Result publishing', 'Send results here'],
  ['Source control', 'Source control'], ['Monitoring', 'Monitoring'], ['Planned', 'Coming later'],
]

export function IntegrationsPage() {
  const location = useLocation()
  const navigate = useNavigate()
  const route = resolveRoute(location.pathname)
  const [projects, setProjects] = useState<Project[]>([])
  const [error, setError] = useState('')
  const projectId = route.kind === 'integrations' ? route.projectId : undefined
  const project = projects.find(item => item.project_id === projectId)
  const active = route.kind === 'integrations'
  const local = document.documentElement.dataset.demo !== 'true' &&
    document.querySelector('meta[name="perfagent-access-mode"]')?.getAttribute('content') !== 'managed'

  useEffect(() => {
    if (!active) return
    const controller = new AbortController()
    api.projects.list(controller.signal).then(result => {
      if (!controller.signal.aborted) { setProjects(result.projects); setError('') }
    }).catch(() => { if (!controller.signal.aborted) setError('Projects could not be loaded.') })
    return () => controller.abort()
  }, [active])

  useEffect(() => {
    if (!active || !project) return
    const query = new URLSearchParams(location.search)
    if (query.get('connection') !== 'connected') return
    notify({ kind: 'success', text: 'Connected to GitHub' })
    query.delete('connection')
    void navigate({ search: query.toString() }, { replace: true })
  }, [active, project, location.search, navigate])

  return (
    <section className="view" id="view-integrations">
      <div className="viewwrap integration-workspace">
        <div className={project ? 'integration-project-bar' : 'card'}>
          <label htmlFor="integrationsProject">{project ? 'Connections for' : 'Project'}</label>
          <select id="integrationsProject" value={projectId || ''} onChange={event =>
            void navigate(event.target.value ? '/projects/' + encodeURIComponent(event.target.value) + '/integrations' : '/integrations')}>
            <option value="">Select a project</option>
            {projects.map(item => <option key={item.project_id} value={item.project_id}>{item.name}</option>)}
          </select>
          {error && <p role="alert">{error}</p>}
        </div>
        {project && <>
          {local ? <>
            <ExecutionSetup key={project.project_id + location.search} project={project} setup={new URLSearchParams(location.search).get('setup')}
              local={document.querySelector('meta[name="perfagent-access-mode"]')?.getAttribute('content') !== 'managed'} />
          </> : <>
            <RepositoryConnection project={project} />
            <p className="note info">Execution connections and publisher setup are available in the local workspace.</p>
          </>}
          <details className="integration-simulation">
            <summary>Try the pipeline connection demo</summary>
            <PipelineDemo key={project.project_id} />
          </details>
        </>}
      </div>
    </section>
  )
}

function PushAccessLine({ projectId }: { projectId: string }) {
  const [access, setAccess] = useState<PushAccess | null>(null)
  useEffect(() => {
    if (document.documentElement.dataset.demo === 'true') return
    const controller = new AbortController()
    requestJson<PushAccess>(pushAccessPath(projectId), { signal: controller.signal }).then(setAccess).catch(() => undefined)
    return () => controller.abort()
  }, [projectId])
  if (!access) return null
  return <p className="integration-push-access" data-access={access.via ? 'saved' : 'token'}>{pushAccessSentence(access)}</p>
}

function RepositoryConnection({ project }: { project: Project }) {
  return (
    <section className="card integration-repository" aria-labelledby="integrationRepository">
            <h3 id="integrationRepository">Git repository</h3>
            <p className="hint">{project.repo_url ? `${project.repo_url} · ${project.branch || 'main'}` : 'Set a clone URL for Azure Repos, GitHub, GitLab, or another Git host.'}</p>
            {project.repo_url && <PushAccessLine projectId={project.project_id} />}
            <div className="btnrow">
              <Link className="btn ghost sm" to={`/projects/${encodeURIComponent(project.project_id)}/settings`}>Repository settings</Link>
              <Link className="btn ghost sm" to={`/projects/${encodeURIComponent(project.project_id)}/import/git`}>Browse or import from Git</Link>
            </div>
          </section>
  )
}

type Connection = { state: 'Connected' | 'Not set up' | 'Needs attention'; account?: string }
const notSetUp: Connection = { state: 'Not set up' }

function ExecutionSetup({ project, setup, local }: { project: Project; setup: string | null; local: boolean }) {
  const connectedRepo = useSyncExternalStore(subscribeConnections, githubRepository)
  const provider = setup && Object.hasOwn(providers, setup) ? setup as keyof typeof providers : undefined
  const [picked, setPath] = useState<RunPath | undefined>(() => setup === 'vm' ? 'vm' : setup === 'github' ? 'github' :
    provider ? 'results' : undefined)
  const path = picked || (connectedRepo || project.default_runner === 'github' ? 'github' : 'local')
  const [selectedProvider, setSelectedProvider] = useState<keyof typeof providers | undefined>(setup === 'vm' ? 'custom' : provider)
  const projectPath = '/projects/' + encodeURIComponent(project.project_id)
  const [github, setGitHub] = useState<Connection>(notSetUp)
  const [azure, setAzure] = useState<Connection>(notSetUp)
  const [publisherState, setPublisherState] = useState<{ accounts: Publisher[]; unavailable: boolean }>({ accounts: [], unavailable: false })
  const [engine, setEngine] = useState<Connection>(notSetUp)
  const [serverMetrics, setServerMetrics] = useState<ServerMetricsStatus>(notSetUp)
  useEffect(() => {
    const controller = new AbortController()
    requestJson<{ k6: boolean }>('/api/run/available', { signal: controller.signal }).then(status => {
      if (!controller.signal.aborted) setEngine({ state: status.k6 ? 'Connected' : 'Needs attention', account: 'This machine' })
    }).catch(() => { if (!controller.signal.aborted) setEngine({ state: 'Needs attention' }) })
    return () => controller.abort()
  }, [])
  function connectionFor(option: typeof runPaths[number]): Connection {
    if (option.value === 'github') return github
    if (option.value === 'local') return engine
    if (option.value === 'repository') {
      if (!project.repo_url) return notSetUp
      let account: string | undefined
      try { account = new URL(project.repo_url).hostname || undefined }
      catch { account = /^[-\w]+@([\w.-]+):/.exec(project.repo_url)?.[1] }
      return { state: 'Connected', account }
    }
    if (option.value === 'monitoring') {
      if (serverMetrics.state !== 'Not set up') return serverMetrics
      const monitors = monLoad()
      return monitors.length ? { state: 'Connected', account: monitors.map((item: { tool: string }) => item.tool).join(', ') } : notSetUp
    }
    if (option.provider === 'azure' && azure.state !== 'Not set up') return azure
    const publisher = publisherState.accounts.find(item => item.provider === (option.value === 'vm' ? 'custom' : option.provider))
    if (publisher) return { state: 'Connected', account: publisher.name }
    return option.provider && publisherState.unavailable ? { state: 'Needs attention' } : notSetUp
  }

  return <div className="connection-studio">
    <fieldset className="integration-catalog">
      <legend>Choose a connection</legend>
      {INTEGRATION_GROUPS.map(([capability, heading]) => <div className="integration-group" key={capability}>
      <h3>{heading}</h3>
      {runPaths.filter(option => option.capability === capability).map(option => {
        const connection = connectionFor(option)
        return <label key={option.title} className="integration-choice">
          <input type="radio" name="integrationRunPath" value={option.value}
            checked={path === option.value && (option.value !== 'results' || (selectedProvider || 'azure') === option.provider)}
            onChange={() => { setPath(option.value); setSelectedProvider(option.value === 'vm' ? 'custom' : option.provider) }} />
          <span className="integration-choice-content">
            <span className="connection-icon"><Icon name={option.value === 'repository' ? 'git' : option.value === 'monitoring' ? 'dashboard' : option.value === 'results' ? 'download' : option.value === 'boards' ? 'projects' : 'pulse'} /></span>
            <strong>{option.title}</strong><span className="hint">{option.description}</span>
            <span className="integration-capability" data-state={connection.state}>{connection.state}{connection.account ? ' · ' + connection.account : ''}</span>
          </span>
        </label>
      })}
      </div>)}
    </fieldset>
    <div className="connection-inspector">
    {path === 'repository' && (
      <RepositoryConnection project={project} />
    )}
    <div hidden={path !== 'monitoring'}>
      <ServerMetricsConnection projectId={project.project_id} local={local} onStatus={setServerMetrics} />
      <section className="card">
        <h3>Monitoring dashboards</h3>
        <p>Keep links to the project's Grafana or other dashboards in Monitoring.</p>
        <Link className="btn ghost sm" to="/monitoring">Open Monitoring</Link>
      </section>
    </div>
    {path === 'boards' && <section className="card">
      <h3>Azure Boards and Jira</h3>
      <p>Issue-tracker connections are planned. Azure Pipelines result publishing is available from its own card.</p>
    </section>}
    {path === 'local' && <section className="card">
      <h3>Ready to run locally</h3>
      <p>Open a saved test in Verify and set <strong>Run on</strong> to <strong>Local</strong>.</p>
      <Link className="btn ghost sm" to={projectPath + '/tests'}>Open test library</Link>
    </section>}
    <div hidden={path !== 'github'}>
      <GitHubConnection project={project} onStatus={setGitHub} />
    </div>
    <div hidden={path !== 'results' && path !== 'vm'}>
      {path === 'vm' && <section className="card">
        <h3>Run k6 on your infrastructure</h3>
        <p>Use your VM as a self-hosted CI runner, or run k6 directly on the VM and send its summary using the publisher below. Choose <strong>Custom CI</strong> for a standalone VM.</p>
        <p>Direct launch from PerfAgent requires a runner connection. You can start these runs from your pipeline or VM and receive the reports here.</p>
      </section>}
      <div hidden={path !== 'results' || selectedProvider !== 'azure'}>
        <AzureConnection projectId={project.project_id} onStatus={setAzure} />
      </div>
      <ResultPublishers project={project} provider={selectedProvider} onStatus={setPublisherState} />
    </div>
    </div>
  </div>
}

type GitHubLink = { available: boolean; method?: 'app' | 'token' | null; legacy?: boolean; repository: string | null; install_url: string | null }

function GitHubConnection({ project, onStatus }: { project: Project; onStatus: (status: Connection) => void }) {
  const location = useLocation()
  const [link, setLink] = useState<GitHubLink | null>(null)
  const [connectError, setConnectError] = useState('')
  const [connecting, setConnecting] = useState(false)
  const [tokenVerified, setTokenVerified] = useState(false)
  const [tokenStatus, setTokenStatus] = useState('')
  const [tokenFailed, setTokenFailed] = useState(false)
  const [revision, setRevision] = useState(0)
  const [status, setStatus] = useState('')
  const [editing, setEditing] = useState(false)
  const projectPath = '/projects/' + encodeURIComponent(project.project_id)
  const connectionEndpoint = '/api' + projectPath + '/github-connection'
  useEffect(() => {
    const controller = new AbortController()
    requestJson<GitHubLink>(connectionEndpoint, { signal: controller.signal })
      .then(result => {
        if (controller.signal.aborted) return
        setLink(result)

      })
      .catch(() => { if (!controller.signal.aborted) setConnectError('GitHub connection status could not be loaded.') })
    return () => controller.abort()
  }, [connectionEndpoint, revision])

  useEffect(() => {
    onStatus(link?.repository ? { state: 'Connected', account: link.repository }
      : connectError ? { state: 'Needs attention' } : notSetUp)
  }, [link, connectError, onStatus])

  async function connect(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (connecting) return
    const data = new FormData(event.currentTarget)
    setConnecting(true)
    setConnectError('')
    try {
      const result = await requestJson<{ authorization_url: string }>(connectionEndpoint, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(Object.fromEntries(data)),
      })
      window.location.assign(result.authorization_url)
    } catch (error) {
      setConnectError((error as Error).message)
      setConnecting(false)
    }
  }

  async function connectWithToken(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (connecting) return
    const form = event.currentTarget
    const save = ((event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null)?.value === 'save'
    const data = new FormData(form)
    setConnecting(true)
    setTokenVerified(false)
    setTokenFailed(false)
    setTokenStatus(save ? 'Verifying and saving connection…' : 'Checking repository and workflow access…')
    try {
      const result = await requestJson<{ repository: string }>(connectionEndpoint + '/token', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...Object.fromEntries(data), save }),
      })
      if (save) {
        form.reset()
        setLink(previous => ({ available: false, install_url: null, ...previous, method: 'token', repository: result.repository }))
        setEditing(false)
        window.dispatchEvent(new Event('perfagent:connection-updated'))
        setRevision(value => value + 1)
        setTokenStatus('GitHub connection saved. Choose GitHub Actions in Verify to run a test.')
        notify({ kind: 'success', text: 'Connected to GitHub' })
      } else {
        setTokenVerified(true)
        setTokenStatus('Connection successful. Repository and workflow access verified. Save to use this connection.')
      }
    } catch (error) {
      setTokenFailed(true)
      setTokenStatus('Connection failed. ' + (error as Error).message)
    }
    finally { setConnecting(false) }
  }

  async function disconnect() {
    if (connecting || !window.confirm('Disconnect GitHub from this project? Saved reports will remain available.')) return
    setConnecting(true)
    try {
      const response = await fetch(connectionEndpoint, { method: 'DELETE', credentials: 'same-origin' })
      if (!response.ok) throw new Error('GitHub could not be disconnected. Please try again.')
      setLink(previous => previous && { ...previous, repository: null })
      window.dispatchEvent(new Event('perfagent:connection-updated'))
      setStatus('')
      setTokenStatus('GitHub disconnected.')
      setTokenVerified(false)
      setConnectError('')
    } catch (error) { setConnectError((error as Error).message) }
    finally { setConnecting(false) }
  }

  const repository = project.repo_url?.match(/^https:\/\/github\.com\/([\w.-]+\/[\w.-]+?)\/?$/i)?.[1]?.replace(/\.git$/i, '')

  return (
    <section className="card" aria-labelledby="githubConnectionTitle">
      <h3 id="githubConnectionTitle">Run on GitHub Actions</h3>
      <p className="hint">Connect once for this project. Choose the workflow for each test in Verify.</p>
      {link?.repository && <div className="btnrow">
        <strong className="connected-repository">Connected · {link.repository}</strong>
        <button className="btn ghost sm" type="button" disabled={connecting} onClick={() => void disconnect()}>Disconnect</button>
      </div>}
      {link?.repository && <button className="btn ghost sm" type="button" onClick={() => setEditing(!editing)}>{editing ? 'Cancel credential change' : 'Manage credential'}</button>}
      {(!link?.repository || editing) && <form className="integration-github-form" onSubmit={connectWithToken} onChange={() => {
        setTokenVerified(false)
        setTokenStatus('')
      }}>
        <h4>{link?.repository ? 'Replace GitHub credential' : 'Connect with a GitHub token'}</h4>
        <fieldset className="integration-github-fields" disabled={connecting}>
          <div className="grid2">
            <div className="field"><label htmlFor="githubTokenRepository">GitHub repository URL</label>
              <input id="githubTokenRepository" name="repository_url" type="url" required maxLength={500}
                defaultValue={link?.repository ? 'https://github.com/' + link.repository : repository ? 'https://github.com/' + repository : ''}
                placeholder="https://github.com/owner/repo" /></div>
            <div className="field"><label htmlFor="githubAccessToken">GitHub access token</label>
              <input id="githubAccessToken" name="token" type="password" required minLength={10} maxLength={512} autoComplete="off"
                aria-describedby="githubTokenHint" />
              <small id="githubTokenHint" className="hint">Use a token scoped to this repository with Actions read and write to start workflows.</small></div>
          </div>
          <div className="btnrow">
            <button className="btn ghost sm" type="submit" value="test">Test connection</button>
            <button className="btn sm" type="submit" value="save" disabled={!tokenVerified}>Save connection</button>
          </div>
        </fieldset>
        {tokenStatus && <p className={`note ${tokenFailed ? 'err' : 'info'}`} role={tokenFailed ? 'alert' : 'status'}>{tokenStatus}</p>}
      </form>}
      {link?.available && (!link.repository || editing) && <details>
        <summary>Sign in with GitHub instead</summary>
        <p>Install the PerfAgent GitHub App on the repository, then authorize the connection with a repository administrator account.</p>
        {link.install_url && <a className="btn ghost sm" href={link.install_url} target="_blank" rel="noopener noreferrer">Install GitHub App</a>}
        <form className="integration-github-form" onSubmit={connect}>
          <div className="field"><label htmlFor="githubConnectionRepository">Repository to authorize</label>
            <input id="githubConnectionRepository" name="repository" required maxLength={150} defaultValue={link.repository || repository} placeholder="owner/repository" /></div>
          <div className="btnrow">
            <button className="btn sm" disabled={connecting}>{link.repository ? 'Reconnect GitHub' : 'Connect GitHub'}</button>
          </div>
        </form>
        {new URLSearchParams(location.search).get('connection') === 'unavailable' &&
          <p role="status">GitHub sign-in could not be verified. Check that the app is installed and your account can administer the repository.</p>}
      </details>}
      {connectError && <p role="status">{connectError}</p>}
      <p role="status">{status}</p>
    </section>
  )
}

function ResultPublishers({ project, provider, onStatus }: {
  project: Project; provider?: keyof typeof providers
  onStatus: (status: { accounts: Publisher[]; unavailable: boolean }) => void
}) {
  const [publishers, setPublishers] = useState<Publisher[]>([])
  const [unavailable, setUnavailable] = useState(false)
  useEffect(() => onStatus({ accounts: publishers, unavailable }), [publishers, unavailable, onStatus])
  const [tests, setTests] = useState<Test[]>([])
  const [status, setStatus] = useState('Loading publishers…')
  const [busy, setBusy] = useState(false)
  const [issued, setIssued] = useState<(Publisher & { token: string }) | null>(null)
  const [revision, setRevision] = useState(0)
  const projectPath = '/projects/' + encodeURIComponent(project.project_id)
  const endpoint = '/api' + projectPath + '/ci-publishers'

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    Promise.all([
      requestJson<{ publishers: Publisher[] }>(endpoint, { signal }),
      requestJson<{ plans: Test[] }>('/api/plans?project_id=' + encodeURIComponent(project.project_id), { signal }),
    ]).then(([connections, plans]) => {
      if (signal.aborted) return
      setUnavailable(false)
      setPublishers(connections.publishers)
      setTests(plans.plans)
      setStatus('')
    }).catch(() => { if (!signal.aborted) { setUnavailable(true); setStatus('Integrations could not be loaded. Refresh to retry.') } })
    return () => controller.abort()
  }, [endpoint, project.project_id, revision])

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    setBusy(true)
    setStatus('Creating publisher…')
    try {
      const body = Object.fromEntries(new FormData(event.currentTarget))
      const result = await requestJson<Publisher & { token: string }>(endpoint, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
      })
      setIssued(result)
      const { token: _token, ...publisher } = result
      setPublishers(previous => [...previous, publisher])
      setStatus('Publisher created. Copy its token into your CI secret store.')
    } catch (error) { setStatus((error as Error).message) }
    finally { setBusy(false) }
  }

  async function revoke(publisher: Publisher) {
    if (busy || !window.confirm(`Revoke ${publisher.name}? This stops future deliveries. Saved reports stay available.`)) return
    setBusy(true)
    try {
      await requestJson(endpoint + '/' + encodeURIComponent(publisher.id), { method: 'DELETE' })
      setPublishers(previous => previous.filter(item => item.id !== publisher.id))
      setIssued(previous => previous?.id === publisher.id ? null : previous)
      setStatus('Publisher revoked.')
    } catch (error) { setStatus((error as Error).message) }
    finally { setBusy(false) }
  }

  return (
    <section className="card integration-publishers" aria-labelledby="publisherTitle">
      <header className="section-header"><h3 id="publisherTitle">Receive CI results</h3>
        <button className="btn ghost sm" type="button" onClick={() => setRevision(value => value + 1)} disabled={busy}>Refresh status</button></header>
      <p className="hint">Choose the saved test that should receive the report. After the job finishes, send the k6 summary using the URL and token created here. Send it even when thresholds fail.</p>
      <details>
        <summary>Set up result publishing</summary>
        {!tests.length && <p><Link to={projectPath + '/tests'}>Open the test library</Link> and save a test to receive results.</p>}
        <form onSubmit={create} className="integration-publisher-form">
          <div className="grid2">
            <div className="field"><label htmlFor="publisherProvider">CI provider</label><select key={provider} id="publisherProvider" name="provider" defaultValue={provider || 'azure'}>{Object.entries(providers).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></div>
            <div className="field"><label htmlFor="publisherName">Connection name</label><input id="publisherName" name="name" maxLength={100} required placeholder="Staging checkout pipeline" /><small className="hint">A label you’ll recognize in PerfAgent.</small></div>
            <div className="field"><label htmlFor="publisherTest">Saved test</label><select id="publisherTest" name="plan_id" required defaultValue=""><option value="">Select a test</option>{tests.map(test => <option key={test.plan_id} value={test.plan_id}>{test.test_name || test.goal || 'Saved test'}</option>)}</select></div>
            <div className="field"><label htmlFor="publisherTarget">Target URL reported by CI</label><input id="publisherTarget" name="target" type="url" maxLength={500} required defaultValue={project.target_url || ''} /><small className="hint">Application URL tested by k6.</small></div>
            <div className="field"><label htmlFor="publisherEnvironment">Environment</label><input id="publisherEnvironment" name="environment" maxLength={100} required defaultValue={project.environment || ''} /><small className="hint">Groups runs and baselines, for example staging.</small></div>
          </div>
          <button className="btn sm" type="submit" disabled={busy || !tests.length}>Create publisher</button>
        </form>
      </details>
      <p role="status">{status}</p>
      {issued && <section className="note info integration-issued" aria-label="Publisher setup">
        <div>
          <p>Store this token as <code>PERFAGENT_PUBLISH_TOKEN</code>. It is shown once.</p>
          <label htmlFor="publisherToken">Publisher token</label><input id="publisherToken" readOnly value={issued.token} />
          <label htmlFor="publisherUrl">Publisher URL</label><input id="publisherUrl" readOnly value={window.location.origin + '/api/ci-publishers/' + issued.id + '/results'} />
          <p className="hint">Set <code>PERFAGENT_PUBLISH_URL</code> to the address your CI runner can reach. Set <code>K6_SUMMARY</code> and <code>CI_RELEASE</code> in your pipeline. <code>CI_RUN_URL</code> is optional.</p>
          <pre>{`printf 'Authorization: Bearer %s\\n' "$PERFAGENT_PUBLISH_TOKEN" |
  curl --fail-with-body --retry 2 --header @- \\
    --form "file=@${'$'}{K6_SUMMARY}" \\
    --form-string "release=$CI_RELEASE" \\
    --form-string "pipeline_url=${'$'}{CI_RUN_URL:-}" \\
    "$PERFAGENT_PUBLISH_URL"`}</pre>
          <button className="btn ghost sm" type="button" onClick={() => setIssued(null)}>Hide token</button>
        </div>
      </section>}
      {publishers.length ? <ul className="publisher-list">{publishers.map(publisher => (
        <li key={publisher.id}>
          <div><strong>{publisher.name}</strong><p className="hint">{providers[publisher.provider]} · {publisher.environment}</p>
            <span className="pill ghost">{publisher.last_run_id ? 'Result received' : 'Waiting for first result'}</span></div>
          <div className="btnrow">
            {publisher.last_run_id && <Link className="btn ghost sm" to={projectPath + '/runs/' + encodeURIComponent(publisher.last_run_id)}>Open latest report</Link>}
            <button className="btn ghost sm" type="button" disabled={busy} onClick={() => void revoke(publisher)}>Revoke</button>
          </div>
        </li>
      ))}</ul> : !status && <p className="hint">No result publishers configured.</p>}
    </section>
  )
}
