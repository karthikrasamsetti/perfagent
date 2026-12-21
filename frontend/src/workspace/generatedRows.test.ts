import { expect, it } from 'vitest'
import { columnSummary, freeName, generatedDataFile, newColumn, pickValues, specProblems, starterSpec } from './generatedRows'

it('starts with unique sign-in emails that the server accepts', () => {
  const spec = starterSpec()
  expect(spec).toEqual({ rows: 1000, columns: [{ name: 'email', kind: 'pattern', pattern: 'user{n:05}+{run}@example.test' }] })
  expect(specProblems(spec)).toEqual([])
})

it('says what is wrong, as the server would', () => {
  expect(specProblems({ rows: 0, columns: [] })).toEqual(['Rows: a whole number from 1 to 100,000.', 'Add 1 to 12 columns.'])
  expect(specProblems({ rows: 5, columns: [{ name: '1x', kind: 'text', length: 8 }] })[0]).toMatch(/^Column 1x: use letters, digits and _ only/)
  expect(specProblems({ rows: 5, columns: [newColumn('text', 'a'), newColumn('text', 'A')] })).toEqual(['Column A: the name is used twice.'])
  expect(specProblems({ rows: 5, columns: [{ name: 'a', kind: 'pattern', pattern: 'x{m}' }] })).toEqual(['Column a: only {n}, {n:06} and {run} inside braces.'])
  expect(specProblems({ rows: 5, columns: [{ name: 'a', kind: 'pattern', pattern: 'x{n:06}-{run}' }] })).toEqual([])
  expect(specProblems({ rows: 5, columns: [{ name: 'a', kind: 'number', min: 5, max: 1 }] })).toEqual(['Column a: whole numbers, with min not above max.'])
  expect(specProblems({ rows: 5, columns: [{ name: 'a', kind: 'text', length: 3 }] })).toEqual(['Column a: a length from 4 to 32.'])
  expect(specProblems({ rows: 5, columns: [{ name: 'a', kind: 'env', env: 'AWS_SECRET' }] })).toEqual([
    'Column a: a name like PERF_FILL_PASSWORD.', 'Add at least one column that is not a secret.',
  ])
})

it('describes each column in plain words', () => {
  expect(columnSummary(newColumn('pattern', 'email'))).toBe('user{n:05}+{run}@example.test (a different value on every row)')
  expect(columnSummary({ name: 'c', kind: 'pattern', pattern: 'fixed' })).toBe('fixed')
  expect(columnSummary(newColumn('pick', 'plan'))).toBe('one of basic, pro')
  expect(columnSummary(newColumn('number', 'qty'))).toBe('a number from 1 to 5')
  expect(columnSummary(newColumn('env', 'pw'))).toBe('PERF_FILL_PASSWORD, read when the test runs (never saved in a file)')
})

it('reads list values and builds the plan data file', () => {
  expect(pickValues(' basic, ,pro ,team')).toEqual(['basic', 'pro', 'team'])
  const spec = { rows: 20, columns: [newColumn('pattern', 'email'), newColumn('env', 'pw')] }
  expect(generatedDataFile(spec, 'users.csv', 'unique')).toEqual({
    filename: 'users.csv', fields: ['email', 'pw'], row_count: 20, source_format: 'csv', row_mode: 'unique', generator: spec,
  })
})

it('names a new column after the ones already there', () => {
  expect(freeName(starterSpec())).toBe('column2')
  expect(freeName({ rows: 1, columns: [newColumn('text', 'a'), newColumn('text', 'column3')] })).toBe('column4')
})
