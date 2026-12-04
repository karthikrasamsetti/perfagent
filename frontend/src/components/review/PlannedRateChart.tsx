import { plannedLoadArea } from '../../workspace/plannedLoad'

export type RateStage = { duration_seconds: number; target_rate: number }

export function PlannedRateChart({ stages, startRate = 0 }: { stages: RateStage[], startRate?: number }) {
  const chart = plannedLoadArea(startRate, stages.map(stage => ({
    duration: stage.duration_seconds, target: stage.target_rate,
  })))
  if (!chart.duration) return null

  return <figure className="review-load-chart guided-rate-chart" aria-label="Planned requests per second over time">
    <div className="review-load-axis"><span>{chart.peak} req/s</span><span>0</span></div>
    <div className="review-load-plot" aria-hidden="true"><div style={{ clipPath: `polygon(${chart.polygon})` }} /></div>
    <figcaption><span>0 s</span><span>{chart.duration} s total</span></figcaption>
  </figure>
}
