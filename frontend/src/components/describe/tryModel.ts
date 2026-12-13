/* Try one request (Quick start and Manual): the result's shape, checks from the reply,
 * and turning AI suggestions into checks the plan supports. */
import { requestJson } from '../../api/client'
import type { Check } from './requestSources'

export type TryResult = {
  status: number
  elapsed_ms: number
  request: { method: string, url: string, headers: Record<string, string>, body: unknown }
  response: { content_type: string, body: string, truncated: boolean, redirect: string, masked: number }
  fields: string[]
  unresolved: string[]
}

export type TryInput = {
  target: string, method: string, path: string, query?: Record<string, string>, headers?: Record<string, string>,
  body?: unknown, data_row?: Record<string, string> | null,
}

export type Suggestion = { check: Check, reason: string }

export const TRY_METHODS = new Set(['GET', 'POST', 'PUT', 'PATCH', 'HEAD', 'OPTIONS'])

export function sendTry(input: TryInput): Promise<TryResult> {
  return requestJson<TryResult>('/api/describe/try-request', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ...input, confirmed: true }),
  })
}

/** The plan's form of a check. */
export function toAssertion(check: Check): Record<string, string> {
  if (check.kind === 'status') return { kind: 'status', op: 'eq', value: check.value }
  if (check.kind === 'json_path') return { kind: 'json_path', op: check.op, path: check.path, ...(check.op === 'exists' ? {} : { value: check.value ?? '' }) }
  return { kind: check.kind, op: 'contains', value: check.value }
}

const OPS: Record<string, string> = { eq: 'is', ne: 'is not', gt: 'is more than', lt: 'is less than' }

/** A check in words, e.g. “HTTP status is 200”, “items.0.price is more than 0”. */
export function checkLabel(check: Check): string {
  if (check.kind === 'status') return `HTTP status is ${check.value}`
  if (check.kind === 'json_path') return check.op === 'exists' ? `${check.path} is in the reply` : `${check.path} ${OPS[check.op]} ${check.value ?? ''}`.trim()
  if (check.kind === 'body_contains') return `Reply contains “${check.value}”`
  return `Reply never contains “${check.value}”`
}

export const sameCheck = (a: Check, b: Check) => JSON.stringify(toAssertion(a)) === JSON.stringify(toAssertion(b))

/** `items[0].id` or `data["user"].id` as the dotted form checks use: `items.0.id`, `data.user.id`. */
export function dottedPath(path: string): string {
  return path.replace(/^\$\.?/, '').replace(/\[(\d+)\]/g, '.$1').replace(/\[["']([\w-]+)["']\]/g, '.$1').replace(/^\./, '')
}

/** AI suggestions as checks this test can run; anything else (or a duplicate) is dropped. */
export function suggestionsFrom(raw: { kind: string, op?: string, path?: string, value?: string, reason?: string }[], have: Check[] = []): Suggestion[] {
  const out: Suggestion[] = []
  for (const item of raw) {
    let check: Check | null = null
    const value = String(item.value ?? '').trim()
    const path = dottedPath(String(item.path ?? ''))
    if (item.kind === 'status' && /^[1-5]\d\d$/.test(value)) check = { kind: 'status', value }
    else if (item.kind === 'json_path' && path && /^[\w.-]{1,160}$/.test(path)) {
      const op = item.op === 'eq' || item.op === 'ne' || item.op === 'gt' || item.op === 'lt' ? item.op : 'exists'
      if (op === 'exists') check = { kind: 'json_path', path, op }
      else if ((op === 'gt' || op === 'lt') ? /^-?\d+(\.\d+)?$/.test(value) : value !== '') check = { kind: 'json_path', path, op, value }
    } else if ((item.kind === 'body_contains' || item.kind === 'not_contains') && value && value.length <= 200) check = { kind: item.kind, value }
    if (check && !have.some(c => sameCheck(c, check!)) && !out.some(s => sameCheck(s.check, check!)))
      out.push({ check, reason: String(item.reason ?? '').slice(0, 300) })
  }
  return out.slice(0, 12)
}

/** Ask the AI for checks, from the masked reply (values that look secret are already hidden). */
export async function suggestChecks(result: TryResult, have: Check[]): Promise<Suggestion[]> {
  const sample = `HTTP ${result.status}\nContent-Type: ${result.response.content_type}\n\n${result.response.body}`
  const reply = await requestJson<{ checks: { kind: string, op?: string, path?: string, value?: string, reason?: string }[] }>('/api/suggest-checks', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ sample_response: sample }) })
  const observed = String(result.status)
  return suggestionsFrom(reply.checks.map(item => item.kind === 'status' && String(item.value) !== observed
    ? { ...item, value: observed, reason: 'This request returned HTTP ' + observed + '.' } : item), have)
}
