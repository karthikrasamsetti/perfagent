/* F8: project environments and the secret store, as the browser sees them.

   Values are write-only. Nothing here reads a value back from the server: the API sends
   names, scopes, versions and dates, and the UI says "set". A value typed into a form is
   sent once and the field is cleared. */
import { useEffect, useSyncExternalStore } from 'react'
import { ApiError, requestJson } from '../api/client'

export const SECRET_NAME = /^[A-Z][A-Z0-9_]{0,39}$/
export const SECRET_NAME_RULE = 'Use capital letters, digits and _, starting with a letter; at most 40 characters.'
export const FILL_PREFIX = 'PERF_FILL_'
/** What the plan and draft APIs send in place of a client secret saved as plain text (B-4). */
export const KEPT_CLIENT_SECRET = '${kept:client_secret}'
/** Where environment presets lived before F8: this browser only. */
export const BROWSER_PRESETS_KEY = 'perfagent.environments'
export const SECRETS_CHANGED = 'perfagent:secrets-changed'
export const MAX_VALUE_CHARS = 8000

export type ProjectEnvironment = {
  id: string, name: string, target_base_url: string, extra_origins: string[], data_file_id: string | null,
  max_users: number | null, max_rps: number | null, production: boolean, created_at?: string | null, updated_at?: string | null,
}
export type ProjectSecret = {
  id: string, name: string, environment_id: string, purpose: string, version: number,
  created_at?: string | null, updated_at?: string | null,
}
export type StoreState = { ready: boolean, detail: string | null }
export type SecretList = { secrets: ProjectSecret[], store: StoreState }
export type EnvironmentInput = {
  name: string, target_base_url: string, extra_origins: string[], data_file_id: string,
  max_users: number | null, max_rps: number | null, production: boolean,
}

const json = (method: string, body: unknown): RequestInit =>
  ({ method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
const project = (projectId: string) => '/api/projects/' + encodeURIComponent(projectId)
export const environmentsPath = (projectId: string, id?: string) =>
  project(projectId) + '/environments' + (id ? '/' + encodeURIComponent(id) : '')
export const secretsPath = (projectId: string, id?: string) =>
  project(projectId) + '/secrets' + (id ? '/' + encodeURIComponent(id) : '')

// ---- references -------------------------------------------------------------------------

export const secretReference = (name: string) => '${secret:' + name + '}'
/** A `.env` value, by its name with or without PERF_FILL_. */
export const envReference = (name: string) => '${env:' + FILL_PREFIX + name.replace(/^PERF_FILL_/, '') + '}'

const WHOLE = /^\$\{(?:secret:([A-Z][A-Z0-9_]{0,39})|env:PERF_FILL_([A-Z0-9_]{1,40}))\}$/

/** The store or `.env` name when the value is exactly one reference. */
export function wholeReference(value: unknown): { kind: 'secret' | 'env', name: string } | null {
  if (typeof value !== 'string') return null
  const match = value.match(WHOLE)
  if (!match) return null
  return match[1] ? { kind: 'secret', name: match[1] } : { kind: 'env', name: match[2] }
}

/** Put `insert` in place of the selected text; the caret lands after it. */
export function insertAt(text: string, start: number | null | undefined, end: number | null | undefined, insert: string) {
  const from = Math.max(0, Math.min(start ?? text.length, text.length))
  const to = Math.max(from, Math.min(end ?? from, text.length))
  return { text: text.slice(0, from) + insert + text.slice(to), caret: from + insert.length }
}

export type ClientSecretChoice =
  | { kind: 'empty' } | { kind: 'store', name: string } | { kind: 'env', name: string } | { kind: 'kept' } | { kind: 'plain' }

/** Where a plan's OAuth client secret comes from. Kept and plain values can move to the store. */
export function clientSecretChoice(value: unknown): ClientSecretChoice {
  if (typeof value !== 'string' || !value) return { kind: 'empty' }
  if (value === KEPT_CLIENT_SECRET) return { kind: 'kept' }
  const reference = wholeReference(value)
  if (reference) return reference.kind === 'secret' ? { kind: 'store', name: reference.name } : { kind: 'env', name: reference.name }
  return { kind: 'plain' }
}

// ---- Move to secret store (adopt) --------------------------------------------------------

/** auth.client_secret, headers.<name> or scenarios.<i>.steps.<j>.headers.<name>. */
export type AdoptField = 'auth.client_secret' | `headers.${string}` | `scenarios.${number}.steps.${number}.headers.${string}`
export type AdoptRequest = { plan_id: string, field: AdoptField, name: string, environment_id: string }
// The adopt route arrives with batch B4, so its types are kept here until schema.d.ts has it.
export type AdoptResult = { plan_id: string, field: string, reference: string, secret: ProjectSecret }

export function adoptCall(projectId: string, body: AdoptRequest): { url: string, init: RequestInit } {
  return { url: secretsPath(projectId) + '/adopt', init: json('POST', body) }
}

/** The server reads the plain value from the saved plan; the browser never sends it. */
export async function adoptSecret(projectId: string, body: AdoptRequest): Promise<AdoptResult> {
  const { url, init } = adoptCall(projectId, body)
  const result = await requestJson<AdoptResult>(url, init)
  announceSecretsChanged(projectId)
  return result
}

/** A name for a moved value: the header name or CLIENT_SECRET, in the store's spelling. */
export function suggestedName(field: string): string {
  const last = field === 'auth.client_secret' ? 'CLIENT_SECRET' : field.split('.').pop() || 'SECRET'
  const name = last.toUpperCase().replace(/[^A-Z0-9]+/g, '_').replace(/^[^A-Z]+/, '').replace(/_+$/, '').slice(0, 40)
  return SECRET_NAME.test(name) ? name : 'SECRET'
}

// ---- production confirmation and run refusals ----------------------------------------------

export type ConfirmationNeeded = { environment: string, message: string }

/** The 409 a full or smoke run gets on a production environment, or null. */
export function confirmationNeeded(status: number, detail: unknown): ConfirmationNeeded | null {
  if (status !== 409 || !detail || typeof detail !== 'object') return null
  const value = detail as { needs_confirmation?: unknown, environment?: unknown, message?: unknown }
  if (value.needs_confirmation !== true || typeof value.environment !== 'string' || !value.environment) return null
  return {
    environment: value.environment,
    message: typeof value.message === 'string' && value.message
      ? value.message : value.environment + ' is a production environment. Type its name to start the run.',
  }
}

export function confirmationFromError(error: unknown): ConfirmationNeeded | null {
  return error instanceof ApiError ? confirmationNeeded(error.status, error.detail) : null
}

/** The typed name must match exactly, case included. */
export const confirmationMatches = (typed: string, environment: string) => Boolean(environment) && typed === environment

/** Why a run did not start, in words: the server's detail, never "[object Object]". */
export function runRefusal(status: number, data: unknown): string {
  const detail = (data as { detail?: unknown } | null)?.detail
  if (typeof detail === 'string' && detail.trim()) return detail.trim()
  if (detail && typeof detail === 'object' && !Array.isArray(detail)) {
    const message = (detail as { message?: unknown }).message
    if (typeof message === 'string' && message.trim()) return message.trim()
  }
  if (Array.isArray(detail)) {
    const messages = detail.map(item => (item as { msg?: unknown })?.msg).filter((msg): msg is string => typeof msg === 'string' && !!msg)
    if (messages.length) return messages.join(' ')
  }
  if (status === 403) return 'You do not have permission to start this run.'
  if (status >= 500) return 'The server could not start the run. Try again.'
  return 'The run could not start.'
}

// ---- browser presets (before F8) ----------------------------------------------------------

export type BrowserPresets = Record<string, { target: string }>

export function browserPresets(storage: Pick<Storage, 'getItem'> | null = safeStorage()): BrowserPresets {
  try {
    const saved = JSON.parse(storage?.getItem(BROWSER_PRESETS_KEY) || '{}')
    if (!saved || typeof saved !== 'object' || Array.isArray(saved)) return {}
    return Object.fromEntries(Object.entries(saved).filter(([name, entry]) =>
      name.trim() && typeof (entry as { target?: unknown })?.target === 'string')) as BrowserPresets
  } catch { return {} }
}

export function forgetBrowserPresets(storage: Pick<Storage, 'removeItem'> | null = safeStorage()) {
  try { storage?.removeItem(BROWSER_PRESETS_KEY) } catch { /* nothing to forget */ }
}

function safeStorage(): Storage | null {
  try { return typeof localStorage === 'undefined' ? null : localStorage } catch { return null }
}

export type ImportResult = { created: string[], skipped: { name: string, reason: string }[] }

export function importCall(projectId: string, presets: BrowserPresets): { url: string, init: RequestInit } {
  const body = Object.fromEntries(Object.entries(presets).map(([name, entry]) => [name, { target: entry.target }]))
  return { url: environmentsPath(projectId) + '/import', init: json('POST', { presets: body }) }
}

export function importSummary(result: ImportResult): string {
  const added = result.created.length
    ? 'Added ' + result.created.join(', ') + '.' : 'No environments were added.'
  const skipped = result.skipped.map(item => item.name + ': ' + item.reason.replace(/\.?$/, '.')).join(' ')
  return skipped ? added + ' Skipped ' + skipped : added
}

// ---- environment form ---------------------------------------------------------------------

export type EnvironmentDraft = {
  name: string, target: string, origins: string, dataFileId: string, maxUsers: string, maxRps: string, production: boolean,
}
export const EMPTY_DRAFT: EnvironmentDraft = { name: '', target: '', origins: '', dataFileId: '', maxUsers: '', maxRps: '', production: false }

export function draftOf(environment: ProjectEnvironment): EnvironmentDraft {
  return {
    name: environment.name, target: environment.target_base_url, origins: environment.extra_origins.join('\n'),
    dataFileId: environment.data_file_id || '', maxUsers: environment.max_users == null ? '' : String(environment.max_users),
    maxRps: environment.max_rps == null ? '' : String(environment.max_rps), production: environment.production,
  }
}

function limit(text: string, what: string): number | null | string {
  const value = text.trim()
  if (!value) return null
  const number = Number(value)
  return Number.isInteger(number) && number >= 1 && number <= 100000 ? number : what + ' must be a whole number from 1 to 100,000, or empty for no limit.'
}

/** The form as the API body, or the first problem in plain words. */
export function environmentInput(draft: EnvironmentDraft): { input: EnvironmentInput } | { problem: string, field: keyof EnvironmentDraft } {
  const name = draft.name.trim().replace(/\s+/g, ' ')
  if (!name) return { problem: 'Name the environment, for example Staging.', field: 'name' }
  if (name.length > 40) return { problem: 'Environment names are 40 characters or fewer.', field: 'name' }
  const target = draft.target.trim()
  if (!/^https?:\/\/[^\s/]+/i.test(target)) return { problem: 'Enter the full target address, starting with http:// or https://.', field: 'target' }
  const origins = draft.origins.split(/[\s,]+/).map(item => item.trim()).filter(Boolean)
  if (origins.some(origin => !/^https?:\/\/[^\s/]+/i.test(origin))) {
    return { problem: 'Each sign-in address starts with http:// or https://, for example https://login.example.com.', field: 'origins' }
  }
  if (origins.length > 5) return { problem: 'An environment can have at most 5 sign-in addresses.', field: 'origins' }
  const maxUsers = limit(draft.maxUsers, 'Max users')
  if (typeof maxUsers === 'string') return { problem: maxUsers, field: 'maxUsers' }
  const maxRps = limit(draft.maxRps, 'Max requests per second')
  if (typeof maxRps === 'string') return { problem: maxRps, field: 'maxRps' }
  return { input: { name, target_base_url: target, extra_origins: origins, data_file_id: draft.dataFileId, max_users: maxUsers, max_rps: maxRps, production: draft.production } }
}

export type SecretGroup = { id: string, title: string, environment: ProjectEnvironment | null, secrets: ProjectSecret[] }

/** One group per environment, then "Every environment" for project-wide secrets. */
export function secretGroups(environments: ProjectEnvironment[], secrets: ProjectSecret[]): SecretGroup[] {
  const byName = (a: ProjectSecret, b: ProjectSecret) => a.name.localeCompare(b.name)
  return [
    ...environments.map(environment => ({
      id: environment.id, title: environment.name, environment,
      secrets: secrets.filter(secret => secret.environment_id === environment.id).sort(byName),
    })),
    { id: '', title: 'Every environment', environment: null, secrets: secrets.filter(secret => !secret.environment_id).sort(byName) },
  ]
}

export function secretNameProblem(name: string): string {
  return SECRET_NAME.test(name) ? '' : SECRET_NAME_RULE
}

export function secretValueProblem(value: string): string {
  return value.length >= 1 && value.length <= MAX_VALUE_CHARS ? '' : 'Enter a value of 1 to 8,000 characters.'
}

/** Org admins and owners write; a local workspace has no organization, so its one user can. */
export function canEditSecrets(me: { mode?: string, organization?: { role?: string } | null } | null): boolean {
  if (!me || me.mode !== 'managed') return true
  const role = me.organization?.role
  return role === 'admin' || role === 'owner'
}

// ---- the project's secret names, shared by every picker ------------------------------------

type NamesEntry = { projectId: string, names: string[], loading: boolean, failed: boolean }
const EMPTY_NAMES: NamesEntry = { projectId: '', names: [], loading: false, failed: false }
let namesEntry: NamesEntry = EMPTY_NAMES
let namesRequest = 0
const nameListeners = new Set<() => void>()

function setNames(next: NamesEntry) {
  namesEntry = next
  nameListeners.forEach(listener => listener())
}

/** Names of secrets a test can use (purpose request), sorted, without repeats. */
export function requestSecretNames(secrets: ProjectSecret[]): string[] {
  return [...new Set(secrets.filter(secret => (secret.purpose || 'request') === 'request').map(secret => secret.name))].sort()
}

export async function loadSecretNames(projectId: string): Promise<string[]> {
  if (!projectId) { setNames(EMPTY_NAMES); return [] }
  const ticket = ++namesRequest
  setNames({ ...namesEntry, projectId, loading: true, names: namesEntry.projectId === projectId ? namesEntry.names : [] })
  try {
    const list = await requestJson<SecretList>(secretsPath(projectId), { cache: 'no-store' })
    const names = requestSecretNames(list.secrets || [])
    if (ticket === namesRequest) setNames({ projectId, names, loading: false, failed: false })
    return names
  } catch {
    if (ticket === namesRequest) setNames({ projectId, names: [], loading: false, failed: true })
    return []
  }
}

export function secretNamesSnapshot(projectId: string): string[] {
  return namesEntry.projectId === projectId ? namesEntry.names : []
}

export function announceSecretsChanged(projectId: string) {
  if (namesEntry.projectId === projectId) void loadSecretNames(projectId)
  if (typeof window !== 'undefined') window.dispatchEvent(new CustomEvent(SECRETS_CHANGED, { detail: { projectId } }))
}

const subscribeNames = (listener: () => void) => { nameListeners.add(listener); return () => { nameListeners.delete(listener) } }
const namesSnapshot = () => namesEntry

/** The project's secret names; loads them once per project. */
export function useSecretNames(projectId: string): NamesEntry {
  const entry = useSyncExternalStore(subscribeNames, namesSnapshot, namesSnapshot)
  useEffect(() => {
    if (projectId && namesEntry.projectId !== projectId) void loadSecretNames(projectId)
  }, [projectId])
  return entry.projectId === projectId ? entry : { ...EMPTY_NAMES, projectId, loading: Boolean(projectId) }
}

// ---- the project's environments, for Review's "Saved environments" ----------------------

let environmentsEntry: { projectId: string, list: ProjectEnvironment[], at: number } = { projectId: '', list: [], at: 0 }

export async function loadProjectEnvironments(projectId: string): Promise<ProjectEnvironment[]> {
  if (!projectId) { environmentsEntry = { projectId: '', list: [], at: 0 }; return [] }
  const result = await requestJson<{ environments: ProjectEnvironment[] }>(environmentsPath(projectId), { cache: 'no-store' })
  const list = Array.isArray(result?.environments) ? result.environments : []
  environmentsEntry = { projectId, list, at: Date.now() }
  return list
}

/** Whether the project's environments were read in the last `ms` milliseconds. */
export function projectEnvironmentsFresh(projectId: string, ms = 30_000): boolean {
  return environmentsEntry.projectId === projectId && Date.now() - environmentsEntry.at < ms
}

export function projectEnvironmentsSnapshot(projectId: string): ProjectEnvironment[] {
  return environmentsEntry.projectId === projectId ? environmentsEntry.list : []
}

export function rememberProjectEnvironments(projectId: string, list: ProjectEnvironment[]) {
  environmentsEntry = { projectId, list, at: Date.now() }
}

// ---- starting a run that may need the typed environment name -------------------------------

export type AskConfirmation = (needed: ConfirmationNeeded) => Promise<string | null>

/** Start a run; on a production 409 ask for the name and retry with confirm_environment.
    The retry happens only with a name that matches exactly. Null means the person cancelled. */
export async function startWithConfirmation<T>(start: (confirmEnvironment?: string) => Promise<T>, ask: AskConfirmation): Promise<T | null> {
  let confirm: string | undefined
  for (let attempt = 0; attempt < 3; attempt++) {
    try {
      return await start(confirm)
    } catch (error) {
      const needed = confirmationFromError(error)
      if (!needed) throw error
      const typed = await ask(needed)
      if (typed === null || !confirmationMatches(typed, needed.environment)) return null
      confirm = typed
    }
  }
  return null
}

// ---- the dialog's queue: the controller asks, the React dialog answers ----------------------

type Pending = ConfirmationNeeded & { resolve: (typed: string | null) => void }
let pendingConfirmation: Pending | null = null
const confirmationListeners = new Set<() => void>()
const emitConfirmation = () => confirmationListeners.forEach(listener => listener())

export const askProductionConfirmation: AskConfirmation = needed => new Promise(resolve => {
  pendingConfirmation?.resolve(null)
  pendingConfirmation = { ...needed, resolve }
  emitConfirmation()
})

/** The dialog's answer: a matching name starts the run; anything else counts as Cancel. */
export function answerProductionConfirmation(typed: string | null) {
  const pending = pendingConfirmation
  if (!pending) return
  pendingConfirmation = null
  pending.resolve(typed !== null && confirmationMatches(typed, pending.environment) ? typed : null)
  emitConfirmation()
}

const subscribeConfirmation = (listener: () => void) => {
  confirmationListeners.add(listener)
  return () => { confirmationListeners.delete(listener) }
}
const confirmationSnapshot = (): ConfirmationNeeded | null => pendingConfirmation

export function useProductionConfirmation(): ConfirmationNeeded | null {
  return useSyncExternalStore(subscribeConfirmation, confirmationSnapshot, confirmationSnapshot)
}
