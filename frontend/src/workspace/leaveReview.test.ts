import { expect, it } from 'vitest'
import { leavesThisPage } from './leaveReview'

const here = { origin: 'http://app.test', pathname: '/projects/p1/tests/t1/review' }
const click = { button: 0, modified: false, target: '' }

it('knows an in-app link that leaves Review (QA B-11)', () => {
  expect(leavesThisPage({ ...click, href: 'http://app.test/projects/p1/tests' }, here)).toBe(true)
  expect(leavesThisPage({ ...click, href: 'http://app.test/projects/p1/tests/t1/review#data' }, here)).toBe(false)
  expect(leavesThisPage({ ...click, href: 'https://docs.example/guide' }, here)).toBe(false)
  expect(leavesThisPage({ ...click, href: 'http://app.test/projects/p1/tests', target: '_blank' }, here)).toBe(false)
  expect(leavesThisPage({ ...click, href: 'http://app.test/projects/p1/tests', modified: true }, here)).toBe(false)
  expect(leavesThisPage({ ...click, href: 'not a url' }, here)).toBe(false)
})
