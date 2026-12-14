/** Horizontal distances follow elapsed time. Vertical distances follow the configured rate. */
export function plannedLoadArea(start: number, stages: { duration: number; target: number }[]) {
  const duration = stages.reduce((sum, stage) => sum + stage.duration, 0)
  const peak = Math.max(1, start, ...stages.map(stage => stage.target))
  let elapsed = 0
  const point = (time: number, value: number) => `${time / duration * 100}% ${100 - value / peak * 100}%`
  const targets = duration ? stages.map(stage => {
    elapsed += stage.duration
    return point(elapsed, stage.target)
  }) : []
  return {
    duration, peak,
    polygon: duration ? ['0% 100%', point(0, start), ...targets, '100% 100%'].join(',') : '',
  }
}

type LoadProfile = {
  stages?: { duration_seconds: number; target_users: number }[]
  arrival_rate?: number | null
  target_request_rate?: number | null
  start_users?: number | null
  executor_options?: {
    executor?: string; iterations?: number | null; start_rate?: number; duration_seconds?: number
    rate_stages?: { duration_seconds: number; target_rate: number }[]
  } | null
}

/** The planned-load shape for a plan's load profile, as Review draws it; null when it has no time shape. */
export function planLoadShape(profile: LoadProfile | undefined | null) {
  if (!profile) return null
  const options = profile.executor_options
  if (options?.iterations != null) return null
  const stages = profile.stages ?? []
  const rampRate = options?.executor === 'ramping-arrival-rate'
  const levels = rampRate
    ? (options?.rate_stages ?? []).map(stage => ({ duration: stage.duration_seconds, target: stage.target_rate }))
    : stages.map(stage => ({ duration: stage.duration_seconds, target: stage.target_users }))
  const arrival = profile.arrival_rate || 0
  const duration = arrival
    ? (levels.reduce((sum, stage) => sum + stage.duration, 0) || Number(options?.duration_seconds ?? 0))
    : levels.reduce((sum, stage) => sum + stage.duration, 0)
  if (!duration) return null
  const peakUsers = Math.max(0, ...stages.map(stage => stage.target_users))
  const start = arrival || (rampRate ? options?.start_rate ?? 0 : options?.executor === 'constant-vus' ? peakUsers : profile.start_users || 0)
  const chart = plannedLoadArea(start, arrival ? [{ duration, target: arrival }] : levels)
  if (!chart.polygon) return null
  const unit = arrival || rampRate ? (profile.target_request_rate ? 'req/s' : 'iterations/s') : 'virtual users'
  return { polygon: chart.polygon, maximum: arrival || chart.peak, unit, duration }
}
