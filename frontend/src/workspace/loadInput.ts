/* Review → Edit load: checks on the typed peak users and duration (pure, unit tested).
 * The limits match the server's /api/load-profile. */

const MAX_USERS = 1_000_000
const MAX_SECONDS = 7 * 24 * 3600

const wholeIn = (text: string, low: number, high: number) => /^\d+$/.test(text.trim()) && +text >= low && +text <= high

/** What is wrong with the typed load, in a sentence, or '' when it can be used. */
export function loadInputProblem(users: string, duration: string, minSeconds = 3): string {
  if (!wholeIn(users, 1, MAX_USERS)) return 'Peak users must be a whole number from 1 to 1,000,000.'
  if (!wholeIn(duration, minSeconds, MAX_SECONDS))
    return `Duration must be a whole number of seconds from ${minSeconds} to 604,800 (7 days).`
  return ''
}

/** "1 row", "1,200 rows". */
export const countOf = (n: number, word: string) => `${(n || 0).toLocaleString('en-US')} ${word}${n === 1 ? '' : 's'}`

/** "Load shape: 1 user for 5s → 10 users for 60s". */
export function loadShapeText(stages: { target_users: number, duration_seconds: number }[]): string {
  return stages.length ? 'Load shape: ' + stages.map(s => `${s.target_users} user${s.target_users === 1 ? '' : 's'} for ${s.duration_seconds}s`).join(' → ') : ''
}
