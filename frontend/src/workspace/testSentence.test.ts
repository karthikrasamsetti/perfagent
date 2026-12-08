import { describe, expect, it } from 'vitest'
import { duration, journeyWords, sentenceText, testSentence } from './testSentence'

const sale = [['POST', '/auth/login'], ['GET', '/products'], ['POST', '/carts'], ['POST', '/carts/${cart_id}/items'], ['POST', '/orders']]
  .map(([method, path]) => ({ method, path }))

describe('the test sentence', () => {
  it('reads a rate test as one plain sentence', () => {
    const parts = testSentence({ kind: 'rate', rate: 50, users: 50, seconds: 300, steps: sale, target: 'http://127.0.0.1:8010',
      rules: [{ metric: 'p95_ms', op: '<', value: 1000 }, { metric: 'error_rate', op: '<', value: 0.01 }] })
    expect(sentenceText(parts)).toBe('Send 50 requests/s through 5 requests (sign in → products → carts → orders) on 127.0.0.1:8010 for 5 min. Passes if p95 < 1000 ms and errors < 1%.')
    expect(parts.filter(p => p.value).map(p => p.part)).toEqual(['traffic', 'requests', 'target', 'traffic', 'must', 'must'])
  })

  it('reads users, one request and no rules plainly', () => {
    expect(sentenceText(testSentence({ kind: 'preset', users: 1, seconds: 10, steps: [{ method: 'GET', path: '/' }], target: 'https://shop.test', rules: [] })))
      .toBe('Run 1 virtual user through 1 request on shop.test for 10 s. No pass rules yet.')
    expect(sentenceText(testSentence({ kind: 'arrival-steps', peakStartsPerSecond: 30, users: 60, seconds: 600, steps: [], target: '', rules: [{ metric: 'error_rate', op: '<=', value: 0 }] })))
      .toBe('Start journeys in steps up to 30 per second through no requests yet. Passes if no errors.')
  })

  it('names the journey without ids or repeats, and shortens long ones', () => {
    expect(journeyWords([{ method: 'GET', path: '/products' }, { method: 'GET', path: '/products/${product_id}' }, { method: 'GET', path: '/{x}' }])).toBe('products → home page')
    expect(journeyWords(['/a', '/b', '/c', '/d', '/e', '/f'].map(path => ({ method: 'GET', path })))).toBe('a → b → c → d → … → f')
  })

  it('writes durations people read', () => {
    expect([duration(45), duration(120), duration(90 * 60), duration(3 * 3600)]).toEqual(['45 s', '2 min', '90 min', '3 h'])
  })
})
