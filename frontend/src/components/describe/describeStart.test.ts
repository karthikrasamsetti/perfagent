import { expect, it } from 'vitest'
import { machineHint, purposeFromWords } from './describeRules'
import { bodyWithSources, suggestSource, withSuggested, type Step } from './requestSources'

it('picks the test purpose from plain words', () => {
  expect(purposeFromWords('Our sale starts Friday')).toBe('peak')
  expect(purposeFromWords('does the gateway return 429 at the limit')).toBe('rate_limit')
  expect(purposeFromWords('flash sale burst at 9am')).toBe('spike')
  expect(purposeFromWords('run it overnight to find a leak')).toBe('endurance')
  expect(purposeFromWords('how much load before it breaks')).toBe('breaking_point')
  expect(purposeFromWords('check the products page')).toBeNull()
})

it('sizes the machine roughly and says when it is too much', () => {
  expect(machineHint(50, 10, 4)).toMatch(/needs about 60 virtual users.*can usually run that/)
  expect(machineHint(null, 5000, 2)).toMatch(/more than this machine/)
})

it('suggests sources with a reason and writes them as plan tokens', () => {
  const [email, reason] = suggestSource('email', 'a@b.test', 'POST', [], null)
  expect(email).toEqual({ kind: 'gen', gen: 'randomEmail' })
  expect(reason).toMatch(/reject a repeated email/)
  expect(suggestSource('product_id', 5, 'POST', ['/products'], null)[0]).toEqual({ kind: 'resp', name: 'product_id' })
  const data = { data_file_id: 'd', filename: 'u.csv', fields: ['password'], row_count: 2, sample_rows: [], mode: 'random' }
  expect(suggestSource('password', 'x', 'POST', [], data)[0]).toEqual({ kind: 'data', column: 'password' })
  const step: Step = { method: 'POST', path: '/orders', body: '{"email":"a@b.test","n":{"quantity":1},"note":"hi"}', sources: {}, checks: [], headers: [], why: {} }
  expect(bodyWithSources(withSuggested(step, [], null))).toEqual({ email: '${randomEmail}', n: { quantity: '${randomInt(1,3)}' }, note: 'hi' })
})

it('reads pass rules from plain requirement lines', async () => {
  const { thresholdsFrom } = await import('./describeRules')
  expect(thresholdsFrom('p95 under 800 ms\nError rate below 1%')).toEqual([
    { metric: 'p95_ms', op: '<', value: 800 }, { metric: 'error_rate', op: '<', value: 0.01 }])
  expect(thresholdsFrom('No errors\np99 below 2 s')).toEqual([{ metric: 'error_rate', op: '<=', value: 0 }, { metric: 'p99_ms', op: '<', value: 2000 }])
  expect(thresholdsFrom('Checkout returns an order ID')).toEqual([])
})

it('keeps sign-in accounts instead of generating random ones', () => {
  expect(suggestSource('email', 'a@b.test', 'POST', [], null, '/auth/login')[0]).toEqual({ kind: 'keep' })
  expect(suggestSource('email', 'a@b.test', 'POST', [], null, '/auth/signup')[0]).toEqual({ kind: 'gen', gen: 'randomEmail' })
})

it('reads requests, users, duration and limits from notes without AI', async () => {
  const { readNotes } = await import('./describeRules')
  const notes = readNotes('On http://127.0.0.1:8096: GET /health, then GET /products. 2 users for 20 seconds. p95 under 300 ms and errors below 1%.')
  expect(notes.steps).toEqual([['GET', '/health'], ['GET', '/products']])
  expect(notes.users).toBe(2)
  expect(notes.seconds).toBe(20)
  expect(notes.must).toEqual(['p95 under 300 ms and errors below 1%'])
  expect(readNotes('run it for 5 minutes').seconds).toBe(300)
  const sale = readNotes('customers place orders. we expect about 50 people at the same time during a sale, pages should load under 1 second')
  expect(sale.seconds).toBe(0)
  expect(sale.users).toBe(50)
  expect(readNotes('responses within 2 s; hold the load for 10 minutes').seconds).toBe(600)
})

// The tester's own plan, pasted into Quick start as it was written (2026-12-23).
const CATALOGUE_BROWSE = `Target: http://localhost:8010

Scenario: Catalogue Browse — anonymous shoppers browsing the product catalogue.

Flow per virtual user:
1. GET /products?page={1-10}&size=20   (list products, paginated)
2. GET /products/{product_id}           (open one product, product_id 1-50)

Load profile (total 60s, 10 VUs):
- Ramp-up:     0 -> 10 VUs over 20s
- Steady state: hold 10 VUs for 20s
- Ramp-down:   10 -> 0 VUs over 20s

Notes:
- No authentication needed.
- Randomise page (1-10) and product_id (1-50) across users.
- Add 1-3s think time between the two steps.

Goal: planned peak — sustain 10 concurrent browsers with low latency and 0% errors.`

it('reads a written test plan: requests in order, random ranges, users, ramp stages, think time and zero errors', async () => {
  const { readNotes, stagesText, thinkText } = await import('./describeRules')
  const notes = readNotes(CATALOGUE_BROWSE)
  expect(notes.steps).toEqual([['GET', '/products?page=${randomInt(1,10)}&size=20'], ['GET', '/products/${randomInt(1,50)}']])
  expect(notes.values).toEqual(['page: a random number from 1 to 10, as your notes say', 'product_id: a random number from 1 to 50, as your notes say'])
  expect(notes.users).toBe(10)
  expect(notes.stages).toEqual([[20, 10], [20, 10], [20, 0]])
  expect(notes.seconds).toBe(60)
  expect(notes.think).toEqual([1, 3])
  expect(notes.must).toEqual(['No errors'])
  expect(stagesText(notes.stages!)).toBe('ramp up to 10 users over 20 s, hold 10 users for 20 s, ramp down over 20 s')
  expect(thinkText(notes.think!)).toBe('a 1–3 s pause')
})

it('keeps a named value for an earlier reply when the notes give no range, and reads full addresses', async () => {
  const { readNotes } = await import('./describeRules')
  const notes = readNotes('1. POST https://shop.test/carts\n2. GET https://shop.test/carts/{cart_id}. 5 users for 2 minutes, think time of 2 s.')
  expect(notes.steps).toEqual([['POST', '/carts'], ['GET', '/carts/${cart_id}']])
  expect(notes.site).toBe('https://shop.test')
  expect(notes.values).toEqual([])
  expect(notes.stages).toBeNull()
  expect(notes.seconds).toBe(120)
  expect(notes.think).toEqual([2, 2])
})
