import { responseCheckLabel } from '../copy'
/* Plain functions behind the Review step: where each request value comes from,
   which values a step saves for later, readable check labels, and step status. */

export type Json = null | boolean | number | string | Json[] | { [key: string]: Json }
export type Assertion = { kind: string, op?: string, path?: string, value?: string }
export type BodyFormat = 'json' | 'form' | 'multipart' | 'raw'
export type FilePart = { field: string, filename: string, content_type: string, content: string, encoding?: 'text' | 'base64' }
export type Capture = { var: string, source?: string, path?: string, pick?: 'value' | 'random', item_field?: string, inferred?: boolean }
/** Send a step again until a condition on its response holds (a check-like condition). */
export type WaitUntil = Assertion & { max_attempts?: number, interval_seconds?: number }
/** OAuth2 client-credentials sign-in helper for the whole test. */
export type SignInHelper = {
  kind?: 'client_credentials', token_url: string, client_id: string, client_secret: string, scope?: string,
  send_credentials?: 'body' | 'basic', token_field?: string, expires_field?: string,
  default_lifetime_seconds?: number, refresh_before_seconds?: number, var?: string, add_header?: boolean,
}
/** F6: test accounts sign in (the app's own sign-in or an OIDC password grant), optionally with a TOTP code. */
export type AccountSignIn = {
  kind: 'sign_in', url: string, body_format?: 'json' | 'form', fields: Record<string, string>,
  token_field?: string, expires_field?: string, default_lifetime_seconds?: number, refresh_before_seconds?: number,
  refresh_url?: string, refresh_token_field?: string,
  mfa?: { url: string, ticket_field?: string, send_ticket_as?: string, code_field?: string, seed: string } | null,
  session?: 'per_user' | 'pool' | 'shared', pool_size?: number, rate_per_second?: number, var?: string, add_header?: boolean,
}
export type SignInStep = { kind: string, path?: string, selector?: string, value?: string, key?: string, text?: string, navigates?: boolean }
/** F6: Chrome signs accounts in on a single sign-on page before the test; the load sends their sessions. */
export type BrowserSignIn = {
  kind: 'browser_capture', steps: SignInStep[], idp_origins?: string[],
  store?: 'local_storage' | 'session_storage' | 'cookie', key: string, token_field?: string, send_as?: 'bearer' | 'cookie',
  session?: 'pool' | 'shared', pool_size?: number, rate_per_second?: number, lifetime_seconds?: number, var?: string, add_header?: boolean,
}
export type AuthHelper = SignInHelper | AccountSignIn | BrowserSignIn
/** F6: the header the client gave so their bot protection lets the load through. Names only. */
export type BypassHeader = { name: string, env: string }

/** A PERF_FILL_* name: where hidden values (passwords, seeds, bypass values) are read from. */
export const HIDDEN_NAME = /^PERF_FILL_[A-Z0-9_]{1,40}$/

/** Turn typed text into a hidden-value name: "bot bypass" -> PERF_FILL_BOT_BYPASS. */
export function hiddenName(text: string): string {
  const core = text.toUpperCase().replace(/^PERF_FILL_/, '').replace(/[^A-Z0-9]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 40)
  return core ? 'PERF_FILL_' + core : ''
}

/** A typed hidden-value name, or why it looks like the secret value itself (QA B-10): a value
 * pasted here would otherwise be saved in the plan as part of a name. Names are a few plain
 * words; values have punctuation, many words, or long runs of mixed letters and digits. */
export function hiddenNameFrom(text: string): { name: string } | { error: string } {
  const core = text.trim().replace(/^PERF_FILL_/i, '')
  const words = core.split(/[\s_-]+/).filter(Boolean)
  const tokenLike = words.some(word => word.length >= 12 && /\d/.test(word) && /[a-z]/i.test(word))
  if (/[^A-Za-z0-9_\s-]/.test(core) || words.length > 3 || core.length > 40 || tokenLike)
    return { error: 'That looks like the value itself. Type only a name, such as BOT_BYPASS, and put the value in .env where the test runs.' }
  return { name: hiddenName(core) }
}

/** A one-line description of the plan's sign-in, for the panel's summary. */
export function authSummary(auth: AuthHelper | null | undefined): string {
  if (!auth) return 'no sign-in'
  const token = '${' + (auth.var || 'token') + '}'
  if (auth.kind === 'sign_in') return 'test accounts sign in' + (auth.mfa ? ' with a one-time code' : '') + ', token as ' + token
  if (auth.kind === 'browser_capture') return 'browser sign-in, session as ' + token
  return 'client credentials, token as ' + token
}

export type PlanStep = {
  name?: string, method?: string, path?: string, body?: Record<string, Json> | null,
  headers?: Record<string,string>, query_params?: Record<string,string>, think_time?: {min_seconds:number,max_seconds:number},
  run_once?: boolean, once_per_user?: boolean, body_format?: BodyFormat, raw_body?: string, content_type?: string, files?: FilePart[],
  assertions?: Assertion[], extract?: Capture[], graphql_query?: string,
  wait_until?: WaitUntil, repeat?: number, tags?: string[],
  kind?: 'http' | 'websocket' | 'grpc', ws?: WsSettings, grpc?: GrpcSettings,
}
/** A unary gRPC call: the method is the step's path (/package.Service/Method), found through server reflection or its .proto file. */
export type GrpcSettings = {
  message?: Record<string, unknown>, metadata?: Record<string, string>, port?: number, timeout_seconds?: number,
  expect_status?: string, expect?: { kind: 'json_field', path: string, value: string }, proto?: string,
  streaming?: GrpcStreaming, messages?: Record<string, unknown>[], listen_seconds?: number, min_replies?: number,
}
/** none: one request, one reply; server: many replies; client: many requests; both: many of each. */
export type GrpcStreaming = 'none' | 'server' | 'client' | 'both'
export const GRPC_CALL_TYPES: [GrpcStreaming, string][] = [
  ['none', 'Single call'], ['server', 'Server stream (many replies)'], ['client', 'Client stream (many requests)'],
  ['both', 'Two-way stream'],
]

/** Change a gRPC call's type, keeping what still applies: the message becomes the first of a list, and back. */
export function setGrpcStreaming(grpc: GrpcSettings, kind: GrpcStreaming) {
  const sendsMany = (value?: GrpcStreaming) => value === 'client' || value === 'both'
  const repliesMany = (value?: GrpcStreaming) => value === 'server' || value === 'both'
  if (sendsMany(kind) && !sendsMany(grpc.streaming)) {
    grpc.messages = [grpc.message && Object.keys(grpc.message).length ? grpc.message : {}]
    delete grpc.message
  } else if (!sendsMany(kind) && sendsMany(grpc.streaming)) {
    const first = grpc.messages?.[0]
    if (first && Object.keys(first).length) grpc.message = first
    delete grpc.messages
  }
  if (!repliesMany(kind)) { delete grpc.listen_seconds; delete grpc.min_replies }
  if (kind === 'none') delete grpc.streaming
  else grpc.streaming = kind
}

/** Parse a JSON list of message objects (a client stream's messages); null if it is not one. */
export function parseMessageList(text: string): Record<string, unknown>[] | null {
  try {
    const value = JSON.parse(text.trim() || '[]')
    if (!Array.isArray(value) || !value.length || value.length > 50) return null
    return value.every(item => item && typeof item === 'object' && !Array.isArray(item)) ? value : null
  } catch {
    return null
  }
}

/** Largest .proto file a gRPC step can carry (the server checks the same limit). */
export const MAX_PROTO_BYTES = 256 * 1024

/** What a .proto file declares, for a one-line summary: its package and services. */
export function protoSummary(text: string): { package: string, services: string[] } {
  const code = text.replace(/\/\*[\s\S]*?\*\//g, ' ').replace(/\/\/[^\n]*/g, ' ')
  return {
    package: /\bpackage\s+([A-Za-z_][\w.]*)\s*;/.exec(code)?.[1] || '',
    services: [...code.matchAll(/\bservice\s+([A-Za-z_]\w*)\s*\{/g)].map(match => match[1]),
  }
}

/** The service part of a gRPC method path: /shop.v1.Prices/GetPrice -> shop.v1.Prices. */
export function grpcService(path: string | undefined): string {
  return /^\/([A-Za-z_][\w.]*)\/[A-Za-z_]\w*$/.exec(path || '')?.[1] || ''
}
/** A WebSocket session step: messages sent after connecting, the reply waited for, how long it stays open. */
export type WsSettings = {
  messages?: { text: string }[], send_interval_ms?: number,
  expect?: { kind: 'contains' | 'json_field', path?: string, value: string },
  reply_timeout_seconds?: number, hold_seconds?: number,
}
export type Journey = {
  name?: string, weight?: number, target_request_rate?: number, steps: PlanStep[],
  think_time?: { min_seconds: number, max_seconds: number },
}
export type Plan = {
  test_name?: string, target_base_url?: string, scenarios: Journey[],
  request_timeout_seconds?: number, load_profile?: unknown, thresholds?: unknown[], headers?: Record<string, string>,
  data_file?: { fields?: string[], filename?: string, row_mode?: string } | null,
  guided_post_bindings?: Record<string, { filename: string, column: string }> | null,
  success_criteria?: SuccessCriterion[],
  auth?: AuthHelper | null,
  access?: { bypass_header?: BypassHeader | null } | null,
}
/** A business statement and the stable references of the checks, rules or rate that prove it. */
export type SuccessCriterion = { text: string, links: string[] }
export type RequirementRef = { ref: string, kind: 'check' | 'threshold' | 'traffic', label: string }
export type CriterionStatus = 'covered' | 'uncovered' | 'broken'

export function criterionStatus(criterion: SuccessCriterion, catalog: RequirementRef[]): CriterionStatus {
  const known = new Set(catalog.map(item => item.ref))
  if (criterion.links.some(link => !known.has(link))) return 'broken'
  return criterion.links.length ? 'covered' : 'uncovered'
}

/** Keep step-scoped pass rules and requirement links attached when a request is renamed. */
export function renameStepReferences(plan: Plan, previous: string, next: string) {
  if (!previous || previous === next) return
  for (const rule of (plan.thresholds || []) as { step?: string }[]) {
    if (rule && rule.step === previous) rule.step = next
  }
  for (const criterion of plan.success_criteria || []) {
    criterion.links = criterion.links.map(link => {
      if (link.startsWith('check:' + previous + ':')) return 'check:' + next + link.slice(('check:' + previous).length)
      const parts = link.split(':')
      if (parts[0] === 'threshold' && parts[2] === 'step' && parts.slice(3).join(':') === previous)
        return ['threshold', parts[1], 'step', next].join(':')
      return link
    })
  }
}
export type Severity = 'error' | 'warning' | 'info'
export type Finding = {
  severity: Severity, code?: string, message: string,
  scenario?: number | null, step?: number | null, field?: string | null, label?: string,
}
export type StepStatus = 'error' | 'warning' | 'ok'

export const GEN_KINDS: [string, string][] = [
  ['uuid', 'Unique ID'], ['randomEmail', 'Unique email'], ['sequential', 'Unique number'],
  ['randomInt', 'Random number between…'], ['randomString', 'Random text of length…'],
  ['randomFrom', 'Random pick from a list…'], ['timestamp', 'Current time (ms)'],
  ['dateOffset', 'Date some days from now…'],
  ['randomFullName', 'Random full name'], ['randomFirstName', 'Random first name'], ['randomLastName', 'Random last name'],
  ['randomCompanyName', 'Random company'], ['randomStreetAddress', 'Random street address'], ['randomCity', 'Random city'],
  ['randomState', 'Random state'], ['randomZipCode', 'Random zip code'], ['randomPhone', 'Random phone'],
  ['randomCatchPhrase', 'Random phrase'], ['randomBic', 'Random code (BIC-like)'],
]
export const GEN_NAMES = new Set(GEN_KINDS.map(kind => kind[0]).concat(['vu', 'iter', 'randomBankAccountBic']))
export const GEN_DEFAULT_ARGS: Record<string, string> = { randomInt: '1,100', randomString: '8', randomFrom: 'a,b,c', dateOffset: "3,'days'" }

export const CHECK_TYPES = [
  { kind: 'status', label: 'Status code is', placeholder: 'e.g. 200' },
  { kind: 'json_path', label: 'JSON field', placeholder: 'expected value', path: true },
  { kind: 'body_contains', label: 'Response body contains', placeholder: 'text e.g. <Rate>' },
  { kind: 'not_contains', label: 'Response body does not contain', placeholder: 'text e.g. <Error>' },
  { kind: 'response_time', label: 'Response time under (ms)', placeholder: 'e.g. 2000' },
]
export const CHECK_OPS: [string, string][] = [
  ['exists', 'exists'], ['eq', 'equals'], ['ne', 'does not equal'], ['contains', 'contains'], ['gt', 'is greater than'], ['lt', 'is less than'],
]
export const CAPTURE_SOURCES: [string, string, string][] = [
  ['json', 'JSON field', 'e.g. order.id or data[0].id'],
  ['header', 'Response header', 'e.g. X-Auth-Token'],
  ['cookie', 'Cookie', 'e.g. session'],
  ['regex', 'Text pattern', 'e.g. token=([A-Za-z0-9]+)'],
]

export type BodyField = { path: (string | number)[], value: Json }
export function flattenBody(value: Json | undefined, path: (string | number)[] = []): BodyField[] {
  const out: BodyField[] = []
  if (Array.isArray(value)) {
    if (!value.length && path.length) out.push({ path, value })
    value.forEach((item, index) => out.push(...flattenBody(item, path.concat(index))))
  } else if (value && typeof value === 'object') {
    const keys = Object.keys(value)
    if (!keys.length && path.length) out.push({ path, value })
    keys.forEach(key => out.push(...flattenBody(value[key], path.concat(key))))
  } else out.push({ path, value: value ?? null })
  return out
}
export function pathLabel(path: (string | number)[]) {
  return path.map((part, index) => typeof part === 'number' ? '[' + part + ']' : (index ? '.' : '') + part).join('')
}
type Container = { [key: string]: Json } | Json[]
export function getAt(target: Json | undefined, path: (string | number)[]): Json | undefined {
  return path.reduce<Json | undefined>((node, key) => node == null ? node : (node as Record<string | number, Json>)[key], target)
}
export function setAt(target: Container, path: (string | number)[], value: Json) {
  let node = target as Record<string | number, Json>
  for (let i = 0; i < path.length - 1; i++) node = node[path[i]] as Record<string | number, Json>
  node[path[path.length - 1]] = value
}
export function deleteAt(target: Container, path: (string | number)[]) {
  let node = target as Record<string | number, Json>
  for (let i = 0; i < path.length - 1; i++) node = node[path[i]] as Record<string | number, Json>
  const key = path[path.length - 1]
  if (Array.isArray(node)) node.splice(key as number, 1)
  else delete node[key]
}

export function capturedNames(plan: Plan) {
  return new Set(plan.scenarios.flatMap(journey => journey.steps.flatMap(step => (step.extract || []).map(capture => capture.var).filter(Boolean))))
}
/** Values saved by earlier steps of the same journey, in order. */
export function earlierCaptures(plan: Plan, si: number, sti: number) {
  return [...new Set(plan.scenarios[si].steps.slice(0, sti).flatMap(step => (step.extract || []).map(capture => capture.var)).filter(Boolean))]
}

export type ValueSource = { source: 'fixed' | 'mixed' | 'generated' | 'captured' | 'file' | 'secret', token: string, base?: string, args?: string }
export function classifyValue(value: Json | undefined, captured: Set<string>, columns: string[]): ValueSource {
  if (typeof value !== 'string') return { source: 'fixed', token: '' }
  const match = value.trim().match(/^\$\{([^}]+)\}$/)
  if (!match) return { source: /\$\{[^}]+\}/.test(value) ? 'mixed' : 'fixed', token: '' }
  const token = match[1].trim(), base = token.split('(')[0]
  // F8: ${secret:NAME} comes from the project's secret store; token is the name.
  const secret = token.match(/^secret:([A-Z][A-Z0-9_]{0,39})$/)
  if (secret) return { source: 'secret', token: secret[1] }
  if (GEN_NAMES.has(base)) return { source: 'generated', token, base, args: (token.match(/\((.*)\)$/)?.[1] ?? '') }
  if (captured.has(token)) return { source: 'captured', token }
  if (columns.includes(token)) return { source: 'file', token }
  return { source: 'captured', token }
}

export function checkChip(check: Assertion) {
  return check.kind === 'json_shape' ? 'Matches imported JSON response shape' : responseCheckLabel(check)
}

export type ValueUse = {
  token: string, destination: string,
  kind: 'dataset' | 'generated' | 'captured' | 'later' | 'unresolved' | 'signin' | 'secret',
  fromStep?: number,
}
export type CaptureUse = { name: string, from: string, usedIn: number[] }
export type StepInsight = { uses: ValueUse[], captures: CaptureUse[], checks: string[] }

function stepInputs(step: PlanStep, headers: [string, string][]): [string, string][] {
  const merged = { ...Object.fromEntries(headers), ...step.headers }
  return [
    ['request path', step.path || ''],
    ...Object.entries(merged).map(([name, value]): [string, string] => ['header ' + name, value]),
    ...Object.entries(step.query_params || {}).map(([name, value]): [string, string] => ['query parameter ' + name, value]),
    ...(step.body_format === 'raw'
      ? [['body text', step.raw_body || ''] as [string, string]]
      : flattenBody(step.body || {}).filter(field => typeof field.value === 'string')
        .map((field): [string, string] => ['body field ' + pathLabel(field.path), field.value as string])),
  ]
}
const tokensIn = (text: string) => [...text.matchAll(/\$\{([^}]+)\}/g)].map(match => match[1].trim())

/** Per step: what it reads, what it saves (and where that is used), and its checks. Also
    the problems that can be found without the server (a value with no source, a value
    saved too late). The server review replaces these when it answers. */
export function analyzePlan(plan: Plan, options: { dataColumns?: string[], headers?: Record<string, string> } = {}) {
  const columns = new Set(options.dataColumns || [])
  const headers = Object.entries(options.headers || {}).filter(([, value]) => value)
  const everywhere = capturedNames(plan)
  const signIn = plan.auth ? plan.auth.var || 'token' : null
  const findings: Finding[] = []
  const target = (plan.load_profile as {target_request_rate?: number} | undefined)?.target_request_rate
  if (target && plan.scenarios.length > 1) {
    const assigned = plan.scenarios.reduce((sum, journey) => sum + (journey.target_request_rate || 0), 0)
    if (assigned !== target || plan.scenarios.some(journey => !journey.target_request_rate)) {
      findings.push({severity: 'error', code: 'journey_rate_allocation',
        message: `Assigned ${assigned} of ${target} HTTP requests/s. Set a rate for every journey in Journey settings.`})
    }
  }
  const headerReported = new Set<string>()
  const steps = plan.scenarios.map((journey, si) => {
    const savedAt = new Map<string, number>()
    const capturedAt = (name: string) => journey.steps.findIndex(step => (step.extract || []).some(capture => capture.var === name))
    const insights: StepInsight[] = journey.steps.map((step, sti) => {
      const uses: ValueUse[] = []
      const problems: string[] = []
      for (const [destination, text] of stepInputs(step, headers)) {
        for (const token of tokensIn(text)) {
          const generator = token.split('(')[0]
          // Store secrets and .env values are filled at run time (F8, F6).
          if (/^(secret:[A-Z][A-Z0-9_]{0,39}|env:PERF_FILL_[A-Z0-9_]{1,40})$/.test(token)) uses.push({ token, destination, kind: 'secret' })
          else if (GEN_NAMES.has(generator)) uses.push({ token, destination, kind: 'generated' })
          else if (token === signIn && !savedAt.has(token)) uses.push({ token, destination, kind: 'signin' })
          else if (savedAt.has(token)) uses.push({ token, destination, kind: 'captured', fromStep: savedAt.get(token)! + 1 })
          else if (everywhere.has(token) && destination.startsWith('header ') && !(destination.slice(7) in (step.headers || {}))
            && capturedAt(token) >= sti) {
            // A header on every request that uses a value this journey saves (the login token):
            // requests before the save send it empty, which is normal for a login request. Same as the server review.
            uses.push({ token, destination, kind: 'later' })
            const key = destination + '|' + token
            // The login step itself sends it empty before saving the token: nothing to look at.
            if (capturedAt(token) === sti) headerReported.add(key)
            if (!headerReported.has(key)) {
              headerReported.add(key)
              findings.push({ severity: 'warning', code: 'header_before_capture', scenario: si, step: sti, label: step.name || step.path || 'Request',
                message: `Header ${destination.slice(7)} uses \${${token}}, saved in step ${capturedAt(token) + 1} of “${journey.name}”. Requests before that step send the header empty, which is normal for a login request.` })
            }
          } else if (everywhere.has(token)) {
            uses.push({ token, destination, kind: 'later' })
            problems.push(token + ' in the ' + destination + ' is only saved by a later step or another journey, so it would be sent empty here.')
          } else if (columns.has(token)) uses.push({ token, destination, kind: 'dataset' })
          else {
            uses.push({ token, destination, kind: 'unresolved' })
            problems.push(token + ' in the ' + destination + ' has no source, so it would be sent empty.')
          }
        }
      }
      if (problems.length) findings.push({ severity: 'error', code: 'unresolved_value', scenario: si, step: sti,
        label: step.name || step.path || 'Request', message: problems.join(' ') })
      const captures = (step.extract || []).filter(capture => capture.var).map(capture => {
        savedAt.set(capture.var, sti)
        return { name: capture.var, from: capture.path || '', usedIn: [] as number[] }
      })
      return { uses, captures, checks: (step.assertions || []).map(checkChip) }
    })
    insights.forEach((insight, sti) => {
      for (const use of insight.uses) {
        if (use.kind !== 'captured' || use.fromStep === undefined) continue
        const capture = insights[use.fromStep - 1].captures.find(item => item.name === use.token)
        if (capture && !capture.usedIn.includes(sti + 1)) capture.usedIn.push(sti + 1)
      }
    })
    return insights
  })
  return { steps, findings }
}

const list = (numbers: number[]) => numbers.length === 1 ? 'step ' + numbers[0] :
  'steps ' + numbers.slice(0, -1).join(', ') + ' and ' + numbers[numbers.length - 1]
/** How a step repeats, in words, or '' for a step sent once. */
export function repeatChip(step: PlanStep) {
  const wait = step.wait_until
  if (wait) return 'Asks again until ' + checkChip(wait).replace(/^Status /, 'status ') + ' (up to ' + (wait.max_attempts ?? 10) + ' times)'
  if ((step.repeat ?? 1) > 1) return 'Sent ' + step.repeat + ' times in a row'
  return ''
}

export function captureChip(capture: CaptureUse) {
  return 'Saves ' + capture.name + (capture.usedIn.length ? ' → used in ' + list(capture.usedIn) : ' · not used yet')
}
export function valueUseChip(use: ValueUse) {
  if (use.kind === 'captured') return 'Uses ' + use.token + ' from step ' + use.fromStep
  if (use.kind === 'dataset') return use.token + ' from the data file'
  if (use.kind === 'generated') {
    const base = use.token.split('(')[0]
    return 'Generated ' + (GEN_KINDS.find(kind => kind[0] === base)?.[1].replace(/…$/, '').toLowerCase() || base)
  }
  if (use.kind === 'signin') return 'Uses ' + use.token + ' from the sign-in helper'
  if (use.kind === 'secret') return use.token.startsWith('secret:') ? use.token.slice(7) + ' from the secret store' : use.token.slice(4) + ' from .env'
  if (use.kind === 'later') return use.token + ' is not saved before this step'
  return 'No source for ' + use.token
}

export const SEVERITY_ORDER: Record<string, number> = { error: 0, warning: 1, info: 2 }
export function sortFindings(findings: Finding[]) {
  return [...findings].sort((a, b) => (SEVERITY_ORDER[a.severity] ?? 3) - (SEVERITY_ORDER[b.severity] ?? 3))
}
export function stepStatus(findings: Finding[], si: number, sti: number): StepStatus {
  const own = findings.filter(item => item.scenario === si && item.step === sti)
  if (own.some(item => item.severity === 'error')) return 'error'
  if (own.some(item => item.severity === 'warning')) return 'warning'
  return 'ok'
}
export const STATUS_LABEL: Record<StepStatus, string> = { error: 'Must fix', warning: 'Check', ok: 'Ready' }
export const FINDING_LABEL: Record<string, string> = { error: 'Must fix', warning: 'Check', info: 'Suggestion' }

/** Where a reviewed value came from, if the server sent source labels for this plan. */
export function provenance(source: string | null | undefined, previous: unknown, current: unknown) {
  if (!source) return ''
  const key = JSON.stringify(previous) === JSON.stringify(current) ? source : 'edited'
  return ({ user: 'From you', suggested: 'Suggested by PerfAgent', profile: 'Load shape uses profile defaults',
    traffic: 'From an aggregate traffic sample', explored: 'Worked when PerfAgent tried it', edited: 'Edited in Review' } as Record<string, string>)[key] || ''
}

/** Turn a request into a WebSocket session, or back. Only a path, headers and tags carry over. */
/** Reads a JSON object typed into a box; null when it is not an object (or, for metadata, not all strings). */
export function parseObject(text: string, stringsOnly = false): Record<string, unknown> | null {
  try {
    const value = JSON.parse(text.trim() || '{}')
    if (!value || typeof value !== 'object' || Array.isArray(value)) return null
    if (stringsOnly && Object.values(value).some(item => typeof item !== 'string')) return null
    return value
  } catch { return null }
}

export function setStepKind(step: PlanStep, kind: 'http' | 'websocket' | 'grpc') {
  delete step.ws
  delete step.grpc
  if (kind === 'http') {
    delete step.kind
    return
  }
  for (const key of ['body', 'raw_body', 'content_type', 'files', 'graphql_query', 'assertions', 'extract', 'wait_until',
    'run_once', 'once_per_user', 'repeat', 'query_params', 'body_format'] as const) delete step[key]
  step.method = 'GET'
  step.kind = kind
  if (kind === 'websocket') step.ws = { messages: [] }
  else {
    // A gRPC call has metadata instead of headers.
    delete step.headers
    if (!/^\/[A-Za-z_][\w.]*\/[A-Za-z_]\w*$/.test(step.path || '')) step.path = '/package.Service/Method'
    step.grpc = {}
  }
}
