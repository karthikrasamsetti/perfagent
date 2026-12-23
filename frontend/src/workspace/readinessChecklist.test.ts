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

  it('shows This machine when the server checked it; a machine that cannot hold the users is a fix (QA C-1)', () => {
    expect(checklistState({ readiness: local }).items.some(item => item.key === 'machine')).toBe(false)
    const machine = (ok: boolean, detail: string) => checklistState({
      readiness: { ...local, checks: [...local.checks, { key: 'machine', name: 'This machine', ok, detail }] },
      syntax: { state: 'ready' }, journeys: { state: 'ready' },
    })
    expect(machine(true, '3 users fit this machine.').items[1]).toMatchObject({ key: 'machine', state: 'ready', required: true, detail: '3 users fit this machine.' })
    const short = machine(false, '5,000 users need about 9.8 GB of memory.')
    expect(short.items[1]).toMatchObject({ state: 'fix', detail: '5,000 users need about 9.8 GB of memory.' })
    expect(short.ready).toBe(false)
    expect(short.fixes).toEqual(['this machine'])
  })

  it('a missing browser for journeys needs a fix on the engine row (QA C-1)', () => {
    const browser = (ok: boolean) => checklistState({
      readiness: { ...local, checks: [...local.checks, { key: 'browser', name: 'Browser for journeys', ok, detail: ok ? '/usr/bin/chrome' : 'Browser journeys need Chrome or Chromium.' }] },
    }).items[0]
    expect(browser(true)).toMatchObject({ key: 'engine', state: 'ready', detail: 'k6 installed' })
    expect(browser(false)).toMatchObject({ key: 'engine', state: 'fix', detail: 'Browser journeys need Chrome or Chromium.' })
  })

  it('adds Sign-in and access only for plans with hidden values, sign-in or bot protection (F6)', () => {
    expect(checklistState({ readiness: local }).items.some(item => item.key === 'access')).toBe(false)
    const withAccess = (...rows: { key: string, ok: boolean, warn?: boolean, detail: string }[]) =>
      checklistState({ readiness: { ...local, checks: [...local.checks, ...rows.map(row => ({ name: row.key, ...row }))] } })
    const ready = withAccess(
      { key: 'access_values', ok: true, detail: 'PERF_FILL_BOT_BYPASS set' },
      { key: 'bot', ok: true, detail: 'Sends the bypass header X-Load-Test' },
    )
    expect(ready.items[3]).toMatchObject({ key: 'access', state: 'ready', required: true, label: 'Sign-in and access' })
    expect(ready.items[3].detail).toBe('PERF_FILL_BOT_BYPASS set Sends the bypass header X-Load-Test')
    const warned = withAccess({ key: 'access_values', ok: true, detail: 'set' }, { key: 'sign_in', ok: true, warn: true, detail: '10 users share 4 MFA accounts.' })
    expect(warned.items[3]).toMatchObject({ state: 'ready', detail: '10 users share 4 MFA accounts.' })
    const blocked = withAccess({ key: 'bot', ok: false, detail: 'The last run of this version was stopped by bot protection (Cloudflare).' })
    expect(blocked.items[3]).toMatchObject({ state: 'fix' })
    expect(blocked.fixes).toEqual(['sign-in and access'])
  })

  it('shows the plain client secret warning in Sign-in and access (F8)', () => {
    const plain = checklistState({ readiness: { ...local, checks: [...local.checks,
      { key: 'sign_in', name: 'Sign-in plan', ok: true, detail: 'Client credentials: token before load.' },
      { key: 'plain_secrets', name: 'Plain secrets', ok: true, warn: true, detail: 'The client secret is plain text in this plan and in 2 saved versions.' },
    ] } })
    expect(plain.items[3]).toMatchObject({ key: 'access', state: 'ready', detail: 'The client secret is plain text in this plan and in 2 saved versions.' })
    const alone = checklistState({ readiness: { ...local, checks: [...local.checks,
      { key: 'plain_secrets', name: 'Plain secrets', ok: true, warn: true, detail: 'The client secret is plain text in this plan.' }] } })
    expect(alone.items.some(item => item.key === 'access')).toBe(true)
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
