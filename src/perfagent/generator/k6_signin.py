"""Signing test accounts in, in generated k6 scripts (F6).

Two pieces:

- TOTP_HELPER makes RFC 6238 codes (HMAC-SHA1, 6 digits, 30 s) from a base32 seed with
  k6/crypto; k6 has no TOTP of its own. A code is never used in its last 3 seconds.
- sign_in_helper_js renders perfagentAuthToken() for a SignInAuth, the same function the client
  credentials helper provides, so requests get the token the same way:
  - per_user: each virtual user signs in once with its own account row and keeps the token,
    refreshing it before it expires (refresh_url) or signing in again;
  - pool and shared: setup() signs pool_size accounts in (shared: one) and every user takes
    pool[(id - 1) % size]; a user whose pooled token expires signs that account in again;
  - first sign-ins are spaced to rate_per_second on each machine, and a failed sign-in waits
    5 seconds before trying again, so a wrong password never floods the identity provider.

Values come from the plan only as names: ${column} reads the account's data row and
${env:PERF_FILL_NAME} reads __ENV, so no password, seed or token is ever in the script.
"""

from __future__ import annotations

import json
import math

from perfagent.contracts.load_model import BrowserCaptureAuth, SignInAuth, fill_source

SIGN_IN_STEP = "Sign in"
MFA_STEP = "Sign in: MFA code"
REFRESH_STEP = "Sign in: refresh"
RETRY_SECONDS = 5

TOTP_HELPER = """import perfagentCrypto from 'k6/crypto';
// One-time codes (RFC 6238: HMAC-SHA1, 6 digits, 30 seconds) from a base32 seed.
function perfagentBase32(text) {
  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
  const clean = String(text || '').toUpperCase().replace(/[\\s=]/g, '');
  const out = [];
  let bits = 0;
  let value = 0;
  for (const ch of clean) {
    const index = alphabet.indexOf(ch);
    if (index < 0) throw new Error('The TOTP seed is not base32.');
    value = ((value << 5) | index) & 0xffff;
    bits += 5;
    if (bits >= 8) {
      out.push((value >>> (bits - 8)) & 0xff);
      bits -= 8;
    }
  }
  return new Uint8Array(out).buffer;
}
function perfagentTotp(seed, atMs) {
  let counter = Math.floor((atMs || Date.now()) / 30000);
  const message = new Uint8Array(8);
  for (let i = 7; i >= 0; i--) {
    message[i] = counter % 256;
    counter = Math.floor(counter / 256);
  }
  const hex = perfagentCrypto.hmac('sha1', perfagentBase32(seed), message.buffer, 'hex');
  const bytes = hex.match(/../g).map((pair) => parseInt(pair, 16));
  const offset = bytes[19] & 15;
  const code = ((bytes[offset] & 127) << 24) | (bytes[offset + 1] << 16) | (bytes[offset + 2] << 8) | bytes[offset + 3];
  return String(code % 1000000).padStart(6, '0');
}
function perfagentTotpFresh(seed) {
  // Never send a code in its last 3 seconds: it could expire on the way.
  const left = 30 - (Date.now() / 1000) % 30;
  if (left < 3) sleep(left + 0.05);
  return perfagentTotp(seed);
}"""


def _js_number(value: float) -> str:
    """A number written the same whether the plan holds 5 or 5.0 (a JSON round trip turns the
    first into the second), so a script rendered from the saved plan matches the generated one."""
    number = float(value)
    return str(int(number)) if number.is_integer() else repr(number)


def _url(path: str) -> str:
    return json.dumps(path) if path.startswith(("http://", "https://")) else "BASE_URL + " + json.dumps(path)


def _path(field: str) -> str:
    return json.dumps(field.replace("[", ".").replace("]", ""))


def value_js(value: str, row: str = "account") -> str:
    """A sign-in value as JS: plain text, the account row's column, or a hidden value by name."""
    source, name = fill_source(value)
    if source == "column":
        return f"String({row}[{json.dumps(name)}] ?? '')"
    if source == "env":
        return f"(__ENV.{name} || '')"
    return json.dumps(value)


def uses_totp(model) -> bool:
    auth = model.auth
    if isinstance(auth, SignInAuth) and auth.mfa:
        return True
    return any(
        step.kind == "fill" and fill_source(step.value)[0] == "totp"
        for journey in (model.browser.journeys if model.browser else [])
        for step in journey.steps
    )


def pooled(auth) -> bool:
    return isinstance(auth, SignInAuth) and auth.session in ("pool", "shared")


def pool_size(auth: SignInAuth) -> int:
    return 1 if auth.session == "shared" else auth.pool_size


def setup_timeout_seconds(auth) -> int | None:
    """Time setup() needs to sign the pool in at the rate cap, with room to spare."""
    if not pooled(auth):
        return None
    return math.ceil(pool_size(auth) / auth.rate_per_second) + 30


def sign_in_helper_js(auth: SignInAuth) -> str:
    fields = "{ " + ", ".join(f"{json.dumps(k)}: {value_js(v)}" for k, v in auth.fields.items()) + " }"
    form = auth.body_format == "form"
    content_type = "application/x-www-form-urlencoded" if form else "application/json"
    encode = "perfagentAuthForm(fields)" if form else "JSON.stringify(fields)"
    expires = f"Number(res.json({_path(auth.expires_field)})) || 0" if auth.expires_field else "0"
    refresh_field = _path(auth.refresh_token_field) if auth.refresh_token_field else "''"
    mfa = ""
    if auth.mfa:
        m = auth.mfa
        mfa = f"""
  // MFA: the first reply holds a ticket; send it back with the current code.
  let ticket = '';
  try {{ ticket = res.json({_path(m.ticket_field)}) || ''; }} catch (e) {{ ticket = ''; }}
  if (ticket && !perfagentTokenOf(res)) {{
    const seed = {value_js(m.seed)};
    for (let attempt = 0; attempt < 2; attempt++) {{
      const second = {{ {json.dumps(m.send_ticket_as)}: String(ticket), {json.dumps(m.code_field)}: perfagentTotpFresh(seed) }};
      res = perfagentSignInPost({_url(m.url)}, second, {json.dumps(MFA_STEP)});
      if (res.status >= 200 && res.status < 300) break;
      // Another user may have used this account's code: wait for the next one.
      sleep(30 - (Date.now() / 1000) % 30 + 0.05);
    }}
  }}"""
    refresh = ""
    if auth.refresh_url:
        refresh = f"""
  if (PERFAGENT_AUTH.refresh) {{
    const res = perfagentSignInPost({_url(auth.refresh_url)}, {{ {json.dumps(auth.refresh_token_field or "refresh_token")}: PERFAGENT_AUTH.refresh }}, {json.dumps(REFRESH_STEP)});
    const session = perfagentSessionOf(res, Date.now());
    if (session.token) return perfagentKeep(session);
    PERFAGENT_AUTH.refresh = '';  // used by another user, or expired: sign in again below
  }}"""
    size = pool_size(auth)
    pool = ""
    if pooled(auth):
        pool = f"""
function perfagentSignInPool() {{
  // Before the test: sign the pool's accounts in, spaced to the rate cap.
  const out = [];
  for (let i = 0; i < {size}; i++) {{
    out.push(perfagentSignIn(i));
    sleep(1 / PERFAGENT_SIGN_IN_RATE);
  }}
  return out;
}}
function perfagentSessionFrom(data) {{
  if (data && data.perfagentSessions && !PERFAGENT_POOL) PERFAGENT_POOL = data.perfagentSessions;
}}"""
    index = f"(perfagentVuIndex() % {size})" if pooled(auth) else "perfagentVuIndex()"
    return f"""// Sign-in helper (F6): test accounts sign in, and the session is reused until it expires.
const PERFAGENT_SIGN_IN_RATE = {_js_number(auth.rate_per_second)};
const PERFAGENT_AUTH = {{ token: '', refresh: '', refreshAt: 0, retryAt: 0, started: false }};
let PERFAGENT_POOL = null;
function perfagentAuthForm(fields) {{
  return Object.keys(fields).map((key) => encodeURIComponent(key) + '=' + encodeURIComponent(fields[key])).join('&');
}}
function perfagentVuIndex() {{
  try {{ return Math.max(0, perfagentExecution.vu.idInTest - 1); }} catch (e) {{ return 0; }}  // setup() has no user
}}
function perfagentAccountRow(index) {{
  return (typeof DATA !== 'undefined' && DATA.length) ? DATA[index % DATA.length] : {{}};
}}
function perfagentSignInPost(url, fields, name) {{
  return http.post(url, {encode}, {{ headers: {{ 'Content-Type': '{content_type}' }}, tags: {{ name: name, perfagent_signin: '1' }}, timeout: REQUEST_TIMEOUT, redirects: 0 }});
}}
function perfagentTokenOf(res) {{
  try {{ return res.json({_path(auth.token_field)}) || ''; }} catch (e) {{ return ''; }}
}}
function perfagentSessionOf(res, started) {{
  const token = res.status >= 200 && res.status < 300 ? perfagentTokenOf(res) : '';
  let lifetime = 0;
  let refresh = '';
  try {{ lifetime = {expires}; refresh = {refresh_field} ? (res.json({refresh_field}) || '') : ''; }} catch (e) {{ lifetime = 0; }}
  const seconds = lifetime > 0 ? lifetime : {auth.default_lifetime_seconds};
  // Refresh early, but never sooner than halfway through the token's life.
  const early = Math.min({auth.refresh_before_seconds}, seconds / 2);
  return {{ token: String(token || ''), refresh: String(refresh || ''), refreshAt: started + (seconds - early) * 1000 }};
}}
function perfagentSignIn(index) {{
  const account = perfagentAccountRow(index);
  const fields = {fields};
  const started = Date.now();
  let res = perfagentSignInPost({_url(auth.url)}, fields, {json.dumps(SIGN_IN_STEP)});{mfa}
  const session = perfagentSessionOf(res, started);
  const ok = check(res, {{ {json.dumps(SIGN_IN_STEP + " got a token")}: () => session.token !== '' }}, {{ perfagent_endpoint: {json.dumps(SIGN_IN_STEP)} }});
  errorRate.add(!ok, {{ name: {json.dumps(SIGN_IN_STEP)} }});
  if (!ok) console.error(`[FAIL][VU ${{__VU}}] {SIGN_IN_STEP} — status ${{res.status}} · no token in the reply`);
  return session;
}}
function perfagentKeep(session) {{
  PERFAGENT_AUTH.token = session.token;
  PERFAGENT_AUTH.refresh = session.refresh;
  PERFAGENT_AUTH.refreshAt = session.refreshAt;
  return PERFAGENT_AUTH.token;
}}{pool}
function perfagentAuthToken() {{
  const now = Date.now();
  if (PERFAGENT_AUTH.token && now < PERFAGENT_AUTH.refreshAt) return PERFAGENT_AUTH.token;
  if (now < PERFAGENT_AUTH.retryAt) return PERFAGENT_AUTH.token;{refresh}
  if (!PERFAGENT_AUTH.started) {{
    PERFAGENT_AUTH.started = true;
    const pooled = PERFAGENT_POOL && PERFAGENT_POOL.length ? PERFAGENT_POOL[perfagentVuIndex() % PERFAGENT_POOL.length] : null;
    if (pooled && pooled.token && now < pooled.refreshAt) return perfagentKeep(pooled);
    // Space first sign-ins to the rate cap on this machine.
    let start = now;
    try {{ start = perfagentExecution.scenario.startTime; }} catch (e) {{ start = now; }}
    const due = start + perfagentVuIndex() * 1000 / PERFAGENT_SIGN_IN_RATE;
    if (due > now) sleep((due - now) / 1000);
  }}
  const session = perfagentSignIn({index});
  if (session.token) return perfagentKeep(session);
  PERFAGENT_AUTH.retryAt = Date.now() + {RETRY_SECONDS * 1000};  // never hammer the identity provider
  return PERFAGENT_AUTH.token;
}}"""


CAPTURE_FILE = "perfagent-sessions.json"
CAPTURE_EXPIRED = "Signed-in browser sessions expired"
CAPTURE_MISSING = "No signed-in browser sessions"


def capture_helper_js(auth: BrowserCaptureAuth) -> str:
    """perfagentAuthToken() for browser sign-in: sessions Chrome signed in before the test,
    read from the run folder. The file is never part of the script, the plan or an export."""
    return f"""// Browser sign-in (F6): accounts were signed in through Chrome before the test started.
let PERFAGENT_CAPTURED = [];
try {{ PERFAGENT_CAPTURED = JSON.parse(open('./{CAPTURE_FILE}')).sessions || []; }} catch (e) {{ PERFAGENT_CAPTURED = []; }}
const PERFAGENT_CAPTURE_LIFETIME_MS = {auth.lifetime_seconds * 1000};
function perfagentVuIndex() {{
  try {{ return Math.max(0, perfagentExecution.vu.idInTest - 1); }} catch (e) {{ return 0; }}
}}
function perfagentAuthToken() {{
  if (!PERFAGENT_CAPTURED.length) {{
    perfagentExecution.test.abort('{CAPTURE_MISSING}: the browser sign-in did not run or signed nobody in.');
  }}
  const session = PERFAGENT_CAPTURED[{"0" if auth.session == "shared" else "perfagentVuIndex() % PERFAGENT_CAPTURED.length"}];
  if (Date.now() > session.at + PERFAGENT_CAPTURE_LIFETIME_MS) {{
    perfagentExecution.test.abort('{CAPTURE_EXPIRED} after {auth.lifetime_seconds // 60} minutes. Shorten the test or raise the session lifetime.');
  }}
  return session.token;
}}"""
