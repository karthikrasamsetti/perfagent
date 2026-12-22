import { describe, expect, it } from 'vitest'
import { paletteKey, score } from './CommandPalette'

describe('keys in the search field', () => {
  it('Esc closes the search at once, even with text typed', () => {
    expect(paletteKey('Escape')).toBe('close')
  })
  it('arrows move and Enter opens', () => {
    expect(paletteKey('ArrowDown')).toBe('down')
    expect(paletteKey('ArrowUp')).toBe('up')
    expect(paletteKey('Enter')).toBe('open')
    expect(paletteKey('a')).toBeNull()
  })
})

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
