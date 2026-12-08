import { useEffect, useState } from 'react'
import { requestJson } from '../api/client'

export type PushAccess = {
  repo_url: string | null
  saved: boolean
  checked_at: string | null
  via: 'saved' | 'github_connection' | null
  push_checked: boolean
}

export function pushAccessPath(projectId: string) {
  return '/api/projects/' + encodeURIComponent(projectId) + '/git-push'
}

/* One plain sentence on how pushes from this project authenticate. */
export function pushAccessSentence(access: PushAccess | null) {
  if (!access) return ''
  if (access.via === 'saved') return access.push_checked
    ? 'Saved push access is used for every save to Git.'
    : 'Saved access could be read but not proven to push. The first save to Git will confirm it.'
  if (access.via === 'github_connection') return "This project's GitHub connection is used to push."
  return 'No push access saved. Each save to Git asks for a one-time token.'
}

/* Project settings: save a token that can push to the project's repository, once, so saving a test to Git does not ask for it. */
export function ProjectPushAccess({ projectId }: { projectId: string }) {
  const [access, setAccess] = useState<PushAccess | null>(null)
  const [token, setToken] = useState('')
  const [status, setStatus] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    requestJson<PushAccess>(pushAccessPath(projectId), { signal: controller.signal })
      .then(setAccess)
      .catch(() => { if (!controller.signal.aborted) setStatus('Push access could not be loaded.') })
    return () => controller.abort()
  }, [projectId])

  async function send(method: 'PUT' | 'DELETE') {
    if (busy) return
    setBusy(true)
    setStatus(method === 'PUT' ? 'Checking the token can push…' : 'Removing push access…')
    try {
      const next = await requestJson<PushAccess>(pushAccessPath(projectId), {
        method,
        headers: method === 'PUT' ? { 'Content-Type': 'application/json' } : undefined,
        body: method === 'PUT' ? JSON.stringify({ token: token.trim() }) : undefined,
      })
      setAccess(next)
      setToken('')
      setStatus(method === 'PUT' ? 'Push access saved.' : 'Push access removed.')
    } catch (error) {
      setStatus((error as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const repo = access?.repo_url
  return (
    <section className="card project-push-access" aria-labelledby="projectPushTitle">
      <h3 id="projectPushTitle">Git push access</h3>
      {!access && !status && <p className="hint">Loading…</p>}
      {access && !repo && <p className="hint">Add a Git repository under Git and CI options, save the project, then save push access here.</p>}
      {access && repo && <>
        <p className="project-push-repo">{repo}</p>
        <p className="hint" id="projectPushState" data-via={access.via || 'none'}>{pushAccessSentence(access)}</p>
        <form className="project-push-form" onSubmit={event => { event.preventDefault(); if (token.trim()) void send('PUT') }}>
          <div className="field">
            <label htmlFor="projectPushToken">{access.saved ? 'Replace with a new token' : 'Token that can push to this repository'}</label>
            <input id="projectPushToken" type="password" autoComplete="new-password" spellCheck={false} value={token}
              onChange={event => setToken(event.target.value)} />
          </div>
          <div className="btnrow">
            <button className="btn sm" type="submit" disabled={busy || !token.trim()}>Save push access</button>
            {access.saved && <button className="btn ghost sm" type="button" disabled={busy} onClick={() => void send('DELETE')}>Remove</button>}
          </div>
          <p className="hint">The token is encrypted on this PerfAgent server and never shown again. It is used only to push to {repo}.</p>
        </form>
      </>}
      <p role="status" id="projectPushStatus" className="statusline">{status}</p>
    </section>
  )
}
