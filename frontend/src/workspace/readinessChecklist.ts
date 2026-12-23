/* Verify's single readiness checklist: what is checked, what needs a fix, and whether the
 * test is ready to load. Pure, so every state can be tested; controller.js gathers the
 * inputs (readiness, syntax check, Verify test, smoke run) and paints the rows. */

import { formatPercent, formatRuleOperator } from '../format'

export type SmokeRule = { metric?: string; target?: number | null; op?: string; step?: string; journey?: string }
type Smoke = { passed: boolean; requests?: number; error_rate?: number; failed_rules?: SmokeRule[]; run_id?: string }

export function smokeDetail(smoke: Smoke) {
  const rules = smoke.failed_rules?.map(rule => {
    const metric = rule.metric || 'Pass rule'
    const rate = metric.endsWith('_rate')
    const name = metric === 'p95_ms' ? 'p95 latency' : metric === 'error_rate' ? 'Error rate'
      : metric.replace(/_ms$/, '').replaceAll('_', ' ')
    const limit = rule.target == null ? '' : rate
      ? Number((rule.target * 100).toPrecision(15)) + '%' : rule.target + (metric.endsWith('_ms') ? ' ms' : '')
    const scope = rule.step || rule.journey
    return name + (scope ? ' for ' + scope : '') + (limit ? ' ' + formatRuleOperator(rule.op || '') + ' ' + limit : '')
  })
  if (!smoke.passed && rules?.length) return 'Failed pass rules: ' + rules.join('; ') + '.'
  if (!smoke.passed && !smoke.error_rate) return 'The smoke test did not pass. Open the report for details.'
  const count = smoke.requests == null ? '' : smoke.requests + (smoke.requests === 1 ? ' request' : ' requests')
  const errors = smoke.error_rate == null ? '' : formatPercent(smoke.error_rate * 100) + ' errors'
  const metrics = [count, errors].filter(Boolean).join(', ')
  return (smoke.passed ? 'Passed' : 'Failed') + (metrics ? ': ' + metrics : '') + '.'
}

export type CheckState = 'unchecked' | 'checking' | 'ready' | 'fix'
export type ItemKey = 'engine' | 'machine' | 'target' | 'data' | 'access' | 'syntax' | 'journeys' | 'smoke'

/** warn: passes, but the detail is worth reading (Enough rows with a thin margin). */
export type ReadinessCheck = { key?: string, name: string, ok: boolean, warn?: boolean, detail?: string | null }
export type Readiness = {
  checks: ReadinessCheck[]
  journeys?: { key: string, name: string, tried: boolean }[]
  verification?: { all_ok: boolean, verified_at?: number | string | null, journeys_checked?: number } | null
  smoke?: Smoke | null
  smoke_supported?: boolean
}
/** The outcome of a step run in this browser; it wins over what the server remembered. */
export type StepResult = { state: CheckState, detail?: string }

export type ChecklistInput = {
  readiness: Readiness | null
  readinessChecking?: boolean
  readinessError?: string | null
  syntax?: StepResult | null
  journeys?: StepResult | null
  smoke?: StepResult | null
  /** Unsaved script edits: the syntax and journey results no longer apply. */
  edited?: boolean
}

export type ChecklistItem = { key: ItemKey, label: string, state: CheckState, detail: string, required: boolean }
export type Checklist = { items: ChecklistItem[], ready: boolean, checked: number, required: number, unchecked: string[], fixes: string[] }

const LABELS: Record<ItemKey, string> = {
  engine: 'Load engine', machine: 'This machine', target: 'Target', data: 'Test data', access: 'Sign-in and access', syntax: 'Script syntax', journeys: 'Each journey', smoke: 'Smoke test',
}

function byKey(readiness: Readiness | null, key: string) {
  return readiness?.checks.filter(check => check.key === key) ?? []
}

/** Server checks become one row: ready when all pass, the failing detail when not. */
function serverRow(input: ChecklistInput, keys: string[], ready: (checks: ReadinessCheck[]) => string): Pick<ChecklistItem, 'state' | 'detail'> {
  if (input.readinessChecking) return { state: 'checking', detail: 'Checking…' }
  if (input.readinessError) return { state: 'fix', detail: input.readinessError }
  const checks = keys.flatMap(key => byKey(input.readiness, key))
  if (!input.readiness || !checks.length) return { state: 'unchecked', detail: 'Not checked yet.' }
  const failing = checks.filter(check => !check.ok)
  return failing.length
    ? { state: 'fix', detail: failing.map(check => check.detail || check.name).join(' ') }
    : { state: 'ready', detail: ready(checks) }
}

/** Hosted workspaces run load in a pipeline, so this browser cannot verify journeys or smoke. */
export function isHosted(readiness: Readiness | null) {
  return !!readiness?.checks.some(check => check.key === 'admission' || check.key === 'limits')
}

export function checklistState(input: ChecklistInput): Checklist {
  const { readiness } = input
  const hosted = isHosted(readiness)
  const journeys = readiness?.journeys ?? []
  const tried = journeys.filter(journey => journey.tried).length
  const triedNote = tried ? ` ${tried === journeys.length ? (journeys.length === 1 ? 'It' : 'All of them') : tried + ' of ' + journeys.length} worked when you tried ${journeys.length === 1 ? 'it' : 'them'} in Describe.` : ''

  // Chrome is part of the engine for browser journeys and page timings: a missing browser needs a fix here.
  const engine = serverRow(input, ['engine', 'browser'], checks => checks.find(check => check.key === 'engine')?.detail || 'Ready')
  // Whether this computer can hold the planned users; shown only when the server checked it (local runs).
  const hasMachine = byKey(readiness, 'machine').length > 0
  const machine = serverRow(input, ['machine'], checks => checks[0].detail || 'Ready')
  const target = serverRow(input, ['target', 'admission', 'limits'], checks => checks.find(check => check.key === 'target')?.detail || 'Ready')
  // Enough rows (F5) joins the data row: a shortage needs a fix, a thin margin is said even when ready.
  const data = serverRow(input, ['data', 'version', 'data_rows'], checks => {
    const rows = checks.find(check => check.key === 'data_rows')
    const base = checks.find(check => check.key === 'data')?.detail
    if (rows?.warn && rows.detail) return [base && base !== 'Ready' ? base : '', rows.detail].filter(Boolean).join(' ')
    return base || rows?.detail || 'Ready'
  })

  // F6: hidden values, the sign-in plan and bot protection, shown only when the plan has them.
  // F8: plain_secrets warns that the OAuth client secret is still plain text in the plan.
  const accessKeys = ['access_values', 'sign_in', 'bot', 'plain_secrets']
  const hasAccess = accessKeys.some(key => byKey(readiness, key).length)
  const access = serverRow(input, accessKeys, checks => {
    const warned = checks.filter(check => check.warn && check.detail).map(check => check.detail)
    return warned.length ? warned.join(' ') : checks.map(check => check.detail).filter(Boolean).join(' ') || 'Ready'
  })

  let syntax: Pick<ChecklistItem, 'state' | 'detail'> = input.syntax && !input.edited
    ? { state: input.syntax.state, detail: input.syntax.detail || '' }
    : { state: 'unchecked', detail: input.edited ? 'The script changed. Check it again.' : 'Not checked yet. Sends no traffic.' }
  if (syntax.state === 'ready' && !syntax.detail) syntax = { ...syntax, detail: 'Syntax and configuration are valid.' }

  const count = journeys.length ? `${journeys.length} journey${journeys.length === 1 ? '' : 's'}` : 'each journey'
  let journeyRow: Pick<ChecklistItem, 'state' | 'detail'>
  if (hosted) journeyRow = { state: 'unchecked', detail: 'Checked by your pipeline run.' }
  else if (input.edited) journeyRow = { state: 'unchecked', detail: 'The script changed. Verify it again.' }
  else if (input.journeys) journeyRow = { state: input.journeys.state, detail: input.journeys.detail || '' }
  else if (readiness?.verification) journeyRow = readiness.verification.all_ok
    ? { state: 'ready', detail: `Verified: ${count} sent once and passed ${journeys.length === 1 ? 'its' : 'their'} checks.` }
    : { state: 'fix', detail: 'The last Verify test found a failing request or check. Open the result below.' }
  else journeyRow = { state: 'unchecked', detail: `Not checked yet. Sends ${count} once with one virtual user.${triedNote}` }

  let smoke: Pick<ChecklistItem, 'state' | 'detail'>
  if (hosted || readiness?.smoke_supported === false) smoke = { state: 'unchecked', detail: hosted ? 'Checked by your pipeline run.' : 'Not available for imported or edited scripts.' }
  else if (input.smoke) smoke = { state: input.smoke.state, detail: input.smoke.detail || '' }
  else if (readiness?.smoke) {
    smoke = { state: readiness.smoke.passed ? 'ready' : 'fix', detail: smokeDetail(readiness.smoke) }
  } else smoke = { state: 'unchecked', detail: 'Optional. 10 seconds with one user per journey.' }

  const items: ChecklistItem[] = [
    { key: 'engine', label: LABELS.engine, required: !hosted, ...engine },
    ...(hasMachine ? [{ key: 'machine' as const, label: LABELS.machine, required: true, ...machine }] : []),
    { key: 'target', label: LABELS.target, required: true, ...target },
    { key: 'data', label: LABELS.data, required: true, ...data },
    ...(hasAccess ? [{ key: 'access' as const, label: LABELS.access, required: true, ...access }] : []),
    { key: 'syntax', label: LABELS.syntax, required: true, ...syntax },
    { key: 'journeys', label: LABELS.journeys, required: !hosted, ...journeyRow },
    { key: 'smoke', label: LABELS.smoke, required: false, ...smoke },
  ]
  // Hosted: the engine row is the managed-execution notice, not a fix for this browser.
  if (hosted && items[0].state === 'fix') items[0] = { ...items[0], state: 'unchecked' }
  const required = items.filter(item => item.required)
  return {
    items,
    ready: required.every(item => item.state === 'ready'),
    checked: required.filter(item => item.state === 'ready').length,
    required: required.length,
    unchecked: required.filter(item => item.state === 'unchecked' || item.state === 'checking').map(item => item.label.toLowerCase()),
    fixes: required.filter(item => item.state === 'fix').map(item => item.label.toLowerCase()),
  }
}

/** The line under Start load test: what is still open, in plain words. */
export function launchNote(list: Checklist): string {
  if (list.ready) return 'Every required check passed.'
  const parts = []
  if (list.fixes.length) parts.push('Needs a fix: ' + list.fixes.join(', ') + '.')
  if (list.unchecked.length) parts.push('Not checked yet: ' + list.unchecked.join(', ') + '.')
  return parts.join(' ') + ' You can still start; problems will show in the run.'
}
