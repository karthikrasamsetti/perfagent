/* Client p95 beside the server's own p95 and CPU, minute by minute (F1). Static SVG with
   classes only, so the theme colours apply and no script runs inside it. */

type Point = { t?: number; p95?: number | null; requests?: number }
type Metric = { key?: string; per_minute?: { minute: number; value: number | null }[] }
export type ServerMetrics = { source?: string; metrics?: Metric[]; pending?: boolean; errors?: string[] }

export const SOURCE_LABELS: Record<string, string> = {
  prometheus: 'Prometheus', datadog: 'Datadog', newrelic: 'New Relic', dynatrace: 'Dynatrace', azure: 'Azure Monitor',
}

export function clientMinutes(timeline: { points?: Point[] } | null | undefined): Map<number, number> {
  const sums = new Map<number, [number, number]>()
  for (const point of timeline?.points || []) {
    const requests = point.requests || 0
    if (point.p95 == null || !requests) continue
    const minute = Math.floor((point.t || 0) / 60)
    const [total, count] = sums.get(minute) || [0, 0]
    sums.set(minute, [total + point.p95 * requests, count + requests])
  }
  return new Map([...sums].map(([minute, [total, count]]) => [minute, total / count]))
}

function serverMinutes(metric: Metric | undefined): Map<number, number> {
  return new Map((metric?.per_minute || []).filter(item => item.value != null).map(item => [item.minute, item.value as number]))
}

export function serverChart(server: ServerMetrics | null | undefined, timeline: { points?: Point[] } | null | undefined): string {
  const metrics = new Map((server?.metrics || []).map(metric => [metric.key, metric]))
  const client = clientMinutes(timeline)
  const latency = serverMinutes(metrics.get('latency_p95_ms'))
  const cpu = serverMinutes(metrics.get('cpu_pct'))
  if (!latency.size && !cpu.size) return ''
  const minutes = [...new Set([...client.keys(), ...latency.keys(), ...cpu.keys()])].sort((a, b) => a - b)
  const first = minutes[0], last = Math.max(minutes[minutes.length - 1], first + 1)
  const width = 640, height = 180, left = 52, right = 44, top = 12, bottom = 26
  const msTop = Math.max(1, ...client.values(), ...latency.values()) * 1.1
  const x = (minute: number) => left + (minute - first) / (last - first) * (width - left - right)
  const y = (value: number, scale: number) => top + (1 - value / scale) * (height - top - bottom)
  const line = (values: Map<number, number>, scale: number, kind: string) => values.size
    ? `<polyline class="server-line ${kind}" points="${[...values].sort((a, b) => a[0] - b[0]).map(([m, v]) => `${x(m).toFixed(1)},${y(v, scale).toFixed(1)}`).join(' ')}"/>`
    : ''
  const label = 'Client and server response times by minute' + (cpu.size ? ", with the server's CPU" : '')
  const keys = [client.size && ['client', 'Client p95'], latency.size && ['server', 'Server p95'], cpu.size && ['cpu', 'CPU (right scale)']]
    .filter(Boolean) as [string, string][]
  return `<figure class="server-chart"><figcaption>${label}.</figcaption>` +
    `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="${label}.">` +
    `<line class="server-axis" x1="${left}" y1="${height - bottom}" x2="${width - right}" y2="${height - bottom}"/>` +
    `<text x="${left - 6}" y="${top + 8}" text-anchor="end">${Number(msTop.toPrecision(3))} ms</text>` +
    `<text x="${left - 6}" y="${height - bottom}" text-anchor="end">0</text>` +
    (cpu.size ? `<text x="${width - right + 6}" y="${top + 8}">100%</text>` : '') +
    `<text x="${left}" y="${height - 8}">minute ${first + 1}</text>` +
    `<text x="${width - right}" y="${height - 8}" text-anchor="end">minute ${last + 1}</text>` +
    line(client, msTop, 'client') + line(latency, msTop, 'server') + line(cpu, 100, 'cpu') +
    `</svg><div class="server-keys">${keys.map(([kind, text]) => `<span class="server-key ${kind}">${text}</span>`).join('')}</div></figure>`
}
