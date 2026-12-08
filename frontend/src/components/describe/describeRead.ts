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
