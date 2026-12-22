import { editPlan, useReviewState } from '../../workspace/planStore'
import { authSummary, type AuthHelper, type SignInHelper as Helper } from '../../workspace/reviewModel'
import { BotProtection } from './BotProtection'
import { DraftInput } from './DraftInput'
import { AccountSignInEditor, BrowserSignInEditor } from './SignInMethods'

const NEW_HELPER: Helper = { kind: 'client_credentials', token_url: '/oauth/token', client_id: '', client_secret: '', refresh_before_seconds: 30, var: 'token', add_header: true }
type Method = 'none' | 'client_credentials' | 'sign_in' | 'browser_capture'
const NEW: Record<Exclude<Method, 'none'>, AuthHelper> = {
  client_credentials: NEW_HELPER,
  sign_in: { kind: 'sign_in', url: '/auth/login', fields: { username: '', password: '${env:PERF_FILL_PASSWORD}' }, session: 'per_user', rate_per_second: 5, var: 'token', add_header: true },
  browser_capture: { kind: 'browser_capture', steps: [{ kind: 'goto', path: '/login' }], key: 'access_token', store: 'local_storage', session: 'pool', pool_size: 10, rate_per_second: 1, lifetime_seconds: 3600, var: 'token', add_header: true },
}
const METHODS: [Method, string, string][] = [
  ['none', 'No sign-in', 'Requests go out without signing in, or the plan has its own sign-in request.'],
  ['client_credentials', 'Client ID and secret', 'For APIs that accept a service token (OAuth2 client credentials).'],
  ['sign_in', 'Test accounts sign in', 'The app\'s own sign-in request, or a password grant at the identity provider, with an optional one-time code.'],
  ['browser_capture', 'Sign in through a browser', 'For single sign-on pages: Chrome signs each account in before the load.'],
]

/** Review → Sign-in and access (F6): bot protection, then how test accounts sign in. */
export function SignInHelper() {
  const plan = useReviewState().plan
  if (!plan) return null
  const auth = plan.auth || null
  const method: Method = auth ? (auth.kind || 'client_credentials') : 'none'
  const choose = (next: Method) => editPlan(current => {
    if (next === 'none') delete current.auth
    else current.auth = structuredClone(NEW[next])
  })
  const about = METHODS.find(([key]) => key === method)?.[2]
  const bypass = plan.access?.bypass_header
  return <details className="review-advanced review-signin" id="reviewSignIn" open={Boolean(auth || bypass) || undefined}>
    <summary>Sign-in and access <span className="muted">· {authSummary(auth)}{bypass ? ', bypass header ' + bypass.name : ''}</span></summary>
    <BotProtection />
    <section className="review-access-part" aria-labelledby="reviewSignInHeading">
      <h4 id="reviewSignInHeading">Sign-in</h4>
      <div className="field">
        <label htmlFor="signIn-method">How test users sign in</label>
        <select id="signIn-method" value={method} aria-describedby="signIn-method-hint" onChange={event => choose(event.target.value as Method)}>
          {METHODS.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
        <small className="hint" id="signIn-method-hint">{about} Changing this starts the sign-in settings again.</small>
      </div>
      {auth?.kind === 'sign_in' && <AccountSignInEditor auth={auth} />}
      {auth?.kind === 'browser_capture' && <BrowserSignInEditor auth={auth} />}
      {auth && (auth.kind || 'client_credentials') === 'client_credentials' && <ClientCredentials auth={auth as Helper} />}
    </section>
  </details>
}

/** OAuth2 client credentials: each virtual user gets a token and a new one before it expires. */
function ClientCredentials({ auth }: { auth: Helper }) {
  const edit = (mutate: (auth: Helper) => void) => editPlan(current => { if (current.auth) mutate(current.auth as Helper) })
  const text = (field: 'token_url' | 'client_id' | 'scope' | 'token_field' | 'expires_field', label: string, placeholder: string, hint?: string) =>
    <div className="field">
      <label htmlFor={'signIn-' + field}>{label}</label>
      <input id={'signIn-' + field} value={auth[field] ?? ''} placeholder={placeholder} autoComplete="off" spellCheck={false}
        aria-describedby={hint ? 'signIn-' + field + '-hint' : undefined}
        onChange={event => edit(current => { current[field] = event.target.value })} />
      {hint && <small className="hint" id={'signIn-' + field + '-hint'}>{hint}</small>}
    </div>
  return <>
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
  </>
}
