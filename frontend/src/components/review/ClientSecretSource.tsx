import { useEffect, useState } from 'react'
import { currentProjectId } from '../../workspace/controller'
import { useReviewState } from '../../workspace/planStore'
import {
  FILL_PREFIX, SECRET_NAME, SECRET_NAME_RULE, adoptSecret, clientSecretChoice, envReference, loadProjectEnvironments,
  projectEnvironmentsSnapshot, secretReference, suggestedName, useSecretNames, type ProjectEnvironment,
} from '../../workspace/secretStore'

type Source = 'store' | 'env' | 'move'

/** Where the OAuth client secret comes from (F8): a store secret, a `.env` value, or, for a
    secret still saved in the plan, "Move to secret store". The value itself is never shown or typed here. */
export function ClientSecretSource({ value, onChange }: { value: string, onChange: (next: string) => void }) {
  const projectId = currentProjectId()
  const { planId } = useReviewState()
  const choice = clientSecretChoice(value)
  const saved = choice.kind === 'kept' || choice.kind === 'plain'
  const current: Source = saved ? 'move' : choice.kind === 'env' ? 'env' : 'store'
  const [source, setSource] = useState<Source>(current)
  const shown: Source = saved ? source : source === 'move' ? current : source
  const { names, loading } = useSecretNames(projectId)
  const [envName, setEnvName] = useState(choice.kind === 'env' ? choice.name : '')

  return <div className="field client-secret-source">
    <label htmlFor="signIn-client_secret">Client secret comes from</label>
    <select id="signIn-client_secret" value={shown} aria-describedby="signIn-client_secret-hint"
      onChange={event => setSource(event.target.value as Source)}>
      <option value="store">The secret store</option>
      <option value="env">.env on this computer</option>
      {saved && <option value="move">Move to secret store</option>}
    </select>
    {shown === 'store' && <select id="signIn-client_secret-name" aria-label="Secret for the client secret"
      value={choice.kind === 'store' ? choice.name : ''} onChange={event => { if (event.target.value) onChange(secretReference(event.target.value)) }}>
      <option value="">{loading ? 'Loading secrets…' : names.length ? 'Choose a secret' : 'No secrets in this project yet'}</option>
      {names.map(name => <option key={name} value={name}>{name}</option>)}
      {choice.kind === 'store' && !names.includes(choice.name) && <option value={choice.name}>{choice.name} (not in the store)</option>}
    </select>}
    {shown === 'env' && <span className="client-secret-env">
      <code aria-hidden="true">{FILL_PREFIX}</code>
      <input id="signIn-client_secret-env" aria-label="Name in .env, after PERF_FILL_" placeholder="CLIENT_SECRET" autoComplete="off" spellCheck={false}
        maxLength={40} value={envName} onChange={event => {
          const name = event.target.value.toUpperCase().replace(/^PERF_FILL_/, '').replace(/[^A-Z0-9_]/g, '_')
          setEnvName(name)
          if (/^[A-Z0-9_]{1,40}$/.test(name)) onChange(envReference(name))
        }} />
    </span>}
    {shown === 'move' && (planId && projectId
      ? <MoveToStore projectId={projectId} planId={planId} onMoved={onChange} />
      : <p className="statusline">Save this test first. Then move its client secret to the secret store.</p>)}
    <small className="hint" id="signIn-client_secret-hint">{
      shown === 'store' ? <>Sent at run time as <code>{choice.kind === 'store' ? secretReference(choice.name) : '${secret:NAME}'}</code>. Add secrets in Project settings, Environments and secrets.</>
      : shown === 'env' ? <>Read from <code>{FILL_PREFIX + (envName || 'NAME')}</code> in <code>.env</code> when the test runs on this computer.</>
      : 'The client secret is saved as plain text in this plan. Move it to the secret store: PerfAgent encrypts it there and the plan keeps only its name.'
    }</small>
  </div>
}

/** "Move to secret store": the server reads the saved value, stores it and rewrites the plan. */
function MoveToStore({ projectId, planId, onMoved }: { projectId: string, planId: string, onMoved: (reference: string) => void }) {
  const [name, setName] = useState(suggestedName('auth.client_secret'))
  const [environments, setEnvironments] = useState<ProjectEnvironment[]>(() => projectEnvironmentsSnapshot(projectId))
  const [environmentId, setEnvironmentId] = useState('')
  const [status, setStatus] = useState('')
  const [busy, setBusy] = useState(false)
  const planEnvironment = String((useReviewState().plan as { environment?: string } | null)?.environment || '').toLowerCase()

  useEffect(() => {
    let live = true
    loadProjectEnvironments(projectId).then(list => {
      if (!live) return
      setEnvironments(list)
      const match = list.find(environment => environment.name.toLowerCase() === planEnvironment)
      if (match) setEnvironmentId(current => current || match.id)
    }).catch(() => { /* "Every environment" still works */ })
    return () => { live = false }
  }, [projectId, planEnvironment])

  async function move() {
    if (!SECRET_NAME.test(name)) { setStatus(SECRET_NAME_RULE); return }
    setBusy(true)
    setStatus('Moving the client secret…')
    try {
      const result = await adoptSecret(projectId, { plan_id: planId, field: 'auth.client_secret', name, environment_id: environmentId })
      onMoved(result.reference || secretReference(name))
      setStatus('Moved. The plan now sends ' + (result.reference || secretReference(name)) + '.')
    } catch (failure) {
      setStatus((failure as Error).message)
    } finally { setBusy(false) }
  }

  return <div className="client-secret-move" role="group" aria-label="Move to secret store">
    <label>Secret name
      <input id="signIn-move-name" maxLength={40} autoComplete="off" spellCheck={false} value={name}
        onChange={event => setName(event.target.value.toUpperCase().replace(/[^A-Z0-9_]/g, '_'))} />
    </label>
    <label>For
      <select id="signIn-move-environment" value={environmentId} onChange={event => setEnvironmentId(event.target.value)}>
        <option value="">Every environment</option>
        {environments.map(environment => <option key={environment.id} value={environment.id}>{environment.name}</option>)}
      </select>
    </label>
    <button type="button" className="btn sm" id="signIn-move" disabled={busy} onClick={() => void move()}>Move to secret store</button>
    {status && <p className="statusline" role="status">{status}</p>}
  </div>
}
