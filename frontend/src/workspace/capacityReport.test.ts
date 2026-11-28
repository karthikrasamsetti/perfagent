import { describe, expect, it } from 'vitest'
import { capacityReportHtml, type CapacityFindings } from './capacityReport'

const findings = (): CapacityFindings => ({
  intent: 'breaking_point',
  answer: 'Highest tested load meeting your requirements: 100 VUs (stage 2).',
  note: 'Stage values are sampled.',
  rules: [{ label: 'p95 < 500 ms' }],
  stages: [
    { index: 1, planned_load: '50 VUs', covered: true, rps: 20, p95_ms: 200, error_rate: 0, active_vus: 50, within_rules: true, breaches: [] },
    { index: 2, planned_load: '150 VUs', covered: true, rps: 55.123, p95_ms: 900, error_rate: 0.0125, active_vus: 150,
      within_rules: false, breaches: [{ rule: 'p95 < 500 ms', measured: '900 ms' }] },
    { index: 3, planned_load: '0 VUs', covered: false, rps: null, p95_ms: null, error_rate: null, active_vus: null, within_rules: null, breaches: [] },
  ],
})

describe('capacity by stage', () => {
  it('renders the answer, every stage and its rule outcome', () => {
    const html = capacityReportHtml(findings())
    expect(html).toContain('Capacity by stage')
    expect(html).toContain('<span class="pill pass">Yes</span>')
    expect(html).toContain('p95 &lt; 500 ms · 900 ms')
    expect(html).toContain('55.12 req/s')
    expect(html).toContain('1.25%')
    expect(html).toContain('No samples')
    expect(html).not.toContain('Rate limited')
  })

  it('escapes server text', () => {
    const data = findings()
    data.answer = '<img src=x onerror=alert(1)>'
    data.stages[0].planned_load = '"><script>'
    const html = capacityReportHtml(data)
    expect(html).not.toContain('<img')
    expect(html).not.toContain('<script>')
    expect(html).toContain('&lt;img src=x onerror=alert(1)&gt;')
    expect(html).toContain('&quot;&gt;&lt;script&gt;')
  })

  it('shows throttling separately for rate-limit tests', () => {
    const html = capacityReportHtml({ ...findings(), intent: 'rate_limit' },
      { count: 600, share: 0.2, other_http_failures: 0, first_seen_s: 41, stage: 3 })
    expect(html).toContain('Rate limited (HTTP 429): 600 requests · 20.00% of all requests · first seen near 41 s (stage 3)')
  })

  it('renders nothing without stage findings', () => {
    expect(capacityReportHtml(null)).toBe('')
    expect(capacityReportHtml(undefined)).toBe('')
    expect(capacityReportHtml({ ...findings(), stages: [] })).toBe('')
  })
})
