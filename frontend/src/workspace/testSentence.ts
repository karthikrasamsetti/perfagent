/* The test in one plain sentence, built from the page's own values (no AI), so a tester can
 * read what will run at a glance. Each value names the part of the page that sets it.
 * Plan: docs/archive/finished-plans/describe-review-redesign.md ("the test sentence on the bench"). */

export type SentencePart = { text: string, value?: boolean, part?: 'requests' | 'traffic' | 'must' | 'target' }
export type SentenceInput = {
  kind: 'rate' | 'preset' | 'arrival-steps'
  rate?: number, users: number, seconds: number, peakStartsPerSecond?: number
  steps: { method: string, path: string }[]
  target: string
  rules: { metric: string, op: string, value: number }[]
}

const SIGN_IN = /(log-?in|sign-?in|auth|token|session)/i

/** "sign in → products → carts → orders": what the journey covers, in its own words. */
export function journeyWords(steps: { method: string, path: string }[]): string {
  const words: string[] = []
  for (const s of steps) {
    const word = SIGN_IN.test(s.path) ? 'sign in'
      : s.path.split(/[/?]/).filter(part => part && !part.includes('{') && !part.includes('$'))[0] || 'home page'
    const last = words[words.length - 1]
    if (word !== last) words.push(word)
  }
  return words.length > 5 ? [...words.slice(0, 4), '…', words[words.length - 1]].join(' → ') : words.join(' → ')
}

export function duration(seconds: number): string {
  if (!(seconds > 0)) return '0 s'
  if (seconds < 120) return `${seconds} s`
  const minutes = seconds / 60
  return minutes >= 120 ? `${+(minutes / 60).toFixed(1)} h` : `${+minutes.toFixed(1)} min`
}

function host(target: string): string {
  try { return new URL(target).host } catch { return '' }
}

function rule(r: { metric: string, op: string, value: number }): string {
  const op = r.op.startsWith('<') ? '<' : r.op.startsWith('>') ? '>' : r.op
  if (r.metric === 'error_rate') return r.value === 0 ? 'no errors' : `errors ${op} ${+(r.value * 100).toPrecision(6)}%`
  const p = /^(p\d+|median|avg|max)_ms$/.exec(r.metric)
  return p ? `${p[1]} ${op} ${r.value} ms` : `${r.metric} ${op} ${r.value}`
}

/** The test as sentence parts; join the text for a plain string. */
export function testSentence(input: SentenceInput): SentencePart[] {
  const n = input.steps.length
  const parts: SentencePart[] = []
  const add = (text: string, part?: SentencePart['part']) => parts.push(part ? { text, value: true, part } : { text })
  if (input.kind === 'rate') { add('Send '); add(`${input.rate ?? 0} requests/s`, 'traffic'); add(' through ') }
  else if (input.kind === 'arrival-steps') { add('Start journeys in steps up to '); add(`${input.peakStartsPerSecond ?? 0} per second`, 'traffic'); add(' through ') }
  else { add('Run '); add(`${input.users} virtual user${input.users === 1 ? '' : 's'}`, 'traffic'); add(' through ') }
  add(n ? `${n} request${n === 1 ? '' : 's'}` : 'no requests yet', 'requests')
  const words = journeyWords(input.steps)
  if (n > 1 && words) add(` (${words})`)
  const site = host(input.target)
  if (site) { add(' on '); add(site, 'target') }
  if (input.kind !== 'arrival-steps') { add(' for '); add(duration(input.seconds), 'traffic') }
  add('. ')
  const rules = input.rules.map(rule)
  if (rules.length) {
    add('Passes if ')
    rules.forEach((text, i) => { if (i) add(i === rules.length - 1 ? ' and ' : ', '); add(text, 'must') })
    add('.')
  } else add('No pass rules yet.')
  return parts
}

export const sentenceText = (parts: SentencePart[]) => parts.map(p => p.text).join('').trim()
