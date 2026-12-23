import { expect, it } from 'vitest'
import { analyzePlan, captureChip, checkChip, classifyValue, flattenBody, repeatChip, stepStatus, valueUseChip, type Plan } from './reviewModel'

const plan: Plan = { scenarios: [{ name: 'Order', steps: [
  { name: 'Create', method: 'POST', path: '/orders', body: { account: '${account_id}', id: '${uuid}' }, extract: [{ var: 'order_id', path: 'order.id' }],
    assertions: [{ kind: 'status', value: '201' }] },
  { name: 'Read', method: 'GET', path: '/orders/${order_id}', assertions: [{ kind: 'json_path', path: 'order.status', op: 'exists' }] },
  { name: 'Pay', method: 'POST', path: '/orders/${order_id}/pay', body: { token: '${missing}', ref: '${late}' } },
  { name: 'Late', method: 'GET', path: '/x', extract: [{ var: 'late', path: 'late' }] },
] }] }

it('explains where values come from and where saved values are used', () => {
  const { steps, findings } = analyzePlan(plan, { dataColumns: ['account_id'] })
  const [create, read, pay] = steps[0]
  expect(create.uses.map(valueUseChip)).toEqual(['account_id from the data file', 'Generated unique id'])
  expect(create.captures.map(captureChip)).toEqual(['Saves order_id → used in steps 2 and 3'])
  expect(steps[0][3].captures.map(captureChip)).toEqual(['Saves late · not used yet'])
  expect(read.uses.map(valueUseChip)).toEqual(['Uses order_id from step 1'])
  expect(create.checks).toEqual(['Status is 201'])
  expect(read.checks).toEqual(['order.status exists'])
  expect(pay.uses.map(use => use.kind)).toEqual(['captured', 'unresolved', 'later'])
  expect(findings).toHaveLength(1)
  expect(findings[0]).toMatchObject({ severity: 'error', scenario: 0, step: 2 })
  expect(findings[0].message).toContain('missing in the body field token has no source')
})

it('treats the sign-in helper token as a known value', () => {
  const signedIn: Plan = { auth: { token_url: '/oauth/token', client_id: 'c', client_secret: 's' },
    scenarios: [{ steps: [{ path: '/me', headers: {}, body: { owner: '${token}' } }] }] }
  const { steps, findings } = analyzePlan(signedIn)
  expect(steps[0][0].uses.map(valueUseChip)).toEqual(['Uses token from the sign-in helper'])
  expect(findings).toEqual([])
  expect(analyzePlan({ ...signedIn, auth: null }).findings).toHaveLength(1)
})

it('follows captures through request headers and query parameters', () => {
  const { steps, findings } = analyzePlan({
    scenarios: [{ steps: [
      { headers: { Authorization: 'fixed' }, extract: [{ var: 'token', path: 'access_token' }] },
      { headers: { Authorization: 'Bearer ${token}' }, query_params: { account: '${account_id}' } },
    ] }],
  }, { headers: { Authorization: 'Bearer ${token}' }, dataColumns: ['account_id'] })

  expect(findings).toEqual([])
  expect(steps[0][0].captures[0].usedIn).toEqual([2])
  expect(steps[0][1].uses).toMatchObject([
    { token: 'token', destination: 'header Authorization', fromStep: 1 },
    { token: 'account_id', destination: 'query parameter account', kind: 'dataset' },
  ])
})

it('describes repeated and waiting steps in words', () => {
  expect(repeatChip({ path: '/a' })).toBe('')
  expect(repeatChip({ path: '/a', repeat: 3 })).toBe('Sent 3 times in a row')
  expect(repeatChip({ path: '/a', wait_until: { kind: 'json_path', path: 'status', op: 'eq', value: 'completed', max_attempts: 8 } }))
    .toBe('Asks again until status is completed (up to 8 times)')
  expect(repeatChip({ path: '/a', wait_until: { kind: 'status', value: '200' } })).toBe('Asks again until status is 200 (up to 10 times)')
})

it('labels checks in words', () => {
  expect(checkChip({ kind: 'json_path', path: 'total', op: 'gt', value: '0' })).toBe('total is more than 0')
  expect(checkChip({ kind: 'response_time', value: '800' })).toBe('Response time under 800 ms')
  expect(checkChip({ kind: 'not_contains', value: 'Error' })).toBe('Reply does not contain “Error”')
})

it('derives the step status from the worst finding for that step', () => {
  const findings = [{ severity: 'warning' as const, message: 'a', scenario: 0, step: 1 }, { severity: 'error' as const, message: 'b', scenario: 0, step: 1 },
    { severity: 'info' as const, message: 'c', scenario: 0, step: 0 }]
  expect(stepStatus(findings, 0, 1)).toBe('error')
  expect(stepStatus(findings, 0, 0)).toBe('ok')
  expect(stepStatus([findings[0]], 0, 1)).toBe('warning')
})

it('flattens bodies and classifies value sources', () => {
  expect(flattenBody({ a: { b: [1, 2] }, c: {} }).map(field => field.path)).toEqual([['a', 'b', 0], ['a', 'b', 1], ['c']])
  expect(classifyValue('${randomInt(1,5)}', new Set(), [])).toMatchObject({ source: 'generated', base: 'randomInt', args: '1,5' })
  expect(classifyValue('${col}', new Set(), ['col']).source).toBe('file')
  expect(classifyValue('id-${uuid}', new Set(), []).source).toBe('mixed')
  expect(classifyValue('${secret:API_KEY}', new Set(), [])).toEqual({ source: 'secret', token: 'API_KEY' })
})

it('treats store secrets and .env values as filled at run time, not missing (F8)', () => {
  const plan = { scenarios: [{ name: 'Buy', steps: [{ method: 'POST', path: '/pay', headers: { 'X-Api-Key': '${secret:API_KEY}' },
    body: { card: '${env:PERF_FILL_CARD}' } }] }] } as unknown as Plan
  const { steps, findings } = analyzePlan(plan)
  expect(findings.filter(finding => finding.code === 'unresolved_value')).toEqual([])
  expect(steps[0][0].uses.map(valueUseChip)).toEqual(['API_KEY from the secret store', 'PERF_FILL_CARD from .env'])
})

it('reports coverage and keeps links attached when a request is renamed', async () => {
    const { criterionStatus, renameStepReferences } = await import('./reviewModel')
    const catalog = [{ ref: 'check:Checkout:orderId exists', kind: 'check' as const, label: 'Checkout · orderId exists' }]
    const plan = {
      scenarios: [{ name: 'Shop', steps: [{ name: 'Checkout' }] }],
      thresholds: [{ metric: 'p95_ms', op: '<', value: 800, step: 'Checkout' }],
      success_criteria: [
        { text: 'Checkout returns an order ID', links: ['check:Checkout:orderId exists', 'threshold:p95_ms:step:Checkout'] },
        { text: 'Customers are happy', links: [] },
      ],
    }
    expect(criterionStatus(plan.success_criteria[1], catalog)).toBe('uncovered')
    expect(criterionStatus({ text: 'x', links: ['check:Checkout:orderId exists'] }, catalog)).toBe('covered')
    expect(criterionStatus({ text: 'x', links: ['check:Gone:status eq 200'] }, catalog)).toBe('broken')
    renameStepReferences(plan, 'Checkout', 'Place order')
    expect(plan.success_criteria[0].links).toEqual(['check:Place order:orderId exists', 'threshold:p95_ms:step:Place order'])
    expect(plan.thresholds[0].step).toBe('Place order')
  })

it('does not block a login step on the shared Authorization header that uses its own token', () => {
  const { findings } = analyzePlan({ scenarios: [{ name: 'Shop', steps: [
    { name: 'Log in', method: 'POST', path: '/auth/login', extract: [{ var: 'token', path: 'token' }] },
    { name: 'Products', method: 'GET', path: '/products' },
  ] }] }, { headers: { Authorization: 'Bearer ${token}' } })
  expect(findings).toHaveLength(0)
  const before = analyzePlan({ scenarios: [{ name: 'Shop', steps: [
    { name: 'Home', method: 'GET', path: '/home' },
    { name: 'Log in', method: 'POST', path: '/auth/login', extract: [{ var: 'token', path: 'token' }] },
  ] }] }, { headers: { Authorization: 'Bearer ${token}' } })
  expect(before.findings).toHaveLength(1)
  expect(before.findings[0]).toMatchObject({ severity: 'warning', code: 'header_before_capture', step: 0 })
  expect(before.findings[0].message).toContain('normal for a login request')
  const other = analyzePlan({ scenarios: [{ name: 'A', steps: [{ path: '/a' }] }, { name: 'B', steps: [{ path: '/login', extract: [{ var: 'token', path: 't' }] }] }] },
    { headers: { Authorization: 'Bearer ${token}' } })
  expect(other.findings.some(f => f.severity === 'error' && f.scenario === 0)).toBe(true)
})
