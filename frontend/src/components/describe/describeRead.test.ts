import { describe, expect, it } from 'vitest'
import { confirmedSteps, foundFromRead, missingColumns, newTestDraftKey, readsOnServer, siteKindFor, stateFromPlan, stepFromRead, withValueTokens, type ReadResult } from './describeRead'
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

describe('reopening a saved test on Quick start', () => {
  const plan = {
    test_name: 'Planned peak products to orders', target_base_url: 'http://shop.test', goal: 'Sale traffic', test_intent: 'peak',
    scenarios: [
      { steps: [{ method: 'POST', path: '/auth/login', body: { email: '${email}', password: '${password}' } },
        { method: 'GET', path: '/products', query_params: { page: '1' }, headers: { Authorization: 'Bearer ${token}' } }] },
      { steps: [{ method: 'POST', path: '/auth/login', body: { email: '${email}', password: '${password}' } },
        { method: 'POST', path: '/orders', body: { cart_id: '${cart_id}' }, headers: { 'Idempotency-Key': '${uuid}' } }] }],
    load_profile: { stages: [{ duration_seconds: 60, target_users: 20 }, { duration_seconds: 240, target_users: 50 }], target_request_rate: 80 },
    thresholds: [{ metric: 'p95_ms', op: '<', value: 900 }, { metric: 'error_rate', op: '<', value: 0.01 }],
    data_file: { data_file_id: 'd1', filename: 'test-account.csv', fields: ['email', 'password'], row_count: 1, row_mode: 'random' },
  }

  it('keeps the journey in order once, without sign-in headers, and the traffic and limits', () => {
    const q = stateFromPlan(plan)!
    const steps = q.steps as ReturnType<typeof stepFromRead>[]
    expect(steps.map(s => s.method + ' ' + s.path)).toEqual(['POST /auth/login', 'GET /products?page=1', 'POST /orders'])
    expect(steps[1].headers).toEqual([])
    expect(steps[2].headers).toEqual([['Idempotency-Key', '${uuid}']])
    expect(JSON.parse(steps[0].body)).toEqual({ email: '${email}', password: '${password}' })
    expect([q.purpose, q.rate, q.users, q.seconds]).toEqual(['peak', 80, 50, 300])
    expect(q.must).toBe('p95 under 900 ms\nError rate below 1%')
    expect((q.data as { fields: string[] }).fields).toEqual(['email', 'password'])
  })

  it('prefers the written success criteria over rebuilt limits', () => {
    expect(stateFromPlan({ ...plan, success_criteria: [{ text: 'Sustains 80 req/s' }, 'p95 under 900 ms'] })!.must).toBe('Sustains 80 req/s\np95 under 900 ms')
  })

  it('leaves tests Quick start cannot show to the Manual form', () => {
    expect(stateFromPlan({ ...plan, test_intent: null })).toBeNull()
    expect(stateFromPlan({ ...plan, scenarios: [{ steps: [{ method: 'POST', path: '/upload', body_format: 'multipart' }] }] })).toBeNull()
    expect(stateFromPlan({ ...plan, scenarios: [{ steps: [{ method: 'POST', path: '/graphql', graphql_query: '{ a }' }] }] })).toBeNull()
  })
})

describe('what the server reads (QA B-1, B-7, B-8, B-14)', () => {
  it('reads a pasted cURL on the server, so a credential is left out and a sign-in body becomes account values', () => {
    expect(readsOnServer('p1', "curl 'http://shop.test/search' -H 'Authorization: Bearer x'", false)).toBe(true)
    expect(readsOnServer('p1', 'people browse products', false)).toBe(true)
    expect(readsOnServer('p1', 'http://shop.test/products', false)).toBe(false)
    expect(readsOnServer('', "curl 'http://shop.test/search'", false)).toBe(false)
  })
  const base: ReadResult = { target: 'http://shop.test', source: { kind: 'openapi', filename: 'openapi.json', operations: 18 },
    steps: [{ method: 'GET', path: '/products', body: null, headers: {}, why: '' }], left_out: [], needs: [], question: '', chosen_by: 'start' }
  it('says an API description on its own starts with lists, and how to choose others', () => {
    const notes = foundFromRead(base, 'openapi.json', false)
    expect(notes.map(n => n.text)).toContain('Read openapi.json: 18 operations')
    expect(notes.some(n => /Started with 1 list.*Say what users do/.test(n.text))).toBe(true)
  })
  it('names what a recorded file or cURL left out', () => {
    const notes = foundFromRead({ ...base, source: { kind: 'curl', filename: 'request.curl', operations: 1 }, chosen_by: 'file',
      notices: ['Left out the recorded Authorization header: recorded sign-in values expire.'] }, '', true)
    expect(notes[0].text).toBe('Read the cURL commands: 1 request')
    expect(notes.some(n => !n.ok && n.text.includes('Authorization'))).toBe(true)
  })
})

describe('a recorded request keeps its query (QA B-1, B-2)', () => {
  it('puts the query back on the path, where Quick start keeps it', () => {
    const step = stepFromRead({ method: 'GET', path: '/search', body: null, headers: { Accept: 'application/json' }, why: '',
      query_params: { q: 'mug', sort: 'price asc' } })
    expect(step.path).toBe('/search?q=mug&sort=price+asc')
    expect(step.headers).toEqual([['Accept', 'application/json']])
  })
  it('leaves a path that already has a query alone', () => {
    expect(stepFromRead({ method: 'GET', path: '/products?page=1', body: null, headers: {}, why: '', query_params: { page: '1' } }).path)
      .toBe('/products?page=1')
  })
})
