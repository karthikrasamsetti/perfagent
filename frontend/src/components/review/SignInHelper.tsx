import { editPlan, useReviewState } from '../../workspace/planStore'
import type { SignInHelper as Helper } from '../../workspace/reviewModel'
import { DraftInput } from './DraftInput'

const NEW_HELPER: Helper = { kind: 'client_credentials', token_url: '/oauth/token', client_id: '', client_secret: '', refresh_before_seconds: 30, var: 'token', add_header: true }

/** Review → OAuth2 client-credentials sign-in: each virtual user gets a token and a new one before it expires. */
export function SignInHelper() {
  const state = useReviewState()
  const plan = state.plan
  if (!plan) return null
  const auth = plan.auth
  const edit = (mutate: (auth: Helper) => void) => editPlan(current => { if (current.auth) mutate(current.auth) })
  const text = (field: 'token_url' | 'client_id' | 'scope' | 'token_field' | 'expires_field', label: string, placeholder: string, hint?: string) =>
    <div className="field">
      <label htmlFor={'signIn-' + field}>{label}</label>
      <input id={'signIn-' + field} value={auth?.[field] ?? ''} placeholder={placeholder} autoComplete="off" spellCheck={false}
        aria-describedby={hint ? 'signIn-' + field + '-hint' : undefined}
        onChange={event => edit(current => { current[field] = event.target.value })} />
      {hint && <small className="hint" id={'signIn-' + field + '-hint'}>{hint}</small>}
    </div>
  return <details className="review-advanced review-signin" id="reviewSignIn" open={Boolean(auth) || undefined}>
    <summary>Sign-in helper {auth ? <span className="muted">· client credentials, token as {'${' + (auth.var || 'token') + '}'}</span> : <span className="muted">· OAuth2 client credentials</span>}</summary>
    {!auth ? <>
      <p className="hint">For APIs that sign in with a client ID and secret. Each virtual user gets an access token and a new one shortly before it expires, so long tests keep working.</p>
      <button type="button" className="btn ghost sm" onClick={() => editPlan(current => { current.auth = { ...NEW_HELPER } })}>Add a sign-in helper</button>
    </> : <>
      <div className="review-step-grid">
        {text('token_url', 'Token URL', '/oauth/token or https://login.example.com/token', 'A path on the target, or an HTTPS address for a separate sign-in server.')}
        {text('client_id', 'Client ID', 'e.g. load-test-client')}
        <div className="field">
          <label htmlFor="signIn-client_secret">Client secret</label>
          <input id="signIn-client_secret" type="password" autoComplete="new-password" value={auth.client_secret}
            aria-describedby="signIn-client_secret-hint" onChange={event => edit(current => { current.client_secret = event.target.value })} />
          <small className="hint" id="signIn-client_secret-hint">Saved with this plan. Scripts use the secret at runtime through PERF_OAUTH_CLIENT_SECRET.</small>
        </div>
        {text('scope', 'Scope (optional)', 'e.g. orders:read')}
        <div className="field">
          <label htmlFor="signIn-send">How the client ID and secret are sent</label>
          <select id="signIn-send" value={auth.send_credentials || 'body'} onChange={event => edit(current => { current.send_credentials = event.target.value as 'body' | 'basic' })}>
            <option value="body">As form fields</option>
            <option value="basic">In a Basic Authorization header</option>
          </select>
        </div>
        <div className="field">
          <label htmlFor="signIn-refresh">Get a new token this many seconds before it expires</label>
          <DraftInput id="signIn-refresh" type="number" min="0" max="3600" step="1" value={String(auth.refresh_before_seconds ?? 30)}
            onCommit={value => { const seconds = Number(value); if (value.trim() && Number.isInteger(seconds) && seconds >= 0 && seconds <= 3600) edit(current => { current.refresh_before_seconds = seconds }) }} />
        </div>
        <div className="field">
          <label htmlFor="signIn-var">Save the token as</label>
          <input id="signIn-var" value={auth.var ?? 'token'} aria-describedby="signIn-var-hint" onChange={event => edit(current => { current.var = event.target.value.trim() })} />
          <small className="hint" id="signIn-var-hint">Use it in a request header as <code>{'${' + (auth.var || 'token') + '}'}</code>.</small>
        </div>
        <div className="field">
          <label className="review-check"><input type="checkbox" checked={auth.add_header ?? true}
            onChange={event => edit(current => { current.add_header = event.target.checked })} /> Send it with every request as <code>Authorization: Bearer …</code></label>
        </div>
      </div>
      <details className="review-advanced">
        <summary>Token response fields</summary>
        <div className="review-step-grid">
          {text('token_field', 'Token field', 'access_token')}
          {text('expires_field', 'Lifetime field (seconds)', 'expires_in')}
          <div className="field">
            <label htmlFor="signIn-lifetime">Lifetime when the response does not say (seconds)</label>
            <DraftInput id="signIn-lifetime" type="number" min="1" max="86400" step="1" value={String(auth.default_lifetime_seconds ?? 300)}
              onCommit={value => { const seconds = Number(value); if (Number.isInteger(seconds) && seconds >= 1 && seconds <= 86400) edit(current => { current.default_lifetime_seconds = seconds }) }} />
          </div>
        </div>
      </details>
      <button type="button" className="btn ghost sm" onClick={() => editPlan(current => { delete current.auth })}>Remove the sign-in helper</button>
    </>}
  </details>
}
