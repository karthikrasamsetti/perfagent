/** F3: load from several regions. The same rules as the server (gitexport/regions.py), so the
 *  form can say what is wrong before saving. The server checks again. */

export type LoadRegion = {
  name: string
  github_runs_on: string[]
  azure_pool: string | null
  weight: number
  machines: number
}

export const REGION_LIMITS = { regions: 5, machines: 20, perRegion: 10, weight: 10, labels: 3 }

const NAME = /^[a-z][a-z0-9-]{0,23}$/
const LABEL = /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/
const POOL = /^[A-Za-z0-9]([A-Za-z0-9 ._-]{0,62}[A-Za-z0-9])?$/

export function emptyRegion(): LoadRegion {
  return { name: '', github_runs_on: [], azure_pool: null, weight: 1, machines: 1 }
}

/** Runner labels as typed: comma or space separated. */
export function parseLabels(text: string): string[] {
  return text.split(/[\s,]+/).map(label => label.trim()).filter(Boolean)
}

/** The first problem with these regions for the chosen CI systems, or '' when they are fine. */
export function regionProblem(regions: LoadRegion[], ci: string[]): string {
  if (regions.length > REGION_LIMITS.regions) return `Use at most ${REGION_LIMITS.regions} regions.`
  const names = new Set<string>()
  let machines = 0
  for (const region of regions) {
    const label = region.name || 'A region'
    if (!NAME.test(region.name)) return `${label}: use lowercase letters, digits and dashes, starting with a letter (at most 24).`
    if (region.name === 'all') return 'The region name "all" is reserved.'
    if (names.has(region.name)) return `${region.name} is listed twice.`
    names.add(region.name)
    if (region.github_runs_on.length > REGION_LIMITS.labels) return `${label}: use at most ${REGION_LIMITS.labels} runner labels.`
    if (new Set(region.github_runs_on).size !== region.github_runs_on.length) return `${label}: each runner label once only.`
    const badLabel = region.github_runs_on.find(item => !LABEL.test(item))
    if (badLabel) return `${label}: "${badLabel}" is not a runner label. Use letters, digits, dots, dashes and underscores.`
    if (region.azure_pool && !POOL.test(region.azure_pool)) return `${label}: the agent pool name has characters Azure does not allow.`
    if (region.azure_pool?.toLowerCase() === 'microsoft-hosted') return `${label}: Microsoft-hosted agents cannot be placed in a region. Name your own agent pool.`
    if (ci.includes('github') && !region.github_runs_on.length) return `${label}: enter the GitHub runner labels for this region.`
    if (ci.includes('azure') && !region.azure_pool) return `${label}: enter the Azure agent pool for this region.`
    if (!(region.weight >= 1 && region.weight <= REGION_LIMITS.weight)) return `${label}: weight is 1 to ${REGION_LIMITS.weight}.`
    if (!(region.machines >= 1 && region.machines <= REGION_LIMITS.perRegion)) return `${label}: machines are 1 to ${REGION_LIMITS.perRegion}.`
    machines += region.machines
  }
  if (machines > REGION_LIMITS.machines) return `All regions together can use at most ${REGION_LIMITS.machines} machines.`
  return ''
}

/** Each region's planned share of the load, in whole percent. */
export function regionShares(regions: LoadRegion[]): { name: string; machines: number; percent: number }[] {
  const total = regions.reduce((sum, region) => sum + region.weight, 0)
  return regions.map(region => ({
    name: region.name,
    machines: region.machines,
    percent: total ? Math.round((region.weight / total) * 100) : 0,
  }))
}

/** "eu-west (2 machines), us-east (1 machine)" */
export function loadFromLine(regions: Pick<LoadRegion, 'name' | 'machines'>[]): string {
  return regions.map(region => `${region.name} (${region.machines} machine${region.machines === 1 ? '' : 's'})`).join(', ')
}
