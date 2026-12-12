/* Pure rules for where request values come from (Describe redesign P3). No DOM or controller imports, so they can be unit tested. */
export type Source =
  | { kind: 'keep' } | { kind: 'data', column: string }
  | { kind: 'gen', gen: Gen, a?: string, b?: string } | { kind: 'resp', name: string }
export type Gen = 'randomEmail' | 'uuid' | 'randomInt' | 'randomString' | 'timestamp' | 'sequential' | 'randomFrom'
export type Check = { kind: 'status', value: string }
  | { kind: 'json_path', path: string, op: 'exists' | 'eq' | 'ne' | 'gt' | 'lt', value?: string }
  | { kind: 'body_contains' | 'not_contains', value: string }
export type DataFile = { data_file_id: string, filename: string, fields: string[], row_count: number, sample_rows: Record<string, unknown>[], mode: string }
export type Step = { method: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE', path: string, body: string,
  sources: Record<string, Source>, checks: Check[], headers: [string, string][], why: Record<string, string>,
  /** Why PerfAgent suggested this request (Describe read). */
  reason?: string,
  /** The request worked when PerfAgent tried it on the site. */
  confirmed?: boolean,
  /** What the API description says about the reply; passed to the planner so it can capture values. */
  evidence?: StepEvidence }
export type StepEvidence = { description?: string, response_fields?: string[], expected_statuses?: number[],
  assertions?: Record<string, unknown>[], query_params?: Record<string, string> }

export const GENS: [Gen, string][] = [['randomEmail', 'Random test email'], ['uuid', 'Unique ID (UUID)'], ['randomInt', 'Number between'],
  ['randomString', 'Random text'], ['timestamp', 'Current time'], ['sequential', 'Counter, unique per user'], ['randomFrom', 'One of a list']]
export const TRY_GENERATORS: Partial<Record<Gen, string>> = { uuid: 'uuid', randomEmail: 'randomEmail', timestamp: 'timestamp' }
export const UNIQUE = /email|username|idempot|reference|order_?id|nonce|request_?id|signup|sku_code/i
export const SECRET = /pass|secret|token|api_?key/i

/** Leaves of a JSON object as [dotted path, value]. */
export function leaves(value: unknown, prefix = ''): [string, unknown][] {
  if (value && typeof value === 'object' && !Array.isArray(value))
    return Object.entries(value).flatMap(([k, v]) => leaves(v, prefix ? prefix + '.' + k : k))
  return prefix ? [[prefix, value]] : []
}
export function parseBody(text: string): Record<string, unknown> | null {
  if (!text.trim()) return null
  try { const v = JSON.parse(text); return v && typeof v === 'object' && !Array.isArray(v) ? v : null } catch { return null }
}

/** A suggested source for one field, with the reason shown as "Why this?". */
/** A request that signs in to an existing account (not one that creates an account). */
export const SIGN_IN_PATH = /(log-?in|sign-?in|auth\/token|session)(?!.*(sign-?up|register))/i

export function suggestSource(path: string, value: unknown, method: string, earlierPaths: string[], data: DataFile | null, path0 = ''): [Source, string] {
  const key = path.split('.').pop()!.toLowerCase()
  const column = data?.fields.find(f => f.toLowerCase() === key)
  if (column) return [{ kind: 'data', column }, `Your data file has a “${column}” column, so each user sends its own row.`]
  const noun = key.replace(/(_id|id|_uuid|_ref)$/, '')
  if (/(_id|id)$/.test(key) && noun && earlierPaths.some(p => p.toLowerCase().includes(noun)))
    return [{ kind: 'resp', name: key }, `An earlier request (${earlierPaths.find(p => p.toLowerCase().includes(noun))}) returns ${noun} items, so the value is taken from its reply.`]
  if (/idempot|request_?id|nonce|uuid|reference/.test(key)) return [{ kind: 'gen', gen: 'uuid' }, 'Must be different on every request, so a unique ID is generated.']
  if (/email|user(name)?|login|password/.test(key) && SIGN_IN_PATH.test(path0)) return [{ kind: 'keep' }, 'Signing in needs a real account. Attach a data file of test accounts so each user signs in as its own account.']
  if (/email/.test(key) && method !== 'GET') return [{ kind: 'gen', gen: 'randomEmail' }, 'Sites usually reject a repeated email, so each request gets a new test email.']
  if (/^(quantity|qty|count)$/.test(key)) return [{ kind: 'gen', gen: 'randomInt', a: '1', b: '3' }, 'A small varying number makes requests less identical.']
  return [{ kind: 'keep' }, typeof value === 'string' && SECRET.test(key) ? 'Sent as written. Use a data file for real accounts.' : 'Sent as written in the example.']
}

export function sourceToken(source: Source): string | null {
  if (source.kind === 'data') return '${' + source.column + '}'
  if (source.kind === 'resp') return '${' + source.name + '}'
  if (source.kind === 'gen') {
    if (source.gen === 'randomInt') return '${randomInt(' + (source.a || '1') + ',' + (source.b || '10') + ')}'
    if (source.gen === 'randomString') return '${randomString(' + (source.a || '8') + ')}'
    if (source.gen === 'randomFrom') return '${randomFrom(' + (source.a || 'a,b').replace(/\s+/g, '') + ')}'
    return '${' + source.gen + '}'
  }
  return null
}

/** The body for Try one request: generated and data-file values become tokens the server fills;
 *  values from earlier replies keep their example value (they only exist during the test). */
export function tryBody(step: Step): Record<string, unknown> | null {
  return bodyWithSources({ ...step, sources: Object.fromEntries(Object.entries(step.sources).filter(([, source]) => source.kind !== 'resp')) })
}

/** The step with PerfAgent's suggestion filled in for every field the tester did not set. */
export function withSuggested(step: Step, earlierPaths: string[], data: DataFile | null): Step {
  const body = parseBody(step.body)
  if (!body) return step
  const sources = { ...step.sources }
  for (const [path, value] of leaves(body)) if (!sources[path]) sources[path] = suggestSource(path, value, step.method, earlierPaths, data, step.path)[0]
  return { ...step, sources }
}

/** The example body with every chosen source written in as a plan token. */
export function bodyWithSources(step: Step): Record<string, unknown> | null {
  const body = parseBody(step.body)
  if (!body) return null
  const copy = JSON.parse(JSON.stringify(body))
  for (const [path, source] of Object.entries(step.sources)) {
    const token = sourceToken(source)
    if (!token) continue
    const keys = path.split('.'), last = keys.pop()!
    const parent = keys.reduce((node, k) => (node && typeof node === 'object' ? node[k] : undefined), copy)
    if (parent && typeof parent === 'object' && last in parent) parent[last] = token
  }
  return copy
}
