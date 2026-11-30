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

/** Keep an invitation token from an invitation link until the person is signed in. */
export function rememberInvitation(search: string) {
  const token = new URLSearchParams(search).get('invitation')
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

/** Wrap fetch so own-API requests carry the chosen organization. Returns the wrapped fetch. */
export function withOrganization(base: typeof fetch, origin: string, organization: () => string | null): typeof fetch {
  return (input, init) => {
    const org = organization()
    if (!org || !isOwnApi(input, origin)) return base(input, init)
    const headers = new Headers(init?.headers ?? (input instanceof Request ? input.headers : undefined))
    headers.set(ORG_HEADER, org)
    return base(input, { ...init, headers })
  }
}

export function installOrganizationScope() {
  window.fetch = withOrganization(window.fetch.bind(window), window.location.origin, chosenOrganization)
}
