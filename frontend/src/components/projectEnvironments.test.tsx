import { renderToString } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'

// Rendering needs no browser: the controller import only has to load.
vi.mock('../workspace/controller', () => ({ currentProjectId: () => 'p1' }))
vi.mock('../workspace/planStore', () => ({ useReviewState: () => ({ planId: 'plan-a', plan: { environment: 'Staging' } }), editPlan: () => {} }))

const leaked = 'hunter2-should-never-show'
// The API never sends a value; these rows carry one anyway to prove nothing would show it.
const secrets = [
  { id: 's1', name: 'API_KEY', environment_id: 'e1', purpose: 'request', version: 3, updated_at: '2026-12-20T10:00:00Z', value: leaked },
  { id: 's2', name: 'TOKEN', environment_id: 'e1', purpose: 'request', version: 1, updated_at: '2026-12-21T10:00:00Z', ciphertext: leaked },
]
const passwordInputs = (html: string) => [...html.matchAll(/<input[^>]*type="password"[^>]*>/g)].map(match => match[0])

describe('secret values are never filled from the server', () => {
  it('shows "set" for each secret, never the value', async () => {
    const { SecretRows } = await import('./ProjectEnvironments')
    const html = renderToString(<SecretRows projectId="p1" secrets={secrets} canEdit onChanged={() => {}} />)
    expect(html).not.toContain(leaked)
    expect(html.match(/>set</g)).toHaveLength(2)
    expect(html).toContain('API_KEY')
    expect(html).toContain('Replace')
  })

  it('opens the add form with an empty password field', async () => {
    const { SecretForm } = await import('./ProjectEnvironments')
    const closed = renderToString(<SecretForm projectId="p1" environmentId="e1" scope="Staging" onSaved={() => {}} />)
    expect(closed).toContain('Add a secret')
    expect(passwordInputs(closed)).toEqual([])
  })

  it('the client secret picker has no password field and never shows a saved value', async () => {
    const { ClientSecretSource } = await import('./review/ClientSecretSource')
    for (const value of ['${kept:client_secret}', 'legacy-plain-' + leaked, '${secret:CLIENT_SECRET}']) {
      const html = renderToString(<ClientSecretSource value={value} onChange={() => {}} />)
      expect(html).not.toContain(leaked)
      expect(passwordInputs(html)).toEqual([])
    }
    const kept = renderToString(<ClientSecretSource value="${kept:client_secret}" onChange={() => {}} />)
    expect(kept).toContain('Move to secret store')
    const stored = renderToString(<ClientSecretSource value="${secret:CLIENT_SECRET}" onChange={() => {}} />)
    expect(stored).not.toContain('Move to secret store')
  })

  it('read-only rows have no Replace or Delete', async () => {
    const { SecretRows } = await import('./ProjectEnvironments')
    const html = renderToString(<SecretRows projectId="p1" secrets={secrets} canEdit={false} onChanged={() => {}} />)
    expect(html).not.toContain('Replace')
    expect(html).not.toContain('Delete')
  })
})

describe('import banner', () => {
  it('offers to add the browser presets or forget them', async () => {
    const { ImportBanner } = await import('./ProjectEnvironments')
    const html = renderToString(<ImportBanner projectId="p1" presets={{ Staging: { target: 'https://staging.test' }, QA: { target: 'https://qa.test' } }}
      onDone={() => {}} onForget={() => {}} />)
    expect(html).toContain('2 environments')
    expect(html).toContain('Staging, QA')
    expect(html).toContain('Add these to the project')
    expect(html).toContain('Forget browser presets')
  })
})
