import { describe, expect, it } from 'vitest'
import { checkLabel, dottedPath, sameCheck, suggestionsFrom, toAssertion } from './tryModel'

describe('Try one request checks', () => {
  it('turns each check into the plan form', () => {
    expect(toAssertion({ kind: 'status', value: '201' })).toEqual({ kind: 'status', op: 'eq', value: '201' })
    expect(toAssertion({ kind: 'json_path', path: 'id', op: 'exists' })).toEqual({ kind: 'json_path', op: 'exists', path: 'id' })
    expect(toAssertion({ kind: 'json_path', path: 'total', op: 'gt', value: '0' })).toEqual({ kind: 'json_path', op: 'gt', path: 'total', value: '0' })
    expect(toAssertion({ kind: 'not_contains', value: 'error' })).toEqual({ kind: 'not_contains', op: 'contains', value: 'error' })
  })

  it('says each check in words', () => {
    expect(checkLabel({ kind: 'status', value: '200' })).toBe('HTTP status is 200')
    expect(checkLabel({ kind: 'json_path', path: 'items.0.id', op: 'exists' })).toBe('items.0.id is in the reply')
    expect(checkLabel({ kind: 'json_path', path: 'total', op: 'gt', value: '0' })).toBe('total is more than 0')
    expect(checkLabel({ kind: 'body_contains', value: 'Lamp' })).toBe('Reply contains “Lamp”')
  })

  it('keeps only AI suggestions the test can run, without duplicates', () => {
    const have = [{ kind: 'status' as const, value: '200' }]
    const out = suggestionsFrom([
      { kind: 'status', value: '200', reason: 'already there' },
      { kind: 'json_path', op: 'exists', path: 'items.0.id', reason: 'each item has an id' },
      { kind: 'json_path', op: 'gt', path: 'total', value: '0', reason: 'a positive total' },
      { kind: 'json_path', op: 'gt', path: 'name', value: 'abc' },
      { kind: 'json_path', op: 'exists', path: 'items.0.id' },
      { kind: 'response_time', value: '500' },
      { kind: 'not_contains', value: 'Internal Server Error', reason: 'error page' },
      { kind: 'json_path', op: 'exists', path: 'bad path!' },
    ], have)
    expect(out.map(item => checkLabel(item.check))).toEqual([
      'items.0.id is in the reply', 'total is more than 0', 'Reply never contains “Internal Server Error”'])
    expect(out[0].reason).toBe('each item has an id')
    expect(sameCheck({ kind: 'json_path', path: 'a', op: 'exists' }, { kind: 'json_path', path: 'a', op: 'exists' })).toBe(true)
  })
  it('reads bracket paths from the AI as the dotted form checks use', () => {
    expect(dottedPath('items[0].id')).toBe('items.0.id')
    expect(dottedPath('$.data["user"].id')).toBe('data.user.id')
    const got = suggestionsFrom([{ kind: 'json_path', op: 'gt', path: 'items[0].price', value: '0', reason: 'positive' }])
    expect(got.map(s => s.check)).toEqual([{ kind: 'json_path', path: 'items.0.price', op: 'gt', value: '0' }])
  })
})
