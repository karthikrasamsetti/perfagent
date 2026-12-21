import { useEffect, useState, type ChangeEvent } from 'react'
import { requestJson } from '../api/client'
import { notify } from './Toasts'
import {
  DEFAULT_ACCENT, EMPTY_BRANDING, accentProblem, brandingPath, brandingText, logoProblem,
  type BrandingText, type ReportBranding,
} from '../workspace/reportBranding'

type Field = { key: keyof Omit<BrandingText, 'accent' | 'footer'>; label: string; placeholder: string }
const FIELDS: Field[] = [
  { key: 'company_name', label: 'Your company', placeholder: 'Acme QA' },
  { key: 'prepared_by', label: 'Prepared by', placeholder: 'Jane Doe, Performance lead' },
  { key: 'client_name', label: 'Client', placeholder: 'Shop Ltd' },
]

/* Project settings: the logo, names and colour the client report and the HTML report carry (F4). */
export function ProjectReportBranding({ projectId }: { projectId: string }) {
  const [saved, setSaved] = useState<ReportBranding | null>(null)
  const [draft, setDraft] = useState<BrandingText>(brandingText(EMPTY_BRANDING))
  const [status, setStatus] = useState('')
  const [tone, setTone] = useState<'info' | 'ok' | 'err'>('info')
  const [busy, setBusy] = useState(false)
  const path = brandingPath(projectId)
  const demo = document.documentElement.dataset.demo === 'true'

  useEffect(() => {
    const controller = new AbortController()
    requestJson<ReportBranding>(path, { signal: controller.signal })
      .then(next => { setSaved(next); setDraft(brandingText(next)) })
      .catch(() => { if (!controller.signal.aborted) { setTone('err'); setStatus('Report branding could not be loaded.') } })
    return () => controller.abort()
  }, [path])

  async function send(label: string, done: string, options: RequestInit, url = path) {
    if (busy) return
    setBusy(true)
    setTone('info')
    setStatus(label)
    try {
      const next = await requestJson<ReportBranding>(url, options)
      setSaved(next)
      setDraft(brandingText(next))
      setTone('ok')
      setStatus(done + '.')
      notify({ kind: 'success', text: done })
    } catch (error) {
      setTone('err')
      setStatus((error as Error).message)
    } finally {
      setBusy(false)
    }
  }

  function save() {
    void send('Saving report branding…', 'Report branding saved', {
      method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(draft),
    })
  }

  function upload(event: ChangeEvent<HTMLInputElement>) {
    const file = event.currentTarget.files?.[0]
    event.currentTarget.value = ''
    if (!file) return
    const problem = logoProblem(file)
    if (problem) { setTone('err'); setStatus(problem); return }
    const form = new FormData()
    form.append('file', file)
    void send('Checking the logo…', 'Logo saved', { method: 'POST', body: form }, path + '/logo')
  }

  const accentError = accentProblem(draft.accent)
  const accent = !accentError && draft.accent.trim() ? draft.accent.trim().toLowerCase() : DEFAULT_ACCENT
  const changed = !!saved && JSON.stringify(brandingText(saved)) !== JSON.stringify(draft)
  const logo = saved?.logo
  const set = (key: keyof BrandingText) => (event: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
    setDraft(previous => ({ ...previous, [key]: event.target.value }))

  return (
    <section className="card project-report-branding" aria-labelledby="projectBrandingTitle">
      <h3 id="projectBrandingTitle">Client report branding</h3>
      <p className="hint">Shown on the client report, its PDF and the HTML report of every run in this project. Leave it empty for the plain PerfAgent look.</p>
      {!saved && !status && <p className="hint">Loading…</p>}
      {saved && <div className="branding-layout">
        <div className="branding-fields">
          <div className="grid2">
            {FIELDS.map(field => <div className="field" key={field.key}>
              <label htmlFor={'branding-' + field.key}>{field.label}</label>
              <input id={'branding-' + field.key} maxLength={80} placeholder={field.placeholder}
                value={draft[field.key]} onChange={set(field.key)} />
            </div>)}
            <div className="field">
              <label htmlFor="branding-accent">Accent colour</label>
              <div className="branding-accent">
                <input type="color" aria-label="Pick the accent colour" value={accent} disabled={busy}
                  onChange={event => setDraft(previous => ({ ...previous, accent: event.target.value }))} />
                <input id="branding-accent" placeholder={DEFAULT_ACCENT} maxLength={7} value={draft.accent}
                  aria-invalid={!!accentError} aria-describedby="branding-accent-help" onChange={set('accent')} />
              </div>
              <p id="branding-accent-help" className={accentError ? 'field-error' : 'hint'}>
                {accentError || 'Headings and rules use it. Empty keeps navy.'}
              </p>
            </div>
          </div>
          <div className="field">
            <label htmlFor="branding-footer">Footer line</label>
            <textarea id="branding-footer" rows={2} maxLength={200} placeholder="Confidential. Prepared for Shop Ltd."
              value={draft.footer} onChange={set('footer')} />
          </div>
          <div className="field">
            <span className="branding-label">Logo</span>
            <div className="branding-logo">
              {logo
                ? <img src={logo.data_url} alt="Current logo" width={logo.width} height={logo.height} />
                : <span className="hint">No logo yet.</span>}
              {!demo && <label className={'btn ghost sm' + (busy ? ' disabled' : '')}>
                {logo ? 'Replace logo…' : 'Upload logo…'}
                <input type="file" className="sr-only" accept="image/png,image/jpeg" disabled={busy}
                  aria-label="Upload a PNG or JPEG logo" onChange={upload} />
              </label>}
              {logo && <button type="button" className="btn ghost sm" disabled={busy}
                onClick={() => void send('Removing the logo…', 'Logo removed', { method: 'DELETE' }, path + '/logo')}>Remove logo</button>}
            </div>
            <p className="hint">{demo ? 'Logos can be added in your own workspace.' : 'PNG or JPEG, up to 100 KB. Hidden data in the file is removed.'}</p>
          </div>
          <div className="btnrow">
            <button type="button" className="btn" id="brandingSave" disabled={busy || !!accentError || !changed} onClick={save}>Save branding</button>
          </div>
        </div>
        <figure className="branding-preview" aria-label="Preview of the report header" style={{ ['--brand-accent' as string]: accent }}>
          <div className="branding-preview-sheet">
            <div className="branding-preview-head">
              <div>
                {(logo || draft.company_name) && <div className="branding-preview-brand">
                  {logo && <img src={logo.data_url} alt="" />}
                  {draft.company_name && <span>{draft.company_name}</span>}
                </div>}
                <strong>Performance test report</strong>
              </div>
              <div className="branding-preview-for">
                <span>Prepared for</span>
                <b>{draft.client_name || 'Your client'}</b>
                {draft.prepared_by && <span>Prepared by {draft.prepared_by}</span>}
              </div>
            </div>
            <div className="branding-preview-lines" aria-hidden="true"><i /><i /><i /></div>
            {draft.footer && <p className="branding-preview-foot">{draft.footer}</p>}
          </div>
          <figcaption className="hint">How page 1 of the client report starts.</figcaption>
        </figure>
      </div>}
      <p className={'statusline ' + tone} role="status">{status}</p>
    </section>
  )
}
