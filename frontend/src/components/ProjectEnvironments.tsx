import { useEffect, useState, type FormEvent } from 'react'
import { ApiError, requestJson } from '../api/client'
import { notify } from './Toasts'
import { useMe } from './organization/useMe'
import type { DataFile } from './testDataModel'
import {
  EMPTY_DRAFT, announceSecretsChanged, browserPresets, canEditSecrets, draftOf, environmentInput, environmentsPath,
  forgetBrowserPresets, importCall, importSummary, rememberProjectEnvironments, secretGroups, secretNameProblem,
  secretValueProblem, secretsPath, type BrowserPresets, type EnvironmentDraft, type ImportResult, type ProjectEnvironment,
  type ProjectSecret, type SecretGroup, type SecretList, type StoreState,
} from '../workspace/secretStore'

const JSON_HEADERS = { 'Content-Type': 'application/json' }
const when = (value?: string | null) => {
  if (!value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '—' : date.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })
}
const limitText = (value: number | null) => value == null ? 'No limit' : value.toLocaleString()

/** Project settings → Environments and secrets (F8). Values are write-only: never read back, shown as "set". */
export function ProjectEnvironments({ projectId }: { projectId: string }) {
  const me = useMe()
  const canEdit = canEditSecrets(me)
  const [environments, setEnvironments] = useState<ProjectEnvironment[] | null>(null)
  const [secrets, setSecrets] = useState<ProjectSecret[]>([])
  const [store, setStore] = useState<StoreState | null>(null)
  const [files, setFiles] = useState<DataFile[]>([])
  const [error, setError] = useState('')
  const [editing, setEditing] = useState<ProjectEnvironment | 'new' | null>(null)
  const [presets, setPresets] = useState<BrowserPresets>(() => browserPresets())

  const [version, setVersion] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    Promise.all([
      requestJson<{ environments: ProjectEnvironment[] }>(environmentsPath(projectId), { signal, cache: 'no-store' }),
      requestJson<SecretList>(secretsPath(projectId), { signal, cache: 'no-store' }),
    ]).then(([environmentList, secretList]) => {
      if (signal.aborted) return
      const list = Array.isArray(environmentList?.environments) ? environmentList.environments : []
      setEnvironments(list)
      rememberProjectEnvironments(projectId, list)
      setSecrets(Array.isArray(secretList?.secrets) ? secretList.secrets : [])
      setStore(secretList?.store || null)
      setError('')
    }).catch(failure => { if (!signal.aborted) setError((failure as Error).message || 'Environments could not be loaded.') })
    return () => controller.abort()
  }, [projectId, version])

  useEffect(() => {
    const controller = new AbortController()
    requestJson<{ files: DataFile[] }>('/api/projects/' + encodeURIComponent(projectId) + '/data-files', { signal: controller.signal })
      .then(result => { if (!controller.signal.aborted) setFiles(Array.isArray(result?.files) ? result.files : []) })
      .catch(() => { /* the data file choice stays empty */ })
    return () => controller.abort()
  }, [projectId])

  const changed = () => { setVersion(value => value + 1); announceSecretsChanged(projectId) }
  const groups = environments ? secretGroups(environments, secrets) : []
  const fileName = (id: string | null) => id ? files.find(file => file.data_file_id === id)?.filename || 'A data file' : 'None'

  return <section className="card project-environments" aria-labelledby="projectEnvironmentsTitle" id="projectEnvironments">
    <div className="project-environments-head">
      <div>
        <h2 id="projectEnvironmentsTitle">Environments and secrets</h2>
        <p className="hint">Where this project's tests send load, the limits for each place, and the secrets its tests use.
          Secret values are encrypted and never shown again; tests refer to them as <code>{'${secret:NAME}'}</code>.</p>
      </div>
      {canEdit && environments && <button type="button" className="btn sm" id="environmentAdd" onClick={() => setEditing('new')}>Add environment</button>}
    </div>
    {!canEdit && <p className="note info" id="environmentsReadOnly">You can see these settings. Only organization admins can change them.</p>}
    {store && !store.ready && <p className="note warn" id="secretStoreNotReady">{store.detail || 'The secret store is not set up, so secrets cannot be saved yet.'}</p>}
    {canEdit && environments && Object.keys(presets).length > 0 && <ImportBanner projectId={projectId} presets={presets}
      onDone={() => { setPresets(browserPresets()); changed() }} onForget={() => { forgetBrowserPresets(); setPresets({}) }} />}
    {error && <p className="statusline err" role="alert">{error}</p>}
    {!environments && !error && <p className="hint">Loading…</p>}
    {editing && <EnvironmentForm projectId={projectId} environment={editing === 'new' ? null : editing} files={files}
      onClose={() => setEditing(null)} onSaved={() => { setEditing(null); changed() }} />}
    {environments && <div className="environment-list">
      {!environments.length && <p className="preset-empty">No environments yet. Add one for each place you test, such as Staging and Production.</p>}
      {groups.map(group => <EnvironmentCard key={group.id || 'every'} projectId={projectId} group={group} canEdit={canEdit}
        storeReady={store?.ready !== false} fileName={fileName} onEdit={environment => setEditing(environment)} onChanged={changed} />)}
    </div>}
  </section>
}

/** Presets saved in this browser before F8: move them into the project, or forget them. */
export function ImportBanner({ projectId, presets, onDone, onForget }: {
  projectId: string, presets: BrowserPresets, onDone: () => void, onForget: () => void,
}) {
  const [busy, setBusy] = useState(false)
  const [status, setStatus] = useState('')
  const names = Object.keys(presets)
  async function add() {
    setBusy(true)
    setStatus('')
    try {
      const { url, init } = importCall(projectId, presets)
      const result = await requestJson<ImportResult>(url, init)
      const summary = importSummary(result)
      if (result.skipped.length) setStatus(summary)
      else { forgetBrowserPresets(); notify({ kind: 'success', text: summary }) }
      onDone()
    } catch (failure) {
      setStatus((failure as Error).message)
    } finally { setBusy(false) }
  }
  return <div className="note info environment-import" role="region" aria-label="Environments saved in this browser" id="environmentImport">
    <p><strong>This browser has {names.length === 1 ? 'an environment' : names.length + ' environments'} saved before projects kept them:</strong> {names.join(', ')}.
      Add them to this project so everyone on it can use them.</p>
    <div className="btnrow">
      <button type="button" className="btn sm" id="environmentImportAdd" disabled={busy} onClick={() => void add()}>Add these to the project</button>
      <button type="button" className="btn ghost sm" id="environmentImportForget" disabled={busy} onClick={() => {
        if (window.confirm('Forget the environments saved in this browser? The project keeps its own.')) onForget()
      }}>Forget browser presets</button>
    </div>
    {status && <p className="statusline" role="status">{status}</p>}
  </div>
}

function EnvironmentForm({ projectId, environment, files, onClose, onSaved }: {
  projectId: string, environment: ProjectEnvironment | null, files: DataFile[], onClose: () => void, onSaved: () => void,
}) {
  const [draft, setDraft] = useState<EnvironmentDraft>(() => environment ? draftOf(environment) : EMPTY_DRAFT)
  const [status, setStatus] = useState('')
  const [busy, setBusy] = useState(false)
  const set = <K extends keyof EnvironmentDraft>(key: K, value: EnvironmentDraft[K]) => setDraft(current => ({ ...current, [key]: value }))
  const id = (field: string) => 'environmentForm-' + field

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const checked = environmentInput(draft)
    if ('problem' in checked) {
      setStatus(checked.problem)
      document.getElementById(id(checked.field))?.focus()
      return
    }
    setBusy(true)
    setStatus('Saving…')
    try {
      await requestJson(environmentsPath(projectId, environment?.id), {
        method: environment ? 'PUT' : 'POST', headers: JSON_HEADERS, body: JSON.stringify(checked.input),
      })
      notify({ kind: 'success', text: 'Environment ' + checked.input.name + (environment ? ' updated.' : ' added.') })
      onSaved()
    } catch (failure) {
      setStatus((failure as Error).message)
    } finally { setBusy(false) }
  }

  return <form className="environment-form" onSubmit={event => void save(event)} noValidate aria-labelledby={id('title')}>
    <h3 id={id('title')}>{environment ? 'Edit ' + environment.name : 'Add an environment'}</h3>
    <div className="environment-form-grid">
      <div className="field">
        <label htmlFor={id('name')}>Name</label>
        <input id={id('name')} maxLength={40} placeholder="Staging" value={draft.name} onChange={event => set('name', event.target.value)} />
      </div>
      <div className="field">
        <label htmlFor={id('target')}>Target address</label>
        <input id={id('target')} type="url" maxLength={500} placeholder="https://staging.example.com" value={draft.target}
          onChange={event => set('target', event.target.value)} />
      </div>
      <div className="field environment-form-wide">
        <label htmlFor={id('origins')}>Sign-in addresses (optional)</label>
        <textarea id={id('origins')} rows={2} placeholder="https://login.example.com" value={draft.origins} aria-describedby={id('origins-hint')}
          onChange={event => set('origins', event.target.value)} />
        <small className="hint" id={id('origins-hint')}>Other sites the tests sign in through, one per line. Secrets are sent only to the target and these.</small>
      </div>
      <div className="field">
        <label htmlFor={id('dataFileId')}>Data file</label>
        <select id={id('dataFileId')} value={draft.dataFileId} onChange={event => set('dataFileId', event.target.value)}>
          <option value="">None</option>
          {files.map(file => <option key={file.data_file_id} value={file.data_file_id}>{file.filename}</option>)}
          {draft.dataFileId && !files.some(file => file.data_file_id === draft.dataFileId) && <option value={draft.dataFileId}>The saved data file</option>}
        </select>
      </div>
      <div className="field">
        <label htmlFor={id('maxUsers')}>Max users</label>
        <input id={id('maxUsers')} type="number" min="1" max="100000" step="1" placeholder="No limit" value={draft.maxUsers}
          onChange={event => set('maxUsers', event.target.value)} />
      </div>
      <div className="field">
        <label htmlFor={id('maxRps')}>Max requests per second</label>
        <input id={id('maxRps')} type="number" min="1" max="100000" step="1" placeholder="No limit" value={draft.maxRps}
          onChange={event => set('maxRps', event.target.value)} />
      </div>
      <div className="field environment-form-wide">
        <label className="review-check"><input type="checkbox" id={id('production')} checked={draft.production}
          onChange={event => set('production', event.target.checked)} /> This is production</label>
        <small className="hint">Full and smoke runs that use its secrets ask for the environment's name before they start.</small>
      </div>
    </div>
    <div className="btnrow">
      <button type="submit" className="btn sm" disabled={busy}>{environment ? 'Save changes' : 'Add environment'}</button>
      <button type="button" className="btn ghost sm" disabled={busy} onClick={onClose}>Cancel</button>
    </div>
    <p className="statusline" role="status">{status}</p>
  </form>
}

function EnvironmentCard({ projectId, group, canEdit, storeReady, fileName, onEdit, onChanged }: {
  projectId: string, group: SecretGroup, canEdit: boolean, storeReady: boolean,
  fileName: (id: string | null) => string, onEdit: (environment: ProjectEnvironment) => void, onChanged: () => void,
}) {
  const environment = group.environment
  const [confirming, setConfirming] = useState(false)
  const [status, setStatus] = useState('')
  const headingId = 'environment-' + (group.id || 'every')

  async function remove() {
    if (!environment) return
    const withSecrets = group.secrets.length > 0
    if (!confirming) { setConfirming(true); return }
    try {
      await requestJson(environmentsPath(projectId, environment.id) + (withSecrets ? '?with_secrets=true' : ''), { method: 'DELETE' })
      notify({ kind: 'success', text: 'Environment ' + environment.name + ' deleted.' })
      onChanged()
    } catch (failure) {
      setStatus(failure instanceof ApiError && failure.status === 409 ? failure.message : (failure as Error).message)
    } finally { setConfirming(false) }
  }

  return <article className={'environment-card' + (environment ? '' : ' is-every')} aria-labelledby={headingId} data-environment={group.title}>
    <header className="environment-card-head">
      <h3 id={headingId}>{group.title}{environment?.production && <span className="environment-badge">Production</span>}</h3>
      {environment && canEdit && <span className="preset-actions">
        <button type="button" className="btn ghost sm" aria-label={'Edit ' + environment.name} onClick={() => onEdit(environment)}>Edit</button>
        <button type="button" className={'btn sm ' + (confirming ? 'danger' : 'ghost')} aria-label={(confirming ? 'Confirm delete ' : 'Delete ') + environment.name}
          onClick={() => void remove()} onBlur={() => setConfirming(false)}>
          {confirming ? (group.secrets.length ? 'Delete it and its ' + group.secrets.length + (group.secrets.length === 1 ? ' secret' : ' secrets') : 'Delete now') : 'Delete'}
        </button>
      </span>}
    </header>
    {environment ? <dl className="environment-facts">
      <div className="environment-facts-wide"><dt>Target</dt><dd><code>{environment.target_base_url}</code></dd></div>
      {environment.extra_origins.length > 0 && <div className="environment-facts-wide"><dt>Sign-in addresses</dt><dd>{environment.extra_origins.join(', ')}</dd></div>}
      <div><dt>Data file</dt><dd>{fileName(environment.data_file_id)}</dd></div>
      <div><dt>Max users</dt><dd>{limitText(environment.max_users)}</dd></div>
      <div><dt>Max req/s</dt><dd>{limitText(environment.max_rps)}</dd></div>
    </dl> : <p className="hint">Secrets here are used by every environment, unless an environment has its own secret with the same name.</p>}
    {status && <p className="statusline err" role="alert">{status}</p>}
    <SecretRows projectId={projectId} secrets={group.secrets} canEdit={canEdit && storeReady} onChanged={onChanged} />
    {canEdit && storeReady && <SecretForm projectId={projectId} environmentId={group.id} scope={group.title} onSaved={onChanged} />}
  </article>
}

/** A scope's secrets: name, "set", version, updated, Replace and Delete. Never a value. */
export function SecretRows({ projectId, secrets, canEdit, onChanged }: {
  projectId: string, secrets: ProjectSecret[], canEdit: boolean, onChanged: () => void,
}) {
  const [replacing, setReplacing] = useState('')
  const [confirming, setConfirming] = useState('')
  const [status, setStatus] = useState('')
  if (!secrets.length) return <p className="preset-empty">No secrets here yet.</p>

  async function remove(secret: ProjectSecret) {
    if (confirming !== secret.id) { setConfirming(secret.id); return }
    try {
      await requestJson(secretsPath(projectId, secret.id), { method: 'DELETE' })
      notify({ kind: 'success', text: 'Secret ' + secret.name + ' deleted.' })
      onChanged()
    } catch (failure) {
      setStatus((failure as Error).message)
    } finally { setConfirming('') }
  }

  return <>
    <table className="secret-table">
      <thead><tr><th scope="col">Name</th><th scope="col">Value</th><th scope="col">Version</th><th scope="col">Updated</th>{canEdit && <th scope="col"><span className="sr-only">Actions</span></th>}</tr></thead>
      <tbody>{secrets.map(secret => <tr key={secret.id}>
        <th scope="row"><code>{secret.name}</code>{secret.purpose === 'apm' && <span className="muted"> · monitoring</span>}</th>
        <td><span className="secret-set">set</span></td>
        <td className="num">{secret.version}</td>
        <td>{when(secret.updated_at || secret.created_at)}</td>
        {canEdit && <td className="secret-actions">
          {replacing === secret.id
            ? <ReplaceValue projectId={projectId} secret={secret} onDone={saved => { setReplacing(''); if (saved) onChanged() }} />
            : <>
              <button type="button" className="btn ghost sm" aria-label={'Replace ' + secret.name} onClick={() => setReplacing(secret.id)}>Replace</button>
              <button type="button" className={'btn sm ' + (confirming === secret.id ? 'danger' : 'ghost')}
                aria-label={(confirming === secret.id ? 'Confirm delete ' : 'Delete ') + secret.name}
                onClick={() => void remove(secret)} onBlur={() => setConfirming('')}>{confirming === secret.id ? 'Delete now' : 'Delete'}</button>
            </>}
        </td>}
      </tr>)}</tbody>
    </table>
    {status && <p className="statusline err" role="alert">{status}</p>}
  </>
}

function ReplaceValue({ projectId, secret, onDone }: { projectId: string, secret: ProjectSecret, onDone: (saved: boolean) => void }) {
  const [value, setValue] = useState('')
  const [status, setStatus] = useState('')
  const [busy, setBusy] = useState(false)
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const problem = secretValueProblem(value)
    if (problem) { setStatus(problem); return }
    setBusy(true)
    try {
      await requestJson(secretsPath(projectId, secret.id), { method: 'PUT', headers: JSON_HEADERS, body: JSON.stringify({ value }) })
      setValue('')
      notify({ kind: 'success', text: secret.name + ' replaced. Tests use the new value from their next run.' })
      onDone(true)
    } catch (failure) {
      setStatus((failure as Error).message)
    } finally { setBusy(false) }
  }
  return <form className="secret-replace" onSubmit={event => void save(event)} noValidate>
    <input type="password" autoComplete="new-password" spellCheck={false} aria-label={'New value for ' + secret.name}
      placeholder="New value" maxLength={8000} value={value} autoFocus onChange={event => setValue(event.target.value)} />
    <button type="submit" className="btn sm" disabled={busy}>Save</button>
    <button type="button" className="btn ghost sm" disabled={busy} onClick={() => { setValue(''); onDone(false) }}>Cancel</button>
    {status && <span className="statusline err" role="alert">{status}</span>}
  </form>
}

/** Add a secret to one scope. The value field starts empty and is cleared after saving. */
export function SecretForm({ projectId, environmentId, scope, onSaved }: {
  projectId: string, environmentId: string, scope: string, onSaved: () => void,
}) {
  const [open, setOpen] = useState(false)
  const [name, setName] = useState('')
  const [value, setValue] = useState('')
  const [status, setStatus] = useState('')
  const [busy, setBusy] = useState(false)
  const id = 'secretForm-' + (environmentId || 'every')
  if (!open) return <button type="button" className="btn ghost sm secret-add" id={id + '-open'} onClick={() => setOpen(true)}>Add a secret</button>

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const problem = secretNameProblem(name) || secretValueProblem(value)
    if (problem) { setStatus(problem); return }
    setBusy(true)
    setStatus('Saving…')
    try {
      await requestJson(secretsPath(projectId), {
        method: 'POST', headers: JSON_HEADERS, body: JSON.stringify({ name, value, environment_id: environmentId, purpose: 'request' }),
      })
      notify({ kind: 'success', text: 'Secret ' + name + ' saved for ' + scope + '.' })
      setName(''); setValue(''); setStatus(''); setOpen(false)
      onSaved()
    } catch (failure) {
      setValue('')
      setStatus((failure as Error).message)
    } finally { setBusy(false) }
  }

  return <form className="secret-form" onSubmit={event => void save(event)} noValidate aria-label={'Add a secret to ' + scope}>
    <div className="field">
      <label htmlFor={id + '-name'}>Name</label>
      <input id={id + '-name'} maxLength={40} placeholder="API_KEY" autoComplete="off" spellCheck={false} value={name}
        onChange={event => setName(event.target.value.toUpperCase().replace(/[^A-Z0-9_]/g, '_'))} />
    </div>
    <div className="field">
      <label htmlFor={id + '-value'}>Value</label>
      <input id={id + '-value'} type="password" autoComplete="new-password" spellCheck={false} maxLength={8000} value={value}
        onChange={event => setValue(event.target.value)} />
    </div>
    <div className="btnrow">
      <button type="submit" className="btn sm" disabled={busy}>Save secret</button>
      <button type="button" className="btn ghost sm" disabled={busy} onClick={() => { setValue(''); setName(''); setStatus(''); setOpen(false) }}>Cancel</button>
    </div>
    <p className="statusline" role="status">{status}</p>
  </form>
}
