import { describe, expect, it } from 'vitest'
import { needsAttention } from './model'

describe('needsAttention', () => {
  it('counts failed runs as well as runs that errored (QA D-1)', () => {
    expect(needsAttention('fail')).toBe(true)
    expect(needsAttention('attention')).toBe(true)
    for (const stage of ['pass', 'inconclusive', 'running', 'ready', 'queued']) expect(needsAttention(stage)).toBe(false)
  })
})
