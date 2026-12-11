import { expect, it } from 'vitest'
import { ORG_HEADER, isOwnApi, rememberInvitation, takeInvitation, withOrganization } from './organizationScope'

const origin = 'https://perf.example.com'

function recorder() {
  const calls: { url: string; org: string | null }[] = []
  const base = (async (input: RequestInfo | URL, init?: RequestInit) => {
    calls.push({ url: String(input instanceof Request ? input.url : input), org: new Headers(init?.headers).get(ORG_HEADER) })
    return new Response('{}')
  }) as typeof fetch
  return { calls, base }
}

it('recognises only this app’s own API', () => {
  expect(isOwnApi('/api/projects', origin)).toBe(true)
  expect(isOwnApi('https://perf.example.com/api/me', origin)).toBe(true)
  expect(isOwnApi('/assets/app.js', origin)).toBe(false)
  expect(isOwnApi('https://evil.example.com/api/projects', origin)).toBe(false)
})

it('adds the chosen organization to own-API requests only', async () => {
  const { calls, base } = recorder()
  const scoped = withOrganization(base, origin, () => 'acme')
  await scoped('/api/projects', { headers: { 'Content-Type': 'application/json' } })
  await scoped('https://other.example.com/api/projects')
  await scoped('/demo')
  expect(calls.map(c => c.org)).toEqual(['acme', null, null])
})

it('sends nothing when no organization is chosen (local mode)', async () => {
  const { calls, base } = recorder()
  await withOrganization(base, origin, () => null)('/api/projects')
  expect(calls[0].org).toBeNull()
})

it('forgets an organization you no longer belong to and repeats the request without it', async () => {
  const seen: (string | null)[] = []
  let chosen: string | null = 'acme'
  const base = (async (_input: RequestInfo | URL, init?: RequestInit) => {
    const org = new Headers(init?.headers).get(ORG_HEADER)
    seen.push(org)
    return org ? new Response(JSON.stringify({ detail: 'Organization not found.' }), { status: 404 })
      : new Response('{"ok":true}')
  }) as typeof fetch
  const response = await withOrganization(base, origin, () => chosen, () => { chosen = null })('/api/me')
  expect(await response.json()).toEqual({ ok: true })
  expect(seen).toEqual(['acme', null])
  expect(chosen).toBeNull()
})

it('leaves other 404 answers alone', async () => {
  const base = (async () => new Response(JSON.stringify({ detail: 'plan not found' }), { status: 404 })) as typeof fetch
  let forgotten = false
  const response = await withOrganization(base, origin, () => 'acme', () => { forgotten = true })('/api/plans/x')
  expect(response.status).toBe(404)
  expect(forgotten).toBe(false)
})

it('keeps an invitation token from the link fragment, or from older query-string links', () => {
  const store = new Map<string, string>()
  const fake = {
    getItem: (k: string) => store.get(k) ?? null,
    setItem: (k: string, v: string) => { store.set(k, v) },
    removeItem: (k: string) => { store.delete(k) },
  }
  const saved = Object.getOwnPropertyDescriptor(globalThis, 'sessionStorage')
  Object.defineProperty(globalThis, 'sessionStorage', { value: fake, configurable: true })
  try {
    const token = 'a'.repeat(40)
    rememberInvitation('', '#invitation=' + token)
    expect(takeInvitation()).toBe(token)
    rememberInvitation('?invitation=' + 'b'.repeat(40), '')
    expect(takeInvitation()).toBe('b'.repeat(40))
    rememberInvitation('', '#invitation=bad token')
    expect(takeInvitation()).toBe(null)
  } finally {
    if (saved) Object.defineProperty(globalThis, 'sessionStorage', saved)
    else delete (globalThis as { sessionStorage?: unknown }).sessionStorage
  }
})
