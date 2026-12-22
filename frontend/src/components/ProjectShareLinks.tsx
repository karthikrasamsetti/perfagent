import { useEffect, useState } from 'react'
import { requestJson } from '../api/client'
import { ShareLinkRows } from './ShareLinkDialog'
import { LOCAL_NOTE, sharePath, type ShareLinkList } from '../workspace/shareLinks'

/* Project settings: every client link of this project, with Revoke (F7). */
export function ProjectShareLinks({ projectId }: { projectId: string }) {
  const [list, setList] = useState<ShareLinkList | null>(null)
  const [error, setError] = useState('')
  const [ended, setEnded] = useState(false)

  const [version, setVersion] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    requestJson<ShareLinkList>(sharePath(projectId), { signal: controller.signal, cache: 'no-store' })
      .then(next => { setList(next); setError('') })
      .catch(failure => { if (!controller.signal.aborted) setError((failure as Error).message || 'Client links could not be loaded.') })
    return () => controller.abort()
  }, [projectId, version])

  const links = list?.links || []
  const active = links.filter(link => link.state === 'active')
  const shown = ended ? links : active
  return <section className="card project-share-links" aria-labelledby="projectShareTitle">
    <h3 id="projectShareTitle">Client links</h3>
    <p className="hint">Read-only links to client reports and release comparisons. Make them from a report or the release timeline.</p>
    {error && <p className="statusline err">{error}</p>}
    {!list && !error && <p className="hint">Loading…</p>}
    {list && !list.hosted && <p className="note info">{LOCAL_NOTE}</p>}
    {list && list.hosted && !list.enabled && <p className="note info">Share links are turned off for this organization. Existing links do not open until an admin turns them on again.</p>}
    {list && list.hosted && <>
      <ShareLinkRows projectId={projectId} links={shown} onChanged={() => setVersion(value => value + 1)}
        empty={ended ? 'No links yet.' : 'No open links.'} />
      {links.length > active.length && <button type="button" className="btn ghost sm" onClick={() => setEnded(value => !value)}>
        {ended ? 'Show open links only' : 'Show ended links too'}
      </button>}
    </>}
  </section>
}
