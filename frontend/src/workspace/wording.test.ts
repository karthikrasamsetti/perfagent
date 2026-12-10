import { describe, expect, it } from 'vitest'
import { cleanValidationLog, countLabel, dateRangeProblem, deleteProjectQuestion, environmentProblem, localDay, passRulesProblem,
  runOptionLabel, scriptLoadSummary, serverTime, testOptionLabels, workspaceTabTitle } from './wording'

describe('workspace wording', () => {
  it('uses the singular for one', () => {
    expect(countLabel(1, 'test')).toBe('1 test')
    expect(countLabel(0, 'run')).toBe('0 runs')
    expect(countLabel(2, 'journey')).toBe('2 journeys')
  })

  it('reads server timestamps without a zone as UTC', () => {
    expect(serverTime('2026-11-19T10:00:00')).toBe(Date.UTC(2026, 10, 19, 10))
    expect(serverTime('2026-11-19T10:00:00.123456')).toBe(Date.UTC(2026, 10, 19, 10, 0, 0, 123))
    expect(serverTime('2026-11-19T10:00:00+02:00')).toBe(Date.UTC(2026, 10, 19, 8))
  })

  it('labels runs and tests by name and date, not by ID', () => {
    const label = runOptionLabel({ run_id: '9fd81aac1234', test_name: 'Checkout', release_label: 'v1.5', created_at: '2026-11-19T10:00:00' })
    expect(label.startsWith('Checkout · v1.5 · ')).toBe(true)
    expect(label).not.toContain('9fd81aac')
    const labels = testOptionLabels([{ plan_id: 'a58e8f63aa', test_name: 'Checkout', created_at: '2026-11-18T10:00:00' },
      { plan_id: 'b1', test_name: 'Checkout', created_at: '2026-11-19T10:00:00' }, { plan_id: 'c1', test_name: 'Login' }])
    expect(labels[2]).toBe('Login')
    expect(labels[0]).toContain('Checkout · created ')
    expect(labels.join()).not.toContain('a58e8f63')
  })

  it('strips temp folders from k6 output', () => {
    const raw = 'time="2026-12-05T10:00:00Z" level=error msg="SyntaxError: file:///private/var/folders/ab/cd/T/tmp1234/script.js: Unexpected token (3:4)"\n' +
      'ERRO[0000] ../../var/folders/x1/y2/T/perfagent-abc/loadtest.js:3:4 Unexpected token\n' +
      'at /tmp/tmpq8/run/script.js:10'
    const clean = cleanValidationLog(raw)
    expect(clean).not.toMatch(/var\/folders|\/tmp\/|time=/)
    expect(clean).toContain('SyntaxError: script.js: Unexpected token (3:4)')
    expect(clean).toContain('loadtest.js:3:4')
    expect(clean).toContain('at script.js:10')
  })

  it('explains an impossible dashboard date range', () => {
    expect(dateRangeProblem('2026-12-10', '2026-12-01', '2026-12-05')).toContain('after the Through date')
    expect(dateRangeProblem('2026-12-10', '', '2026-12-05')).toContain('in the future')
    expect(dateRangeProblem('2026-12-01', '', '2026-12-05')).toBe('')
    expect(dateRangeProblem('2026-12-01', '2026-12-01', '2026-12-05')).toBe('')
    expect(localDay(new Date(2026, 0, 2))).toBe('2026-01-02')
  })

  it('shows the load an imported script sets', () => {
    expect(scriptLoadSummary({ load_source: 'script', duration_seconds: 30, peak_users: 3 })).toBe('30 seconds · 3 peak users (set by the script)')
    expect(scriptLoadSummary({ load_source: 'script', duration_seconds: 1, peak_users: 1 })).toBe('1 second · 1 peak user (set by the script)')
    expect(scriptLoadSummary({ load_source: 'script', duration_seconds: 120, peak_users: null })).toBe('2 minutes (set by the script)')
    expect(scriptLoadSummary({ load_source: 'script' })).toBe('Duration and users are set by the script')
  })

  it('checks presets before saving them', () => {
    expect(environmentProblem('', 'https://a.test')).toContain('environment name')
    expect(environmentProblem('staging', '')).toContain('target base URL')
    expect(environmentProblem('staging', 'not a url')).toContain('Target base URL')
    expect(environmentProblem('staging', 'https://user:pw@a.test')).toContain('user name and password')
    expect(environmentProblem('staging', 'https://a.test/?x=1')).toContain('query')
    expect(environmentProblem('staging', 'https://a.test')).toBe('')
    expect(passRulesProblem('', '100', '')).toContain('rule set name')
    expect(passRulesProblem('Fast', '', '')).toContain('maximum p95')
    expect(passRulesProblem('Fast', '-1', '')).toContain('Maximum p95')
    expect(passRulesProblem('Fast', '', '150')).toContain('Error rate')
    expect(passRulesProblem('Fast', '200', '1')).toBe('')
  })

  it('names the project and its tests before deleting', () => {
    expect(deleteProjectQuestion('Commerce', 1)).toContain('Commerce and its 1 test,')
    expect(deleteProjectQuestion('Commerce', 3)).toContain('3 tests')
  })

  it('names the page in the browser tab', () => {
    expect(workspaceTabTitle('Runs')).toBe('Runs · PerfAgent')
    expect(workspaceTabTitle('  ')).toBe('PerfAgent')
  })
})
