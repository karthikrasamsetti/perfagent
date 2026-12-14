import { notify } from './Toasts'
import { useEffect, useState } from 'react'
import { requestJson } from '../api/client'

export type PushAccess = {
  repo_url: string | null
  saved: boolean
  checked_at: string | null
  via: 'saved' | 'machine' | 'github_connection' | null
  method?: 'token' | 'machine' | null
  push_checked: boolean
}

export function pushAccessPath(projectId: string) {
  return '/api/projects/' + encodeURIComponent(projectId) + '/git-push'
}

/* One plain sentence on how pushes from this project authenticate. */
export function pushAccessSentence(access: PushAccess | null) {
  if (!access) return ''
  if (access.via === 'machine') return "Pushes use this computer's Git sign-in. Nothing is stored in PerfAgent."
  if (access.via === 'saved') return access.push_checked
    ? 'A saved access token is used for every save to Git.'
    : 'The saved token could read the repository but was not proven to push. The first save to Git will confirm it.'
  if (access.via === 'github_connection') return "This project's GitHub connection is used to push."
  return 'No push access set. Each save to Git asks for a one-time token.'
}

export type GitHost = 'github' | 'azure' | 'gitlab' | 'bitbucket' | 'bitbucket-server' | 'other'

/** Which Git host a repository address points at, for host-specific help. */
export function gitHost(repo: string | null | undefined): GitHost {
  const value = (repo || '').toLowerCase()
  const host = value.startsWith('https://') ? value.slice(8).split('/')[0] : (value.match(/@([^:/]+)/)?.[1] || '')
  if (host.includes('github')) return 'github'
  if (host.endsWith('dev.azure.com') || host.endsWith('visualstudio.com')) return 'azure'
  if (host.includes('gitlab')) return 'gitlab'
  if (host === 'bitbucket.org') return 'bitbucket'
  if (host.includes('bitbucket')) return 'bitbucket-server'
  return 'other'
}

/** What token to create on each host: the narrowest one that can push. */
export const TOKEN_HELP: Record<GitHost, { name: string, how: string }> = {
  github: { name: 'GitHub', how: 'Create a fine-grained personal access token for this repository only, with Contents: Read and write.' },
  azure: { name: 'Azure DevOps', how: 'Create a personal access token for this organization with Code: Read & write. Tokens for all organizations stop working in January 2027.' },
  gitlab: { name: 'GitLab', how: 'Create a project access token (or a personal one) with the write_repository scope and the Developer role or higher.' },
  bitbucket: { name: 'Bitbucket', how: 'Create a repository access token with Write, or an API token with repository write scope. App passwords no longer work.' },
  'bitbucket-server': { name: 'Bitbucket Data Center', how: 'Create an HTTP access token for this repository or project with Repository write.' },
  other: { name: 'your Git server', how: 'Create an access token that can push to this repository.' },
}

const SIGN_IN_HELP: Record<GitHost, string> = {
  github: 'Sign in once with Git Credential Manager or the GitHub CLI (gh auth login), or use an SSH address.',
  azure: 'Sign in once with Git Credential Manager (it uses your Microsoft account), or use an SSH address.',
  gitlab: 'Sign in once with Git Credential Manager or the GitLab CLI (glab auth login), or use an SSH address.',
  bitbucket: 'Sign in once with Git Credential Manager, or use an SSH address.',
  'bitbucket-server': 'Sign in once with Git Credential Manager, or use an SSH address.',
  other: 'Sign in once with your Git credential helper, or use an SSH address.',
}

/* Project settings: choose how saving a test to Git signs in: this computer's own Git sign-in,
 * or an access token saved once. Either way saving to Git stops asking for a token. */
export function ProjectPushAccess({ projectId }: { projectId: string }) {
  const [access, setAccess] = useState<PushAccess | null>(null)
  const [choice, setChoice] = useState<'machine' | 'token'>('machine')
  const [token, setToken] = useState('')
  const [status, setStatus] = useState('')
  const [tone, setTone] = useState<'info' | 'ok' | 'err'>('info')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    requestJson<PushAccess>(pushAccessPath(projectId), { signal: controller.signal })
      .then(next => { setAccess(next); if (next.via === 'saved') setChoice('token') })
      .catch(() => { if (!controller.signal.aborted) { setTone('err'); setStatus('Push access could not be loaded.') } })
    return () => controller.abort()
  }, [projectId])

  async function send(method: 'PUT' | 'DELETE', body?: object) {
    if (busy) return
    setBusy(true)
    setTone('info')
    setStatus(method === 'DELETE' ? 'Removing push access…'
      : choice === 'machine' ? "Checking this computer's Git sign-in can push…" : 'Checking the token can push…')
    try {
      const next = await requestJson<PushAccess>(pushAccessPath(projectId), {
        method,
        headers: body ? { 'Content-Type': 'application/json' } : undefined,
        body: body ? JSON.stringify(body) : undefined,
      })
      setAccess(next)
      setToken('')
      setTone(next.via === 'saved' && !next.push_checked ? 'info' : 'ok')
      setStatus(method === 'DELETE' ? 'Push access removed.'
        : next.via === 'machine' ? "Saving to Git now uses this computer's Git sign-in." : 'Push access saved.')
      notify({ kind: next.via === 'saved' && !next.push_checked ? 'info' : 'success',
        text: method === 'DELETE' ? 'Push access removed' : next.via === 'saved' && !next.push_checked
          ? 'Push access saved. The first push will confirm it.' : 'Push access saved' })
    } catch (error) {
      setTone('err')
      setStatus((error as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const repo = access?.repo_url
  const host = gitHost(repo)
  const https = !!repo?.startsWith('https://')
  return (
    <section className="card project-push-access" aria-labelledby="projectPushTitle">
      <h3 id="projectPushTitle">Git push access</h3>
      {!access && !status && <p className="hint">Loading…</p>}
      {access && !repo && <p className="hint">Add a Git repository under Git and CI options, save the project, then set push access here.</p>}
      {access && repo && <>
        <p className="project-push-repo">{repo}</p>
        <p className="hint" id="projectPushState" data-via={access.via || 'none'}>{pushAccessSentence(access)}</p>
        <fieldset className="project-push-choice">
          <legend className="sr-only">How saving to Git signs in</legend>
          <label className="project-push-option" data-checked={choice === 'machine'}>
            <input type="radio" name="projectPushMethod" value="machine" checked={choice === 'machine'} onChange={() => setChoice('machine')} />
            <span><strong>Use this computer's Git sign-in</strong>
              <small>Pushes the way <code>git push</code> does in your terminal. Works with any Git host; nothing is stored in PerfAgent.</small></span>
          </label>
          <label className="project-push-option" data-checked={choice === 'token'}>
            <input type="radio" name="projectPushMethod" value="token" checked={choice === 'token'} onChange={() => setChoice('token')} disabled={!https} />
            <span><strong>Save an access token</strong>
              <small>{https ? 'For when this computer is not signed in, or you want a token limited to this repository.' : 'Only for https:// addresses. This SSH address uses your SSH key.'}</small></span>
          </label>
        </fieldset>
        {choice === 'machine' ? <div className="project-push-form">
          <p className="hint">{https ? SIGN_IN_HELP[host] : 'Uses the SSH key this computer already has for ' + TOKEN_HELP[host].name + '.'} PerfAgent checks with a dry-run push, which changes nothing.</p>
          <div className="btnrow">
            <button className="btn sm" type="button" id="projectPushMachine" disabled={busy} onClick={() => void send('PUT', { method: 'machine' })}>
              {access.via === 'machine' ? 'Check again' : 'Check and use'}</button>
            {access.saved && <button className="btn ghost sm" type="button" disabled={busy} onClick={() => void send('DELETE')}>Remove</button>}
          </div>
        </div> : <form className="project-push-form" onSubmit={event => { event.preventDefault(); if (token.trim()) void send('PUT', { token: token.trim() }) }}>
          <p className="hint" id="projectPushTokenHelp">{TOKEN_HELP[host].name}: {TOKEN_HELP[host].how}</p>
          <div className="field">
            <label htmlFor="projectPushToken">{access.via === 'saved' ? 'Replace with a new token' : 'Token that can push to this repository'}</label>
            <input id="projectPushToken" type="password" autoComplete="new-password" spellCheck={false} value={token}
              aria-describedby="projectPushTokenHelp" onChange={event => setToken(event.target.value)} />
          </div>
          <div className="btnrow">
            <button className="btn sm" type="submit" disabled={busy || !token.trim()}>Save push access</button>
            {access.saved && <button className="btn ghost sm" type="button" disabled={busy} onClick={() => void send('DELETE')}>Remove</button>}
          </div>
          <p className="hint">The token is encrypted on this PerfAgent server and never shown again. It is used only to push to {repo}.</p>
        </form>}
        <details className="project-push-why">
          <summary>Why does pushing need a sign-in?</summary>
          <p>A Git host only accepts changes from someone it can identify. Over SSH, a key on your computer proves who you are. Over https, the push is a web request, so it needs a token attached: hosts no longer accept account passwords. Your terminal usually does not ask because a credential helper saved your sign-in earlier, and the first option uses that same sign-in.</p>
        </details>
      </>}
      <p role="status" id="projectPushStatus" className={status ? 'note ' + tone : 'statusline'} hidden={!status}>{status}</p>
    </section>
  )
}
