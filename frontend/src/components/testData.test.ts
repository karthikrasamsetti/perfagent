import { describe, expect, it } from 'vitest'
import { rowsLeftText, staleScripts, type DataFile, type DataTest } from './testDataModel'

const test = (over: Partial<DataTest> = {}): DataTest => ({
  plan_id: 'p', test_name: 'Checkout', row_mode: 'unique', latest_run: null, rows_needed: null, script_current: true, ...over,
})
const file = (over: Partial<DataFile> = {}): DataFile => ({
  data_file_id: 'd', filename: 'users.csv', source_format: 'csv', fields: ['email'], row_count: 1000,
  uploaded_at: '', tests: [test()], rows_needed: null, rows_left: null, ...over,
})

describe('test data wording', () => {
  it('explains rows left for each-row-once tests', () => {
    expect(rowsLeftText(file()).text).toBe('Rows needed shows after a full run.')
    expect(rowsLeftText(file({ tests: [test({ row_mode: 'random' })] })).text).toBe('Rows can repeat, so they never run out.')
    expect(rowsLeftText(file({ rows_needed: 1200, rows_left: -200 })))
      .toEqual({ text: '200 rows short: the last full run needed 1,200. Add rows before the next run.', tone: 'short' })
    expect(rowsLeftText(file({ rows_needed: 900, rows_left: 100 })).tone).toBe('low')
    expect(rowsLeftText(file({ rows_needed: 300, rows_left: 700 })).text).toBe('700 rows to spare: a full run needs about 300.')
  })

  it('names tests whose script still has the old rows', () => {
    expect(staleScripts(file({ tests: [test({ script_current: false }), test({ plan_id: 'q', test_name: 'Browse', script_current: null })] })))
      .toEqual(['Checkout'])
  })
})
