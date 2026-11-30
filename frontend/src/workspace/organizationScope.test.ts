import { expect, it } from 'vitest'
import { ORG_HEADER, isOwnApi, withOrganization } from './organizationScope'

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
