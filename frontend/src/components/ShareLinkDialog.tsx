import { useCallback, useRef, useState } from 'react'
import { requestJson } from '../api/client'
import { DialogClose } from './DialogClose'
import { notify } from './Toasts'
import {
  EXPIRY_CHOICES, LOCAL_NOTE, WHO_CAN_OPEN, expiryLabel, fullLink, hostedWorkspace, linkOpens, linkStatus,
  linkSummary, sharePath, type MadeShareLink, type ShareKind, type ShareLink, type ShareLinkList,
} from '../workspace/shareLinks'

/** A project's links with Revoke behind a second click (F7). Used in the dialog and in Project settings. */
export function ShareLinkRows({ projectId, links, onChanged, empty }: {
  projectId: string, links: ShareLink[], onChanged: () => void, empty: string
}) {
  const [confirming, setConfirming] = useState('')
  const [busy, setBusy] = useState('')
  async function revoke(link: ShareLink) {
    if (confirming !== link.id) { setConfirming(link.id); return }
    setBusy(link.id)
    try {
      await requestJson(sharePath(projectId, link.id), { method: 'DELETE' })
      notify({ kind: 'success', text: 'Link revoked. The client now sees that it was turned off.' })
      onChanged()
    } catch (error) {
      notify({ kind: 'error', text: (error as Error).message })
    } finally {
      setBusy('')
      setConfirming('')
    }
  }
  if (!links.length) return <p className="hint">{empty}</p>
  return <ul className="share-link-rows">
    {links.map(link => <li key={link.id} className={'share-link-' + link.state}>
      <div>
        <strong>{linkSummary(link)}</strong>
        <span>{linkStatus(link)} · {linkOpens(link)}</span>
        <span className="share-link-by">Made by {link.created_by}</span>
      </div>
      {link.state === 'active' && <button type="button" className={'btn sm ' + (confirming === link.id ? 'danger' : 'ghost')}
        disabled={busy === link.id} onClick={() => void revoke(link)} onBlur={() => setConfirming('')}>
        {confirming === link.id ? 'Revoke now' : 'Revoke'}
      </button>}
    </li>)}
  </ul>
}

type Props = {
  kind: ShareKind
  /** Read when the dialog opens: the workspace knows its project and report only then. */
  projectId: () => string
  runId?: () => string | null
  environments?: string[]
  label?: string
  className?: string
}

/** "Share with client": make a read-only link, copy it once, and see or revoke earlier ones (F7). */
export function ShareLinkDialog({ kind, projectId, runId, environments = [], label = 'Share with client', className = 'btn ghost sm' }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [project, setProject] = useState('')
  const [run, setRun] = useState('')
  const [list, setList] = useState<ShareLinkList | null>(null)
  const [clientName, setClientName] = useState('')
  const [environment, setEnvironment] = useState(environments[0] || '')
  const [days, setDays] = useState(30)
  const [made, setMade] = useState<MadeShareLink | null>(null)
  const [status, setStatus] = useState('')
  const [busy, setBusy] = useState(false)
  const [hosted, setHosted] = useState(false)

  const load = useCallback(async (projectValue: string, runValue: string) => {
    try {
      const query = kind === 'run' && runValue ? '?run_id=' + encodeURIComponent(runValue) : ''
      const next = await requestJson<ShareLinkList>(sharePath(projectValue) + query, { cache: 'no-store' })
      setList(next)
      setDays(next.default_expiry_days || 30)
    } catch (error) {
      setStatus((error as Error).message)
    }
  }, [kind])

  async function open() {
    const projectValue = projectId()
    const runValue = runId?.() || ''
    setProject(projectValue)
    setRun(runValue)
    if (kind === 'releases' && !environments.includes(environment)) setEnvironment(environments[0] || '')
    setMade(null)
    setStatus('')
    setList(null)
    const hostedNow = hostedWorkspace()
    setHosted(hostedNow)
    dialog.current?.showModal()
    if (!projectValue || (kind === 'run' && !runValue)) {
      setStatus('Open a saved report first.')
      return
    }
    if (!hostedNow) return
    void load(projectValue, runValue)
    try {
      const branding = await requestJson<{ client_name?: string }>(
        '/api/projects/' + encodeURIComponent(projectValue) + '/report-branding')
      setClientName(current => current || branding.client_name || '')
    } catch { /* the name stays empty; the page then uses the project name */ }
  }

  async function create() {
    if (busy) return
    setBusy(true)
    setStatus('Making the page…')
    try {
      const body = kind === 'run'
        ? { kind, run_id: run, client_name: clientName, expires_days: days }
        : { kind, environment, client_name: clientName, expires_days: days }
      const next = await requestJson<MadeShareLink>(sharePath(project), {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
      })
      setMade(next)
      setStatus('')
      void load(project, run)
    } catch (error) {
      setStatus((error as Error).message)
    } finally {
      setBusy(false)
    }
  }

  async function copy() {
    if (!made) return
    try {
      await navigator.clipboard.writeText(fullLink(made.path))
      notify({ kind: 'success', text: 'Link copied' })
    } catch {
      setStatus('Copy did not work here. Select the link and copy it yourself.')
    }
  }

  const title = kind === 'releases' ? 'Share the release comparison' : 'Share with client'
  const empty = kind === 'run' ? 'No links to this report yet.' : 'No links yet.'
  const links = (list?.links || []).filter(link => link.kind === kind && (kind === 'run' || link.environment === environment))

  return <>
    <button type="button" className={className} onClick={() => void open()}>{label}</button>
    <dialog ref={dialog} className="card share-dialog" aria-labelledby={'shareTitle-' + kind}
      onClose={() => { setMade(null); setStatus('') }}>
      <DialogClose onClose={() => dialog.current?.close()} />
      <h2 id={'shareTitle-' + kind}>{title}</h2>
      {!hosted && <p className="note info share-local">{LOCAL_NOTE}</p>}
      {hosted && list && !list.enabled && <p className="note info">Share links are turned off for this organization. An admin can turn them on in Usage and limits.</p>}
      {hosted && list?.enabled && !made && <>
        <p className="hint">{WHO_CAN_OPEN}</p>
        <div className="share-fields">
          {kind === 'releases' && <div className="field">
            <label htmlFor="shareEnvironment">Environment</label>
            <select id="shareEnvironment" value={environment} onChange={event => setEnvironment(event.target.value)}>
              {environments.map(name => <option key={name} value={name}>{name}</option>)}
            </select>
          </div>}
          <div className="field">
            <label htmlFor={'shareClient-' + kind}>Prepared for</label>
            <input id={'shareClient-' + kind} maxLength={80} placeholder="Shop Ltd" value={clientName}
              onChange={event => setClientName(event.target.value)} />
          </div>
          <div className="field">
            <label htmlFor={'shareExpiry-' + kind}>Link ends after</label>
            <select id={'shareExpiry-' + kind} value={days} onChange={event => setDays(Number(event.target.value))}>
              {(list.expiry_days?.length ? list.expiry_days : EXPIRY_CHOICES).map(choice =>
                <option key={choice} value={choice}>{expiryLabel(choice)}</option>)}
            </select>
          </div>
        </div>
        <p className="hint">The page is made now. Later runs or branding changes do not change it; make a new link for those.</p>
        <div className="actions">
          <button type="button" className="btn primary" disabled={busy || (kind === 'releases' && !environment)} onClick={() => void create()}>
            Make link
          </button>
        </div>
      </>}
      {made && <div className="share-made" role="group" aria-label="Your new link">
        <p><strong>Copy the link now.</strong> PerfAgent keeps only a fingerprint of it, so it cannot show it again.</p>
        <div className="share-copy">
          <input readOnly aria-label="Link for the client" value={fullLink(made.path)} onFocus={event => event.currentTarget.select()} />
          <button type="button" className="btn primary" onClick={() => void copy()}>Copy link</button>
        </div>
        <p className="hint">{linkStatus(made)}.</p>
      </div>}
      <p className="statusline" role="status">{status}</p>
      {hosted && list && <section className="share-existing" aria-label="Links already made">
        <h3>{kind === 'run' ? 'Links to this report' : 'Links to this comparison'}</h3>
        <ShareLinkRows projectId={project} links={links} empty={empty} onChanged={() => void load(project, run)} />
      </section>}
    </dialog>
  </>
}
