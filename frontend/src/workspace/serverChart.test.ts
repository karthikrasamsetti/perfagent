import { describe, expect, it } from 'vitest'
import { clientMinutes, serverChart } from './serverChart'

const timeline = { points: [0, 1, 2, 3].map(m => ({ t: m * 60, p95: [200, 210, 220, 600][m], requests: 100 })) }
const metric = (key: string, values: number[]) => ({ key, per_minute: values.map((value, minute) => ({ minute, value })) })

describe('serverChart', () => {
  it('weights the client p95 by requests within a minute', () => {
    const minutes = clientMinutes({ points: [{ t: 0, p95: 100, requests: 1 }, { t: 30, p95: 400, requests: 3 }, { t: 60, p95: null, requests: 5 }] })
    expect([...minutes]).toEqual([[0, 325]])
  })

  it('draws client, server and CPU lines with classes, not script or colours', () => {
    const chart = serverChart({ metrics: [metric('latency_p95_ms', [150, 150, 160, 400]), metric('cpu_pct', [40, 45, 50, 70])] }, timeline)
    expect(chart.match(/<polyline/g)).toHaveLength(3)
    expect(chart).toContain('server-line cpu')
    expect(chart).toContain('CPU (right scale)')
    expect(chart).not.toMatch(/<script|stroke="#/)
  })

  it('draws nothing without server latency or CPU', () => {
    expect(serverChart({ metrics: [metric('memory_pct', [10, 20])] }, timeline)).toBe('')
    expect(serverChart(null, timeline)).toBe('')
  })
})
