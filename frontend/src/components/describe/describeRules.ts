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

/** What plain notes say without AI: requests ("GET /health"), users, duration and limits. */
export function readNotes(text: string): { steps: ['GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE', string][], users: number, seconds: number, must: string[] } {
  const steps = [...text.matchAll(/\b(GET|POST|PUT|PATCH|DELETE)\s+(\/[^\s,;)]*)/g)].map(m => [m[1], m[2].replace(/[.:]+$/, '')] as ['GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE', string])
  const users = Number(/(\d+)\s*(?:virtual\s+|concurrent\s+|simultaneous\s+)?(?:users?|people|persons|customers|visitors|shoppers|players)\b/i.exec(text)?.[1] ?? 0)
  // A time is the test's length only when it is not a response-time limit ("load under 1 second").
  const time = [...text.matchAll(/(\d+)\s*(seconds?|secs?|s|minutes?|mins?|m)\b/gi)].find(match =>
    !/(?:under|below|within|less than|faster than|no more than|at most|<|in)\s*$/i.test(text.slice(Math.max(0, (match.index ?? 0) - 16), match.index)))
  const seconds = time ? Number(time[1]) * (/^m/i.test(time[2]) ? 60 : 1) : 0
  const must = text.split(/[.\n;]/).map(line => line.trim()).filter(line => thresholdsFrom(line).length)
  return { steps, users, seconds, must }
}
