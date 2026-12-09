export type Rule = { metric: string; op: string; value: number; step?: string; journey?: string; tag?: string }
export type LibraryTest = {
  plan_id: string; project_id: string; project_name: string; test_name: string; uses: 'all' | 'some'
  latest: { run_id: string; at: string; outcome: 'met' | 'missed' | 'unknown'; missed: string[]; unknown: string[] } | null
}
export type Usage = { id: string; tests: LibraryTest[]; met: number; missed: number; not_run: number }

const OPS: Record<string, string> = { '<=': '≤', '>=': '≥' }

/** 'p95 ≤ 800 ms', 'error rate < 1%', with ' for Checkout' when the rule is scoped. */
export function ruleLabel(rule: Rule) {
  const op = OPS[rule.op] || rule.op
  const scope = rule.step || rule.journey || (rule.tag ? 'requests tagged ' + rule.tag : '')
  const text = rule.metric === 'error_rate' ? `error rate ${op} ${+(rule.value * 100).toPrecision(6)}%`
    : rule.metric === 'checks_rate' ? `checks passed ${op} ${+(rule.value * 100).toPrecision(6)}%`
    : `${rule.metric.replace(/_ms$/, '')} ${op} ${rule.value} ms`
  return scope ? `${text} for ${scope}` : text
}

/** One line for a set: who uses it and how their latest full runs measure up. */
export function usageSummary(usage: Usage | undefined) {
  if (!usage) return ''
  const count = usage.tests.length
  if (!count) return 'No test uses these rules yet.'
  const parts = [`${usage.met} meet${usage.met === 1 ? 's' : ''} it`]
  if (usage.missed) parts.push(`${usage.missed} miss${usage.missed === 1 ? 'es' : ''} it`)
  const unknown = count - usage.met - usage.missed - usage.not_run
  if (unknown) parts.push(`${unknown} not measured`)
  if (usage.not_run) parts.push(`${usage.not_run} not run yet`)
  return `Used by ${count} ${count === 1 ? 'test' : 'tests'}: ${parts.join(', ')}.`
}

export function outcomeText(test: LibraryTest) {
  if (!test.latest) return 'Not run yet'
  if (test.latest.outcome === 'met') return 'Meets it'
  if (test.latest.outcome === 'missed') return 'Misses ' + test.latest.missed.join(', ')
  return 'Not measured: ' + test.latest.unknown.join(', ')
}
