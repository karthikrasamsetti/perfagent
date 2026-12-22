import { expect, it } from 'vitest'
import { thinkTimeEdit } from './thinkTime'

const think = { min_seconds: 5, max_seconds: 8 }

it('refuses a longest pause below the shortest, and says so (QA B-13)', () => {
  expect(thinkTimeEdit(think, 'max', '1')).toEqual({ error: 'The longest pause must be at least the shortest (5 seconds).' })
  expect(thinkTimeEdit(think, 'max', '6')).toEqual({ value: { min_seconds: 5, max_seconds: 6 } })
})

it('raises the longest pause with the shortest, and refuses text that is not a number', () => {
  expect(thinkTimeEdit(think, 'min', '10')).toEqual({ value: { min_seconds: 10, max_seconds: 10 } })
  expect(thinkTimeEdit(think, 'min', '-1')).toEqual({ error: 'Enter a pause of 0 seconds or more.' })
  expect(thinkTimeEdit(think, 'max', '')).toEqual({ error: 'Enter a pause of 0 seconds or more.' })
})
