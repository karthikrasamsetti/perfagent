import type { components } from './schema'

export type ProjectInput = components['schemas']['ProjectBody']
export type Project = ProjectInput & { project_id: string; created_at?: string; tests?: number }
export type PlanInput = components['schemas']['PlanRequest']
export type WorkloadInput = components['schemas']['WorkloadBody']
export type RunInput = components['schemas']['RunOptions']

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); this.name = 'ApiError' }
}

export async function requestJson<T>(url: string, options: RequestInit = {}): Promise<T> {
  if (!url.startsWith('/api/')) throw new Error('API requests must use the application API.')
  const response = await fetch(url, { ...options, credentials: 'same-origin' })
  let data: unknown
  try { data = await response.json() }
  catch { throw new ApiError(response.status, 'The server returned an unreadable response. Please retry.') }
  if (!response.ok) {
    const detail = (data as { detail?: unknown })?.detail
    throw new ApiError(response.status, typeof detail === 'string' ? detail
      : validationMessage(detail) || 'The request failed. Check the form values and retry.')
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
