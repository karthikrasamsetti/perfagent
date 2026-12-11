/* Which organization the workspace acts in (hosted workspaces, phase O2).

   The server decides access; this module only remembers the person's choice and sends it as
   X-PerfAgent-Org on same-origin /api/ requests, so every screen (including the imperative
   controller's own fetch calls) acts in the same organization. Local mode sends nothing. */

export const ORG_HEADER = 'X-PerfAgent-Org'
const ORG_KEY = 'perfagent.organization'
const INVITE_KEY = 'perfagent.pendingInvitation'

function read(storage: Storage | undefined, key: string): string | null {
  try { return storage?.getItem(key) ?? null } catch { return null }
}
function write(storage: Storage | undefined, key: string, value: string | null) {
  try { if (value == null) storage?.removeItem(key); else storage?.setItem(key, value) } catch { /* choice is a convenience */ }
}

export const chosenOrganization = () => read(globalThis.localStorage, ORG_KEY)
export const chooseOrganization = (id: string | null) => write(globalThis.localStorage, ORG_KEY, id)

/** Keep an invitation token from an invitation link until the person is signed in.
 *  Links carry it after '#', which browsers never send to servers or proxies; links
 *  made before that carry it in the query string. */
export function rememberInvitation(search: string, hash = '') {
  const token = new URLSearchParams(hash.replace(/^#/, '')).get('invitation')
    ?? new URLSearchParams(search).get('invitation')
  if (token && /^[A-Za-z0-9_-]{20,200}$/.test(token)) write(globalThis.sessionStorage, INVITE_KEY, token)
}
export function takeInvitation(): string | null {
  const token = read(globalThis.sessionStorage, INVITE_KEY)
  write(globalThis.sessionStorage, INVITE_KEY, null)
  return token
}

/** True for requests to this app's own API, the only ones that carry the organization. */
export function isOwnApi(input: RequestInfo | URL, origin: string): boolean {
  const url = new URL(input instanceof Request ? input.url : String(input), origin)
  return url.origin === origin && url.pathname.startsWith('/api/')
}

export const NOT_A_MEMBER = 'Organization not found.'

/** Wrap fetch so own-API requests carry the chosen organization. Returns the wrapped fetch.

    The choice is remembered per browser. When it no longer applies (another person signed in
    on this browser, or they left that organization) the server answers 404 "Organization not
    found."; the choice is then forgotten and the request is repeated without it, so the person
    lands in their own default organization instead of a page of errors. */
export function withOrganization(base: typeof fetch, origin: string, organization: () => string | null,
  forget: () => void = () => {}): typeof fetch {
  return async (input, init) => {
    const org = organization()
    if (!org || !isOwnApi(input, origin)) return base(input, init)
    const headers = new Headers(init?.headers ?? (input instanceof Request ? input.headers : undefined))
    headers.set(ORG_HEADER, org)
    const response = await base(input, { ...init, headers })
    if (response.status !== 404) return response
    const detail = await response.clone().json().then(body => body?.detail).catch(() => null)
    if (detail !== NOT_A_MEMBER) return response
    forget()
    return base(input, init)
  }
}

export function installOrganizationScope() {
  window.fetch = withOrganization(window.fetch.bind(window), window.location.origin, chosenOrganization,
    () => chooseOrganization(null))
}
