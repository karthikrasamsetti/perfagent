import { describe, expect, it } from 'vitest'
import { setStepKind, type PlanStep } from './reviewModel'

describe('switching a step between HTTP and WebSocket', () => {
  it('keeps only the path, headers and tags for a WebSocket session', () => {
    const step: PlanStep = {
      name: 'Prices', method: 'POST', path: '/ws/prices', headers: { 'X-Team': 'a' }, tags: ['live'],
      body: { a: 1 }, assertions: [{ kind: 'status', op: 'eq', path: '', value: '200' }], extract: [{ var: 'id', source: 'json', path: 'id' }],
      repeat: 3, run_once: true, body_format: 'json',
    }
    setStepKind(step, 'websocket')
    expect(step).toEqual({
      name: 'Prices', method: 'GET', path: '/ws/prices', headers: { 'X-Team': 'a' }, tags: ['live'], kind: 'websocket', ws: { messages: [] },
    })
    setStepKind(step, 'http')
    expect(step).toEqual({ name: 'Prices', method: 'GET', path: '/ws/prices', headers: { 'X-Team': 'a' }, tags: ['live'] })
  })
})
