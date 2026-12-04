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
