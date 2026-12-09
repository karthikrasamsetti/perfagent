import { describe, expect, it } from 'vitest'
import { score } from './CommandPalette'

const entry = (label: string, detail = '') => ({ label, detail })

describe('search ranking', () => {
  it('prefers a label that starts with the query', () => {
    expect(score(entry('Checkout'), 'check')).toBe(0)
    expect(score(entry('Sample shop checkout'), 'check')).toBe(1)
    expect(score(entry('Precheck'), 'check')).toBe(2)
    expect(score(entry('Run', 'checkout · v1.5'), 'check')).toBe(4)
  })
  it('needs every word to match somewhere', () => {
    expect(score(entry('Checkout run', 'Passed · 1.5'), 'checkout 1.5')).toBe(4)
    expect(score(entry('Checkout run', 'Passed'), 'checkout login')).toBeNull()
  })
  it('an empty query keeps everything', () => {
    expect(score(entry('Home'), '  ')).toBe(0)
  })
})
