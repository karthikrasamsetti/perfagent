/* Will PerfAgent be able to measure this requirement? The same patterns the planner uses to link
 * a requirement to a pass rule or the rate target (src/perfagent/planner/criteria.py), so
 * Describe promises only what Review will show as Measured. Response wording ("returns an
 * order id") depends on the replies, so Describe leaves that to Review. */
const NUMBER = String.raw`(\d[\d,]*(?:\.\d+)?)`
const LIMIT = String.raw`(?:under|below|less than|within|faster than|at most|no more than|<=?|≤)`
const RATE = new RegExp(NUMBER + String.raw`\s*(?:(?:http\s+)?req(?:uest)?s?\s*/\s*s(?:ec(?:ond)?)?|(?:http\s+)?requests?\s+(?:per|a|each)\s+second|rps)\b`)
const LATENCY = new RegExp(String.raw`\b(p50|p90|p95|p99|median|average|avg|max(?:imum)?)\b[^.;]*?` + LIMIT + String.raw`\s*` + NUMBER + String.raw`\s*(ms|milliseconds?|s|secs?|seconds?)\b`)
const ERRORS = new RegExp(String.raw`\b(?:error rate|errors?|failures?|failed requests?)\b[^.;]*?` + LIMIT + String.raw`\s*` + NUMBER + String.raw`\s*%`)
const ZERO_ERRORS = /\b(?:no|zero|0)\s+(?:http\s+)?(?:errors?|failures?|failed requests?)\b/
const RESPONSE = /\b(?:returns?|responds? with|includes?|gets?|receives?|contains?|shows?)\b/

export type Measurability = 'measured' | 'response' | 'unmeasured'

const number = (text: string) => Number(text.replace(/,/g, ''))

/** `rate`: the requests-per-second target, or null when the test has none. */
export function measurability(line: string, rate: number | null): Measurability {
  const text = line.toLowerCase().split(/\s+/).join(' ')
  const r = RATE.exec(text)
  if (r && rate && number(r[1]) === rate) return 'measured'
  if (LATENCY.test(text)) return 'measured'
  const e = ERRORS.exec(text)
  if ((e && number(e[1]) <= 100) || ZERO_ERRORS.test(text)) return 'measured'
  return RESPONSE.test(text) ? 'response' : 'unmeasured'
}
