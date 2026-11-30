// Migration fidelity: a side-by-side table of what a migrated k6 script keeps,
// approximates or drops when it becomes a PerfAgent draft plan. The rows come from
// POST /api/scripts/extract-plan (`fidelity` and `fidelity_summary`).

export type FidelityStatus = 'preserved' | 'changed' | 'unsupported'

export interface FidelityRow {
  area: string
  item: string
  status: FidelityStatus
  source: string
  result: string
  note?: string
}

export interface FidelityCounts {
  preserved: number
  changed: number
  unsupported: number
}

export interface FidelityGroup {
  area: string
  label: string
  rows: FidelityRow[]
  counts: FidelityCounts
}

export const fidelityStatuses: FidelityStatus[] = ['preserved', 'changed', 'unsupported']

export const fidelityStatusLabels: Record<FidelityStatus, string> = {
  preserved: 'Preserved',
  changed: 'Changed',
  unsupported: 'Unsupported',
}

export const fidelityAreaLabels: Record<string, string> = {
  requests: 'Requests',
  checks: 'Checks',
  correlation: 'Correlation',
  data: 'Test data',
  pacing: 'Pacing',
  load: 'Load',
  thresholds: 'Pass rules',
  journeys: 'Journeys and groups',
  setup: 'Setup and teardown',
  other: 'Other',
}

const emptyCounts = (): FidelityCounts => ({ preserved: 0, changed: 0, unsupported: 0 })

function isStatus(value: unknown): value is FidelityStatus {
  return value === 'preserved' || value === 'changed' || value === 'unsupported'
}

/** Rows grouped by area, in the order the areas first appear (the API sorts them). */
export function groupFidelity(rows: readonly FidelityRow[]): FidelityGroup[] {
  const groups = new Map<string, FidelityGroup>()
  for (const row of rows) {
    if (!row || !isStatus(row.status)) continue
    let group = groups.get(row.area)
    if (!group) {
      group = { area: row.area, label: fidelityAreaLabels[row.area] || row.area, rows: [], counts: emptyCounts() }
      groups.set(row.area, group)
    }
    group.rows.push(row)
    group.counts[row.status] += 1
  }
  return [...groups.values()]
}

export function countFidelity(rows: readonly FidelityRow[]): FidelityCounts {
  const counts = emptyCounts()
  for (const row of rows) if (row && isStatus(row.status)) counts[row.status] += 1
  return counts
}

function escapeHtml(value: unknown): string {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

export function countsText(counts: FidelityCounts): string {
  return fidelityStatuses.map(status => `${counts[status]} ${fidelityStatusLabels[status].toLowerCase()}`).join(' · ')
}

function badge(status: FidelityStatus, text = fidelityStatusLabels[status]): string {
  return `<span class="fidelity-badge" data-status="${status}">${escapeHtml(text)}</span>`
}

/** An accessible HTML table (escaped) comparing the original script with the draft. */
export function fidelityTableHtml(rows: readonly FidelityRow[], idPrefix = 'migrationFidelity'): string {
  const groups = groupFidelity(rows)
  if (!groups.length) return ''
  const counts = countFidelity(rows)
  const title = `${idPrefix}Title`
  const totals = fidelityStatuses
    .map(status => `<li>${badge(status, `${counts[status]} ${fidelityStatusLabels[status].toLowerCase()}`)}</li>`)
    .join('')
  const body = groups.map(group => {
    const head = `<tr class="fidelity-area"><th scope="rowgroup" colspan="4">${escapeHtml(group.label)}`
      + ` <span class="fidelity-area-counts">${escapeHtml(countsText(group.counts))}</span></th></tr>`
    const items = group.rows.map(row => {
      const note = row.note ? `<small>${escapeHtml(row.note)}</small>` : ''
      return `<tr data-status="${row.status}"><th scope="row">${escapeHtml(row.item)}</th>`
        + `<td>${badge(row.status)}</td>`
        + `<td><code>${escapeHtml(row.source)}</code></td>`
        + `<td>${escapeHtml(row.result)}${note}</td></tr>`
    }).join('')
    return `<tbody>${head}${items}</tbody>`
  }).join('')
  const attention = counts.unsupported
    ? `${counts.unsupported} item${counts.unsupported === 1 ? '' : 's'} from the script will not be measured by the draft.`
    : counts.changed
      ? 'Everything was carried over, but some items are approximated.'
      : 'Everything PerfAgent found in the script was carried over as written.'
  return `<section class="migration-fidelity" aria-labelledby="${title}">`
    + `<h4 id="${title}">Migration fidelity</h4>`
    + `<p class="hint">Compare the original script with the draft before you accept it. ${escapeHtml(attention)}</p>`
    + `<ul class="fidelity-totals" aria-label="Totals">${totals}</ul>`
    + '<div class="fidelity-scroll"><table>'
    + '<caption class="sr-only">What the original k6 script does and what the PerfAgent draft will do, grouped by area</caption>'
    + '<thead><tr><th scope="col">Item</th><th scope="col">Status</th>'
    + '<th scope="col">Original script</th><th scope="col">PerfAgent draft</th></tr></thead>'
    + body
    + '</table></div></section>'
}
