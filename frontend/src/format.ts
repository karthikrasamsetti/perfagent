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
  const abs = Math.abs(ms)
  return (ms < 0 ? '−' : '') + (abs >= 1000 ? oneDecimal.format(abs / 1000) + ' s' : measurement.format(abs) + ' ms')
}

/** The value is in percentage points. Multiply fractions by 100 before calling. */
export function formatPercent(value: unknown, missing = 'Unavailable') {
  if (!isMeasurement(value)) return missing
  const magnitude = oneDecimal.format(Math.abs(value))
  return (value < 0 && magnitude !== '0' ? '−' : '') + magnitude + '%'
}

export function formatChange(value: unknown, unit = '') {
  if (!isMeasurement(value)) return 'Unavailable'
  const magnitude = Math.abs(value)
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
