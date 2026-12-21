import { describe, expect, it } from 'vitest'
import { checklistState, launchNote, type Readiness } from './readinessChecklist'

const local: Readiness = {
  checks: [
    { key: 'engine', name: 'Load engine', ok: true, detail: 'k6 installed' },
    { key: 'target', name: 'Target', ok: true, detail: 'http://localhost:8010' },
    { key: 'data', name: 'Test data', ok: true, detail: 'users.csv' },
    { key: 'version', name: 'Execution version', ok: true, detail: 'Frozen plan and data' },
  ],
  journeys: [{ key: 'journey:0', name: 'Main journey', tried: true }],
  verification: null,
  smoke: null,
  smoke_supported: true,
}
const state = (list: ReturnType<typeof checklistState>) => Object.fromEntries(list.items.map(item => [item.key, item.state]))

describe('checklistState', () => {
  it('starts with server checks ready and the rest unchecked, naming what Try found', () => {
    const list = checklistState({ readiness: local })
    expect(state(list)).toEqual({ engine: 'ready', target: 'ready', data: 'ready', syntax: 'unchecked', journeys: 'unchecked', smoke: 'unchecked' })
    expect(list.items[4].detail).toContain('It worked when you tried it in Describe.')
    expect(list.ready).toBe(false)
    expect(list.unchecked).toEqual(['script syntax', 'each journey'])
    expect(launchNote(list)).toBe('Not checked yet: script syntax, each journey. You can still start; problems will show in the run.')
  })

  it('is ready to load when every required check passes; smoke stays optional', () => {
    const list = checklistState({ readiness: local, syntax: { state: 'ready' }, journeys: { state: 'ready', detail: 'Passed' } })
    expect(list.ready).toBe(true)
    expect(list.checked).toBe(5)
    expect(list.items.find(item => item.key === 'smoke')?.required).toBe(false)
    expect(launchNote(list)).toBe('Every required check passed.')
  })

  it('uses the saved verification and smoke run after a reload', () => {
    const list = checklistState({
      readiness: { ...local, verification: { all_ok: true }, smoke: { passed: true, requests: 6, error_rate: 0 } },
      syntax: { state: 'ready' },
    })
    expect(state(list).journeys).toBe('ready')
    expect(list.items[5]).toMatchObject({ state: 'ready', detail: 'Passed: 6 requests, 0% errors.' })
    expect(list.ready).toBe(true)
  })

  it('shows a failing server check as a fix with its reason', () => {
    const list = checklistState({ readiness: { ...local, checks: local.checks.map(c => c.key === 'data' ? { ...c, ok: false, detail: 'The data file is missing.' } : c) } })
    expect(list.items[2]).toMatchObject({ state: 'fix', detail: 'The data file is missing.' })
    expect(list.fixes).toEqual(['test data'])
  })

  it('joins Enough rows to the data row: short needs a fix, a thin margin is said while ready', () => {
    const withRows = (row: { ok: boolean, warn?: boolean, detail: string }) => checklistState({ readiness: { ...local, checks: [...local.checks, { key: 'data_rows', name: 'Enough rows', ...row }] } }).items[2]
    expect(withRows({ ok: true, warn: false, detail: '5,000 rows for about 1,200 needed.' })).toMatchObject({ state: 'ready', detail: 'users.csv' })
    expect(withRows({ ok: true, warn: true, detail: 'Only 4% spare.' })).toMatchObject({ state: 'ready', detail: 'users.csv Only 4% spare.' })
    expect(withRows({ ok: false, detail: 'Needs 1,200 rows; the file has 500.' })).toMatchObject({ state: 'fix', detail: 'Needs 1,200 rows; the file has 500.' })
  })

  it('drops syntax and journey results when the script has unsaved edits', () => {
    const list = checklistState({ readiness: local, syntax: { state: 'ready' }, journeys: { state: 'ready' }, edited: true })
    expect(state(list).syntax).toBe('unchecked')
    expect(state(list).journeys).toBe('unchecked')
  })

  it('does not require journeys or smoke in a hosted workspace', () => {
    const hosted: Readiness = { ...local, checks: [...local.checks.map(c => c.key === 'engine' ? { ...c, ok: false } : c), { key: 'limits', name: 'Organization limits', ok: true }], smoke_supported: false }
    const list = checklistState({ readiness: hosted, syntax: { state: 'ready' } })
    expect(list.items[4]).toMatchObject({ required: false, detail: 'Checked by your pipeline run.' })
    expect(list.items[0].state).toBe('unchecked')
    expect(list.ready).toBe(true)
  })
})
