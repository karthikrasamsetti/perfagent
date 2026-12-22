import { useState } from 'react'
import { requestJson } from '../../api/client'
import { currentProjectBypass, currentProjectId } from '../../workspace/controller'
import { editPlan, useReviewState } from '../../workspace/planStore'
import { HIDDEN_NAME, hiddenNameFrom, type BypassHeader } from '../../workspace/reviewModel'

type Addresses = { mode: 'local' | 'hosted', addresses: string[], looked_up: boolean, echo_service: string, message: string, ci_note: string }

const NEW_BYPASS: BypassHeader = { name: 'X-Load-Test', env: 'PERF_FILL_BOT_BYPASS' }

/** Review → Sign-in and access → Bot protection (F6): the client's bypass header, by name only,
 *  and the addresses they can allow-list instead. */
export function BotProtection() {
  const plan = useReviewState().plan
  // Text that looks like the secret value is shown back but never put in the plan (QA B-10).
  const [refused, setRefused] = useState<{ text: string, error: string } | null>(null)
  if (!plan) return null
  const bypass = plan.access?.bypass_header || null
  const projectDefault = currentProjectBypass() as BypassHeader | null
  const set = (next: BypassHeader | null) => editPlan(current => {
    if (next) current.access = { ...(current.access || {}), bypass_header: next }
    else delete current.access
  })
  const envProblem = bypass && !HIDDEN_NAME.test(bypass.env)
  return <section className="review-access-part" aria-labelledby="reviewBotHeading">
    <h4 id="reviewBotHeading">Bot protection</h4>
    <p className="hint">If the site sits behind Cloudflare, Akamai, AWS WAF or similar, load tests get challenged and the results measure the block. Ask the client for a bypass header, or for them to allow-list the load machines.</p>
    {!bypass ? <div className="review-access-actions">
      <button type="button" className="btn ghost sm" onClick={() => set({ ...(projectDefault || NEW_BYPASS) })}>
        {projectDefault ? 'Use the project\'s bypass header (' + projectDefault.name + ')' : 'Add a bypass header'}
      </button>
      {projectDefault && <button type="button" className="btn ghost sm" onClick={() => set({ ...NEW_BYPASS })}>Add a different one</button>}
    </div> : <>
      <div className="review-step-grid">
        <div className="field">
          <label htmlFor="bypass-name">Header name</label>
          <input id="bypass-name" value={bypass.name} autoComplete="off" spellCheck={false}
            onChange={event => set({ ...bypass, name: event.target.value.trim() })} />
        </div>
        <div className="field">
          <label htmlFor="bypass-env">Hidden value name</label>
          <input id="bypass-env" value={refused?.text ?? bypass.env} autoComplete="off" spellCheck={false} aria-invalid={Boolean(refused || envProblem) || undefined}
            aria-describedby="bypass-env-hint" onChange={event => {
              const typed = hiddenNameFrom(event.target.value)
              if ('error' in typed) { setRefused({ text: event.target.value, error: typed.error }); set({ ...bypass, env: '' }); return }
              setRefused(null)
              set({ ...bypass, env: typed.name || event.target.value })
            }} />
          <small className="hint" id="bypass-env-hint">
            {refused ? refused.error : envProblem ? 'Use a name like PERF_FILL_BOT_BYPASS.' : <>Put the value in <code>.env</code> as <code>{bypass.env}=…</code> where the test runs, and as a CI secret. The value is never saved in the plan.</>}
          </small>
        </div>
      </div>
      <p className="hint">Sent with every request to the target only, never to a sign-in site.</p>
      <button type="button" className="btn ghost sm" onClick={() => set(null)}>Remove the bypass header</button>
    </>}
    <LoadAddresses />
  </section>
}

function LoadAddresses() {
  const projectId = currentProjectId()
  const [result, setResult] = useState<Addresses | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  if (!projectId) return null
  const load = async (lookup: boolean) => {
    setBusy(true)
    setError('')
    try {
      setResult(await requestJson<Addresses>('/api/projects/' + encodeURIComponent(projectId) + '/load-addresses' + (lookup ? '?lookup=true' : '')))
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Could not get the addresses.')
    } finally {
      setBusy(false)
    }
  }
  return <details className="review-advanced review-allow-list" onToggle={event => { if ((event.target as HTMLDetailsElement).open && !result) load(false) }}>
    <summary>Addresses to allow-list</summary>
    {result && <>
      {result.addresses.length > 0 && <ul className="review-addresses">{result.addresses.map(address => <li key={address}><code>{address}</code></li>)}</ul>}
      <p className="hint" role="status">{result.message}</p>
      {result.mode === 'local' && !result.looked_up && <button type="button" className="btn ghost sm" disabled={busy} aria-busy={busy || undefined} onClick={() => load(true)}>
        Find this computer's address
      </button>}
      <p className="hint">{result.ci_note}</p>
    </>}
    {!result && busy && <p className="hint" role="status">Loading…</p>}
    {error && <p className="hint review-access-error" role="alert">{error}</p>}
  </details>
}
