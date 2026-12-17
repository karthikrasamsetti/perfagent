import { formatDuration, formatRuleOperator } from './format'

export const copy = {
  describe: 'Describe',
  review: 'Review',
  verify: 'Verify',
  run: 'Run',
  report: 'Report',
  createTest: 'Create test',
  tryRequest: 'Try one request',
  askAi: 'Ask AI',
  // Each AI button says what it asks for; "Ask AI" alone stays for section headings.
  askAiWhy: 'Ask AI why it failed',
  askAiChecks: 'Ask AI to suggest checks',
  askAiData: 'Ask AI to fill in values',
  askAiImprove: 'Ask AI for improvements',
  askAiChange: 'Ask AI to change the plan',
  saveDraft: 'Save draft',
  restoreDraft: 'Restore draft',
  demo: 'Try the demo',
  reportReady: 'Report ready',
} as const

export type Verdict = 'pass' | 'fail' | 'inconclusive' | 'running' | 'stopped' | 'error'

const verdicts: Record<Verdict, string> = {
  pass: 'Passed', fail: 'Failed', inconclusive: 'Inconclusive', running: 'Running', stopped: 'Stopped', error: 'Run error',
}

export function runVerdict(verdict?: string | null, status?: string | null): Verdict {
  if (status === 'stopped' || verdict === 'stopped') return 'stopped'
  // A run that crashed has no verdict; it is its own outcome, not an inconclusive one.
  if (status === 'error') return 'error'
  if (status === 'running' || verdict === 'running') return 'running'
  return verdict === 'pass' || verdict === 'fail' ? verdict : 'inconclusive'
}

export function verdictLabel(verdict?: string | null, status?: string | null) {
  return verdicts[runVerdict(verdict, status)]
}

const checkOperators: Record<string, string> = {
  eq: 'is', ne: 'is not', gt: 'is more than', gte: 'is at least', lt: 'is less than', lte: 'is at most',
}

export function responseCheckLabel({ kind, op, path, value }: { kind: string; op?: string; path?: string; value?: string | number }) {
  if (kind === 'status') return 'Status is ' + (value ?? '')
  if (kind === 'response_time') return value == null || value === '' || !Number.isFinite(Number(value))
    ? 'Response time check (no limit set)' : 'Response time under ' + formatDuration(Number(value))
  if (kind === 'json_path') {
    if (op === 'exists') return path + ' exists'
    const operator = op || 'eq'
    return [path, checkOperators[operator] || formatRuleOperator(operator), value].join(' ').trim()
  }
  if (kind === 'body_contains') return 'Reply contains “' + value + '”'
  if (kind === 'not_contains') return 'Reply does not contain “' + value + '”'
  return kind.replaceAll('_', ' ')
}

export function verdictTone(verdict?: string | null, status?: string | null) {
  const outcome = runVerdict(verdict, status)
  return outcome === 'pass' || outcome === 'fail' ? outcome : outcome === 'error' ? 'fail' : 'na'
}
