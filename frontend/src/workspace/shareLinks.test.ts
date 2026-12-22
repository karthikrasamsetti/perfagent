import { describe, expect, it } from 'vitest'
import { expiryLabel, fullLink, linkOpens, linkStatus, linkSummary, sharePath, type ShareLink } from './shareLinks'

const link: ShareLink = {
  id: 'l1', kind: 'run', run_id: 'r1', environment: null, client_name: 'Shop Ltd', created_by: 'founder',
  created_at: '2026-12-01T10:00:00Z', expires_at: '2026-12-31T10:00:00Z', revoked_at: null, state: 'active',
  view_count: 0, last_opened_at: null,
}

describe('client share links (F7)', () => {
  it('builds paths and the full link', () => {
    expect(sharePath('p 1')).toBe('/api/projects/p%201/share-links')
    expect(sharePath('p', 'l/1')).toBe('/api/projects/p/share-links/l%2F1')
    expect(fullLink('/share/abc', 'https://perf.example.com/')).toBe('https://perf.example.com/share/abc')
  })

  it('describes a link in plain words', () => {
    expect(linkSummary(link)).toBe('Client report for Shop Ltd')
    expect(linkSummary({ ...link, kind: 'releases', environment: 'staging', client_name: '' })).toBe('Release comparison, staging')
    expect(linkStatus(link)).toMatch(/^Open until /)
    expect(linkStatus({ ...link, state: 'revoked', revoked_at: '2026-12-02T10:00:00Z' })).toMatch(/^Revoked /)
    expect(linkStatus({ ...link, state: 'expired' })).toMatch(/^Expired /)
    expect(linkOpens(link)).toBe('Not opened yet')
    expect(linkOpens({ ...link, view_count: 1 })).toBe('Opened once')
    expect(linkOpens({ ...link, view_count: 3, last_opened_at: '2026-12-03T10:00:00Z' })).toMatch(/^Opened 3 times, last /)
    expect(expiryLabel(1)).toBe('1 day')
    expect(expiryLabel(30)).toBe('30 days')
  })
})
