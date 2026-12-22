import { renderToString } from 'react-dom/server'
import { expect, it, vi } from 'vitest'

// ExplorePanel's controller import only needs these at load time; nothing here is rendered in a browser.
vi.mock('../../workspace/controller', () => ({ describeRequests: () => ({ target: '', endpoints: [] }), planFromExploration: async () => '' }))

it('keeps each Try panel’s site choice to itself (QA B-5)', async () => {
  const { ExplorePanel } = await import('./ExplorePanel')
  // Quick start and the Manual form each mount a panel; one radio group name made the
  // browser move the checked dot to the hidden copy.
  const html = renderToString(<><ExplorePanel siteKind="test" /><ExplorePanel bare siteKind="staging" /></>)
  const names = [...html.matchAll(/type="radio" name="([^"]+)"/g)].map(m => m[1])
  expect(names).toHaveLength(6)
  expect(new Set(names).size).toBe(2)
})
