import { expect, it } from 'vitest'
import { countOf, loadInputProblem, loadShapeText } from './loadInput'

it('names what is wrong with the peak users and duration (QA B-6)', () => {
  expect(loadInputProblem('5', '60')).toBe('')
  expect(loadInputProblem('0', '60')).toBe('Peak users must be a whole number from 1 to 1,000,000.')
  expect(loadInputProblem('-5', '60')).toBe('Peak users must be a whole number from 1 to 1,000,000.')
  expect(loadInputProblem('100000000', '60')).toBe('Peak users must be a whole number from 1 to 1,000,000.')
  expect(loadInputProblem('2.5', '60')).toBe('Peak users must be a whole number from 1 to 1,000,000.')
  expect(loadInputProblem('', '60')).toBe('Peak users must be a whole number from 1 to 1,000,000.')
  expect(loadInputProblem('5', '0')).toBe('Duration must be a whole number of seconds from 3 to 604,800 (7 days).')
  expect(loadInputProblem('5', '2')).toBe('Duration must be a whole number of seconds from 3 to 604,800 (7 days).')
  expect(loadInputProblem('5', '2', 1)).toBe('')
  expect(loadInputProblem('5', '700000')).toMatch(/^Duration must/)
})

it('counts rows with the right word (QA B-16)', () => {
  expect(countOf(1, 'row')).toBe('1 row')
  expect(countOf(1200, 'row')).toBe('1,200 rows')
  expect(countOf(0, 'row')).toBe('0 rows')
})

it('says "1 user", not "1 users" (QA B-16)', () => {
  expect(loadShapeText([{ target_users: 1, duration_seconds: 5 }, { target_users: 10, duration_seconds: 60 }]))
    .toBe('Load shape: 1 user for 5s → 10 users for 60s')
  expect(loadShapeText([])).toBe('')
})
