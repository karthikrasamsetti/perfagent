import { describe, expect, it } from 'vitest'
import { grpcService, parseMessageList, parseObject, protoSummary, setGrpcStreaming, setStepKind, type GrpcSettings, type PlanStep } from './reviewModel'

describe('switching a step to gRPC', () => {
  it('keeps the name and tags, drops HTTP-only fields and headers, and suggests a method path', () => {
    const step: PlanStep = {
      name: 'Price', method: 'POST', path: '/prices', headers: { 'X-Team': 'a' }, tags: ['live'],
      body: { a: 1 }, assertions: [{ kind: 'status', op: 'eq', path: '', value: '200' }], repeat: 2,
    }
    setStepKind(step, 'grpc')
    expect(step).toEqual({ name: 'Price', method: 'GET', path: '/package.Service/Method', tags: ['live'], kind: 'grpc', grpc: {} })
    step.path = '/shop.v1.Prices/GetPrice'
    setStepKind(step, 'websocket')
    expect(step.grpc).toBeUndefined()
    expect(step.ws).toEqual({ messages: [] })
    setStepKind(step, 'grpc')
    expect(step.path).toBe('/shop.v1.Prices/GetPrice')
    setStepKind(step, 'http')
    expect(step).toEqual({ name: 'Price', method: 'GET', path: '/shop.v1.Prices/GetPrice', tags: ['live'] })
  })

  it('reads message and metadata boxes as JSON objects', () => {
    expect(parseObject('{"symbol": "AAA"}')).toEqual({ symbol: 'AAA' })
    expect(parseObject('')).toEqual({})
    expect(parseObject('[1]')).toBeNull()
    expect(parseObject('{"n": 1}', true)).toBeNull()
    expect(parseObject('not json')).toBeNull()
  })
})

describe('a gRPC step with a .proto file', () => {
  it('summarises the package and services, ignoring comments', () => {
    const text = 'syntax = "proto3";\n// service Old {}\npackage shop.v1;\n/* service Hidden { } */\nservice Prices {\n  rpc GetPrice (A) returns (B);\n}\nservice Orders { }\n'
    expect(protoSummary(text)).toEqual({ package: 'shop.v1', services: ['Prices', 'Orders'] })
    expect(protoSummary('message A {}')).toEqual({ package: '', services: [] })
  })

  it('finds the service a method belongs to', () => {
    expect(grpcService('/shop.v1.Prices/GetPrice')).toBe('shop.v1.Prices')
    expect(grpcService('/Prices/GetPrice')).toBe('Prices')
    expect(grpcService('/prices')).toBe('')
    expect(grpcService(undefined)).toBe('')
  })

  it('drops the file when the step stops being a gRPC call', () => {
    const step: PlanStep = { name: 'Price', path: '/shop.v1.Prices/GetPrice', kind: 'grpc', grpc: { proto: 'service Prices {}' } }
    setStepKind(step, 'http')
    expect(step.grpc).toBeUndefined()
  })
})

describe('changing a gRPC call type', () => {
  it('turns the message into the first of a list and back, and drops settings that no longer apply', () => {
    const grpc: GrpcSettings = { message: { symbol: 'AAA' }, port: 8011 }
    setGrpcStreaming(grpc, 'client')
    expect(grpc).toEqual({ streaming: 'client', messages: [{ symbol: 'AAA' }], port: 8011 })
    setGrpcStreaming(grpc, 'both')
    grpc.listen_seconds = 5
    grpc.min_replies = 2
    expect(grpc.messages).toEqual([{ symbol: 'AAA' }])
    setGrpcStreaming(grpc, 'server')
    expect(grpc).toEqual({ streaming: 'server', message: { symbol: 'AAA' }, port: 8011, listen_seconds: 5, min_replies: 2 })
    setGrpcStreaming(grpc, 'none')
    expect(grpc).toEqual({ message: { symbol: 'AAA' }, port: 8011 })
  })

  it('starts an empty list with one empty message', () => {
    const grpc: GrpcSettings = {}
    setGrpcStreaming(grpc, 'client')
    expect(grpc.messages).toEqual([{}])
  })

  it('reads a list of message objects', () => {
    expect(parseMessageList('[{"symbol": "A"}, {"symbol": "B"}]')).toEqual([{ symbol: 'A' }, { symbol: 'B' }])
    expect(parseMessageList('[]')).toBeNull()
    expect(parseMessageList('{"symbol": "A"}')).toBeNull()
    expect(parseMessageList('[1]')).toBeNull()
    expect(parseMessageList(JSON.stringify(Array.from({ length: 51 }, () => ({}))))).toBeNull()
  })
})
