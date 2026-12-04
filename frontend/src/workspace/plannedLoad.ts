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
