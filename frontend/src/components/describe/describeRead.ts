/* Describe read (docs/status/describe-usability.md): the server's suggested journey as page state.
 * Pure helpers, no DOM or controller imports, so they can be unit tested. */
import type { DataFile, Step } from './requestSources'

const METHODS: Step['method'][] = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE']

export type ReadStep = { method: string, path: string, body: unknown, headers: Record<string, string>, why: string, description?: string,
  response_fields?: string[], expected_statuses?: number[], assertions?: Record<string, unknown>[], query_params?: Record<string, string> }
export type LeftOut = { method: string, path: string, summary?: string, reason: string }
export type Need = { kind: 'account' | 'secret', columns: string[] }
export type ReadResult = { target: string, source: { kind: string, url?: string, filename?: string, operations?: number },
  steps: ReadStep[], left_out: LeftOut[], needs: Need[], question: string, chosen_by: string }

/** A request from the server's read, as the page edits it. */
export function stepFromRead(r: ReadStep): Step {
  const method = (METHODS.includes(r.method as Step['method']) ? r.method : 'GET') as Step['method']
  return { method, path: r.path, body: r.body == null ? '' : JSON.stringify(r.body, null, 2), sources: {}, checks: [], why: {},
    headers: Object.entries(r.headers || {}), reason: r.why,
    evidence: { description: r.description, response_fields: r.response_fields, expected_statuses: r.expected_statuses,
      assertions: r.assertions, query_params: r.query_params } }
}

/** "/carts/{cart_id}/items" as a step path: path parameters become saved values. */
export const withValueTokens = (path: string) => path.replace(/(?<!\$)\{([^}]+)\}/g, '${$1}')

/** Columns a test-account need asks for that the attached data file does not have. */
export function missingColumns(needs: Need[], data: DataFile | null): string[] {
  const have = new Set((data?.fields || []).map(f => f.toLowerCase()))
  return needs.flatMap(n => n.columns).filter(c => !have.has(c.toLowerCase()))
}

/** This browser's copy of an unfinished new test, per project. */
export const newTestDraftKey = (projectId: string) => projectId ? 'perfagent:quick:new:' + projectId : ''

/** "Planned peak products to orders": the purpose and what the journey covers, not its sign-in. */
export function suggestTestName(label: string, steps: Step[]): string {
  const nouns = steps.filter(s => !/(log-?in|sign-?in|auth|token|session)/i.test(s.path))
    .map(s => s.path.split(/[/?]/).filter(part => part && !part.includes('{'))[0]).filter(Boolean)
  const first = nouns[0], last = nouns[nouns.length - 1]
  return [label, first, last && last !== first ? 'to ' + last : ''].filter(Boolean).join(' ').slice(0, 120)
}

/** Steps whose request worked when PerfAgent tried them on the site (any successful reply). */
export function confirmedSteps(steps: Step[], records: { method: string, path: string, status: number | null }[]): Set<number> {
  const worked = new Set(records.filter(r => r.status !== null && r.status < 300).map(r => r.method + ' ' + r.path.split('?')[0]))
  return new Set(steps.flatMap((s, i) => worked.has(s.method + ' ' + s.path.split('?')[0]) ? [i] : []))
}

/** The project's environment name as the kind of site Explore should treat it as. */
export function siteKindFor(environment: string): 'test' | 'staging' | 'production' {
  if (/stag|pre-?prod|uat|qa/i.test(environment)) return 'staging'
  if (/prod|live/i.test(environment)) return 'production'
  return 'test'
}

type PlanStep = { method: string, path: string, body?: unknown, headers?: Record<string, string>, query_params?: Record<string, string>,
  graphql_query?: string, body_format?: string, files?: unknown[] }
export type SavedPlan = { test_name?: string, target_base_url?: string, goal?: string, test_intent?: string | null,
  scenarios?: { steps?: PlanStep[] }[], load_profile?: { stages?: { duration_seconds?: number, target_users?: number }[],
    target_request_rate?: number | null, arrival_rate?: number | null, pre_allocated_vus?: number },
  thresholds?: { metric: string, op: string, value: number }[], success_criteria?: (string | { text?: string })[],
  data_file?: { data_file_id?: string | null, filename: string, fields: string[], row_count?: number, row_mode?: string } | null }

const INTENTS = ['release', 'peak', 'breaking_point', 'spike', 'endurance', 'rate_limit', 'smoke']
const SIGN_IN_HEADER = /^(authorization|cookie)$/i

/** A saved test as Quick start state, so it reopens on the page it was made on. Null when the test
 * has something Quick start cannot show (GraphQL, form or file uploads, other methods): the Manual form opens instead. */
export function stateFromPlan(plan: SavedPlan): Record<string, unknown> | null {
  if (!plan.test_intent || !INTENTS.includes(plan.test_intent)) return null
  const seen = new Set<string>(), steps: Step[] = []
  for (const s of (plan.scenarios || []).flatMap(journey => journey.steps || [])) {
    if (!METHODS.includes(s.method as Step['method']) || s.graphql_query || s.files?.length || (s.body_format && s.body_format !== 'json')) return null
    const query = new URLSearchParams(s.query_params || {}).toString()
    const path = s.path + (query ? (s.path.includes('?') ? '&' : '?') + query : '')
    if (seen.has(s.method + ' ' + path)) continue
    seen.add(s.method + ' ' + path)
    const headers = Object.fromEntries(Object.entries(s.headers || {}).filter(([k]) => !SIGN_IN_HEADER.test(k)))
    steps.push(stepFromRead({ method: s.method, path, body: s.body ?? null, headers, why: '' }))
  }
  if (!steps.length) return null
  const profile = plan.load_profile || {}, stages = profile.stages || []
  const users = Math.max(0, ...stages.map(st => st.target_users || 0)) || profile.pre_allocated_vus || 1
  const seconds = stages.reduce((sum, st) => sum + (st.duration_seconds || 0), 0) || 60
  const criteria = (plan.success_criteria || []).map(c => typeof c === 'string' ? c : c.text || '').filter(Boolean)
  const rules = (plan.thresholds || []).map(t => t.metric === 'error_rate'
    ? (t.value === 0 ? 'No errors' : `Error rate below ${+(t.value * 100).toPrecision(6)}%`)
    : /^p\d+_ms$/.test(t.metric) ? `${t.metric.replace('_ms', '')} under ${t.value} ms` : '').filter(Boolean)
  const file = plan.data_file
  return {
    name: plan.test_name || '', target: plan.target_base_url || '', purpose: plan.test_intent, steps,
    must: (criteria.length ? criteria : rules).join('\n'), rate: profile.target_request_rate || profile.arrival_rate || 50, users, seconds,
    data: file?.data_file_id ? { data_file_id: file.data_file_id, filename: file.filename, fields: file.fields, row_count: file.row_count || 0, sample_rows: [], mode: file.row_mode || 'random' } : null,
    setupNotes: plan.goal || '', text: plan.goal || '', found: true, drafted: true, fromPlan: true,
  }
}
