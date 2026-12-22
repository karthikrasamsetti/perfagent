/* Review → journey pause (think time): one typed bound, checked before it is kept. Pure, unit tested. */
export type ThinkTime = { min_seconds: number, max_seconds: number }

export function thinkTimeEdit(think: ThinkTime, field: 'min' | 'max', text: string): { value: ThinkTime } | { error: string } {
  const value = Number(text)
  if (!text.trim() || !Number.isFinite(value) || value < 0) return { error: 'Enter a pause of 0 seconds or more.' }
  if (field === 'min') return { value: { min_seconds: value, max_seconds: Math.max(think.max_seconds, value) } }
  if (value < think.min_seconds)
    return { error: `The longest pause must be at least the shortest (${think.min_seconds} second${think.min_seconds === 1 ? '' : 's'}).` }
  return { value: { min_seconds: think.min_seconds, max_seconds: value } }
}
