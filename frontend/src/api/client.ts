import type { components } from './schema'

export type ProjectInput = components['schemas']['ProjectBody']
export type Project = ProjectInput & { project_id: string; created_at?: string; tests?: number }
export type PlanInput = components['schemas']['PlanRequest']
export type WorkloadInput = components['schemas']['WorkloadBody']
export type RunInput = components['schemas']['RunOptions']

export class ApiError extends Error {
  /** The server's detail when it is an object, such as a production run's needs_confirmation answer. */
  constructor(public status: number, message: string, public detail?: unknown) { super(message); this.name = 'ApiError' }
}

/* Several parts of one page read the project list, the workspace session, a project's
   tests, a script's readiness and the usage total at the same moment. Those reads share
   one request: a caller gets the answer of a request that is still running or finished
   less than SHARED_FOR_MS ago. Each caller gets its own copy,
   and its own signal only stops its own wait. Any change sent through requestJson, and any
   workspace update, forgets the shared answers, so a change is always followed by a fresh
   read. Failed reads are never shared afterwards. */
const SHARED_URLS = new Set(['/api/projects', '/api/workspace/session', '/api/usage/total'])
const SHARED_PATTERNS = [/^\/api\/plans\?project_id=[^&]+$/, /^\/api\/scripts\/[^/?]+\/readiness$/]
export const SHARED_FOR_MS = 1000
type Shared = { promise: Promise<unknown>; settledAt?: number }
const shared = new Map<string, Shared>()

export function forgetSharedRequests() { shared.clear() }

function isSharedRead(url: string, options: RequestInit) {
  const method = (options.method || 'GET').toUpperCase()
  return (SHARED_URLS.has(url) || SHARED_PATTERNS.some(pattern => pattern.test(url))) && method === 'GET' && !options.body && !options.headers && options.cache !== 'no-store'
}

function aborted(signal: AbortSignal) {
  return signal.reason ?? new DOMException('The request was stopped.', 'AbortError')
}

function sharedRead<T>(url: string, signal?: AbortSignal | null): Promise<T> {
  if (signal?.aborted) return Promise.reject(aborted(signal))
  let entry = shared.get(url)
  if (!entry || (entry.settledAt !== undefined && Date.now() - entry.settledAt > SHARED_FOR_MS)) {
    const fresh: Shared = { promise: Promise.resolve() }
    fresh.promise = fetchJson(url, {}).then(
      value => { fresh.settledAt = Date.now(); return value },
      error => { if (shared.get(url) === fresh) shared.delete(url); throw error },
    )
    shared.set(url, fresh)
    entry = fresh
  }
  const copy = entry.promise.then(value => structuredClone(value) as T)
  if (!signal) return copy
  return new Promise<T>((resolve, reject) => {
    const stop = () => reject(aborted(signal))
    signal.addEventListener('abort', stop, { once: true })
    copy.then(
      value => { signal.removeEventListener('abort', stop); resolve(value) },
      error => { signal.removeEventListener('abort', stop); reject(error) },
    )
  })
}

export async function requestJson<T>(url: string, options: RequestInit = {}): Promise<T> {
  if (!url.startsWith('/api/')) throw new Error('API requests must use the application API.')
  if (isSharedRead(url, options)) return sharedRead<T>(url, options.signal)
  const method = (options.method || 'GET').toUpperCase()
  if (method === 'GET' || method === 'HEAD') return fetchJson<T>(url, options)
  forgetSharedRequests()
  try { return await fetchJson<T>(url, options) }
  finally { forgetSharedRequests() }
}

async function fetchJson<T>(url: string, options: RequestInit): Promise<T> {
  const response = await fetch(url, { ...options, credentials: 'same-origin' })
  let data: unknown
  try { data = await response.json() }
  catch { throw new ApiError(response.status, 'The server returned an unreadable response. Please retry.') }
  if (!response.ok) {
    const detail = (data as { detail?: unknown })?.detail
    const message = detail && typeof detail === 'object' && !Array.isArray(detail) ? (detail as { message?: unknown }).message : undefined
    throw new ApiError(response.status, typeof detail === 'string' ? detail
      : typeof message === 'string' && message ? message
      : validationMessage(detail) || 'The request failed. Check the form values and retry.', detail)
  }
  return data as T
}

const FIELD_NAMES: Record<string, string> = {
  target_url: 'Target URL', repo_url: 'Repository URL', name: 'Name', description: 'Description',
  environment: 'Environment', branch: 'Branch', framework_name: 'Framework folder', default_runner: 'Default runner', ci: 'CI',
  idp_origins: 'Sign-in sites', token_field: 'Token field', client_secret: 'Client secret', target_base_url: 'Site address',
}
const PLACES: Record<string, string> = { journeys: 'Browser journey', scenarios: 'Journey', steps: 'step', thresholds: 'Pass rule', pages: 'Page' }

/** Where in a plan an error is: ["load_model", "scenarios", 0, "steps", 1, "path"] -> "Journey 1, step 2". */
function planPlace(loc: unknown[]): string {
  const words = loc.flatMap((part, i) => typeof loc[i + 1] === 'number' && PLACES[String(part)] ? [PLACES[String(part)] + ' ' + ((loc[i + 1] as number) + 1)] : [])
  return words.join(', ').replace(/^\w/, letter => letter.toUpperCase())
}

/** A plan the server rejects, as one sentence ending in one full stop. */
export function planRejectedMessage(message: string): string {
  const text = message.trim().replace(/\.+$/, '') || 'A value is not valid'
  return 'The server cannot accept this plan yet. ' + text + '.'
}

/* FastAPI validation errors name the field and the problem. Only the field and the message are
   shown: the submitted value is never echoed, because it may hold a secret. */
export function validationMessage(detail: unknown) {
  if (!Array.isArray(detail)) return ''
  const lines = detail.flatMap(item => {
    if (!item || typeof item !== 'object') return []
    const { loc, msg } = item as { loc?: unknown; msg?: unknown }
    if (typeof msg !== 'string' || !msg.trim()) return []
    const key = Array.isArray(loc) ? String(loc[loc.length - 1] ?? '') : ''
    const field = (Array.isArray(loc) && planPlace(loc)) || FIELD_NAMES[key] || (key && !/^\d+$/.test(key) && key !== 'body'
      ? key.replace(/_/g, ' ').replace(/^\w/, letter => letter.toUpperCase()) : '')
    const message = msg.replace(/^Value error,\s*/i, '').replace(/^\w/, letter => letter.toUpperCase())
    return [(field ? field + ': ' : '') + message.replace(/\.?$/, '.')]
  })
  return [...new Set(lines)].join(' ')
}

const json = (body: unknown): RequestInit => ({ headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
export const api = {
  projects: {
    list: (signal?: AbortSignal) => requestJson<{ projects: Project[] }>('/api/projects', { signal }),
    create: (body: ProjectInput) => requestJson<Project>('/api/projects', { ...json(body), method: 'POST' }),
    update: (id: string, body: ProjectInput) => requestJson<Project>(`/api/projects/${encodeURIComponent(id)}`, { ...json(body), method: 'PUT' }),
  },
  plan: (body: PlanInput) => requestJson('/api/plan', { ...json(body), method: 'POST' }),
  saveWorkload: (id: string, body: WorkloadInput) => requestJson(`/api/plans/${encodeURIComponent(id)}/workloads`, { ...json(body), method: 'POST' }),
  run: (id: string, body: RunInput) => requestJson(`/api/scripts/${encodeURIComponent(id)}/run`, { ...json(body), method: 'POST' }),
}
