const measurement = new Intl.NumberFormat('en-US', { maximumFractionDigits: 2 })
const oneDecimal = new Intl.NumberFormat('en-US', { maximumFractionDigits: 1 })
const whole = new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 })

export const isMeasurement = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value)

export function formatNumber(value: unknown, missing = 'Unavailable', fractionDigits: 0 | 1 | 2 = 2) {
  const formatter = fractionDigits === 0 ? whole : fractionDigits === 1 ? oneDecimal : measurement
  return isMeasurement(value) ? formatter.format(value) : missing
}

export function formatCount(value: unknown, missing = 'Unavailable') {
  return isMeasurement(value) ? whole.format(value) : missing
}

export function formatDuration(ms: unknown, missing = 'Unavailable') {
  if (!isMeasurement(ms)) return missing
  // Decide ms or s after rounding, so 999.996 ms reads "1.0 s", not "1,000 ms".
  const abs = Math.abs(ms)
  const rounded = Number(abs.toFixed(2))
  const text = rounded >= 1000 ? oneDecimal.format(rounded / 1000) + ' s' : measurement.format(rounded) + ' ms'
  return (ms < 0 && rounded !== 0 ? '−' : '') + text
}

const twoSignificant = new Intl.NumberFormat('en-US', { maximumSignificantDigits: 2 })

/**
 * The value is in percentage points. Multiply fractions by 100 before calling.
 * A non-zero rate never reads "0%": 3 failures in 10,000 requests is 0.03%.
 */
export function formatPercent(value: unknown, missing = 'Unavailable') {
  if (!isMeasurement(value)) return missing
  const abs = Math.abs(value)
  if (abs === 0) return '0%'
  const sign = value < 0 ? '−' : ''
  if (abs < 0.01) return (value < 0 ? '>−' : '<') + '0.01%'
  return sign + (abs < 1 ? twoSignificant.format(abs) : oneDecimal.format(abs)) + '%'
}

/** An axis label: compact from 1,000 ("2.5K", "10K"), otherwise as many decimals as the tick step has. */
export function formatTick(value: number, step: number) {
  if (Math.abs(value) >= 1000) return new Intl.NumberFormat('en-US', { notation: 'compact', maximumSignificantDigits: 3 }).format(value)
  const decimals = Math.min(6, (String(Number(step.toPrecision(6))).split('.')[1] || '').length)
  return new Intl.NumberFormat('en-US', { maximumFractionDigits: decimals }).format(value)
}

export function formatChange(value: unknown, unit = '') {
  if (!isMeasurement(value)) return 'Unavailable'
  const magnitude = Math.abs(value)
  // A change under 0.01 points is no change worth a sign.
  if (unit === '%' && magnitude < 0.01) return '0%'
  const result = unit === '%' ? formatPercent(magnitude)
    : unit === 'ms' ? formatDuration(magnitude)
    : unit === 'requests' ? formatCount(magnitude) : oneDecimal.format(magnitude) + (unit ? ' ' + unit : '')
  return (value && !/^0(?: |%|$)/.test(result) ? value < 0 ? '−' : '+' : '') + result
}

const ruleOperators: Record<string, string> = {
  '<=': '≤', lte: '≤', gte: '≥', '>=': '≥', eq: '=', ne: '≠', '!=': '≠', lt: '<', gt: '>',
}
export function formatRuleOperator(op: string) {
  return Object.hasOwn(ruleOperators, op) ? ruleOperators[op] : op
}

export function measurementTicks(maximum: number, count = 4): { ticks: number[]; top: number } {
  const end = maximum > 0 && Number.isFinite(maximum) ? maximum : 1
  const raw = end / count
  const power = 10 ** Math.floor(Math.log10(raw))
  const step = ([1, 2, 2.5, 5, 10].find(n => n * power >= raw * (1 - 1e-9)) || 10) * power
  const intervals = Math.max(1, Math.ceil(end / step - 1e-9))
  const ticks = Array.from({ length: intervals + 1 }, (_, index) => Number((index * step).toPrecision(12)))
  return { ticks, top: ticks[intervals] }
}

export const urlParts = (url: string) => url.split(/(?<=[/?])/).filter(Boolean)
