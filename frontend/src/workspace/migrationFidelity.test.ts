import { describe, expect, it } from 'vitest'
import { countFidelity, fidelityTableHtml, groupFidelity, type FidelityRow } from './migrationFidelity'

const rows: FidelityRow[] = [
  { area: 'checks', item: 'Login: is 200', status: 'preserved', source: '(r) => r.status === 200', result: 'Status is 200', note: '' },
  { area: 'checks', item: 'Login: has items', status: 'changed', source: "r.json('items').length > 0", result: 'JSON field items exists', note: 'Only presence is checked.' },
  { area: 'pacing', item: 'Main journey: think time', status: 'changed', source: '2 pause(s)', result: '1–2 s after each step', note: '' },
  { area: 'other', item: 'WebSocket traffic', status: 'unsupported', source: "import … from 'k6/ws'", result: 'Not in the plan.', note: '<b>only HTTP</b>' },
]

describe('migration fidelity', () => {
  it('groups rows by area with counts per status', () => {
    const groups = groupFidelity(rows)
    expect(groups.map(group => group.label)).toEqual(['Checks', 'Pacing', 'Other'])
    expect(groups[0].counts).toEqual({ preserved: 1, changed: 1, unsupported: 0 })
    expect(countFidelity(rows)).toEqual({ preserved: 1, changed: 2, unsupported: 1 })
  })

  it('renders an accessible, escaped table with text status labels', () => {
    const html = fidelityTableHtml(rows)
    expect(html).toContain('<table>')
    expect(html).toContain('<th scope="col">Original script</th>')
    expect(html).toContain('<th scope="rowgroup" colspan="4">Checks')
    expect(html).toContain('<th scope="row">Login: is 200</th>')
    expect(html).toContain('>Preserved</span>')
    expect(html).toContain('>Unsupported</span>')
    expect(html).toContain('data-status="changed">2 changed</span>')
    expect(html).toContain('Checks <span class="fidelity-area-counts">1 preserved · 1 changed · 0 unsupported</span>')
    expect(html).toContain('1 item from the script will not be measured')
    expect(html).toContain('&lt;b&gt;only HTTP&lt;/b&gt;')
    expect(html).not.toContain('<b>only HTTP</b>')
  })

  it('renders nothing without rows', () => {
    expect(fidelityTableHtml([])).toBe('')
  })
})
