/** Release budgets as the API returns them, and the one-line summary shown before a run. */
export type Budgets = {
  max_p95_ms: number | null; max_error_percent: number | null; min_rps: number | null; max_p95_regression_percent: number | null
  max_request_p95_regression_percent?: number | null; request_p95_regression_percent?: Record<string, number>
}

export function budgetSummary(budgets: Budgets) {
  return [
    budgets.max_p95_ms != null && `p95 ≤ ${budgets.max_p95_ms} ms`,
    budgets.max_error_percent != null && `errors ≤ ${budgets.max_error_percent}%`,
    budgets.min_rps != null && `throughput ≥ ${budgets.min_rps} req/s`,
    budgets.max_p95_regression_percent != null && `p95 at most ${budgets.max_p95_regression_percent}% above baseline`,
    budgets.max_request_p95_regression_percent != null && `each request's p95 at most ${budgets.max_request_p95_regression_percent}% above baseline`,
    ...Object.entries(budgets.request_p95_regression_percent || {})
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([name, limit]) => `${name} p95 at most ${limit}% above baseline`),
  ].filter(Boolean).join(' · ')
}
