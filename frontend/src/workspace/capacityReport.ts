import { formatCount, formatDuration, formatNumber, formatPercent } from '../format'

// "Capacity by stage" in the web report. The server computes every value
// (src/perfagent/analyzer/capacity.py); this module only escapes and lays it out.

export interface CapacityBreach { rule: string; measured: string }

export interface CapacityStage {
  index: number
  planned_load: string
  covered: boolean
  rps: number | null
  p95_ms: number | null
  error_rate: number | null
  active_vus: number | null
  within_rules: boolean | null
  breaches: CapacityBreach[]
}

export interface CapacityFindings {
  intent: string | null
  answer: string
  note: string
  rules: { label: string }[]
  unjudged_rules?: string[]
  rules_note?: string | null
  stages: CapacityStage[]
}

export interface ThrottlingEvidence {
  count: number
  share: number | null
  other_http_failures?: number
  first_seen_s?: number | null
  stage?: number | null
}

export function escapeHtml(value: unknown): string {
  return String(value).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;')
}

const finite = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value)
const number = (value: unknown, unit = '') =>
  finite(value) ? escapeHtml(formatNumber(value) + unit) : 'Unavailable'
const percent = (value: unknown) => finite(value) ? escapeHtml(formatPercent(value * 100)) : 'Unavailable'

function withinCell(stage: CapacityStage): string {
  if (stage.within_rules === true) return '<span class="pill pass">Yes</span>'
  if (stage.within_rules === false) {
    const detail = (stage.breaches || []).map(item => item.rule + ' · ' + item.measured).join('; ')
    return '<span class="pill fail">No</span> <span class="capacity-breach">' + escapeHtml(detail) + '</span>'
  }
  return '<span class="pill na">' + (stage.covered ? 'Not judged' : 'No samples') + '</span>'
}

export function capacityReportHtml(capacity: CapacityFindings | null | undefined,
  throttling?: ThrottlingEvidence | null): string {
  if (!capacity || !Array.isArray(capacity.stages) || !capacity.stages.length) return ''
  const rows = capacity.stages.map(stage => '<tr><th scope="row">' + escapeHtml(stage.index) + '</th><td>' +
    escapeHtml(stage.planned_load) + '</td><td>' + number(stage.rps, ' req/s') + '</td><td>' + formatDuration(stage.p95_ms) +
    '</td><td>' + percent(stage.error_rate) + '</td><td>' + formatCount(stage.active_vus) + '</td><td>' + withinCell(stage) +
    '</td></tr>').join('')
  let limited = ''
  if (throttling && (throttling.count > 0 || capacity.intent === 'rate_limit')) {
    const share = finite(throttling.share) ? ' · ' + percent(throttling.share) + ' of all requests' : ''
    const seen = finite(throttling.first_seen_s)
      ? ' · first seen near ' + escapeHtml(throttling.first_seen_s) + ' s' + (throttling.stage ? ' (stage ' + escapeHtml(throttling.stage) + ')' : '')
      : ''
    limited = '<p class="capacity-throttling">Rate limited (HTTP 429): ' + escapeHtml(formatCount(throttling.count)) +
      ' requests' + share + seen + '. Other HTTP failures: ' + escapeHtml(formatCount(throttling.other_http_failures ?? 0)) + '.</p>'
  }
  let rules = capacity.rules_note || ('Judged against ' + capacity.rules.map(rule => rule.label).join(', ') + '.')
  if (capacity.unjudged_rules?.length) rules += ' Not judged per stage: ' + capacity.unjudged_rules.join(', ') + '.'
  return '<h2>Capacity by stage</h2><p class="capacity-answer"><strong>' + escapeHtml(capacity.answer) + '</strong></p>' + limited +
    '<p class="hint">' + escapeHtml(rules) + ' ' + escapeHtml(capacity.note) + '</p>' +
    '<div class="table-scroll" role="region" aria-label="Capacity by stage" tabindex="0"><table><thead><tr><th>Stage</th>' +
    '<th>Planned load</th><th>Measured rps</th><th>p95 (sampled)</th><th>Error rate</th><th>Peak virtual users (sampled)</th>' +
    '<th>Within rules?</th></tr></thead><tbody>' + rows + '</tbody></table></div>'
}

export function renderCapacityReport(host: HTMLElement | null, capacity: CapacityFindings | null | undefined,
  throttling?: ThrottlingEvidence | null): void {
  if (!host) return
  const markup = capacityReportHtml(capacity, throttling)
  host.hidden = !markup
  host.innerHTML = markup
}
