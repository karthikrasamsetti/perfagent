import type { TestIntent } from '../../workspace/testIntents'

/** The test purpose the words point to, or null when they do not say. */
export function purposeFromWords(text: string): TestIntent | null {
  const t = text.toLowerCase()
  if (/\b429\b|throttl|rate.?limit/.test(t)) return 'rate_limit'
  if (/spike|burst|flash sale|all at once/.test(t)) return 'spike'
  if (/hours|overnight|soak|endurance|leak/.test(t)) return 'endurance'
  if (/break|capacity|headroom|how much load|limit of/.test(t)) return 'breaking_point'
  if (/\bsale\b|peak|launch|black friday|campaign|event|season/.test(t)) return 'peak'
  if (/smoke|works at all|sanity/.test(t)) return 'smoke'
  return null
}

/** A rough sizing hint: about one virtual user per request a second for typical APIs, and
 * k6 runs several hundred simple virtual users per CPU core. */
export function machineHint(rate: number | null, users: number, cores = (typeof navigator !== 'undefined' && navigator.hardwareConcurrency) || 4): string {
  const needed = rate ? Math.max(users, Math.ceil(rate * 1.2)) : users
  const roomy = cores * 300
  return (rate ? `${rate} requests per second needs about ${needed} virtual users. ` : '')
    + (needed <= roomy ? `This machine (${cores} CPU cores) can usually run that.` : `That is more than this machine (${cores} CPU cores) usually runs well; use the runner machine or lower the load.`)
}

/** Pass rules from plain requirement lines, so "p95 under 800 ms" becomes p95 < 800 ms rather
 * than the planner's default. Lines it cannot read are left to the planner's linking. */
export function thresholdsFrom(text: string): { metric: string, op: string, value: number }[] {
  const rules: { metric: string, op: string, value: number }[] = []
  for (const line of text.split('\n')) {
    const p = /\bp(50|90|95|99)\b[^\d]*(?:under|below|less than|<=?|within)\s*(\d+(?:\.\d+)?)\s*(ms|s)\b/i.exec(line)
    if (p) rules.push({ metric: `p${p[1]}_ms`, op: '<', value: Number(p[2]) * (p[3].toLowerCase() === 's' ? 1000 : 1) })
    const e = /\berror(?:s| rate)?\b[^\d]*(?:under|below|less than|<=?)\s*(\d+(?:\.\d+)?)\s*%/i.exec(line)
    if (e) rules.push({ metric: 'error_rate', op: '<', value: Number(e[1]) / 100 })
    if (/^\s*no errors\s*$/i.test(line)) rules.push({ metric: 'error_rate', op: '<=', value: 0 })
  }
  const seen = new Set<string>()
  return rules.filter(r => !seen.has(r.metric) && seen.add(r.metric))
}

type NoteMethod = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'
export type NotesRead = {
  steps: [NoteMethod, string][], users: number, seconds: number, must: string[],
  /** Origin of a full address written with a request ("GET https://shop.test/products"). */
  site: string,
  /** Ramp-up, hold and ramp-down from the notes, as [seconds, users] stages; null when not given. */
  stages: [number, number][] | null,
  /** Pause between steps, [min, max] seconds; null when not given. */
  think: [number, number] | null,
  /** What was made of {1-10} ranges and {name} values, in plain words. */
  values: string[],
}

const TIME = String.raw`(\d+(?:\.\d+)?)\s*(seconds?|secs?|s|minutes?|mins?|m)\b`
const toSeconds = (n: string, unit: string) => Number(n) * (/^m/i.test(unit) ? 60 : 1)

/** The first length of time after a keyword, in any short part of the notes that has it. */
function timeAfter(parts: string[], keyword: RegExp, skip?: RegExp): number {
  for (const part of parts) {
    const k = keyword.exec(part)
    if (!k || skip?.test(part)) continue
    const t = new RegExp(TIME, 'i').exec(part.slice(k.index + k[0].length))
    if (t) return toSeconds(t[1], t[2])
  }
  return 0
}

/** "{1-10}" becomes a random number in the range; "{product_id}" becomes ${product_id}, or a
 * random number when the notes give its range ("product_id 1-50"). Values are never sent as braces. */
function withNoteValues(path: string, text: string, values: string[]): string {
  return path
    .replace(/([A-Za-z_][\w-]*)=\{\s*(\d+)\s*(?:-|–|to)\s*(\d+)\s*\}/g, (_, name: string, low: string, high: string) => {
      values.push(`${name}: a random number from ${low} to ${high}, as your notes say`)
      return `${name}=\${randomInt(${low},${high})}`
    })
    .replace(/(?<!\$)\{\s*(\d+)\s*(?:-|–|to)\s*(\d+)\s*\}/g, (_, low: string, high: string) => {
      values.push(`A random number from ${low} to ${high}, as your notes say`)
      return `\${randomInt(${low},${high})}`
    })
    .replace(/(?<!\$)\{([A-Za-z_]\w*)\}/g, (_, name: string) => {
      const range = new RegExp(String.raw`\b${name}\b[^\n\d{}]{0,12}?(\d+)\s*(?:-|–|to)\s*(\d+)`).exec(text)
      if (range) {
        values.push(`${name}: a random number from ${range[1]} to ${range[2]}, as your notes say`)
        return `\${randomInt(${range[1]},${range[2]})}`
      }
      return '${' + name + '}'
    })
}

/** What plain notes say without AI: requests ("GET /health", "POST https://shop.test/orders"),
 * users, duration, ramp stages, think time and limits. */
export function readNotes(text: string): NotesRead {
  const values: string[] = []
  let site = ''
  const steps = [...text.matchAll(/\b(GET|POST|PUT|PATCH|DELETE)\s+(https?:\/\/[^\s/]+)?(\/[^\s,;)]*)?/g)]
    .filter(m => m[2] || m[3])
    .map(m => {
      if (m[2] && !site) site = m[2]
      return [m[1], withNoteValues((m[3] || '/').replace(/[.:]+$/, ''), text, values)] as [NoteMethod, string]
    })
  const people = /(\d+)\s*(?:vus?\b|virtual\s+users?\b|(?:virtual\s+|concurrent\s+|simultaneous\s+)?(?:users?|people|persons|customers|visitors|shoppers|players|browsers)\b)/gi
  const users = Number([...text.matchAll(people)].map(m => m[1]).find(n => Number(n) > 0) ?? 0)
  const parts = text.split(/\n|;|,|\.\s/)
  // Ramp-up, steady and ramp-down, each with its own length of time.
  const up = timeAfter(parts, /ramp[\s-]*up|warm[\s-]*up/i)
  const down = timeAfter(parts, /ramp[\s-]*down|cool[\s-]*down/i)
  const hold = timeAfter(parts, /\b(?:steady|hold|holds|sustain|plateau)\b/i, /ramp/i)
  const stages: [number, number][] | null = users > 0 && (up || hold) && (up + hold + down) > 0
    ? ([[up, users], [hold, users], [down, 0]] as [number, number][]).filter(([s]) => s > 0) : null
  // Pause between steps: "1-3s think time", "think time of 2 s", "pause 1 to 3 seconds".
  const range = /(\d+(?:\.\d+)?)\s*(?:s|secs?|seconds?)?\s*(?:-|–|to)\s*(\d+(?:\.\d+)?)\s*(?:s|secs?|seconds?)\b[^\n.]{0,24}?\b(?:think|pause|wait)/i.exec(text)
    || /\b(?:think|pause|wait)\w*[^\n.\d]{0,24}?(\d+(?:\.\d+)?)\s*(?:s|secs?|seconds?)?\s*(?:-|–|to)\s*(\d+(?:\.\d+)?)\s*(?:s|secs?|seconds?)\b/i.exec(text)
  const single = range ? null : /(\d+(?:\.\d+)?)\s*(?:s|secs?|seconds?)\s+(?:of\s+)?(?:think|pause)/i.exec(text)
    || /\b(?:think|pause)\w*(?:\s+time)?\s*(?:of|:|=)?\s*(\d+(?:\.\d+)?)\s*(?:s|secs?|seconds?)\b/i.exec(text)
  const think: [number, number] | null = range ? [Number(range[1]), Number(range[2])].sort((a, b) => a - b) as [number, number]
    : single ? [Number(single[1]), Number(single[1])] : null
  // A time is the test's length only when it is not a response-time limit ("load under 1 second")
  // or a pause ("1-3s think time").
  const time = [...text.matchAll(/(\d+)\s*(seconds?|secs?|s|minutes?|mins?|m)\b/gi)].find(match => {
    const before = text.slice(Math.max(0, (match.index ?? 0) - 16), match.index)
    const after = text.slice((match.index ?? 0) + match[0].length, (match.index ?? 0) + match[0].length + 16)
    return !/(?:under|below|within|less than|faster than|no more than|at most|<|in)\s*$/i.test(before)
      && !/\d\s*(?:-|–|to)\s*$/.test(before) && !/^\s*(?:of\s+)?(?:think|pause)/i.test(after)
  })
  const seconds = stages ? stages.reduce((sum, [s]) => sum + s, 0) : time ? Number(time[1]) * (/^m/i.test(time[2]) ? 60 : 1) : 0
  const must = text.split(/[.\n;]/).map(line => line.trim()).filter(line => thresholdsFrom(line).length)
  // "0% errors", "zero errors", "error rate 0%": a rule PerfAgent can measure.
  if (!must.some(line => thresholdsFrom(line).some(rule => rule.metric === 'error_rate'))
    && /\b(?:0\s*%|zero|no)\s*(?:errors?|error rate|failures?|failed requests?)\b|\berror rate\s*(?:of|at|=|:)?\s*0\s*%/i.test(text)) must.push('No errors')
  return { steps, users, seconds, must, site, stages, think, values }
}

const users = (n: number) => n + (n === 1 ? ' user' : ' users')

/** "ramp up to 10 users over 20 s, hold 20 s, ramp down over 20 s" from [seconds, users] stages. */
export function stagesText(stages: [number, number][]): string {
  let level = 0
  return stages.map(([s, u]) => {
    const part = u > level ? `ramp up to ${users(u)} over ${s} s` : u === level ? `hold ${users(u)} for ${s} s` : u === 0 ? `ramp down over ${s} s` : `go down to ${users(u)} over ${s} s`
    level = u
    return part
  }).join(', ')
}
export const thinkText = ([low, high]: [number, number]) => low === high ? `a ${low} s pause` : `a ${low}–${high} s pause`
