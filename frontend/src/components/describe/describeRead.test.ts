import { describe, expect, it } from 'vitest'
import { confirmedSteps, missingColumns, newTestDraftKey, siteKindFor, stepFromRead, withValueTokens } from './describeRead'
import { bodyWithSources, withSuggested, type DataFile } from './requestSources'

const account: DataFile = { data_file_id: 'd1', filename: 'test-account.csv', fields: ['email', 'password'], row_count: 1, sample_rows: [], mode: 'random' }

describe('Describe read', () => {
  it('keeps the suggested request, its headers, its reason and its reply evidence', () => {
    const step = stepFromRead({ method: 'POST', path: '/orders', body: { cart_id: '${cart_id}' }, headers: { 'Idempotency-Key': '${uuid}' },
      why: 'Your notes mention order.', response_fields: ['id', 'status'], expected_statuses: [201] })
    expect(step.method).toBe('POST')
    expect(JSON.parse(step.body)).toEqual({ cart_id: '${cart_id}' })
    expect(step.headers).toEqual([['Idempotency-Key', '${uuid}']])
    expect(step.reason).toBe('Your notes mention order.')
    expect(step.evidence?.response_fields).toEqual(['id', 'status'])
  })

  it('shows a request without a body as empty, not example JSON', () => {
    expect(stepFromRead({ method: 'GET', path: '/products', body: null, headers: {}, why: '' }).body).toBe('')
  })

  it('turns path parameters of a left-out request into saved values', () => {
    expect(withValueTokens('/carts/{cart_id}/items')).toBe('/carts/${cart_id}/items')
    expect(withValueTokens('/carts/${cart_id}')).toBe('/carts/${cart_id}')
  })

  it('asks for a test account until a file with those columns is attached', () => {
    const needs = [{ kind: 'account' as const, columns: ['email', 'password'] }]
    expect(missingColumns(needs, null)).toEqual(['email', 'password'])
    expect(missingColumns(needs, { ...account, fields: ['Email'] })).toEqual(['password'])
    expect(missingColumns(needs, account)).toEqual([])
  })

  it('sends sign-in fields from the account file', () => {
    const login = stepFromRead({ method: 'POST', path: '/auth/login', body: { email: '${email}', password: '${password}' }, headers: {}, why: '' })
    expect(bodyWithSources(withSuggested(login, [], account))).toEqual({ email: '${email}', password: '${password}' })
  })

  it('keeps one unfinished new test per project', () => {
    expect(newTestDraftKey('p1')).toBe('perfagent:quick:new:p1')
    expect(newTestDraftKey('')).toBe('')
  })
})

describe('Suggested test name', () => {
  it('names the journey, not its sign-in', async () => {
    const { suggestTestName } = await import('./describeRead')
    const steps = ['/auth/login', '/products', '/carts', '/carts/${cart_id}/items', '/orders']
      .map(path => stepFromRead({ method: 'POST', path, body: null, headers: {}, why: '' }))
    expect(suggestTestName('Planned peak', steps)).toBe('Planned peak products to orders')
    expect(suggestTestName('Smoke', steps.slice(1, 2))).toBe('Smoke products')
  })
})

describe('trying the journey on the site', () => {
  const steps = ['/auth/login', '/products', '/carts/${cart_id}/items', '/orders']
    .map(path => stepFromRead({ method: path === '/products' ? 'GET' : 'POST', path, body: null, headers: {}, why: '' }))

  it('confirms only the steps that worked, ignoring query strings', () => {
    const got = confirmedSteps(steps, [
      { method: 'POST', path: '/auth/login', status: 200 },
      { method: 'GET', path: '/products?page=1', status: 200 },
      { method: 'POST', path: '/orders', status: 409 },
      { method: 'POST', path: '/carts/${cart_id}/items', status: null },
    ])
    expect([...got]).toEqual([0, 1])
  })

  it('reads the kind of site from the project environment', () => {
    expect(siteKindFor('Production')).toBe('production')
    expect(siteKindFor('live')).toBe('production')
    expect(siteKindFor('UAT')).toBe('staging')
    expect(siteKindFor('pre-prod')).toBe('staging')
    expect(siteKindFor('')).toBe('test')
  })
})
