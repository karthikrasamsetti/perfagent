import { describe, expect, it } from 'vitest'
import { changeText } from './ReleaseTimeline'

describe('release timeline p95 change', () => {
  it('says slower, faster or the same', () => {
    expect(changeText(0.124)).toEqual({ text: '+12% vs previous', tone: 'worse' })
    expect(changeText(-0.05)).toEqual({ text: '-5% vs previous', tone: 'better' })
    expect(changeText(0.004)).toEqual({ text: 'same as before', tone: '' })
    expect(changeText(null)).toEqual({ text: '', tone: '' })
  })
})
