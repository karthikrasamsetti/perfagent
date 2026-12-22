import { editPlan } from '../../workspace/planStore'
import type { AccountSignIn, BrowserSignIn, SignInStep } from '../../workspace/reviewModel'
import { DraftInput } from './DraftInput'

/* Review → Sign-in and access (F6): the account sign-in and browser sign-in editors. Every
   password, code seed and secret is a data column (${column}) or a hidden value
   (${env:PERF_FILL_NAME}); the server refuses plain text for them. */

const VALUE_HINT = <>Text, a data column as <code>{'${email}'}</code>, or a hidden value as <code>{'${env:PERF_FILL_PASSWORD}'}</code>.</>

function editAuth<T>(mutate: (auth: T) => void) {
  editPlan(current => { if (current.auth) mutate(current.auth as T) })
}

function numberField(id: string, label: string, value: number, min: number, max: number, step: number, commit: (value: number) => void, hint?: string) {
  return <div className="field">
    <label htmlFor={id}>{label}</label>
    <DraftInput id={id} type="number" min={String(min)} max={String(max)} step={String(step)} value={String(value)}
      aria-describedby={hint ? id + '-hint' : undefined}
      onCommit={text => { const n = Number(text); if (text.trim() && Number.isFinite(n) && n >= min && n <= max) commit(n) }} />
    {hint && <small className="hint" id={id + '-hint'}>{hint}</small>}
  </div>
}

function textField(id: string, label: string, value: string, change: (value: string) => void, placeholder = '', hint?: React.ReactNode) {
  return <div className="field">
    <label htmlFor={id}>{label}</label>
    <input id={id} value={value} placeholder={placeholder} autoComplete="off" spellCheck={false}
      aria-describedby={hint ? id + '-hint' : undefined} onChange={event => change(event.target.value)} />
    {hint && <small className="hint" id={id + '-hint'}>{hint}</small>}
  </div>
}

/** How sessions are reused: shared by both editors. */
function SessionFields({ auth, browser }: { auth: AccountSignIn | BrowserSignIn, browser: boolean }) {
  const session = auth.session || (browser ? 'pool' : 'per_user')
  return <div className="review-step-grid">
    <div className="field">
      <label htmlFor="signIn-session">Sessions</label>
      <select id="signIn-session" value={session} onChange={event => editAuth<AccountSignIn>(current => { current.session = event.target.value as AccountSignIn['session'] })}>
        {!browser && <option value="per_user">Each user signs in once and keeps the session</option>}
        <option value="pool">A pool of accounts signs in before the load</option>
        <option value="shared">One account for everyone (short tests)</option>
      </select>
    </div>
    {session === 'pool' && numberField('signIn-pool', 'Accounts in the pool', auth.pool_size ?? 10, 1, 500, 1,
      value => editAuth<AccountSignIn>(current => { current.pool_size = value }), 'Each account signs in once. Users share the pool.')}
    {numberField('signIn-rate', 'Sign-ins per second, at most', auth.rate_per_second ?? (browser ? 1 : 5), 0.1, browser ? 10 : 50, 0.1,
      value => editAuth<AccountSignIn>(current => { current.rate_per_second = value }), 'Keeps the sign-in site from becoming the load target.')}
  </div>
}

export function AccountSignInEditor({ auth }: { auth: AccountSignIn }) {
  const fields = Object.entries(auth.fields || {})
  const setFields = (entries: [string, string][]) => editAuth<AccountSignIn>(current => { current.fields = Object.fromEntries(entries) })
  return <>
    <div className="review-step-grid">
      {textField('signIn-url', 'Sign-in URL', auth.url, value => editAuth<AccountSignIn>(current => { current.url = value }),
        '/auth/login or https://login.example.com/oauth/token', 'A path on the target, or the identity provider\'s token URL for a password grant.')}
      <div className="field">
        <label htmlFor="signIn-format">Send the fields as</label>
        <select id="signIn-format" value={auth.body_format || 'json'} onChange={event => editAuth<AccountSignIn>(current => { current.body_format = event.target.value as 'json' | 'form' })}>
          <option value="json">JSON</option>
          <option value="form">A form (OIDC password grant)</option>
        </select>
      </div>
    </div>
    <fieldset className="review-signin-fields">
      <legend>Fields sent to sign in</legend>
      {fields.map(([name, value], index) => <div className="review-signin-row" key={index}>
        <input aria-label={'Field ' + (index + 1) + ' name'} value={name} autoComplete="off" spellCheck={false}
          onChange={event => setFields(fields.map((entry, i) => i === index ? [event.target.value, entry[1]] : entry))} />
        <input aria-label={'Field ' + (index + 1) + ' value'} value={value} autoComplete="off" spellCheck={false}
          onChange={event => setFields(fields.map((entry, i) => i === index ? [entry[0], event.target.value] : entry))} />
        <button type="button" className="btn ghost sm" disabled={fields.length === 1} onClick={() => setFields(fields.filter((_, i) => i !== index))}>Remove</button>
      </div>)}
      <small className="hint">{VALUE_HINT} Passwords and secrets must be a column or a hidden value.</small>
      <button type="button" className="btn ghost sm" disabled={fields.length >= 12} onClick={() => setFields([...fields, ['', '']])}>Add a field</button>
    </fieldset>
    <div className="review-step-grid">
      {textField('signIn-token', 'Token field in the reply', auth.token_field ?? 'access_token', value => editAuth<AccountSignIn>(current => { current.token_field = value }))}
      {textField('signIn-var', 'Save the token as', auth.var ?? 'token', value => editAuth<AccountSignIn>(current => { current.var = value.trim() }), 'token',
        <>Use it in a header as <code>{'${' + (auth.var || 'token') + '}'}</code>.</>)}
    </div>
    <label className="review-check"><input type="checkbox" checked={Boolean(auth.mfa)}
      onChange={event => editAuth<AccountSignIn>(current => {
        if (event.target.checked) current.mfa = { url: '/auth/mfa', seed: '${env:PERF_FILL_TOTP_SEED}' }
        else delete current.mfa
      })} /> The accounts also type a one-time code (TOTP)</label>
    {auth.mfa && <div className="review-step-grid">
      {textField('signIn-mfa-url', 'Code URL', auth.mfa.url, value => editAuth<AccountSignIn>(current => { if (current.mfa) current.mfa.url = value }), '/auth/mfa')}
      {textField('signIn-mfa-seed', 'Code seed', auth.mfa.seed, value => editAuth<AccountSignIn>(current => { if (current.mfa) current.mfa.seed = value }),
        '${env:PERF_FILL_TOTP_SEED}', <>The base32 seed from the authenticator setup: a hidden value or a data column such as <code>{'${totp_seed}'}</code>.</>)}
      {textField('signIn-mfa-ticket', 'Ticket field in the first reply', auth.mfa.ticket_field ?? 'mfa_token', value => editAuth<AccountSignIn>(current => { if (current.mfa) current.mfa.ticket_field = value }))}
      {textField('signIn-mfa-code', 'Send the code as', auth.mfa.code_field ?? 'code', value => editAuth<AccountSignIn>(current => { if (current.mfa) current.mfa.code_field = value }))}
    </div>}
    <SessionFields auth={auth} browser={false} />
    <details className="review-advanced">
      <summary>Token lifetime and refresh</summary>
      <div className="review-step-grid">
        {textField('signIn-expires', 'Lifetime field (seconds)', auth.expires_field ?? 'expires_in', value => editAuth<AccountSignIn>(current => { current.expires_field = value }))}
        {numberField('signIn-lifetime', 'Lifetime when the reply does not say (seconds)', auth.default_lifetime_seconds ?? 300, 1, 86400, 1,
          value => editAuth<AccountSignIn>(current => { current.default_lifetime_seconds = value }))}
        {numberField('signIn-refresh', 'Refresh this many seconds before it expires', auth.refresh_before_seconds ?? 30, 0, 3600, 1,
          value => editAuth<AccountSignIn>(current => { current.refresh_before_seconds = value }))}
        {textField('signIn-refresh-url', 'Refresh URL (optional)', auth.refresh_url ?? '', value => editAuth<AccountSignIn>(current => { current.refresh_url = value }),
          '/auth/refresh', 'Without one, users sign in again when the token runs out.')}
      </div>
    </details>
  </>
}

const STEP_KINDS: [string, string][] = [['goto', 'Open a page'], ['fill', 'Type into'], ['click', 'Click'], ['press', 'Press a key'], ['wait_for', 'Wait for'], ['expect_text', 'Expect text']]
const KEYS = ['Enter', 'Tab', 'Escape', 'ArrowDown', 'ArrowUp']

function blankStep(kind: string): SignInStep {
  if (kind === 'goto') return { kind, path: '/login' }
  if (kind === 'fill') return { kind, selector: '', value: '' }
  if (kind === 'press') return { kind, selector: '', key: 'Enter' }
  if (kind === 'expect_text') return { kind, selector: '', text: '' }
  return { kind, selector: '' }
}

export function BrowserSignInEditor({ auth }: { auth: BrowserSignIn }) {
  const steps = auth.steps || []
  const setStep = (index: number, step: SignInStep) => editAuth<BrowserSignIn>(current => { current.steps[index] = step })
  return <>
    <p className="hint">Chrome walks these steps once per account before the load starts, on the target and the sign-in sites you list only, and keeps the session the site stores. The sessions stay in the run folder and are deleted after the run.</p>
    <ol className="review-signin-steps">
      {steps.map((step, index) => <li key={index} className="review-signin-row">
        <select aria-label={'Step ' + (index + 1)} value={step.kind} disabled={index === 0}
          onChange={event => setStep(index, blankStep(event.target.value))}>
          {STEP_KINDS.map(([kind, label]) => <option key={kind} value={kind}>{label}</option>)}
        </select>
        {step.kind === 'goto'
          ? <input aria-label={'Step ' + (index + 1) + ' path'} value={step.path || ''} placeholder="/login" onChange={event => setStep(index, { ...step, path: event.target.value })} />
          : <input aria-label={'Step ' + (index + 1) + ' selector'} value={step.selector || ''} placeholder="#password" spellCheck={false} onChange={event => setStep(index, { ...step, selector: event.target.value })} />}
        {step.kind === 'fill' && <input aria-label={'Step ' + (index + 1) + ' value'} value={step.value || ''} placeholder="${env:PERF_FILL_PASSWORD}" spellCheck={false}
          onChange={event => setStep(index, { ...step, value: event.target.value })} />}
        {step.kind === 'press' && <select aria-label={'Step ' + (index + 1) + ' key'} value={step.key || 'Enter'} onChange={event => setStep(index, { ...step, key: event.target.value })}>
          {KEYS.map(key => <option key={key}>{key}</option>)}
        </select>}
        {step.kind === 'expect_text' && <input aria-label={'Step ' + (index + 1) + ' text'} value={step.text || ''} onChange={event => setStep(index, { ...step, text: event.target.value })} />}
        {step.kind === 'click' && <label className="review-check"><input type="checkbox" checked={Boolean(step.navigates)}
          onChange={event => setStep(index, { ...step, navigates: event.target.checked || undefined })} /> Opens a page</label>}
        <button type="button" className="btn ghost sm" disabled={index === 0} onClick={() => editAuth<BrowserSignIn>(current => { current.steps.splice(index, 1) })}>Remove</button>
      </li>)}
    </ol>
    <small className="hint">Typed values: {VALUE_HINT} A one-time code: <code>{'${totp:PERF_FILL_TOTP_SEED}'}</code>.</small>
    <button type="button" className="btn ghost sm" disabled={steps.length >= 15} onClick={() => editAuth<BrowserSignIn>(current => { current.steps.push(blankStep('fill')) })}>Add a step</button>
    <div className="review-step-grid">
      {textField('capture-idp', 'Sign-in sites the browser may open', (auth.idp_origins || []).join(', '),
        value => editAuth<BrowserSignIn>(current => { current.idp_origins = value.split(',').map(origin => origin.trim()).filter(Boolean) }),
        'https://login.example.com', 'Comma-separated. Everything else is blocked.')}
      <div className="field">
        <label htmlFor="capture-store">Where the site keeps the session</label>
        <select id="capture-store" value={auth.store || 'local_storage'} onChange={event => editAuth<BrowserSignIn>(current => {
          current.store = event.target.value as BrowserSignIn['store']
          current.send_as = current.store === 'cookie' ? 'cookie' : 'bearer'
        })}>
          <option value="local_storage">Local storage</option>
          <option value="session_storage">Session storage</option>
          <option value="cookie">A cookie</option>
        </select>
      </div>
      {textField('capture-key', auth.store === 'cookie' ? 'Cookie name' : 'Storage key', auth.key, value => editAuth<BrowserSignIn>(current => { current.key = value.trim() }), 'access_token')}
      {auth.store !== 'cookie' && textField('capture-field', 'Field, when the stored value is JSON (optional)', auth.token_field ?? '',
        value => editAuth<BrowserSignIn>(current => { current.token_field = value.trim() }), 'access_token')}
      {numberField('capture-lifetime', 'A session lasts (minutes)', Math.round((auth.lifetime_seconds ?? 3600) / 60), 1, 1440, 1,
        value => editAuth<BrowserSignIn>(current => { current.lifetime_seconds = value * 60 }), 'A longer test stops with "sessions expired".')}
    </div>
    <SessionFields auth={auth} browser />
  </>
}
